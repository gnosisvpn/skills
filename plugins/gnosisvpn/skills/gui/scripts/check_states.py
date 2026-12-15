#!/usr/bin/env python3
"""Checks states.tsv against an app checkout: every view file exists and every row builds a fixture.

Usage: check_states.py <repo>
"""
import json
import subprocess
import sys
from pathlib import Path
from urllib.parse import parse_qs

repo = Path(sys.argv[1])
here = Path(__file__).resolve().parent
problems = []

for line in (here.parent / "references" / "states.tsv").read_text().splitlines():
    if not line.strip() or line.startswith("#"):
        continue
    sid, views, _, query = line.split("\t")[:4]
    for view in views.split(","):
        if not (repo / "src" / view).is_file():
            problems.append(f"{sid}: view src/{view} is gone")
    q = {k: v[-1] for k, v in parse_qs(query).items()}
    for key in ("status", "balance"):
        name = q.get(key)
        is_special = name in ("serviceNotRunning", "inUseByOtherUser")
        if name and not is_special and not (repo / "src/services/fixtures" / f"{name}.json").is_file():
            problems.append(f"{sid}: fixture {name}.json is gone")
    built = subprocess.run([sys.executable, "-I", str(here / "fixture.py"), str(repo), query],
                           capture_output=True, text=True)
    if built.returncode != 0:
        problems.append(f"{sid}: fixture.py failed: {built.stderr.strip().splitlines()[-1:]}")
        continue
    json.loads(built.stdout)

print("\n".join(problems) or "states.tsv matches the app")
sys.exit(1 if problems else 0)
