# Gotchas

## Version mismatch
hoprd and gnosis_vpn-client must speak the same HOPR wire protocol. Compare
the `hoprnet` rev that the deployed hoprd pins with the one in the client's
`Cargo.lock`, not either repo's main. A mismatch shows as "invalid start protocol version", `Message.version`
deserialize errors and destinations stuck at "Needs channel" (check in the
testenv README). The IPC protocol version must also match between ctl and
root.

## Client
- Connect is async; poll status. Refused if another VPN is up
  (`OtherVpnActive`); `DestinationAmbiguous` when a bare exit address matches
  the same exit at several hop counts (use one of the returned ids).
- After 3 failed in-place retries the worker restarts: status briefly
  `WorkerRestarting` (75) or `WorkerOffline` (69).
- `mode bootstrap` restarts the worker and drops the connection.
- Root cannot own the worker; run `start-client` as a normal user.
- Default log level `info` hides debug lines.
- macOS socket is `/var/run/gnosisvpn.sock`; the client system tests are
  Linux only.

## Desktop app
- Closing the window hides it to the tray. It starts hidden only with "start
  minimized" on and a tray host present; show it from the tray menu.
  Without a live socket it shows the service-not-running screen.
- Env and flag overrides (`GNOSISVPN_SOCKET_PATH`, `--socket-path`) work only
  from a terminal launch, not Finder.
- Vite port 1420 is strict: a second dev instance fails.

## Identities
- Never run two nodes on one identity (double announce, Safe contention).
- Safe owner keys and password files are secrets; do not fetch them.
