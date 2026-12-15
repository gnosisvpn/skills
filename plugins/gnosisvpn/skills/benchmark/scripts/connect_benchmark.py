#!/usr/bin/env python3
"""Connect-time benchmark for the installed Gnosis VPN client.

Iterates over destinations (`gnosis_vpn-ctl destinations`), connects N times
each, polls `gnosis_vpn-ctl -o json status` for the outcome, and reports per
exit the min/max/avg connect time split into worker-log steps (deposit
request, proof, relay and mining, exit confirm) plus retries and exit
rejections.

Connecting spends funds (PIX payments) and changes routing. The script is a
dry run unless `--yes-spend` AND `--max-connects` are both given. It always
tries to disconnect on exit, error, SIGINT and SIGTERM. Stdlib only.
"""
from __future__ import annotations

import argparse
import json
import re
import signal
import statistics
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

POLL_DEFAULT = 0.25
CONNECT_TIMEOUT_DEFAULT = 120.0  # client HANDSHAKE_DEADLINE is 90s
DISCONNECT_TIMEOUT = 30.0
RETRY_LOG_LINE = "connection failed - retrying in place"
START_LINE = "establishing connection to new destination"
REQUEST_LINE = "generated client SSA commitment and deposit address"
PROOF_LINE = "Curvy proof timing"
FLUSHED_LINE = "deposit flushed successfully"
CONNECTED_LINE = "connection established successfully"
WG_OPEN_LINE = "wg session open"
REJECT_LINE = "reason=UnacceptablePixParams"
STEP_NAMES = ("to_request", "to_proof", "proof", "relay_mined", "exit_confirm")
ANSI = re.compile(r"\x1b\[[0-9;]*m")
LOG_TS = re.compile(r"^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.(\d+))?Z?\s")
PIX_KEYS = ("chunks_committed", "chunks_paid", "chunks_failed", "cost")


class CtlError(RuntimeError):
    pass


def norm(value) -> str:
    """Lowercase letters only, so Connected/connected/CONNECTED all match."""
    return re.sub(r"[^a-z]", "", str(value).lower())


def label_part(value) -> str:
    if value is None:
        return ""
    if isinstance(value, dict):
        return "_".join(f"{k}:{label_part(v)}" for k, v in value.items())
    return str(value)


class Ctl:
    """Thin wrapper around the installed gnosis_vpn-ctl binary."""

    def __init__(self, binary: str, socket_path: str | None = None):
        self.binary = binary
        self.socket_path = socket_path

    def run(self, *args: str, timeout: float = 30.0):
        cmd = [self.binary]
        if self.socket_path:
            cmd += ["-s", self.socket_path]
        cmd += ["-o", "json", *args]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise CtlError(f"{' '.join(args)}: {exc}") from exc
        obj = None
        try:
            obj = json.loads(proc.stdout) if proc.stdout.strip() else None
        except json.JSONDecodeError:
            pass
        return proc.returncode, obj, (proc.stdout + proc.stderr)


def data_of(obj):
    if isinstance(obj, dict) and "data" in obj:
        return obj["data"]
    return obj


def extract_destinations(obj) -> list[str]:
    """Tolerant: shape of `destinations -o json` was not verified."""
    data = data_of(obj)
    if isinstance(data, dict):
        data = data.get("destinations", data.get("items", []))
    ids: list[str] = []
    for item in data or []:
        if isinstance(item, str):
            ids.append(item)
        elif isinstance(item, dict):
            for key in ("id", "destination", "address"):
                if isinstance(item.get(key), str):
                    ids.append(item[key])
                    break
    return ids


def parse_status(obj) -> dict:
    data = data_of(obj) or {}
    conn = data.get("connection") or {}
    if not isinstance(conn, dict):
        conn = {"type": conn}
    return {
        "type": norm(conn.get("type", "")),
        "phase": label_part(conn.get("phase")),
        "step": label_part(conn.get("step")),
        "issue": conn.get("issue"),
        "pix": conn.get("pix"),
        "since": conn.get("since"),
    }


def find_pix_counters(obj) -> dict:
    """Pull PIX counters out of `nerd-stats` wherever they are nested."""
    found: dict = {}

    def walk(node):
        if isinstance(node, dict):
            for key, val in node.items():
                if key in PIX_KEYS and key not in found:
                    found[key] = val
                else:
                    walk(val)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(obj)
    return found


def state_label(st: dict) -> str:
    return "/".join(p for p in (st["type"], st["phase"], st["step"]) if p)


def short_label(label: str) -> str:
    """Readable step name: 'connecting/type:verify_ping/type:paying_payment:type:requested'
    -> 'paying_payment_requested' (the user-facing step wins over the phase)."""
    last = label.split("/")[-1]
    return re.sub(r"type:", "", last).replace(":", "_") or label


