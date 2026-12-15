---
name: gui
description: >
  Runs, drives and screenshots the Gnosis VPN desktop app's UI (gnosis_vpn-app,
  Tauri 2 + Solid) with no client and no funds, using the repo's own headless
  shim and driver (.claude/skills/run-gnosis-vpn-app) fed from the generated
  fixtures; captures every screen and state in light and dark, and reports
  visually what a PR changes in the UI. Use when asked to run, click through,
  UI-test, or screenshot the Gnosis VPN app, or to show what a PR does to its
  UI, locally or in an orb. Application-layer only; HOPR protocol issues belong
  to hopr:debug.
---

# Drive the Gnosis VPN app UI (mocked, no funds)

GUI tests never talk to a real client: no socket, no connect, no funds. The
page is the app's real frontend (`src/`), served by the repo's Vite. The Tauri
layer under it is the **repo's own mock**: `.claude/skills/run-gnosis-vpn-app/`
(`shim.js` fakes `__TAURI_INTERNALS__`, `driver.ts` drives headless Chromium
over CDP). Read that skill's `SKILL.md` for the shim's fixture keys.

This skill adds three things on top:

- `scripts/fixture.py` builds the shim's fixture from the generated
  `src/services/fixtures/*.json` (written by `cargo test --test
  serialize_fixtures`), so states follow the app's real wire format. Use it
  instead of the repo's hand-written `fixture.json`, which has fallen behind the
  status schema and renders "Critical error during initialization".
- [`references/states.tsv`](references/states.tsv) catalogues every capturable state; `scripts/shoot.sh` captures
  any of them in light and dark.
- `scripts/affected.py` and `scripts/pr-visual.sh` give before/after captures
  of the states a PR changes ([pr](references/pr.md)).

Out of scope: the Rust side, tray, native window, live OS theme switches, and
real client states. Say so in every report.

## Requirements

- A shell, `git`, and a **full** (not shallow) checkout of `gnosis_vpn-app`: the
  scripts call its `.claude/skills/run-gnosis-vpn-app/` shim and driver, and
  `nix develop` fails on a `--depth` clone with "getting Git object ... not found".
- `nix`, or `deno` already on `PATH`. `shoot.sh` re-runs itself inside
  `nix develop` when `deno` is missing.
- **A `chromium` executable on `PATH`.** The driver launches it by that name
  with `--headless --remote-debugging-port=0` and a throwaway profile, so it
  never touches your own browser profile. `shoot.sh` stops with "no chromium on
  PATH" when it is absent. Any Chromium-based browser that starts headless works.
  On macOS use a small wrapper script; a symlink may fail to find the app's
  frameworks, and the wrapper is the form that has been run:
  `printf '#!/bin/sh\nexec "/Applications/<Browser>.app/Contents/MacOS/<Binary>" "$@"\n' > <dir>/chromium`,
  `chmod +x <dir>/chromium`, and prepend `<dir>` to `PATH`. Only in an Amp orb
  does the script find agent-browser's Chrome on its own.
- `python3` for `scripts/fixture.py` and `scripts/affected.py`.
- ImageMagick 7 (`magick`) for the before/after pairs in `scripts/pr-visual.sh`.
  The app's nix dev shell provides it on Linux only, so on macOS install it
  yourself (for example with Homebrew).
- Port 1420 free.
- A model that can view images: every capture is to be looked at before it is
  reported.

1. **Capture**: `bash <skill>/scripts/shoot.sh <repo> <out-dir> <state-id>...`
   (`all` for every state). It enters `nix develop` (deno is not on PATH
   otherwise; the first entry takes about 40 s), runs `deno install` if needed,
   stands in agent-browser's Chrome for the `chromium` the driver needs, starts
   one Vite on 1420 for the run, and calls `driver.ts` once per state and theme.
   States and how to reach new ones: [screens](references/screens.md).
2. **Explore by hand**: [driving](references/driving.md) (driver steps:
   `eval`, `click`, `text`, `shot`, `wait`).
3. **View every capture** before reporting it.
4. **Check the run is clean**: `<out-dir>/unhandled.txt` must be empty. It lists
   `unhandled invoke: <cmd>` (the shim lacks a handler: the app gained a
   command) and "Critical error" (a fixture fails the app's schema). Note it in
   the report; adding the handler belongs in the repo's `shim.js`.
5. **Screenshots**: fixtures hold only placeholder identities, so no blurring
   is needed; still follow [screenshots](references/screenshots.md) and say so.
   Posting to a PR needs the user's explicit "post".

**For a PR** ("show what this PR does to the UI"), follow [pr](references/pr.md).

Checks worth running next to a UI change: `nix develop --command deno task test`
(`tsc --noEmit && vitest run`, node environment, no component tests).

Known gaps of the repo's mock, tracked for an upstream issue: no `connect`,
`disconnect` or `set_mode` handlers (clicking Connect in the cost dialog
rejects), a stale default `fixture.json`, 1x screenshots, `matchMedia`
listeners that never fire (no live theme switch), and replies that are not
checked against the app's schemas.
