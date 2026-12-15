"""Tests run against a fake ctl executable. They never touch a real client."""
import contextlib
import io
import json
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import connect_benchmark as cb  # noqa: E402

FAKE_CTL = r'''#!{python}
import json, os, sys
a = sys.argv[1:]
cmd = []
i = 0
while i < len(a):
    if a[i] in ("-o", "-s"):
        i += 2
        continue
    cmd.append(a[i]); i += 1
sc = json.load(open(os.environ["FAKE_SCENARIO"]))
sp = os.environ["FAKE_STATE"]
st = json.load(open(sp)) if os.path.exists(sp) else {"mode": "idle", "idx": 0, "connects": 0, "disconnects": 0}
def save(): json.dump(st, open(sp, "w"))
def conn(**kw):
    return {"type": "status", "data": {"connection": kw}}
c = cmd[0]
if c == "destinations":
    print(json.dumps({"type": "destinations", "data": [{"id": d} for d in sc["destinations"]]}))
elif c == "info":
    print(json.dumps({"type": "info", "data": {"worker_log_dir": sc["log_dir"]}}))
elif c == "connect":
    st["connects"] += 1
    if sc.get("other_vpn"):
        print(json.dumps({"type": "connect", "data": "OtherVpnActive"})); save(); sys.exit(0)
    st["mode"] = "connecting"; st["idx"] = 0
    for _ in range(sc.get("retry_lines", 0)):
        with open(os.path.join(sc["log_dir"], "worker.log.2026-01-01"), "a") as f:
            f.write("WARN connection failed - retrying in place\n")
    print(json.dumps({"type": "connect", "data": "Connecting"})); save()
elif c == "disconnect":
    st["disconnects"] += 1; st["mode"] = "idle"; save()
    print(json.dumps({"type": "disconnect", "data": "Disconnecting"}))
elif c == "status":
    if st["mode"] == "garbage":
        print("not json")
    elif st["mode"] == "idle":
        print(json.dumps(conn(type="disconnected")))
    else:
        seq = sc["sequence"]
        print(json.dumps(conn(**seq[min(st["idx"], len(seq) - 1)])))
        st["idx"] += 1; save()
elif c == "nerd-stats":
    print(json.dumps({"type": "nerd_stats", "data": {"pix": {"chunks_paid": 3, "cost": "0.01"}}}))
'''

SEQ_OK = [
    {"t": "connecting", "phase": "opening_ping"},
    {"t": "connecting", "phase": "awaiting_payment", "step": {"paying": "requested"}},
    {"t": "connecting", "phase": "awaiting_payment", "step": {"paying": "sent"}},
    {"t": "connected"},
]


def seq_fix(seq):
    # fake ctl builds {"type": ...}; scenario uses "t" for brevity
    return [{("type" if k == "t" else k): v for k, v in s.items()} for s in seq]


class FakeCtlCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.log_dir = self.tmp / "logs"
        self.log_dir.mkdir()
        (self.log_dir / "worker.log.2026-01-01").write_text("")
        self.ctl = self.tmp / "fake_ctl"
        self.ctl.write_text(FAKE_CTL.replace("{python}", sys.executable))
        self.ctl.chmod(self.ctl.stat().st_mode | stat.S_IXUSR)
        os.environ["FAKE_STATE"] = str(self.tmp / "state.json")
        os.environ["FAKE_SCENARIO"] = str(self.tmp / "scenario.json")
        self.out = self.tmp / "out.json"

    def scenario(self, **kw):
        sc = {"destinations": ["node-a", "node-b"], "sequence": seq_fix(SEQ_OK), "log_dir": str(self.log_dir)}
        sc.update(kw)
        Path(os.environ["FAKE_SCENARIO"]).write_text(json.dumps(sc))

    def state(self):
        p = Path(os.environ["FAKE_STATE"])
        return json.loads(p.read_text()) if p.exists() else {"connects": 0, "disconnects": 0}

    def run_main(self, *extra):
        argv = ["--ctl", str(self.ctl), "--poll", "0.01", "--cooldown", "0", "--out", str(self.out), *extra]
        buf, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
            rc = cb.main(argv)
        return rc, buf.getvalue(), err.getvalue()

    def test_dry_run_connects_nothing(self):
        self.scenario()
        rc, out, _ = self.run_main("--runs", "2")
        self.assertEqual(rc, 0)
        self.assertIn("4 connects", out)
        self.assertEqual(self.state()["connects"], 0)
        self.assertFalse(self.out.exists())

    def test_live_requires_max_connects(self):
        self.scenario()
        rc, _, err = self.run_main("--yes-spend")
        self.assertEqual(rc, 2)
        self.assertIn("--max-connects", err)
        self.assertEqual(self.state()["connects"], 0)

    def test_cap_exceeded_refused(self):
        self.scenario()
        rc, _, err = self.run_main("--yes-spend", "--runs", "3", "--max-connects", "5")
        self.assertEqual(rc, 2)
        self.assertEqual(self.state()["connects"], 0)

    def test_live_happy_path(self):
        self.scenario()
        rc, out, _ = self.run_main("--yes-spend", "--runs", "2", "--max-connects", "4")
        self.assertEqual(rc, 0)
        data = json.loads(self.out.read_text())
        self.assertEqual(data["summary"]["node-a"]["successes"], 2)
        self.assertEqual(data["summary"]["node-b"]["attempts"], 2)
        s = data["samples"]["node-a"][0]
        self.assertGreater(s["payment_wait_seconds"], 0)
        self.assertEqual(s["pix"]["chunks_paid"], 3)
        self.assertLessEqual(data["summary"]["node-a"]["connect_min"], data["summary"]["node-a"]["connect_max"])
        self.assertEqual(self.state()["connects"], 4)
        self.assertGreaterEqual(self.state()["disconnects"], 4)
        self.assertIn("node-a", out)

    def test_other_vpn_aborts(self):
        self.scenario(other_vpn=True)
        rc, _, err = self.run_main("--yes-spend", "--runs", "2", "--max-connects", "4")
        self.assertEqual(rc, 2)
        self.assertIn("other_vpn_active", err)
        self.assertEqual(self.state()["connects"], 1)

    def test_log_retries_counted(self):
        self.scenario(retry_lines=2, destinations=["node-a"])
        rc, _, _ = self.run_main("--yes-spend", "--runs", "1", "--max-connects", "1")
        self.assertEqual(rc, 0)
        s = json.loads(self.out.read_text())["samples"]["node-a"][0]
        self.assertEqual(s["log_retries"], 2)
        self.assertEqual(s["retries"], 2)

    def test_timeout_recorded_and_disconnects(self):
        self.scenario(destinations=["node-a"], sequence=[{"type": "connecting", "phase": "opening_ping"}])
        rc, _, _ = self.run_main("--yes-spend", "--runs", "1", "--max-connects", "1", "--timeout", "0.2")
        self.assertEqual(rc, 1)
        s = json.loads(self.out.read_text())["samples"]["node-a"][0]
        self.assertFalse(s["ok"])
        self.assertEqual(s["error"], "timeout")
        self.assertEqual(s["phases"][0]["label"], "opening_ping")
        self.assertEqual(s["phases"][0]["raw"], "connecting/opening_ping")
        self.assertGreaterEqual(self.state()["disconnects"], 1)

    def test_refuses_when_not_disconnected(self):
        self.scenario(destinations=["node-a"])
        Path(os.environ["FAKE_STATE"]).write_text(
            json.dumps({"mode": "connecting", "idx": 3, "connects": 0, "disconnects": 0}))
        rc, _, err = self.run_main("--yes-spend", "--runs", "1", "--max-connects", "1")
        self.assertEqual(rc, 2)
        self.assertEqual(self.state()["connects"], 0)

    def test_in_place_setup_restart_counts_as_retry_without_log_lines(self):
        real = [
            {"t": "connecting", "phase": {"type": "init"}, "step": {"type": "checking_exit"}},
            {"t": "connecting", "phase": {"type": "register_wg"}, "step": {"type": "securing"}},
            {"t": "connecting", "phase": {"type": "verify_ping"}, "step": {"type": "verifying"},
             "issue": {"type": "exit_unreachable"}},
            {"t": "connecting", "phase": {"type": "register_wg"}, "step": {"type": "securing"}},
            {"t": "connecting", "phase": {"type": "awaiting_payment"}, "step": {"type": "paying_payment", "x": {"type": "sent"}}},
            {"t": "connected"},
        ]
        self.scenario(destinations=["node-a"], sequence=seq_fix(real))
        rc, out, _ = self.run_main("--runs", "1", "--yes-spend", "--max-connects", "1")
        self.assertEqual(rc, 0)
        sample = json.loads(self.out.read_text())["samples"]["node-a"][0]
        self.assertEqual(sample["log_retries"], 0)
        self.assertEqual(sample["retries"], 1)
        self.assertEqual(sample["setup_restarts"], 1)
        self.assertGreaterEqual(sample["setup_seconds"], 0)
        self.assertEqual(sample["issues"], ["exit_unreachable"])
        labels = [p["label"] for p in sample["phases"]]
        self.assertIn("securing", labels)
        self.assertNotIn("/", "".join(labels))

    def test_refuses_when_status_unreadable(self):
        self.scenario(destinations=["node-a"])
        Path(os.environ["FAKE_STATE"]).write_text(
            json.dumps({"mode": "garbage", "idx": 0, "connects": 0, "disconnects": 0}))
        rc, _, err = self.run_main("--yes-spend", "--runs", "1", "--max-connects", "1")
        self.assertEqual(rc, 2)
        self.assertIn("unreadable", err)
        self.assertEqual(self.state()["connects"], 0)


