# Client: root, worker, ctl

Checked against `gnosis_vpn-client` main at `ce113e7` (2026-12-15).

## Processes
- `gnosis_vpn-root`: privileged service. Owns the control socket, TUN
  device, routing, killswitch, DNS. Spawns the worker.
- `gnosis_vpn-worker`: runs as the regular user. Runs the hopr edge node,
  connection state machine, PIX payments, WireGuard pump (NepTUN). Main loop:
  `gnosis_vpn-lib/src/core/mod.rs`.
- `gnosis_vpn-ctl`: thin CLI over IPC. `gnosis_vpn-ipc` holds wire types.
- The worker receives its TUN fd from root over SCM_RIGHTS.

## IPC
- Socket: Linux `/run/gnosisvpn/gnosisvpn.sock`, macOS
  `/var/run/gnosisvpn.sock`. Override with `GNOSISVPN_SOCKET_PATH` or
  `-s/--socket-path` (`gnosis_vpn-ipc/src/socket.rs`).
- Mode 0666; root checks the caller uid against the worker's owner (any
  user passes while no worker runs). Another user gets `InUseByOtherUser`,
  except for `ping` and `info`. Root may use every command but
  `start-client` (`RootCannotOwnWorker`).
- Newline-delimited JSON, one connection per call: `Envelope{protocol,
  request}` in, `Reply{ok|err}` out (`PROTOCOL_VERSION` in
  `gnosis_vpn-ipc/src/protocol.rs`). 30 s client timeout. Protocol mismatch
  is rejected: use a ctl built from the same tree as root.
- JSON timestamps are unix milliseconds, durations milliseconds.

## ctl commands
Global flags: `-o plain|json|yaml`, `-s <socket>`.
`status`, `destinations`, `connect <id>`, `disconnect`, `probe <id>`,
`unprobe`, `quickprobe <id>`, `probing-boost`, `balance`, `fundpixpool <amt>`,
`refuel [-f]`,
`ping`, `telemetry` (Prometheus text from the hopr edge client, none while
the node is down), `nerd-stats`, `info` (returns `version`,
`package_version`, `log_file`, `worker_log_dir`), `start-client <humantime>`, `stop-client`,
`mode normal|bootstrap`.

- `connect` returns immediately (Connecting, AlreadyConnected,
  WaitingToConnect, UnableToConnect, DestinationNotFound,
  DestinationAmbiguous, OtherVpnActive). Poll `status -o json`.
- `destinations -o json` is `{"type":"destinations","data":["<id>",...]}`.
  Configured exits use their config key as id; discovered exits use
  `<name slug or checksum address>-<4-char hash>`.
- `status -o json`: `{"type":"status","data":{run_mode, destinations[],
  target, connection, disconnecting[], probes, pix_chunk_bytes,
  pix_price_per_byte, recent, mode, bootstrap_available, other_vpns}}`.
  Every enum is an object tagged `type` in snake_case, e.g.
  `{"type":"awaiting_payment"}` or
  `{"type":"paying","payment":{"type":"sent"}}`. `connection` fields depend
  on its type: `connecting` has destination, since, phase, step, issue, pix;
  `reconnecting` the same without pix; `connected` has destination, since,
  tunnel_ping_rtt, stall, pix. Per-step timestamps are not in status: take
  them from the worker log.
- Status can show `target` set while `connection` is still Disconnected
  ("waiting to connect").
- Mutating commands (`connect`, `disconnect`, `start-client`, `mode`,
  `fundpixpool`, `refuel`) need user authorization.

## Startup and run mode
`status .data.run_mode.type` walks `init` → `preparing_safe` (waiting for
funds; shows node address and balances) → `deploying_safe` → `warmup` →
`running`, plus `shutdown`, `restarting`, `not_running`. `init`,
`preparing_safe` and `warmup` carry `issue{kind,message,since}` when a step
keeps failing; `since` is the first failure of the streak. Kinds come from
`edgli`'s classification of Blokli and chain errors:

- `unreachable`: DNS, connect or TLS failed: the user's network, proxy,
  firewall or captive portal.
- `service_unavailable`: Blokli answers but is unhealthy or slow.
- `incompatible`: Blokli's answer cannot be parsed: this client needs an
  update, or Blokli changed.
- `other`.

