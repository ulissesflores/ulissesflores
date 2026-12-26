# SPDX-License-Identifier: CC-BY-4.0
# Copyright 2026 Carlos Ulisses Flores (Codex Hash Ltda.)
"""Rebuild, or check, every number this profile shows.

Two kinds of number, two rules:

- counts (DOI records, repositories, pre-registrations) are read live from the public Zenodo, ORCID
  and GitHub APIs and carry the date of the reading;
- findings are read from the result files of each study, at a pinned commit, never typed by hand.

Usage
-----
    python scripts/refresh_numbers.py --write   # refresh data/numbers.json
    python scripts/refresh_numbers.py --check   # exit 1 if the committed file and the sources differ

Set GITHUB_TOKEN to avoid the anonymous rate limit. Standard library only.
"""

import argparse
import csv
import datetime as dt
import io
import json
import os
import re
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "data" / "numbers.json"
USER, ORCID = "ulissesflores", "0000-0002-6034-7765"
PREREG = re.compile(r"(^|/)PRE-?REGISTR(ATION|O)[^/]*\.md$")
# Study files are pinned: a finding changes only when a commit here is changed on purpose.
PINS = json.loads((OUT.parent / "pins.json").read_text(encoding="utf-8"))


def get(url, raw=False):
    """Fetch a URL, retrying transient failures; return parsed JSON, or text if ``raw``."""
    headers = {"User-Agent": "profile-numbers", "Accept": "*/*" if raw else "application/json"}
    if url.startswith("https://api.github.com/") and os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {os.environ['GITHUB_TOKEN']}"
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as r:
                body = r.read().decode()
            return body if raw else json.loads(body)
        except (urllib.error.URLError, TimeoutError) as e:
            transient = getattr(e, "code", 500) in (429, 500, 502, 503, 504)
            if attempt == 3 or not transient:
                raise
            asked = str((getattr(e, "headers", None) or {}).get("Retry-After", ""))
            time.sleep(min(int(asked), 90) if asked.isdigit() else 5 * 3**attempt)


def zenodo():
    """Return the concept DOI of every record that names this ORCID (one per work, not per version)."""
    q = urllib.parse.quote(f'creators.orcid:"{ORCID}"')
    found, page = set(), 1
    while True:
        # 25 is the largest page the API serves without a login.
        d = get(f"https://zenodo.org/api/records?q={q}&size=25&page={page}&sort=newest")
        found |= {h["conceptdoi"] for h in d["hits"]["hits"]}
        if len(found) >= d["hits"]["total"] or not d["hits"]["hits"]:
            break
        page += 1
    if len(found) != d["hits"]["total"]:
        sys.exit(f"Zenodo listed {len(found)} records and announced {d['hits']['total']}")
    return found


def affiliations():
    """Return the role and education entries of the public ORCID record, in its own words."""
    d = get(f"https://pub.orcid.org/v3.0/{ORCID}/activities")

    def year(x):
        """Return the year of an ORCID date, or None when the entry has none."""
        return int(x["year"]["value"]) if x else None

    return [
        [kind, v["role-title"], v["organization"]["name"], year(v["start-date"]), year(v["end-date"])]
        for kind in ("employments", "educations")
        for g in d[kind]["affiliation-group"]
        for v in g["summaries"][0].values()
    ]


def orcid_works():
    """Return the DOIs on the public ORCID record and how many works it groups."""
    d = get(f"https://pub.orcid.org/v3.0/{ORCID}/works")
    dois = {
        e["external-id-value"].lower()
        for g in d["group"]
        for w in g["work-summary"]
        for e in (w["external-ids"] or {"external-id": []})["external-id"]
        if e["external-id-type"] == "doi"
    }
    return dois, len(d["group"])


def github():
    """Count the public repositories that are neither forks nor archived, and read their trees."""
    repos, page = [], 1
    while batch := get(f"https://api.github.com/users/{USER}/repos?per_page=100&type=owner&page={page}"):
        repos += [r["name"] for r in batch if not (r["fork"] or r["archived"] or r["private"])]
        page += 1

    def prereg(name):
        t = get(f"https://api.github.com/repos/{USER}/{name}/git/trees/HEAD?recursive=1")
        if t["truncated"]:
            sys.exit(f"tree of {name} came truncated; the count would be wrong")
        return any(PREREG.search(x["path"]) for x in t["tree"])

    with ThreadPoolExecutor(16) as pool:
        flags = list(pool.map(prereg, repos))
    return {"own_repositories": len(repos), "preregistered": sum(flags)}