class UnitCase(unittest.TestCase):
    def test_breakdown_merges_and_sums(self):
        obs = [(0.0, "connecting/a"), (1.0, "connecting/awaiting_payment"), (1.5, "connecting/awaiting_payment"),
               (3.0, "connected")]
        parts = cb.breakdown(obs, 3.0)
        self.assertEqual([p["label"] for p in parts], ["connecting/a", "connecting/awaiting_payment", "connected"])
        self.assertAlmostEqual(parts[1]["seconds"], 2.0)

    def test_payment_label(self):
        self.assertTrue(cb.is_payment_label("connecting/x/paying:requested"))
        self.assertTrue(cb.is_payment_label("Connecting/AwaitingPayment"))
        self.assertFalse(cb.is_payment_label("connecting/verify_ping"))

    def test_parse_status_case_insensitive(self):
        st = cb.parse_status({"type": "status", "data": {"connection": {"type": "Connected"}}})
        self.assertEqual(st["type"], "connected")

    def test_table_shows_setup_issues_and_where_failures_stuck(self):
        summary = {
            "exit-a": {"successes": 1, "attempts": 1, "retries_total": 0, "connect_min": 20.0,
                       "connect_max": 20.0, "connect_avg": 20.0, "setup_avg": 5.0,
                       "payment_wait_avg": 15.0},
            "exit-b": {"successes": 0, "attempts": 1, "retries_total": 0, "issues": ["exit_unreachable"],
                       "failures": [{"error": "timeout", "stuck_at": "checking_exit"}]},
        }
        table = cb.render_table(summary)
        self.assertIn("setup s", table)
        self.assertIn("5.00", table)
        self.assertIn("exit_unreachable", table)
        self.assertIn("timeout at checking_exit", table)

    def test_short_label(self):
        self.assertEqual(
            cb.short_label("connecting/type:verify_ping/type:paying_payment:type:requested"),
            "paying_payment_requested",
        )
        self.assertEqual(cb.short_label("connected"), "connected")


if __name__ == "__main__":
    unittest.main()
