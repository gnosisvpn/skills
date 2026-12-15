# Client: root, worker, ctl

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
- Mode 0666; root checks the caller uid. A non-owner of the worker can only
  use `ping` and `info`.
- Newline-delimited JSON, one connection per call: `Envelope{protocol:9,
  request}` in, `Reply{ok|err}` out. 30 s client timeout. Protocol mismatch
  is rejected: use a ctl built from the same tree as root.
- JSON timestamps are unix milliseconds, durations milliseconds.

## ctl commands
Global flags: `-o plain|json|yaml`, `-s <socket>`.
`status`, `destinations`, `connect <id>`, `disconnect`, `probe <id>`,
`unprobe`, `quickprobe <id>`, `probing-boost`, `balance`, `fundpixpool <amt>`,
`ping`, `telemetry` (Prometheus text from the hopr edge client, none while
the node is down), `nerd-stats`, `info` (returns `log_file`,
`worker_log_dir`), `start-client <humantime>`, `stop-client`,
`mode normal|bootstrap`.

- `connect` returns immediately (Connecting, AlreadyConnected,
  WaitingToConnect, UnableToConnect, DestinationNotFound,
  DestinationAmbiguous, OtherVpnActive). Poll `status -o json`.
- `status -o json`: `{"type":"status","data":{connection{type,destination,
  since,phase,step,issue,pix}, target, destinations[], probe, recent, mode,
  disconnecting[]}}`. `since` is the unix ms of the current state; whether it
  resets on every state change is (inferred). Per-phase timestamps are not
  exposed: derive them by polling or from logs.
- Status can show `target` set while `connection` is still Disconnected
  ("waiting to connect").
- Mutating commands (`connect`, `disconnect`, `start-client`, `mode`,
  `fundpixpool`) need user authorization.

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
Sent}, Verifying. Diagram: `docs/connection_sequence.mmd`.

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
- Runtime reconnect triggers: pump exit, ping failures, inbound stall 8 s,
  counter stall 20 s, WAN change, PIX hold failure.
- Probe tunnel ping: every 10 s, max RTT 3 s.

## Failures
`ConnectIssue{kind,attempts,message}`; kinds: PeersUnavailable,
ExitUnreachable, PaymentRouteUnavailable, RegistrationFailed, PaymentFailed,
InsufficientFunds, TunnelUnverified, Internal.

## Logs, config, data
- Root log: `--log-file` / `GNOSISVPN_LOG_FILE`, else stdout. Packaged
  default `/var/log/gnosisvpn/gnosisvpn.log` (inferred). Use `ctl info -o
  json` for the real paths.
- Worker log `worker.log.YYYY-MM-DD`, daily, 7 kept. Linux
  `~/.local/state/gnosisvpn`, macOS `~/Library/Logs/GnosisVPN`.
- Data: Linux `~/.local/share/gnosisvpn`, macOS `~/Library/Application
  Support/GnosisVPN`; per-network `networks/<net>/hopr.id`, `hopr.pass`,
  `pix/`. Never print these.
- Config `/etc/gnosisvpn/config.toml` (`-c`), template
  `documented-config.toml`, versions up to v7. Root flags:
  `--hopr-blokli-url`, `--worker-binary`.
- `RUST_LOG` default `info`. Debug lines (for example "attempting to
  register") need `RUST_LOG=debug` on the root process; that the worker
  inherits it is (inferred), check `lib/src/worker_params.rs`.
- Grep by log string: state machine is spread over `runner.rs` (~1.1k lines)
  and `core/mod.rs` (~5k lines).

## Build and test
CI: `nix build -L .#binary-gnosis_vpn-<arch>`, `nix flake check -L`, `nix run
.#audit`. Plain cargo `cargo test --workspace` (inferred). `just run-local
<config> <blokli_url>` runs root under sudo. System tests: see
[testenv](testenv.md).