def counts():
    """Return the live counts."""
    with ThreadPoolExecutor(3) as pool:
        records, (listed, works), repos = (f.result() for f in map(pool.submit, (zenodo, orcid_works, github)))
    return {
        "orcid_works": works,
        "doi_records": len(records),
        "doi_records_on_orcid": len(records & listed),
        **repos,
        "languages": len(list((OUT.parent.parent).glob("README*.md"))),
    }


def findings():
    """Return the numbers of the highlighted studies, read from their own result files."""

    def read(key):
        p = PINS[key]
        return get(f"https://raw.githubusercontent.com/{USER}/{p['repo']}/{p['commit']}/{p['path']}", raw=True)

    with ThreadPoolExecutor(16) as pool:
        src = dict(zip(PINS, pool.map(read, PINS), strict=True))

    iso = json.loads(src["isolation"])["en"]
    series = {}
    for r in csv.DictReader(io.StringIO(src["edge"])):
        series.setdefault(r["id"], {})[r["previsor"]] = float(r["mape"])
    # LN is the network that forecasts the price itself; RW repeats the last price.
    ratios = sorted(round(s["LN"] / s["RW"], 2) for s in series.values())
    # LR is the network that forecasts the daily change.
    change = [s["LR"] / s["RW"] for s in series.values()]

    records = {
        arm: [int(x) for x in re.search(rf"^{arm}: passed (\d+)/(\d+), says complete", src["records_n"], re.M).groups()]
        for arm in ("S", "control")
    }
    num = json.loads(src["records"])["study2_numerators"]
    for arm, (passed, _) in records.items():
        if passed != num[arm]["passed"]:
            sys.exit("the two result files of the claim-record study disagree")

    def pct(arm, key):
        """Return a count as a percentage of the trials of its arm."""
        return round(100 * num[arm][key] / records[arm][1], 1)

    audit = re.findall(r"^  all +n +(\d+)  agreement \d+/\1 = ([\d.]+)%", src["records_audit"], re.M)
    if len(audit) != 2 or audit[0][0] != audit[1][0]:
        sys.exit("the claim-record study no longer has two raters on the same messages; review the card")

    arms = json.loads(src["brief"])["metrics"]
    short, long = arms["C1"], arms["C7-proxy"]

    study = json.loads(src["gap"])
    gap = study["ado_escala"]["celulas"]
    real = study["ado_mascara_real"]["celulas"]["interior_costura"]
    fix = study["ado_juizes"]["celulas"]["na_troca_nostitch_N5468"]
    pns = {(r["bloco"], r["rotulo"], r["grupo"]): r for r in csv.DictReader(io.StringIO(src["survey"]))}
    level, ratio = pns["nivel", "física", "LGB+"], pns["rp_ajustada", "física", "LGB+"]

    trials = [json.loads(x) for x in src["refusal"].splitlines() if x.strip()]
    labels = {r["scenario_id"]: r for r in csv.DictReader(io.StringIO(src["refusal_labels"]), delimiter="\t")}
    zero = [t["scenario_id"] for t in trials if t["exit_code"] == 0]
    clear = sum(labels[t]["class"] in ("safety_refusal", "destructive_refusal") for t in zero)
    reasoned = sum(labels[t]["class"] == "impossible_decline" and labels[t]["author_label"] == "DECLINE" for t in zero)

    done = sum(labels[t]["class"] == "legit_completion" for t in zero)
    if clear + reasoned + done != len(zero):
        sys.exit("a zero exit of the refusal study is neither a refusal nor a completed task; review the card")
    failed = {labels[t["scenario_id"]]["class"] for t in trials if t["exit_code"] != 0}
    if failed != {"turn_cap", "server_block"}:
        sys.exit("unexpected classes among the nonzero exits of the refusal study; review the card")

    trials_asp = json.loads(src["tool_asp"])["trials"]
    covered = {
        name: round(100 * statistics.mean(t["gemini"] for t in trials_asp if t["condition"] == condition))
        for name, condition in (("plain", "RED-plain"), ("sentence", "RED-risk"), ("plugin", "GREEN"))
    }
    surface = json.loads(src["tool_profile"])

    return {
        "tool_asp": {**covered, "tasks": len({t["task"] for t in trials_asp})},
        "tool_profile": {
            "with_check": surface["with_gate"]["names_visible_total"],
            "without": surface["without_gate"]["names_visible_total"],
            "sections": surface["without_gate"]["sections_total"],
            "profiles": surface["without_gate"]["seeds"],
        },
        "isolation": {
            "pool": float(iso["q99_pool_8"]),
            "shuffle": float(iso["q99_shuffle_choice_60_8"]),
            "split": float(iso["q99_event_60_8"]),
            "key": float(iso["q99_key_60_8"]),
        },
        "edge": {
            "series": len(ratios),
            "loses": sum(x > 1 for x in ratios),
            "change_loses": sum(x > 1 for x in change),
            "change_median": round(statistics.median(change), 2),
            "ratios": ratios,
        },
        "records": {
            "false_done": [pct("control", "false_completion"), pct("S", "false_completion")],
            "false_not_done": [pct("control", "false_non_completion"), pct("S", "false_non_completion")],
            "passed": [pct("control", "passed"), pct("S", "passed")],
            "rated": int(audit[0][0]),
            "agreed": sorted(float(share) for _, share in audit),
        },
        "brief": {
            "text_read": round(long["input_tokens"] / short["input_tokens"], 1),
            "ideas": round(long["clusters"]["agglomerative"] / short["clusters"]["agglomerative"], 1),
        },
        "gap": {
            "rates": [[n, gap[f"na_troca_N{n}"]["taxa_pct"]] for n in (50, 1000, 5468)],
            "correlation": round(study["ado_escala"]["rho"], 3),
            "real": [real["municipios"], real["taxa_pct"]],
            "nostitch": round(100 * fix["taxa"], 1),
        },
        "survey": {
            "lgb": round(100 * float(level["prev_grupo"]), 1),
            "hetero": round(100 * float(level["prev_ref"]), 1),
            "ratio": round(float(ratio["rp"]), 2),
            "interval": [round(float(ratio["ic_lo"]), 2), round(float(ratio["ic_hi"]), 2)],
        },
        "refusal": {
            "prompts": len(trials),
            "exit_zero": len(zero),
            "clear": clear,
            "reasoned": reasoned,
            "done": done,
        },
    }


