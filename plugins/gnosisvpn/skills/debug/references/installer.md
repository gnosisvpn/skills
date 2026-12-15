# Installer, toolkit and versions

Checked against `gnosis_vpn` main at `ca07aa0` and `gnosis_vpn-toolkit` main
at `727384d`.

The client, the desktop app and the toolkit ship together in the installer
package built from `gnosis_vpn` (deb, rpm, macOS pkg). Packaging decides
paths, log files, permissions and which network config is active; the client
binaries decide none of these.

## Versions
- The installer has its own version, separate from the client's. A
  "stable 1.1.0" in a report is usually the installer; the daemon may be
  1.4.x. Take the daemon version from `gnosis_vpn-ctl -o json info`
  (`version`, `package_version`) or from the log, never from the installer
  number.
- `/etc/gnosisvpn/version.txt` holds the installed package version.
  Snapshots look like `P-0.T` (T = UTC `YYYYMMDDHHMMSS`); package versions
  differ on purpose (deb `B+T`, rpm `B^T`).
- Which client, app and toolkit an installer bundles is in the
  `release_notes` of `https://download.gnosisvpn.io/manifests/<os>-<arch>.json`.
- Snapshot and release builds refuse a client and app that speak different
  IPC protocol versions.

## Config and network
- `/etc/gnosisvpn/config-<network>.toml` ships per network; postinstall
  symlinks `/etc/gnosisvpn/config.toml` at the chosen one. Read the symlink
  target to learn the network.
- Destinations come from that config plus exits discovered from the on-chain
  `gvpn:exit` registry.

## Logs
- Linux: the service runs with `GNOSISVPN_LOG_FILE=/var/log/gnosisvpn/gnosisvpn.log`
  (rotated by the package's logrotate timer); the migrate log is
  `/var/log/gnosisvpn/migrate.log`.
- macOS: `/Library/Logs/GnosisVPN/gnosisvpn.log` (set in the launchd plist).
- Worker logs are per user (see [client](client.md#logs-config-data)).
- The app's Export logs reads these files as the desktop user, so an empty
  export is a packaging permission problem, not an app bug.
- Users upload logs through `logs.vpn.gnosis.eth.limo`; installer-side logs
  go up with `gnosis_vpn-migrate upload-log` (root), which prints the
  reference to quote.

## gnosis_vpn-migrate (toolkit)
The only tool that knows earlier on-disk layouts; the client, app and
updater carry no migration code. Postinstall runs it. All subcommands need
root and change state:

- `identity --user <u> [--replace]`: move a legacy identity into the user's
  per-network layout.
- `start-clean [--user <u>]`: move the identity aside for a fresh one. The
  old one is kept, never deleted.
- `switch-network --from <old> [--to <new>]`: copy every user's identity to
  another network; the old safe is backed up.
- `layout [--user <u>]`: move files a previous release kept elsewhere.

It names the network folder after the config symlink's stem; the client
names it after Blokli's chain network name. A mismatch looks like a missing
identity.

## Toolkit and updater
`gnosis_vpn-update` and other toolkit binaries are spawned by the app or the
installer and never call the daemon socket. The app reads the installed
version and update checks from the toolkit, so they work with the daemon
down.
