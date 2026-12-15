# Testenv (local reproduction)

`gnosis_vpn-testenv` runs a local HOPR localcluster (hoprd native on the
host, default CLUSTER_SIZE=3, anvil chain, Blokli on :8080), dockerised exits
(`gnosis_vpn-server`), a dockerised client, a target container, a metrics
stack, a regression suite T01-T32, PIX tests and browser e2e. Sibling repos
must sit next to it (hoprd, gnosis_vpn-server, gnosis_vpn-client); override
with `HOPRD_DIR`, `GVPN_SERVER_DIR`, `GVPN_CLIENT_DIR`.

## Bring-up
- `just development-setup` (build and start), `just up`, `just up-nobuild`,
  `just down`, `just summary`.
- Client logs: `docker logs -f gnosis_vpn-client`.
- Drive the client: `docker exec -it gnosis_vpn-client gnosis_vpn-ctl status`
  or `connect <id>`. Start the worker with `docker exec -u gnosisvpn
  gnosis_vpn-client gnosis_vpn-ctl start-client 30min` (root cannot own it).
- Other: `just e2e`, `just suite --fast`, `just test t04`, `just matrix
  <cells>`, `just system-test-pix`, `just up-pix-test`, `just up-pix-curvy`.
- Network: docker `gnosis-vpn-testenv` 172.30.0.0/24; target 198.18.0.0/24;
  tunnel ping alias 10.128.0.1; chain name `anvil-localhost`; state in
  `/tmp/gnosis_vpn-testenv-state`, nodes in `/tmp/hopr-nodes`. `gen-config`
  regenerates destinations, identity and Blokli URL on every run.

## Traps
- `just system-tests` stages an identity into the user's own
  `~/.local/share/gnosisvpn/networks/anvil-localhost/` and wipes it first,
  needs sudo, and routes the whole machine's traffic through the exit. Never
  run it without explicit authorization.
- Do not run two nodes on one chain identity; system tests refuse while the
  client container is up.
- Client on the same host as the exit causes a routing loop (hence the
  container).
- hoprd and client must share the hopr-lib commit (see
  [gotchas](gotchas.md#version-mismatch)).
- Exit API and WireGuard ports in testenv were not confirmed (server justfile
  maps 8000 and 51821/udp, inferred).

## Client system tests (client repo)
`just system-tests` in `gnosis_vpn-client` is Linux only (useradd), uses
sudo, needs `SYSTEM_TEST_HOPRD_ID`, `_ID_PASSWORD`, `_NETWORK`,
`_WORKER_BINARY`, `_ROOT_BINARY`, `_CTL_BINARY`, runs against a live Blokli.
`gnosis_vpn-system_tests/src/fixtures/control_client.rs` is the reference
ctl/IPC driver.