def breakdown(observations: list[tuple[float, str]], end: float) -> list[dict]:
    """Collapse (t, label) samples into [{label, seconds}] per label change."""
    out: list[dict] = []
    for i, (t, label) in enumerate(observations):
        nxt = observations[i + 1][0] if i + 1 < len(observations) else end
        if out and out[-1]["label"] == label:
            out[-1]["seconds"] += nxt - t
        else:
            out.append({"label": label, "seconds": nxt - t})
    return out


def worker_log_dir(ctl: Ctl) -> Path | None:
    try:
        _, obj, _ = ctl.run("info")
    except CtlError:
        return None
    log_dir = (data_of(obj) or {}).get("worker_log_dir")
    return Path(log_dir) if log_dir else None


def latest_worker_log(log_dir: Path | None) -> Path | None:
    if log_dir is None:
        return None
    files = sorted(log_dir.glob("worker.log*"), key=lambda p: p.stat().st_mtime)
    return files[-1] if files else None


def read_new_log(start_file: Path | None, offset: int, end_file: Path | None) -> str:
    """Log text written during an attempt; reads both files when the daily log rotated mid-attempt."""
    text = ""
    for path, skip in ((start_file, offset), (end_file if end_file != start_file else None, 0)):
        if path is None:
            continue
        try:
            with path.open("rb") as fh:
                fh.seek(skip)
                text += fh.read().decode("utf-8", "replace")
        except OSError:
            pass
    return text


