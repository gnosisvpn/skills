---
name: debug
description: >
  Diagnose Gnosis VPN product failures: the client (root, worker, ctl), exit
  server, desktop app interplay, installer and toolkit (versions, network
  config, identities, logs), local testenv, and PIX payment and funding
  state. HOPR protocol internals (sessions,
  channels, SURBs, routing, tickets) belong to hopr:debug.
---

# Diagnose a Gnosis VPN incident

Scope is the application layer on top of HOPR: `gnosis_vpn-client` (root
service, user worker, `gnosis_vpn-ctl`), `gnosis_vpn-server` (exit),
`gnosis_vpn-app` (desktop UI), the `gnosis_vpn` installer with its toolkit
(`gnosis_vpn-migrate`, updater) and `gnosis_vpn-testenv` (local
environment).

Read-only by default. Restarts, config changes, funding, Safe transactions,
connecting (it spends funds and changes routing) and anything state-changing
need the user's explicit authorization. Never read or print secrets (`.env*`,
keystores, key and password files, credentials).

## Boundary with HOPR

This skill does not restate protocol ground truth. Load
[hopr:concepts](https://github.com/hoprnet/skills) first when the evidence
points at sessions, channels, SURBs, routing, tickets or PIX protocol, and
hand the incident to `hopr:debug` once the last Gnosis VPN boundary is
established. Hand off when: the client reaches `Connecting` but session
open, relay or return path fails below the exit API, hoprd logs show packet
or ticket errors, or hoprd and the client disagree on protocol version.
Report back the last boundary supported by evidence. The hoprnet-side
counterpart is
[`hopr:debug`](https://github.com/hoprnet/skills/tree/main/plugins/hopr/skills/debug).

## Triage: symptom, where to look

| Symptom | Start with |
| --- | --- |
| Stuck in Init / Warmup with an issue (Unreachable, ServiceUnavailable, Incompatible) | [client](references/client.md#startup-and-run-mode) |
| Stuck at "Fund your VPN" / PreparingSafe | [client](references/client.md#startup-and-run-mode), [payments-funding](references/payments-funding.md) |
| Missing identity, wrong network, empty log export, version questions | [installer](references/installer.md) |
| `WorkerOffline` / exit code 69 | [client](references/client.md#worker-lifecycle): `start-client` as a normal user |
| Connect never completes, stuck phase | [client](references/client.md#connect-flow), then worker log |
| Repeated "retrying in place", worker restarts | [client](references/client.md#retries-and-timeouts) |
| `ConnectIssue` (PeersUnavailable, ExitUnreachable...) | [client](references/client.md#failures) |
| Stuck at AwaitingPayment, PaymentFailed, InsufficientFunds | [payments-funding](references/payments-funding.md) |
| Destinations stuck at "Needs channel", "invalid start protocol version" | [gotchas](references/gotchas.md#version-mismatch) |
| No exits listed / none usable / none routable | [client](references/client.md#failures), then [server-exit](references/server-exit.md) |
| Exit full, slots exhausted | [server-exit](references/server-exit.md#capacity) |
| Local reproduction needed | [testenv](references/testenv.md) |
| A user's exported log bundle to read | [log-bundles](references/log-bundles.md) |
| Did the exit credit the deposit? | [server-exit](references/server-exit.md#hoprd-log-on-a-deployed-exit) |
| `OtherVpnActive`, `DestinationAmbiguous`, `RootCannotOwnWorker` | [gotchas](references/gotchas.md) |

## Workflow

1. Pin the deployed versions (client, ctl, root, hoprd, server) and network
   (the `config.toml` symlink target, and whether it is dev, staging or
   prod). The installer version is not the client version: see
   [installer](references/installer.md#versions). Read the deployed tag,
   not `main`.
2. Capture `gnosis_vpn-ctl -o json status` and `info`, then the worker log
   around the failure. Prefer existing captures and read-only queries.
3. Locate the first failed boundary: app, ctl/IPC, root, worker connect
   steps, exit API, payment, then HOPR. Hand off below the exit API.
4. Return the supported finding, evidence locations, remaining uncertainty
   and the smallest next check. State-changing fixes are written as exact
   commands for the user, marked as state-changing.

Each reference names the commit it was checked against. Source moves on:
confirm a constant, path or log line on the deployed tag before relying on
it. Sibling skills: connect-time benchmark and
GUI/PR-screenshot skills in this plugin.
