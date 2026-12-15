#!/usr/bin/env bash
# Captures states from states.tsv with the repo's own shim and driver
# (.claude/skills/run-gnosis-vpn-app), in light and dark.
# Usage: shoot.sh <repo-checkout> <out-dir> <state-id>... ("all" for every state)
# Writes <out-dir>/<state>.<theme>.png, <out-dir>/logs/<state>.<theme>.log (driver
# stderr) and <out-dir>/unhandled.txt (commands the shim does not answer, and errors).
set -euo pipefail
REPO=$(cd "$1" && pwd); OUT=$(mkdir -p "$2" && cd "$2" && pwd); shift 2
HERE=$(cd "$(dirname "$0")" && pwd)
CATALOG="$HERE/../references/states.tsv"
DRIVER="$REPO/.claude/skills/run-gnosis-vpn-app/driver.ts"
[ -f "$DRIVER" ] || { echo "no $DRIVER at this checkout" >&2; exit 1; }

# deno exists only inside the nix dev shell: re-run this script there once.
if ! command -v deno >/dev/null; then
  exec nix develop "$REPO" --command bash "$0" "$REPO" "$OUT" "$@"
fi
# The driver runs `chromium`; in an orb, agent-browser's Chrome stands in.
if ! command -v chromium >/dev/null; then
  chrome=
  for candidate in "$HOME"/.agent-browser/browsers/chrome-*/chrome; do
    [ -x "$candidate" ] && chrome=$candidate
  done
  [ -n "$chrome" ] || { echo "no chromium on PATH" >&2; exit 1; }
  BIN=$(mktemp -d); ln -s "$chrome" "$BIN/chromium"; export PATH="$BIN:$PATH"
fi
[ -d "$REPO/node_modules" ] || (cd "$REPO" && deno install >/dev/null)
# A read loop, not mapfile: macOS ships bash 3.2.
if [ "${1:-}" = all ]; then
  set --
  while IFS= read -r id; do set -- "$@" "$id"; done < <(grep -v '^#' "$CATALOG" | cut -f1)
fi

# One Vite for the whole run; the driver reuses a server already on :1420.
# bash's /dev/tcp works on Linux and macOS, unlike ss.
port_busy() { (exec 3<>/dev/tcp/localhost/1420) 2>/dev/null; }
for _ in $(seq 30); do port_busy || break; sleep 1; done
if port_busy; then echo "port 1420 is taken; stop the other server first" >&2; exit 1; fi
(cd "$REPO" && exec deno task dev >"$OUT/vite.log" 2>&1) & VITE=$!
stop_vite() {
  pkill -P $VITE 2>/dev/null; kill $VITE 2>/dev/null || true
  for _ in $(seq 30); do port_busy || return 0; sleep 1; done
}
trap stop_vite EXIT
for _ in $(seq 60); do curl -sf -o /dev/null http://localhost:1420/ && break; sleep 1; done

CLICK='const click = (label) => { const hits = [...document.querySelectorAll("button, [role=button]")].filter((b) => b.offsetParent !== null && (b.textContent.trim() === label || (b.getAttribute("aria-label") ?? "").startsWith(label))); if (!hits.length) throw new Error(`no button "${label}"`); hits[hits.length - 1].click(); };'
mkdir -p "$OUT/logs"; : >"$OUT/unhandled.txt"
for theme in light dark; do
  for id in "$@"; do
    row=$(awk -F'\t' -v id="$id" '$1 == id' "$CATALOG")
    [ -n "$row" ] || { echo "unknown state: $id" >&2; continue; }
    IFS=$'\t' read -r _ _ width query steps <<<"$row"
    fixture="$OUT/logs/$id.$theme.json"
    python3 "$HERE/fixture.py" "$REPO" "$query&theme=$theme" >"$fixture"
    args=(--fixture "$fixture" --size "${width}x612")
    while IFS= read -r step; do
      [ -n "$step" ] && args+=(eval "(() => { $CLICK $step })()" wait 1500)
    done < <(printf '%s\n' "${steps:-}" | awk '{ gsub(/ ;; /, "\n"); print }')
    log="$OUT/logs/$id.$theme.log"
    deno run -A "$DRIVER" "${args[@]}" wait 500 shot "$OUT/$id.$theme.png" >"$log" 2>&1 \
      || echo "$id.$theme: driver failed, see logs/$id.$theme.log" >>"$OUT/unhandled.txt"
    grep -oE 'unhandled invoke: [a-z_:|]+|Critical error[^"]*' "$log" | sort -u \
      | sed "s/^/$id: /" >>"$OUT/unhandled.txt" || true
  done
done
sort -u -o "$OUT/unhandled.txt" "$OUT/unhandled.txt"
echo "$OUT"