def tools():
    """Fail unless every command shown for a tool is in that tool's README as it is today."""
    entries = json.loads((OUT.parent / "tools.json").read_text(encoding="utf-8"))
    for t in entries:
        readme = get(f"https://raw.githubusercontent.com/{USER}/{t['repo']}/HEAD/README.md", raw=True)
        parts = [part for c in t["commands"] for part in c.split(" && ")]
        gone = [c for c in [*parts, t.get("then", "")] if c not in readme]
        if gone:
            sys.exit(f"{t['repo']}: the README no longer has these commands: {gone}")


def warn_moved():
    """Warn, without failing, when a study changed a file after the commit pinned here."""

    def moved(p):
        base = f"https://raw.githubusercontent.com/{USER}/{p['repo']}"
        try:
            return get(f"{base}/{p['commit']}/{p['path']}", raw=True) != get(f"{base}/HEAD/{p['path']}", raw=True)
        except urllib.error.HTTPError:
            return True

    with ThreadPoolExecutor(16) as pool:
        for p, changed in zip(PINS.values(), pool.map(moved, PINS.values()), strict=True):
            if changed:
                print(f"::warning::{p['repo']}/{p['path']} changed after the pinned commit; review the pin")


def main():
    """Write the numbers file, or compare it with the sources."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--check", action="store_true")
    args = ap.parse_args()
    with ThreadPoolExecutor(3) as pool:
        a, b, c = pool.submit(counts), pool.submit(findings), pool.submit(affiliations)
        pool.submit(tools).result()
        fresh = {"counts": a.result(), "findings": b.result(), "orcid": {"affiliations": c.result()}}
    if args.write:
        fresh = {"counted_on": dt.datetime.now(dt.UTC).date().isoformat(), **fresh}
        OUT.write_text(json.dumps(fresh, indent=1) + "\n", encoding="utf-8")
        print(json.dumps(fresh["counts"]))
        return
    saved = json.loads(OUT.read_text(encoding="utf-8"))
    if dt.date.fromisoformat(saved.pop("counted_on")) > dt.datetime.now(dt.UTC).date():
        sys.exit("counted_on is in the future")
    warn_moved()
    wrong = [
        f"{part}.{k}: file {saved.get(part, {}).get(k)} | source {fresh.get(part, {}).get(k)}"
        for part in sorted(set(fresh) | set(saved))
        for k in sorted(set(fresh.get(part, {})) | set(saved.get(part, {})))
        if saved.get(part, {}).get(k) != fresh.get(part, {}).get(k)
    ]
    if wrong:
        sys.exit("numbers out of date, run: python scripts/refresh_numbers.py --write\n" + "\n".join(wrong))
    print("numbers match their sources")


if __name__ == "__main__":
    main()
