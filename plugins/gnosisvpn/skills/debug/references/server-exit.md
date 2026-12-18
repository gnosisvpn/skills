# Server (exit)

Checked against `gnosis_vpn-server` main at `3680217`.

`gnosis_vpn-server` runs next to a WireGuard server and manages peers. Rust
with a rocket HTTP API: register, unregister, per-client status, versioned
status, ping, `/metrics`, `/versions` (`src/runner.rs`).

## Discovery and selection
No discovery code in the server repo. Operators publish a `gvpn:exit` entry
in the on-chain service registry with `hopli service register`; Blokli
indexes it and the client reads it through `edgli`, next to the exits in
its config. Destination ids are config keys, or `<name slug or checksum
address>-<4-char hash>` for discovered exits; the client picks one with
`ctl connect <id>`.

## Capacity
The server's slot count is the size of `allowed_client_ips`. Deployments
size that range and shape per-peer bandwidth outside the server, so an
exit's capacity and throughput ceiling are deployment settings: ask the
operator rather than reading them from the server code. A cleanup job drops clients
without a handshake within `client_handshake_timeout_s` (default 300), run
every `client_cleanup_interval_s` (default 180). Status reports
`slots{total,available,connected}` and `clients_outside_of_slots_range`.
`connected` is live handshakes, not fullness; fullness is
`(total-available)/total`.

## Logs, metrics, config
- `RUST_LOG` via `tracing_subscriber::fmt::init()`; logs go to stdout, so read
  them wherever the exit's supervisor (systemd, docker) keeps them.
- `/metrics` exposes only `gnosisvpn_registered_clients` (peer count from
  `wg show`).
- `config.toml`: `allowed_client_ips{start,end}`, `wireguard_config_path`,
  optional `endpoint`, the two timeouts above. The WG conf holds the private
  key: do not read it.
- Exits deploy from `gnosis_vpn-server` release tags, so a server fix
  reaches the fleet only after a release.
- CLI (root): `gnosis_vpn-server -c config.toml status --json`;
  `register <PUBKEY>` is state-changing.
- `serve --sync-wg-interface` makes the server own the WireGuard interface
  (`wg-quick up` at start, `down` on exit) and save peers into the WG conf;
  without it, peers are only added with `wg set`. The cleanup job runs only
  with `--periodically-run-cleanup`.
- The listen default is `127.0.0.1:8000`; the README's `0.0.0.0:1429` is
  stale, and the docker config uses `0.0.0.0:8000`.

## hoprd log on a deployed exit
The client log shows only that a deposit was flushed; whether the exit
credited it is visible only in the exit's hoprd log (operator access; state
the host and time window before reading). Logs are JSON:
`jq -r '.timestamp, .fields.message'`. Per session id (the client
pseudonym), a paid session logs:
`retrieved first client SSA commitment and deposit address` →
`discovered Curvy PIX pending note` → `correlated committed Curvy PIX note` →
`ssa deposit confirmed`. Unpaid or abandoned: `abandoned ssa commitment was
already live` plus `session closed reason=PixFailure` (also when the client
disconnects before committing). A client-side close is `reason=EmptyRead`.
Community exits run outside the operator inventory: no hoprd log is
reachable for them.

## Build
`just build` (nix, static x86_64), `just docker-build`, `just docker-run`
(needs `PRIVATE_KEY`, publishes 8000 and host 51821/udp to container
51820, NET_ADMIN). No test recipe in
the justfile.
