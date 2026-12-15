# Screens and states

`states.tsv` (in this folder) lists every state `shoot.sh` captures, by id. Each row gives
the views that render it, the width, the `fixture.py` query and any click
steps. Add a row when a change needs data no row has, and say so in the
report. CI runs `scripts/check_states.py` against the app's main on every PR
and weekly, so a renamed view or fixture fails there instead of silently
widening `affected.py` to every state.

## fixture.py queries

| Key | Meaning |
| --- | --- |
| `status=` | `status_*` fixture, or `serviceNotRunning` / `inUseByOtherUser` |
| `raw=1` | keep the fixture's own (usually empty) exit list |
| `balance=` | balance fixture, e.g. `balance_response_with_issues` |
| `settings=` | URL-encoded JSON over `settings_default`, e.g. `{"advancedView":true}` |
| `theme=` | OS colour scheme, `light` or `dark` (`shoot.sh` sets it per run) |
| `platform=` | `linux` or `macos` (Start service button, install flow) |

## Screens (`AppScreen`)

| Screen | Row | Shows |
| --- | --- | --- |
| `serviceNotRunning` | `service-not-running` | not-running text, migrate log path, start command (Start service button only with `platform=macos`) |
| `initialization` | `initialization` | spinner, "Running startup tasks", network issue banner |
| `onboarding` | `onboarding`, `onboarding-recommendation` | "Fund your VPN", node address, Open funding site |
| `synchronization` | `sync-deploying`, `sync-warmup`, `sync-looking-for-exits` | "Discovering the network" globe |
| `main` | every `main-*` row | status line, exit card, More locations, Connect |

## Main-screen states

Not connected, Connecting, Connected, Connected · stalled, Reconnecting,
Restarting..., Service unavailable (`main-shutdown`, and `main-no-exits` with no
exits), In use by another user, the other-VPN, channel-maintenance and
low-balance banners, and the advanced view with its details panel.

There is no "Disconnecting" label: `StatusIndicator.tsx` shows "Not connected"
during a plain teardown and "Connecting" during a switch to another exit.

Not reached yet: PreparingSafe, DeployingSafe and warmup as main-screen states,
each `ConnectStage` step, update and end-of-life banners (try
`settings={"lastCheckOutcome":...}` with a matching `packageVersion`, see the
repo skill).

## Overlays

Rows `connect-cost-confirm` (shown before Connect while "Hide data cost before
connecting" is off), `exit-list` ("Choose location"), `settings-general`,
`settings-usage`, `settings-usage-low-balance`, `settings-about`,
`settings-update`, `check-update-modal` ("Your connection is not private",
while disconnected), `export-logs-modal` ("Logs saved"), `traffic-pane`
(820 px wide; the real window widens by 460 px).

Confirming the cost dialog calls `connect`, which the shim does not answer, so
a click-driven connect flow ends in an error. Show Connecting and Connected
from their status fixtures instead.

## Theme

`theme=` sets the OS scheme the page sees (the shim patches `matchMedia`, the
driver sets `prefers-color-scheme`); `settings={"theme":"light"|"dark"}` pins
the app over it, as Settings → Theme does. Check both pins:
`status=status_running&settings=%7B%22theme%22%3A%22light%22%7D` under
`theme=dark`, and the reverse. A live OS switch on a loaded page cannot be
tested: the shim's `matchMedia` listeners never fire.
