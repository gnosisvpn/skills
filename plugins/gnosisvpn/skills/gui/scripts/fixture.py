#!/usr/bin/env python3
"""Builds a fixture for the repo's run-gnosis-vpn-app shim from src/services/fixtures.

Usage: fixture.py <repo> '<query>' > fixture.json
query, URL-style:
  status=<name>    status_* fixture basename, or serviceNotRunning / inUseByOtherUser
                   (default status_running)
  raw=1            keep the fixture's destinations; by default destinations and
                   exit_names come from status_route_health_variants, since most
                   status fixtures have none and then never leave synchronization
  balance=<name>   balance fixture basename (default balance_response)
  settings=<json>  shim settings (camelCase, as SettingsSchema), URL-encoded
  theme=dark|light the OS colour scheme the page sees (default light)
  platform=<os>    linux (default) or macos

Generated fixtures use since: 0 (ms since epoch); those are moved a minute into the
past (checked_at and walked_at likewise) so durations read "1 min", not "499164 h". Every status fixture is also exposed
as __GVPN_FIXTURE__.states.<name> for __GVPN_FIRE_EVENT__('status', ...).
"""
import json
import sys
import time
from pathlib import Path
from urllib.parse import parse_qs

repo, query = Path(sys.argv[1]), sys.argv[2] if len(sys.argv) > 2 else ""
q = {k: v[-1] for k, v in parse_qs(query).items()}
fx_dir = repo / "src/services/fixtures"


def f(name: str):
    return json.loads((fx_dir / f"{name}.json").read_text())


ago = int(time.time() * 1000) - 60_000  # ms since epoch, a minute ago
TIMES = {"checked_at", "walked_at"}     # ms too; reconnect_at is a count, not a time


def freshen(v):
    if isinstance(v, list):
        return [freshen(x) for x in v]
    if isinstance(v, dict):
        return {k: ago if (k == "since" or k.endswith("_since") or k in TIMES) and x == 0
                else freshen(x)
                for k, x in v.items()}
    return v


variants = f("status_route_health_variants")


def status(name: str, raw: bool):
    if name == "serviceNotRunning":
        return {"Err": "service_not_running"}
    if name == "inUseByOtherUser":
        return {"Err": "in_use_by_other_user"}
    s = f(name)
    if not raw and not s["destinations"]:
        s["destinations"] = variants["destinations"]
        s["exit_names"] = {**variants["exit_names"], **s["exit_names"]}
    return {"Ok": freshen(s)}


raw = q.get("raw") == "1"
toolkit = f("toolkit_info")
fixture = {
    "cached_state": {
        "status": status(q.get("status", "status_running"), raw),
        "balance": {"Ok": f(q.get("balance", "balance_response"))},
        "service_info": f("service_info"),
    },
    "settings": {**f("settings_default"), **json.loads(q.get("settings", "{}"))},
    "theme": q.get("theme", "light"),
    "platform": q.get("platform", "linux"),
    "toolkitVersion": toolkit["version"],
    "packageVersion": toolkit["package_version"],
    "traffic": {
        "interfaces": [{"id": "eth0", "name": "eth0", "addresses": [], "is_default": True}],
        "frames": [f("traffic_frame")],
        "loop": True,
    },
    "states": {
        **{p.stem: status(p.stem, raw) for p in sorted(fx_dir.glob("status_*.json"))},
        "serviceNotRunning": {"Err": "service_not_running"},
        "inUseByOtherUser": {"Err": "in_use_by_other_user"},
    },
}
json.dump(fixture, sys.stdout)
