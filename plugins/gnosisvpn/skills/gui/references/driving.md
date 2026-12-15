# Driving the app by hand

Use the repo's driver directly when exploring a state that `states.tsv` does
not cover yet. Run it inside `nix develop`, from the repo root, with a
`chromium` on PATH (in an orb:
`ln -s ~/.agent-browser/browsers/chrome-*/chrome <dir>/chromium` and prepend
`<dir>` to PATH).

```bash
python3 <skill>/scripts/fixture.py . 'status=status_connected&theme=dark' > /tmp/fx.json
deno run -A .claude/skills/run-gnosis-vpn-app/driver.ts --fixture /tmp/fx.json \
  shot /tmp/before.png \
  eval "__GVPN_FIRE_EVENT__('status', __GVPN_FIXTURE__.states.status_connected_stalled)" \
  wait 1500 \
  text 'p' \
  shot /tmp/after.png
```

- Steps: `shot <png>`, `click <css>`, `text <css>`, `eval <js>`, `wait <ms>`.
  `--size 820x612` for the traffic pane. The driver starts Vite if none
  answers on 1420 and stops it again; `shoot.sh` keeps one running instead.
- `__GVPN_FIXTURE__.states.<name>` holds every `status_*` fixture plus
  `serviceNotRunning` and `inUseByOtherUser`, ready for
  `__GVPN_FIRE_EVENT__('status', ...)`.
- `__GVPN_FIRE_EVENT__('settings:open', 'usage')` opens Settings as the tray
  does; `__GVPN_OPENED_URLS__` lists links the app tried to open.
- Buttons without a CSS hook: `eval "[...document.querySelectorAll('button')].find(b => b.textContent.trim() === 'Update').click()"`.
- Load a fresh run per state rather than chaining status events: screen
  selection keeps state (the sync screen is spent once main is reached), and
  each screen shows at least 1333 ms.
- Console warnings and errors come out on stderr as `[browser warning] ...`.
