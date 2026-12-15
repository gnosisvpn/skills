#!/usr/bin/env bash
# Before/after captures of chosen states for a change.
# Usage: pr-visual.sh <repo> <base-ref> <head-ref> <out-dir> <state-id>... ("all" for every state)
# Checks out base and head in throwaway worktrees (the repo's own checkout is left
# alone), shoots each, then writes per state and theme:
#   <out-dir>/pairs/<state>.<theme>.png   before | after, side by side
# and <out-dir>/summary.tsv: state, theme, changed pixels (%), or "missing".
set -euo pipefail
REPO=$(cd "$1" && pwd); BASE=$2; HEAD=$3; OUT=$(mkdir -p "$4" && cd "$4" && pwd); shift 4
HERE=$(cd "$(dirname "$0")" && pwd)
# ImageMagick is in the app's nix dev shell on Linux only: re-run this script there once
# (as shoot.sh does for deno), and stop if the shell still has no magick (macOS).
if ! command -v magick >/dev/null; then
  if [ -n "${GVPN_PR_VISUAL_IN_NIX:-}" ] || ! command -v nix >/dev/null; then
    echo "need ImageMagick 7 (magick) on PATH (the app's nix dev shell provides it on Linux only)" >&2
    exit 1
  fi
  export GVPN_PR_VISUAL_IN_NIX=1
  exec nix develop "$REPO" --command bash "$0" "$REPO" "$BASE" "$HEAD" "$OUT" "$@"
fi
WT=$(mktemp -d /tmp/gui-pr.XXXXXX)
cleanup() {
  for side in base head; do git -C "$REPO" worktree remove --force "$WT/$side" 2>/dev/null || true; done
  rm -rf "$WT"
}
trap cleanup EXIT

for side in base head; do
  ref=$BASE; [ "$side" = head ] && ref=$HEAD
  git -C "$REPO" worktree add -q --detach "$WT/$side" "$ref"
  # Same tooling on both sides: head's shim and driver, so only the app differs.
  rm -rf "$WT/$side/.claude/skills/run-gnosis-vpn-app"
  mkdir -p "$WT/$side/.claude/skills"
  git -C "$REPO" archive "$HEAD" .claude/skills/run-gnosis-vpn-app | tar -x -C "$WT/$side"
  # Reuse the repo's installed packages; a lockfile change is re-installed by shoot.sh.
  if [ -d "$REPO/node_modules" ] && cmp -s "$REPO/deno.lock" "$WT/$side/deno.lock"; then
    ln -s "$REPO/node_modules" "$WT/$side/node_modules"
  fi
  git -C "$WT/$side" rev-parse --short HEAD >"$OUT/$side.commit"
  bash "$HERE/shoot.sh" "$WT/$side" "$OUT/$side" "$@" >/dev/null
done

mkdir -p "$OUT/pairs"
FONT=
for candidate in /System/Library/Fonts/Helvetica.ttc /usr/share/fonts/truetype/dejavu/DejaVuSans.ttf /usr/share/fonts/dejavu/DejaVuSans.ttf; do
  [ -f "$candidate" ] && { FONT=$candidate; break; }
done
printf 'state\ttheme\tchanged_pct\n' >"$OUT/summary.tsv"
for before in "$OUT"/base/*.png "$OUT"/head/*.png; do basename "$before"; done | sort -u | while read -r f; do
  name=${f%.png}; state=${name%.*}; theme=${name##*.}
  b="$OUT/base/$f"; a="$OUT/head/$f"
  if [ ! -f "$b" ] || [ ! -f "$a" ]; then
    printf '%s\t%s\tmissing\n' "$state" "$theme" >>"$OUT/summary.tsv"; continue
  fi
  px=$(magick compare -metric AE -fuzz 2% "$b" "$a" null: 2>&1 | awk '{print $1}' || true)
  total=$(magick identify -format '%[fx:w*h]' "$a")
  pct=$(awk -v p="${px:-0}" -v t="$total" 'BEGIN { printf "%.2f", 100 * p / t }')
  printf '%s\t%s\t%s\n' "$state" "$theme" "$pct" >>"$OUT/summary.tsv"
  # Labels need a font; Homebrew's ImageMagick has no default one and montage then fails.
  montage_opts=(-tile 2x1 -geometry +8+8 -pointsize 22 -background '#888')
  if ! magick montage ${FONT:+-font "$FONT"} -label "before $(cat "$OUT/base.commit")" "$b" \
      -label "after $(cat "$OUT/head.commit")" "$a" "${montage_opts[@]}" "$OUT/pairs/$f" 2>/dev/null; then
    magick montage "$b" "$a" "${montage_opts[@]}" "$OUT/pairs/$f"
  fi
done
column -t "$OUT/summary.tsv"
for side in base head; do
  [ -s "$OUT/$side/unhandled.txt" ] && { echo "unhandled on $side:"; sed 's/^/  /' "$OUT/$side/unhandled.txt"; }
done
true