def timed_lines(text: str) -> list[tuple[float, str]]:
    out = []
    for raw in text.splitlines():
        line = ANSI.sub("", raw)
        m = LOG_TS.match(line)
        if not m:
            continue
        stamp = datetime.strptime(m.group(1), "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
        frac = float(f"0.{m.group(2)}") if m.group(2) else 0.0
        out.append((stamp.timestamp() + frac, line))
    return out


def first_after(lines: list[tuple[float, str]], needle: str, after: float):
    for t, line in lines:
        if t >= after and needle in line:
            return t, line
    return None, None


def log_steps(lines: list[tuple[float, str]]) -> dict:
    """Counters plus the step split of the attempt that connected last, from worker-log timestamps."""
    out = {
        "log_retries": sum(RETRY_LOG_LINE in line for _, line in lines),
        "wg_opens": sum(WG_OPEN_LINE in line for _, line in lines),
        "rejects": sum(REJECT_LINE in line for _, line in lines),
    }
    starts = [t for t, line in lines if START_LINE in line]
    connected = [t for t, line in lines if CONNECTED_LINE in line]
    if not starts or not connected:
        return out
    start, done = starts[0], connected[-1]
    requests = [t for t, line in lines if REQUEST_LINE in line and t <= done]
    if not requests:
        return out
    # The last deposit request before connecting belongs to the attempt that succeeded.
    request = requests[-1]
    proof_end, proof_line = first_after(lines, PROOF_LINE, request)
    if proof_end is None:
        return out
    flushed, _ = first_after(lines, FLUSHED_LINE, proof_end)
    if flushed is None:
        return out
    m = re.search(r"total_ms=(\d+)", proof_line)
    proof = int(m.group(1)) / 1000 if m else 0.0
    steps = {
        "to_request": request - start,
        "to_proof": proof_end - proof - request,
        "proof": proof,
        "relay_mined": flushed - proof_end,
        "exit_confirm": done - flushed,
    }
    out["steps"] = {k: round(v, 3) for k, v in steps.items()}
    out["log_total"] = round(done - start, 3)
    return out


def log_size(path: Path | None) -> int:
    try:
        return path.stat().st_size if path else 0
    except OSError:
        return 0


def disconnect(ctl: Ctl, poll: float) -> bool:
    try:
        ctl.run("disconnect")
        deadline = time.monotonic() + DISCONNECT_TIMEOUT
        while time.monotonic() < deadline:
            _, obj, _ = ctl.run("status")
            if parse_status(obj)["type"] == "disconnected":
                return True
            time.sleep(poll)
    except CtlError:
        pass
    return False


def one_attempt(ctl: Ctl, dest: str, args, log_dir: Path | None) -> dict:
    sample: dict = {"destination": dest, "ok": False}
    log_file = latest_worker_log(log_dir)
    offset = log_size(log_file)
    start = time.monotonic()
    rc, obj, raw = ctl.run("connect", dest)
    resp = norm(raw)
    if "othervpnactive" in resp:
        sample["error"] = "other_vpn_active"
        sample["fatal"] = True
        return sample
    for bad in ("destinationnotfound", "destinationambiguous", "unabletoconnect"):
        if bad in resp:
            sample["error"] = bad
            return sample

    observations: list[tuple[float, str]] = []
    reconnects = 0
    issues: list = []
    prev_type = ""
    last_label = None
    connected_at = None
    while True:
        now = time.monotonic()
        if now - start > args.timeout:
            sample["error"] = "timeout"
            break
        try:
            _, sobj, _ = ctl.run("status")
        except CtlError as exc:
            sample["error"] = f"status: {exc}"
            break
        st = parse_status(sobj)
        label = state_label(st)
        if label != last_label:
            observations.append((now, label))
            last_label = label
        if st["type"] == "reconnecting" and prev_type != "reconnecting":
            reconnects += 1
        prev_type = st["type"]
        if st["issue"]:
            iss = st["issue"]
            kind = (iss.get("kind") or iss.get("type")) if isinstance(iss, dict) else iss
            kind = str(kind)
            if kind not in issues:
                issues.append(kind)
        if st["type"] == "connected":
            connected_at = now
            break
        time.sleep(args.poll)

    end = connected_at if connected_at is not None else time.monotonic()
    parts = breakdown(observations, end)
    for p in parts:
        p["raw"] = p["label"]
        p["label"] = short_label(p["raw"])
    sample["ok"] = connected_at is not None
    sample["phases"] = [
        {"label": p["label"], "raw": p["raw"], "seconds": round(p["seconds"], 3)} for p in parts
    ]
    sample["last_step"] = parts[-1]["label"] if parts else None
    sample["reconnects"] = reconnects
    sample["issues"] = issues

    log = log_steps(timed_lines(read_new_log(log_file, offset, latest_worker_log(log_dir)))) if log_file else {}
    sample["log_found"] = log_file is not None
    sample["log_retries"] = log.get("log_retries")
    sample["rejects"] = log.get("rejects")
    sample["steps"] = log.get("steps")
    # Every connect attempt opens one WG session; extra opens are retries, whatever caused them.
    wg_retries = max(0, (log.get("wg_opens") or 0) - 1)
    restarts = max(0, sum(1 for p in parts if p["label"] == "securing") - 1)
    sample["setup_restarts"] = restarts
    sample["retries"] = max(wg_retries, log.get("log_retries") or 0, restarts) + reconnects

    polled = (connected_at - start) if connected_at else None
    has_log_total = sample["ok"] and log.get("log_total") is not None
    sample["connect_seconds"] = log["log_total"] if has_log_total else polled
    sample["connect_source"] = "log" if has_log_total else "poll"
    if sample["ok"]:
        try:
            _, nobj, _ = ctl.run("nerd-stats")
            sample["pix"] = find_pix_counters(nobj)
        except CtlError:
            sample["pix"] = {}
    return sample


def summarize(samples: list[dict]) -> dict:
    ok = [s for s in samples if s["ok"]]
    times = [s["connect_seconds"] for s in ok]
    out = {
        "attempts": len(samples),
        "successes": len(ok),
        "retries_total": sum(s.get("retries", 0) for s in samples),
        "rejects_total": sum(s.get("rejects") or 0 for s in samples),
    }
    issues = sorted({str(i) for s in samples for i in s.get("issues", [])})
    if issues:
        out["issues"] = issues
    failed = [s for s in samples if not s["ok"]]
    if failed:
        out["failures"] = [
            {"error": s.get("error"), "stuck_at": s.get("last_step")} for s in failed
        ]
    if any(s.get("connect_source") == "poll" for s in ok):
        out["poll_only"] = True
    with_steps = [s["steps"] for s in ok if s.get("steps")]
    if with_steps:
        out["step_avg"] = {k: round(statistics.fmean(st[k] for st in with_steps), 2) for k in STEP_NAMES}
    if times:
        out.update(
            connect_min=min(times),
            connect_max=max(times),
            connect_avg=statistics.fmean(times),
        )
    return out


def render_table(summary: dict[str, dict]) -> str:
    head = (
        f"{'destination':<28} {'ok':>5} {'min s':>7} {'max s':>7} {'avg s':>7} "
        f"{'request':>7} {'proof':>6} {'mined':>6} {'confirm':>7} {'retries':>7} {'rejects':>7}  notes"
    )
    rows = [head, "-" * len(head)]
    for dest, s in summary.items():
        f = lambda k: f"{s[k]:.2f}" if s.get(k) is not None else "-"  # noqa: E731
        st = s.get("step_avg", {})
        g = lambda k: f"{st[k]:.1f}" if k in st else "-"  # noqa: E731
        request = f"{st['to_request'] + st['to_proof']:.1f}" if st else "-"
        notes = list(s.get("issues", []))
        if s.get("poll_only"):
            notes.append("no worker log: totals from status polling")
        for fail in s.get("failures", []):
            notes.append(f"{fail['error']} at {fail['stuck_at']}")
        rows.append(
            f"{dest[:28]:<28} {s['successes']}/{s['attempts']:<3} {f('connect_min'):>7} "
            f"{f('connect_max'):>7} {f('connect_avg'):>7} {request:>7} {g('proof'):>6} "
            f"{g('relay_mined'):>6} {g('exit_confirm'):>7} {s['retries_total']:>7} "
            f"{s['rejects_total']:>7}  {'; '.join(notes)}"
        )
    rows.append("")
    rows.append("Step averages over successful connects, from worker-log timestamps:")
    rows.append("  request = connect until proof start, proof = Curvy proof,")
    rows.append("  mined = proof end until the deposit is flushed on chain, confirm = flushed until connected.")
    rows.append("rejects = exit refused the PIX terms (UnacceptablePixParams); each one costs a retry.")
    return "\n".join(rows)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--ctl", default="gnosis_vpn-ctl", help="installed ctl binary (protocol must match root)")
    p.add_argument("-s", "--socket-path", default=None)
    p.add_argument("--destinations", nargs="*", help="subset of destination ids (default: all)")
    p.add_argument("--runs", type=int, default=3, help="connects per destination")
    p.add_argument("--max-connects", type=int, default=None, help="hard cap on total connects (required for live runs)")
    p.add_argument("--yes-spend", action="store_true", help="confirm that connecting spends funds and changes routing")
    p.add_argument("--timeout", type=float, default=CONNECT_TIMEOUT_DEFAULT)
    p.add_argument("--poll", type=float, default=POLL_DEFAULT)
    p.add_argument("--cooldown", type=float, default=2.0, help="seconds between attempts")
    p.add_argument("--out", default="connect-benchmark.json")
    return p


class _Interrupted(Exception):
    pass


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    ctl = Ctl(args.ctl, args.socket_path)

    try:
        rc, obj, raw = ctl.run("destinations")
    except CtlError as exc:
        print(f"cannot reach client: {exc}", file=sys.stderr)
        return 3
    if rc != 0:
        print(f"destinations failed (exit {rc}): {raw.strip()[:200]}\n"
              "If the worker is offline, run `gnosis_vpn-ctl start-client 1h` as a normal user.", file=sys.stderr)
        return 3
    dests = extract_destinations(obj)
    if args.destinations:
        dests = [d for d in dests if d in set(args.destinations)]
    if not dests:
        print("no destinations to test", file=sys.stderr)
        return 3

    planned = len(dests) * args.runs
    live = args.yes_spend
    print(f"planned: {len(dests)} destinations x {args.runs} runs = {planned} connects "
          f"({'LIVE' if live else 'dry run'})")
    for d in dests:
        print(f"  {d}")
    if not live:
        print("dry run: nothing connected. Re-run with --yes-spend --max-connects N to spend funds.")
        return 0
    if args.max_connects is None:
        print("refused: --max-connects is required for a live run", file=sys.stderr)
        return 2
    if planned > args.max_connects:
        print(f"refused: planned {planned} connects exceeds --max-connects {args.max_connects}", file=sys.stderr)
        return 2

    rc, sobj, _ = ctl.run("status")
    current = parse_status(sobj)["type"]
    if rc != 0 or current != "disconnected":
        print(f"refused: client status is {current or 'unreadable'}, not disconnected", file=sys.stderr)
        return 2

    def _on_signal(signum, _frame):
        raise _Interrupted()

    signal.signal(signal.SIGTERM, _on_signal)
    log_dir = worker_log_dir(ctl)
    samples: dict[str, list[dict]] = {d: [] for d in dests}
    status = 0
    try:
        for dest in dests:
            for _ in range(args.runs):
                try:
                    sample = one_attempt(ctl, dest, args, log_dir)
                finally:
                    disconnect(ctl, args.poll)
                samples[dest].append(sample)
                if sample.get("fatal"):
                    print(f"aborting: {sample['error']}", file=sys.stderr)
                    status = 2
                    raise _Interrupted()
                if not sample["ok"]:
                    status = status or 1
                time.sleep(args.cooldown)
    except (KeyboardInterrupt, _Interrupted):
        status = status or 130
    finally:
        disconnect(ctl, args.poll)
        summary = {d: summarize(s) for d, s in samples.items() if s}
        print(render_table(summary))
        out = Path(args.out)
        out.write_text(json.dumps({"summary": summary, "samples": samples}, indent=2))
        out.chmod(0o600)
        print(f"raw samples: {out}")
    return status


if __name__ == "__main__":
    sys.exit(main())
