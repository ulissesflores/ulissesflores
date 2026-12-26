# SPDX-License-Identifier: CC-BY-4.0
# Copyright 2026 Carlos Ulisses Flores (Codex Hash Ltda.)
# The demonstration on the profile page: real commands of this repository, recorded with
# charmbracelet/vhs. check-light.tape and check-dark.tape set the theme and load this scene.
# From the repository root, inside an environment with requirements.txt installed (here .venv):
#   vhs assets/demo/check-light.tape && vhs assets/demo/check-dark.tape
#   for t in light dark; do ffmpeg -y -sseof -0.5 -i assets/demo/check-$t.gif -update 1 assets/demo/check-$t.png; done
# The first command reads public APIs; set GITHUB_TOKEN to avoid the anonymous rate limit.
# The script edits data/numbers.json on purpose and restores it with git.
Set Shell "bash"
Set FontSize 19
Set Width 930
Set Height 660
Set Padding 20
Set TypingSpeed 30ms
Env PS1 "$ "
Env VIRTUAL_ENV_DISABLE_PROMPT "1"
Env PYTHONDONTWRITEBYTECODE "1"
Hide
Type "source .venv/bin/activate && clear" Enter
Sleep 1s
Show
Type "# Compare this page's numbers with their public sources" Enter
Type "python scripts/refresh_numbers.py --check" Enter
Wait+Screen@120s /numbers match their sources/
Sleep 1500ms
Type "# Now type a wrong count into the data" Enter
Type `sed -i.bak 's/"doi_records": /&9/' data/numbers.json` Enter
Type "python scripts/build.py --check 2>&1 | grep -e produce -e README" Enter
Wait+Screen@60s /README\.he\.md/
Sleep 3s
Type "git checkout data/numbers.json" Enter
Type "python scripts/build.py --check" Enter
Wait+Screen@60s /generated files match/
Sleep 1500ms
Type "python -m unittest discover -s tests" Enter
Wait+Screen@120s /OK/
Sleep 5s
Hide
Type "rm data/numbers.json.bak" Enter
Sleep 500ms
