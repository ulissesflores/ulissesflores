# SPDX-License-Identifier: CC-BY-4.0
# Copyright 2026 Carlos Ulisses Flores (Codex Hash Ltda.)
"""Offline checks: the page is what the sources produce, and the five languages say the same.

Run with ``python -m unittest discover -s tests``. The comparison with Zenodo, ORCID, GitHub and the
study files needs the network and is ``python scripts/refresh_numbers.py --check``.
"""

import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
READMES = {p.name: p.read_text(encoding="utf-8") for p in sorted(ROOT.glob("README*.md"))}
NUM = json.loads((ROOT / "data" / "numbers.json").read_text(encoding="utf-8"))
CARD = re.compile(r'<a href="https://doi\.org/10\.5281/zenodo\.\d+"><picture>.*?alt="([^"]*)"></picture></a>')


def alts(text):
    """Return the alternative text of every picture."""
    return re.findall(r'<img [^>]*alt="([^"]*)"', text)


def digits(text):
    """Return the numbers of a text, whatever the separators of its language."""
    return sorted(re.sub(r"[.,]", "", n) for n in re.findall(r"\d[\d.,]*\d|\d", text))


def build_check(folder):
    """Run the generator in check mode and return the finished process."""
    command = [sys.executable, "scripts/build.py", "--check"]
    return subprocess.run(command, cwd=folder, capture_output=True, text=True, check=False)


class Page(unittest.TestCase):
    """What a visitor sees."""

    def test_five_languages(self):
        """The count of languages on the page is the count of READMEs."""
        self.assertEqual(len(READMES), NUM["counts"]["languages"])

    def test_generated_files_are_current(self):
        """READMEs and pictures are exactly what the sources produce."""
        run = build_check(ROOT)
        self.assertEqual(run.returncode, 0, run.stderr)

    def test_a_changed_number_is_caught(self):
        """If the data move and the page does not, the check fails and names the five READMEs."""
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "profile"
            shutil.copytree(ROOT, copy, ignore=shutil.ignore_patterns(".git"))
            data = json.loads((copy / "data" / "numbers.json").read_text(encoding="utf-8"))
            data["counts"]["doi_records"] += 1
            (copy / "data" / "numbers.json").write_text(json.dumps(data), encoding="utf-8")
            run = build_check(copy)
        self.assertNotEqual(run.returncode, 0)
        for name in READMES:
            self.assertIn(name, run.stderr)

    def test_counts_are_on_every_page(self):
        """The four counts are readable without the picture."""
        wanted = [str(NUM["counts"][k]) for k in ("orcid_works", "doi_records", "own_repositories", "preregistered")]
        for name, text in READMES.items():
            self.assertEqual(digits(alts(text)[1]), sorted(wanted), name)

    def test_languages_carry_the_same_numbers(self):
        """Picture by picture, every language states the same numbers."""
        reference = [digits(a) for a in alts(READMES["README.md"])]
        for name, text in READMES.items():
            self.assertEqual([digits(a) for a in alts(text)], reference, name)

    def test_six_cards_are_links_with_their_limit(self):
        """Each card is one link to its study, and its alternative text ends with the limit."""
        for name, text in READMES.items():
            lang = "en" if name == "README.md" else name[7:-3]
            locale = json.loads((ROOT / "locales" / f"{lang}.json").read_text(encoding="utf-8"))
            cards = CARD.findall(text)
            self.assertEqual(len(cards), 6, name)
            for alt in cards:
                self.assertIn(f"{locale['limit']}: ", alt)

    def test_tools_on_the_page(self):
        """A shown tool has its picture and its commands on every page; a hidden one has neither."""
        tools = json.loads((ROOT / "data" / "tools.json").read_text(encoding="utf-8"))
        for name, text in READMES.items():
            for tool in tools:
                link = f'<a href="https://github.com/ulissesflores/{tool["repo"]}"><picture>'
                block = "```bash\n" + "\n".join(tool["commands"]) + "\n```"
                self.assertEqual(text.count(link), int(tool["show"]), f"{name}: {tool['key']}")
                self.assertEqual(text.count(block), int(tool["show"]), f"{name}: {tool['key']}")

    def test_a_hidden_tool_returns_when_switched_on(self):
        """One switch in the data puts a tool back, with nothing else to edit."""
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "profile"
            shutil.copytree(ROOT, copy, ignore=shutil.ignore_patterns(".git", ".venv"))
            data = copy / "data" / "tools.json"
            tools = json.loads(data.read_text(encoding="utf-8"))
            for tool in tools:
                tool["show"] = True
            data.write_text(json.dumps(tools), encoding="utf-8")
            command = [sys.executable, "scripts/build.py"]
            subprocess.run(command, cwd=copy, capture_output=True, check=True)
            page = (copy / "README.md").read_text(encoding="utf-8")
        for tool in tools:
            self.assertIn(f'github.com/ulissesflores/{tool["repo"]}"><picture>', page)

    def test_no_number_is_typed_in_a_card(self):
        """Card texts take their numbers from the data; only the 1× of the baseline is text."""
        for path in (ROOT / "locales").glob("*.json"):
            locale = json.loads(path.read_text(encoding="utf-8"))
            texts = re.sub(r"\{\w+\}", "", json.dumps(locale["tools"], ensure_ascii=False))
            self.assertEqual(re.findall(r"\d+", texts), [], path.name)
            cards = locale["cards"]
            typed = re.findall(r"\d+", json.dumps(cards, ensure_ascii=False).replace("1×", ""))
            self.assertEqual(typed, [], path.name)

    def test_local_files_exist(self):
        """Every relative link and picture resolves."""
        for name, text in READMES.items():
            paths = re.findall(r'(?:src|srcset)="([^"]+)"', text) + re.findall(r"\]\((?!https?:)([^)#]+)\)", text)
            for path in paths:
                self.assertTrue((ROOT / path).exists(), f"{name}: {path}")

    def test_each_profile_link_appears_once(self):
        """The contact links are not repeated."""
        for name, text in READMES.items():
            for link in ("https://ulissesflores.com)", "lattes.cnpq.br", "linkedin.com"):
                self.assertEqual(text.count(link), 1, f"{name}: {link}")

    def test_pictures_load_nothing_and_respect_reduced_motion(self):
        """No script, no external resource, and motion only for readers who accept it."""
        for path in (ROOT / "assets").glob("*/*.svg"):
            svg = path.read_text(encoding="utf-8")
            self.assertNotRegex(svg, r'<script|<image|url\(|href="(?!#)', path.name)
            self.assertIn("prefers-reduced-motion:no-preference", svg, path.name)


if __name__ == "__main__":
    unittest.main()
