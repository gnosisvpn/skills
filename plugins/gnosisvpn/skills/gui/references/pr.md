# Report what a PR changes in the UI

Goal: before/after captures of only the views a PR changes, in both themes.

## 1. Pick the states from the code

```bash
git -C <repo> fetch origin pull/<n>/head:pr-<n>          # or use the PR branch
base=$(git -C <repo> merge-base origin/main pr-<n>)
git -C <repo> worktree add --detach /tmp/pr-head pr-<n>   # affected.py reads the head tree
python3 <skill>/scripts/affected.py /tmp/pr-head "$base" pr-<n>
git -C <repo> worktree remove --force /tmp/pr-head
```

`affected.py` walks the PR's changed `src/` files up the static import graph
and stops at the views each state in `states.tsv` renders. On the first hop it
follows only the exports the diff touches. It counts re-exports (`export …
from`) and dynamic `import()` as imports and skips type-only ones.
For each candidate it prints the path that picked it.

Its list is candidates, not the answer:

- A change in a hub (`stores/appStore.ts`, `services/vpnService.ts`,
  `utils/destinations.ts`) reaches almost every view, and the script prints
  `BROAD`. **Read the diff** and keep the states where the changed code can
  visibly show. Look at the rendered strings, the branches the fixtures take
  and the conditions. For example, a change to only the low-balance text in
  `funding.ts` narrows the candidates to `main-low-balance` and
  `settings-usage-low-balance`.
- A state needs the data that triggers the change. If no catalogued state
  carries it, for example a banner that only shows with a given balance, add a
  row to `states.tsv` with that query and say so in the report.
- Stylesheets, `index.html`, `utils/theme.ts`, fixtures the mock always loads
  and files that reach no view select every state. Narrow these by reading as
  well.
- Rust-only changes (`src-tauri/`) don't render in the mock. List them as not
  shown. The exception is a PR that also regenerated `src/services/fixtures/`:
  then the fixture rows pick the states.

Write down why each state was kept. That list goes into the report.

## 2. Capture before and after

```bash
bash <skill>/scripts/pr-visual.sh <repo> "$base" pr-<n> <out-dir> <state-id>...
```

The script checks out base and head in throwaway worktrees, so the repo's own
checkout stays as it is. Each worktree gets its own `deno install`: the
checkout's `node_modules` may hold packages its lockfile no longer names. Both sides use the **PR head's**
`.claude/skills/run-gnosis-vpn-app` (shim and driver), so only the app differs;
each side builds its fixtures from its own `src/services/fixtures`. It runs
`shoot.sh` on each side, light and dark, one Vite at a time. It writes:

- `pairs/<state>.<theme>.png`: before and after side by side, labelled with
  the commits;
- `summary.tsv`: the share of changed pixels per pair (2% fuzz), or `missing`;
- `unhandled on base/head`: commands the shim doesn't answer, and schema
  failures, at that commit.

## 3. Check and report

- A pair with `0.00` changed pixels means the code pointed at a view that
  didn't change. Either the state lacks the triggering data, or the change
  is not visible. Fix the state or drop it, and say which.
- A command listed as unhandled on head means the PR added a command without a
  shim handler. Say so in the report: the PR should add the handler to the
  repo's `shim.js`. For this run, copy the head worktree's shim, add the
  handler locally, and rerun; never edit the user's checkout.
- A command unhandled only on base means the app had a command the PR head's
  shim no longer answers. It is harmless unless the before capture looks wrong.
- View every pair before reporting. The report gives, per kept state, why it
  was picked and its before/after pair (light, then dark). Then list the
  candidates you dropped with the reason, the changes the mock cannot show
  (Rust, tray, window), and the commits. Fixture data only, so no blurring is
  needed; say so. Post to the PR only after the user's explicit "post".
