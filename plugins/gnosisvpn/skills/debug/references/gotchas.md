# Gotchas

## Version mismatch
hoprd and gnosis_vpn-client must be built against the same hopr-lib commit.
A mismatch shows as "invalid start protocol version", `Message.version`
deserialize errors and destinations stuck at "Needs channel" (check in the
testenv README). The IPC protocol (currently 9) must also match between ctl
and root.

## Client
- Connect is async; poll status. Refused if another VPN is up
  (`OtherVpnActive`); `DestinationAmbiguous` when several paths match.
- After 3 failed in-place retries the worker restarts: status briefly
  `WorkerRestarting` (75) or `WorkerOffline` (69).
- `mode bootstrap` restarts the worker and drops the connection.
- Root cannot own the worker; run `start-client` as a normal user.
- Default log level `info` hides debug lines.
- macOS socket is `/var/run/gnosisvpn.sock`; the client system tests are
  Linux only.

## Desktop app
- Window starts hidden and closes to the tray; show it from the tray menu.
  Without a live socket it shows the service-not-running screen.
- Env and flag overrides (`GNOSISVPN_SOCKET_PATH`, `--socket-path`) work only
  from a terminal launch, not Finder.
- Vite port 1420 is strict: a second dev instance fails.

## Identities
- Never run two nodes on one identity (double announce, Safe contention).
- Safe owner keys and password files are secrets; do not fetch them.
