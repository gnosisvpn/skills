---
name: benchmark
description: >
  Measure connect times of the installed Gnosis VPN client across its
  destinations: connect each exit several times and report min/max/avg connect
  time split into worker-log steps (deposit request, proof, mining, exit
  confirm), retries and exit rejections. Live runs spend funds
  and change routing, so they need the user's explicit go-ahead.
---

# Benchmark Gnosis VPN connect times

Runs `scripts/connect_benchmark.py` against the **installed** client. Stdlib
only, Python 3.11+ intended (tests also pass on 3.9).

For failures found during a run, switch to [`gnosisvpn:debug`](../debug/SKILL.md).
HOPR protocol questions (sessions, channels, tickets) belong to `hopr:debug`.

## Before any live run

1. **Ask the user first, every time.** A live run is never covered by an
   earlier approval.
2. **State the cost.** Every connect opens a session and pays via PIX from the
   user's funds, and it changes the machine's routing while connected (traffic
   goes through the exit; any other VPN or session is in the way). Say
   `destinations x runs = N connects` and agree a cap. Without
   `--destinations` the run covers every configured and discovered exit:
   prefer a named subset sized to the question.
3. **Check the funds cover it.** Each connect makes one deposit, and the PIX
   pool does not refill itself mid-run; a run that drains it ends in
   `InsufficientFunds` failures that say nothing about connect time. Compare
   `gnosis_vpn-ctl balance` against N deposits first.
4. **One client per exit set.** Don't run parallel benchmarks against
   production exits; run comparison rounds back to back.
5. Check the worker is up: `gnosis_vpn-ctl start-client 1h` as a normal user
   (root cannot own the worker).
6. Use the installed `gnosis_vpn-ctl`. A ctl from a different tree can fail on
   the IPC protocol version. Pass `-s <socket>` only if the client uses a
   non-default socket.

## Run

Dry run (default, connects nothing, prints the plan):

```sh
python3 scripts/connect_benchmark.py --runs 3
```

Live (only after the user approved the printed plan):

```sh
python3 scripts/connect_benchmark.py --runs 3 --yes-spend --max-connects 12 --out run.json
```

The script refuses a live run without both `--yes-spend` and `--max-connects`,
refuses when planned connects exceed the cap, and refuses if the client is not
disconnected or reports `OtherVpnActive`. It disconnects after every attempt
and on exit, Ctrl-C and SIGTERM. Use `--destinations id1 id2` to test a subset.

## Output

A table per destination: successes, min/max/avg connect seconds, the average
step split, retries, rejects, and a notes column with the issue kinds seen
and, for failures, the step the attempt was stuck in (for example `timeout
at checking_exit` means the exit never answered, `timeout at
paying_payment_sent` means a payment went out but the exit never confirmed
it).

Steps come from worker-log timestamps of the attempt that connected (all
INFO lines):

| column | from | to |
| --- | --- | --- |
| `request` | `establishing connection to new destination` | proof start (`Curvy proof timing` minus `total_ms`) |
| `proof` | proof start | `Curvy proof timing` |
| `mined` | proof end | `deposit flushed successfully` |
| `confirm` | flushed | `connection established successfully` |

The total runs from the first to the last of these lines. A clean connect
(no retry) is about 28 s; read a slow total through its steps before calling
it a client regression: `mined` and `confirm` depend on the chain, and every
reject or retry adds a whole extra attempt.

`retries` counts extra `wg session open` lines (one per attempt),
`connection failed - retrying in place` lines and restarts of the `securing`
step, whichever saw more, plus runtime reconnects. `rejects` counts the exit
refusing the PIX terms (`reason=UnacceptablePixParams`), today the most
common cause of connects over 30 s.

Without a readable worker log (`ctl info` gives no `worker_log_dir`, or it
belongs to another user) the total falls back to status polling and the
notes say so; steps stay empty.

`--out` JSON (mode 0600) has every sample (steps, readable status phases
plus the raw status label, issues, reconnects, rejects, PIX counters) and a
per-exit `step_avg`. Report the table and name the raw file; do not paste
destination or wallet details beyond what the user asked for. See
[interpreting results](references/interpreting-results.md).

### Exit codes

`0` every attempt succeeded, `1` at least one attempt failed (the table still
prints), `2` aborted on `OtherVpnActive`, `130` interrupted. A `1` is a result
to report, not a script failure.

### Another VPN blocks the connect

On macOS the client counts any other up `utun` interface with a routable
address as a VPN, including idle IPv6-only ones, and refuses the first connect
(`OtherVpnActive`). Check `ifconfig -l` and `ifconfig <utunN>`, find the owner,
and ask the user before turning anything off. A reboot cleared a stale one in
the first live run.

## Limits to state in the report

- Steps depend on the log lines above. A renamed line leaves its step empty;
  check `steps` in the raw file after the first live run.
- Status phases are sampled at the poll interval (default 250 ms) and serve
  only the failure notes.
- Each connect is a fresh paid connect: a user disconnect drops the paid
  session the client would otherwise resume.
- On-chain timing beyond `deposit flushed successfully` needs a Blokli or
  chain query.
