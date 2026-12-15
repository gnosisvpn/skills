# Interpreting benchmark results

## Fields per sample

| field | meaning |
| --- | --- |
| `connect_seconds` | worker-log total (`connect_source: log`), or `connect` issued until status shows `connected` (`poll`) |
| `steps` | `to_request`, `to_proof`, `proof`, `relay_mined`, `exit_confirm` seconds of the attempt that connected (`null` without a log) |
| `phases` | observed status steps with seconds in each (`label` readable, `raw` the status label) |
| `last_step` | the last status step observed; for a failure, where the attempt was stuck |
| `rejects` | `reason=UnacceptablePixParams` lines during the attempt |
| `log_retries` | `connection failed - retrying in place` lines during the attempt |
| `setup_restarts` | times the `securing` step reappeared |
| `reconnects` | transitions into `reconnecting` seen while polling |
| `retries` | the largest of extra WG opens, `log_retries` and `setup_restarts`, plus `reconnects` |
| `issues` | `ConnectIssue` kinds seen (peers_unavailable, exit_unreachable, payment_route_unavailable, registration_failed, payment_failed, insufficient_funds, tunnel_unverified, internal) |
| `pix` | `chunks_committed/paid/failed` and `cost` from `nerd-stats` after connecting |
| `error` | `timeout`, `other_vpn_active`, `destinationnotfound`, `destinationambiguous`, `unabletoconnect`, or a status error |

## Reading them

- The client retries a failed connect in place up to 3 times (2s to 10s
  backoff), then restarts the worker. A restart shows as a status error or
  `WorkerRestarting` and usually ends the attempt as a failure.
- Registration and session opens back off from 1s to 10s, so a long
  `opening_ping` or `register` phase with `retries > 0` points at an exit or
  route problem; use `gnosisvpn:debug`.
- A long `mined` step is the deposit waiting for the chain; a long `confirm`
  is the exit waiting for enough blocks to trust it. Neither is client time.
- `rejects > 0` means the exit refused the session's PIX terms and the client
  started over; compare totals with and without rejects separately.
- The client gives up after 90 s without a payment hold; a lost deposit
  request shows as a connect close to that.
- Small samples (3 runs) give rough averages. Say so; report min and max next
  to the average.
- Failure rows count toward `attempts` and `retries_total` but not toward
  min/max/avg.