`mode` is `normal` (configured plus discovered exits) or `bootstrap` (only
the config's bootstrap exits and relays); switching restarts the worker.

## Worker lifecycle
`start-client 1h` as a normal user first, otherwise `WorkerOffline` (exit
code 69; `WorkerRestarting` is 75). Root cannot own a worker
(`RootCannotOwnWorker`). The keep-alive timer is reset by most commands (not
`info`, `stop-client`, `ping`).

## Connect flow
States (`Connection`): Disconnected, Connecting, Reconnecting, Connected,
each with `destination` and `since`. Phases (`ConnectPhase`): Init,
KillswitchLockdown, GeneratingWg, RegisterWg, OpeningPing, EstablishWgTunnel,
AwaitingPayment, VerifyPing, AdjustToMain, ConnectionEstablished. User steps
(`ConnectStep`): CheckingExit, Securing, OpeningTunnel, Paying{Requested|
Sent}, Verifying. Diagram: `docs/connection_sequence.mmd`. `DestinationAmbiguous` means a bare
exit address matched several destinations (the same exit at different hop
counts); the reply lists the candidate ids.

Runner (`gnosis_vpn-lib/src/connection/up/runner.rs`): relayer side-car;
killswitch lockdown; WG keys; register WG pubkey over the probe session in
parallel with opening the UDP WG session (logs `wg session open` with
`elapsed_ms`); root sets up TUN and routing; worker starts the pump;
gateway-only killswitch; `await_exit_serving` (WG handshake, then ping
10.128.0.1 until the exit serves); killswitch open; adjust SURB to main
session. A probe session to the exit (version, ping, load) must be ready
before connecting.

## Retries and timeouts
- Registration/open-session: exponential 1 s to 10 s, factor 2, jitter
  (`lib/src/remote_data.rs`).
- Tunnel ping: gives up after 5 failures (`PING_FAILURES_BEFORE_GIVING_UP`).
- `HANDSHAKE_DEADLINE` 90 s of silence without a payment hold.
- Session-level: `CONNECT_RETRY_BACKOFF` 2 s to 10 s, x2, jitter, max 3
  tries. Log: `connection failed - retrying in place`. After 3, the worker
  restarts: `restarting connection worker process due to final connection
  error`.
- Runtime reconnect triggers: pump exit, tunnel ping over max failures,
  inbound stall 8 s, counter stall 20 s, WAN change, PIX hold failure (`PIX
  deposit failed during payment hold - reconnecting`).
- Tunnel ping: every 10 s, max RTT 3 s by default (`connection` options in
  config).

## Failures
`ConnectIssue{kind,attempts,message}`; kinds: PeersUnavailable,
ExitUnreachable, PaymentRouteUnavailable, RegistrationFailed, PaymentFailed,
InsufficientFunds, TunnelUnverified, Internal.

## Logs, config, data
- Root log: `--log-file` / `GNOSISVPN_LOG_FILE`, else stdout. The packaged
  path is set by the installer, not the client (see
  [installer](installer.md#logs)). Use `ctl info -o json` for the real paths.
- Worker log `worker.log.YYYY-MM-DD`, daily, 7 kept. Linux
  `~/.local/state/gnosisvpn`, macOS `~/Library/Logs/GnosisVPN`.
- Data: Linux `~/.local/share/gnosisvpn`, macOS `~/Library/Application
  Support/GnosisVPN`; per-network `networks/<net>/hopr.id`, `hopr.pass`,
  `pix/`. Never print these.
- Config `/etc/gnosisvpn/config.toml` (`-c`), template
  `documented-config.toml`, versions up to v7. Root flags:
  `--hopr-blokli-url`, `--worker-binary`.
- `RUST_LOG` default `info`. Debug lines (for example "attempting to
  register") need `RUST_LOG=debug` on the root process; the worker inherits
  root's environment.
- Grep by log string: the state machine is spread over
  `connection/up/runner.rs` and `core/mod.rs`, both large.
- The root log has no PIX lines. In the worker log, `grep -i pix` matches
  nearly every DEBUG `on_results … phase=` line (they dump the PIX config).
  Filter on these instead: target `hopr_strategy::pix` (deposit address,
  flush result, spend-limit refusal), `session closed` (`reason=Eviction`
  usually means an unpaid SSA), `post-establishment`, `ConnectionResult`,
  `WgPumpExited`, `Curvy relayer is unreachable`.
- `Connection refused (os error 111)` is libp2p peer-dial noise
  (`DialFailure`); drop it before counting errors.
- For one run, note the log size (`stat -c %s`) first and read from there
  with `tail -c +<size+1>`. Rotated logs are compressed: sweep with
  `find -name '*log*'` and `zgrep`.

## Build and test
CI: `nix build -L .#binary-gnosis_vpn-<arch>`, `nix flake check -L`, `nix run
.#audit`. `just run-local <config> <blokli_url>` runs root under sudo.
System tests: see [testenv](testenv.md).
