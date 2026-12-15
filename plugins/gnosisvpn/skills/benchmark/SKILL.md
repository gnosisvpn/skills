---
name: benchmark
description: >
  Measure connect times of the installed Gnosis VPN client across its
  destinations: connect each exit several times and report min/max/avg connect
  time, retries, setup phase breakdown and payment wait. Live runs spend funds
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
   `destinations x runs = N connects` and agree a cap.
3. Check the worker is up: `gnosis_vpn-ctl start-client 1h` as a normal user
   (root cannot own the worker).
4. Use the installed `gnosis_vpn-ctl`. A ctl from a different tree can fail on
   the protocol version (9). Pass `-s <socket>` only if the client uses a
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

A table per destination: successes, min/max/avg connect seconds, `setup s`
(connect time minus payment wait: checking_exit, securing, opening_tunnel,
verifying), `pay-wait s`, retries, and a notes column with the issue kinds
seen and, for failures, the step the attempt was stuck in (for example
`timeout at checking_exit` means the exit never answered, `timeout at
paying_payment_sent` means a payment went out but the exit never confirmed it).

`retries` counts setup restarts (the `securing` step appearing again), runtime
reconnects and `connection failed - retrying in place` log lines, whichever
signal saw more. A failed attempt shows 0 retries when the client simply waited
until the timeout; read the notes column for why.

`--out` JSON (mode 0600) has every sample (readable phase labels plus the raw
status label, issues, reconnects, log retries, PIX counters) and a per-exit
`step_avg` with the average seconds spent in each step. Report the table and
name the raw file; do not paste destination or wallet details beyond what the
user asked for. See [interpreting results](references/interpreting-results.md).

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

- Timing accuracy is about the poll interval (default 250 ms), measured on the
  script's own monotonic clock. The client exposes no per-phase timestamps.
- The `since` field in status is not used: whether it resets on every state
  change was not verified.
- "Payment wait" is a proxy (time in `awaiting_payment` / `paying` phases until
  Connected) and the PIX counters come from `nerd-stats`. On-chain payment
  arrival is out of scope; it needs a Blokli or chain query.
- JSON shapes of `destinations` and `nerd-stats` were not verified against a
  live client; the script is tolerant, but check the first dry run's list.
