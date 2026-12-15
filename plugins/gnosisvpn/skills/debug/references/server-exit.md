# Server (exit)

`gnosis_vpn-server` runs next to a WireGuard server and manages peers. Rust
with a rocket HTTP API: register, unregister, per-client status, versioned
status, ping, `/metrics`, `/versions` (`src/runner.rs`).

## Discovery and selection
No discovery code in the server repo (inferred: exits register through
hoprd/hopli and the client learns of them from Blokli). Destination ids look
like `node-<peer-id>`; the client picks one with `ctl connect <id>`.

## Capacity
Capacity is the size of `allowed_client_ips`. A cleanup job drops clients
without a handshake within `client_handshake_timeout_s` (default 300), run
every `client_cleanup_interval_s` (default 180). Status reports
`slots{total,available,connected}` and `clients_outside_of_slots_range`.
`connected` is live handshakes, not fullness; fullness is
`(total-available)/total`.

## Logs, metrics, config
- `RUST_LOG` via `tracing_subscriber::fmt::init()`; logs go to stderr, so read
  them wherever the exit's supervisor (systemd, docker) keeps them.
- `/metrics` exposes only `gnosisvpn_registered_clients` (peer count from
  `wg show`).
- `config.toml`: `allowed_client_ips{start,end}`, `wireguard_config_path`,
  optional `endpoint`, the two timeouts above. The WG conf holds the private
  key: do not read it.
- CLI (root): `gnosis_vpn-server -c config.toml status --json`;
  `register <PUBKEY>` is state-changing.
- Docs mismatch: README says HTTP on :1429, the docker recipe publishes
  8000.

## Build
`just build` (nix, static x86_64), `just docker-build`, `just docker-run`
(needs `PRIVATE_KEY`, ports 8000 and 51821/udp, NET_ADMIN). No test recipe in
the justfile.
