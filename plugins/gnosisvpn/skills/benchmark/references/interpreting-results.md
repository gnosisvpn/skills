# Interpreting benchmark results

## Fields per sample

| field | meaning |
| --- | --- |
| `connect_seconds` | `connect` issued until status first shows `connected` |
| `phases` | observed steps with seconds in each (`label` is the readable step, `raw` the status label) |
| `setup_seconds` | connect time minus `payment_wait_seconds` (`null` on failure) |
| `setup_restarts` | times the `securing` step reappeared (setup retried in place) |
| `last_step` | the last step observed; for a failure, where the attempt was stuck |
| `payment_wait_seconds` | seconds in labels containing `awaiting_payment` or `paying` |
| `log_retries` | count of `connection failed - retrying in place` in the worker log written during the attempt (`null` if the log dir was not found) |
| `reconnects` | transitions into `reconnecting` seen while polling |
| `retries` | the larger of `log_retries + reconnects` and `setup_restarts + reconnects` |
| `issues` | `ConnectIssue` kinds seen (PeersUnavailable, ExitUnreachable, PaymentRouteUnavailable, RegistrationFailed, PaymentFailed, InsufficientFunds, TunnelUnverified, Internal) |
| `pix` | `chunks_committed/paid/failed` and `cost` from `nerd-stats` after connecting |
| `error` | `timeout`, `other_vpn_active`, `destinationnotfound`, `destinationambiguous`, `unabletoconnect`, or a status error |

## Reading them

- The client retries a failed connect in place up to 3 times (2s to 10s
  backoff), then restarts the worker. A restart shows as a status error or
  `WorkerRestarting` and usually ends the attempt as a failure.
- Registration and session opens back off from 1s to 10s, so a long
  `opening_ping` or `register` phase with `retries > 0` points at an exit or
  route problem; use `gnosisvpn:debug`.
- A long `awaiting_payment` phase means the exit holds the handshake until it
  sees the PIX deposit. The client gives up after 90s of silence.
- Small samples (3 runs) give rough averages. Say so; report min and max next
  to the average.
- Failure rows count toward `attempts` and `retries_total` but not toward
  min/max/avg.
