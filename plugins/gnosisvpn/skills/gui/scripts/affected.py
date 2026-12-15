#!/usr/bin/env python3
"""Picks the states a change can affect, from the app's static import graph.

Usage: affected.py <repo> <base-ref> <head-ref>

For each file changed under src/ it walks reverse imports and stops at the first
files a state in states.tsv renders, so a change deep in a component maps to the
most specific views. Prints, per changed file, the states reached and the import
path, then the union of state ids on the last line ("STATES: ...").
Rules on top of the graph:
- a changed fixture selects the states whose query uses it (or every state for the
  status_route_health_variants / settings_default / balance_response fixtures the
  mock always loads);
- a stylesheet, index.html or a file that reaches no state's view selects every
  state, listed as "all";
- a change outside src/ and index.html is reported as not visible in the mock.
"""
import re
import subprocess
import sys
from collections import deque
from pathlib import Path

repo, base, head = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
here = Path(__file__).resolve().parent
src = repo / "src"

states = []  # (id, [views], query)
for line in (here.parent / "references" / "states.tsv").read_text().splitlines():
    if not line.strip() or line.startswith("#"):
        continue
    cols = line.split("\t")
    states.append((cols[0], [f"src/{v}" for v in cols[1].split(",")], cols[3]))
view_to_states: dict[str, list[str]] = {}
for sid, views, _ in states:
    for v in views:
        view_to_states.setdefault(v, []).append(sid)
all_ids = [s[0] for s in states]

changed = subprocess.run(
    ["git", "-C", str(repo), "diff", "--name-only", f"{base}...{head}"],
    check=True, capture_output=True, text=True,
).stdout.split()

# Reverse import graph of src/ at head (the working tree must be at head); re-exports and dynamic imports count as imports.
# importers[target][importer] = set of names imported, or {"*"} for default/namespace/side-effect.
imp = re.compile(
    r"""import\s+(type\s+)?([^;]*?)\s*from\s*["']([^"']+)["']"""
    r"""|import\s*\(?\s*["']([^"']+)["']"""
    r"""|export\s+(type\s+)?(\{[^}]*\}|\*(?:\s+as\s+\w+)?)\s*from\s*["']([^"']+)["']""",
    re.S,
)


def resolve(f: Path, spec: str):
    if spec.startswith("@src/"):
        target = src / spec[5:]
    elif spec.startswith("@assets/"):
        target = src / "assets" / spec[8:]
    elif spec.startswith("."):
        target = (f.parent / spec).resolve()
    else:
        return None
    for cand in (target, Path(f"{target}.ts"), Path(f"{target}.tsx"), target / "index.ts"):
        if cand.is_file():
            return str(cand.resolve().relative_to(repo.resolve()))
    return None


def bindings(clause: str) -> set[str]:
    names: set[str] = set()
    brace = re.search(r"\{([^}]*)\}", clause)
    rest = re.sub(r"\{[^}]*\}", "", clause).strip(" ,")
    if rest:  # default or namespace import
        names.add("*")
    if brace:
        for part in brace.group(1).split(","):
            part = part.strip()
            if not part or part.startswith("type "):
                continue
            names.add(part.split(" as ")[0].strip())
    return names


importers: dict[str, dict[str, set[str]]] = {}
for f in list(src.rglob("*.ts")) + list(src.rglob("*.tsx")):
    if f.name.endswith(".test.ts"):
        continue
    me = str(f.relative_to(repo))
    for m in imp.finditer(f.read_text(errors="ignore")):
        if m.group(1) or m.group(5):  # type-only import or re-export
            continue
        clause = m.group(2) if m.group(3) else m.group(6)
        spec = m.group(3) or m.group(4) or m.group(7)
        names = bindings(clause) if clause is not None else {"*"}
        target = resolve(f, spec)
        if target and names:
            importers.setdefault(target, {}).setdefault(me, set()).update(names)

DECL = re.compile(r"^(export\s+)?(?:default\s+)?(?:async\s+)?(?:function\*?|const|let|var|class|enum)\s+([A-Za-z_$][\w$]*)", re.M)


def changed_exports(path: str):
    """Exported names whose code (or a local helper they use) the change touches; None = whole file."""
    text = (repo / path).read_text(errors="ignore")
    lines = text.splitlines()
    diff = subprocess.run(["git", "-C", str(repo), "diff", "-U0", f"{base}...{head}", "--", path],
                          capture_output=True, text=True).stdout
    touched: set[int] = set()
    for a, b in re.findall(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@", diff, re.M):
        start, count = int(a), int(b or 1)
        touched.update(range(start, start + max(count, 1)))  # a pure deletion marks the next line
    decls = [(text.count("\n", 0, m.start()) + 1, m.group(2), bool(m.group(1))) for m in DECL.finditer(text)]
    if not decls or any(n < decls[0][0] for n in touched):
        return None  # imports or module-level code changed
    spans = []
    for i, (line, name, exported) in enumerate(decls):
        end = decls[i + 1][0] - 1 if i + 1 < len(decls) else len(lines)
        spans.append((name, exported, line, end, "\n".join(lines[line - 1:end])))
    hit = {name for name, _, a, b, _ in spans if any(a <= n <= b for n in touched)}
    while True:  # exported code that calls a changed helper is changed too
        more = {name for name, _, _, _, body in spans if name not in hit
                and any(re.search(rf"\b{re.escape(h)}\b", body) for h in hit)}
        if not more:
            break
        hit |= more
    if any(name == "default" for name in hit):
        return None
    return {name for name, exported, *_ in spans if exported and name in hit}


# Fixtures the mock answers commands with, and the states that show them.
REPLIES = {
    "traffic_frame": ["traffic-pane"],
    "check_result_up_to_date": ["check-update-modal"],
    "connect_connecting": ["main-connecting"],
    "disconnect_disconnecting": ["main-disconnected"],
    "status_disconnecting": ["main-disconnected"],
    "status_connecting": ["connect-cost-confirm"],
}
ALWAYS = ("status_route_health_variants", "settings_default", "balance_response.json",
          "service_info", "toolkit_info")
selected: set[str] = set()


def report(path: str, ids, why: str) -> None:
    ids = sorted(set(ids), key=all_ids.index) if ids != "all" else "all"
    print(f"{path}\n  -> {'all states' if ids == 'all' else ', '.join(ids) or 'none'}  ({why})")
    selected.update(all_ids if ids == "all" else ids)


for path in changed:
    if path.endswith(".test.ts"):
        continue
    if path.startswith("src/services/fixtures/"):
        name = Path(path).stem
        if any(a in Path(path).name for a in ALWAYS):
            report(path, "all", "fixture the mock loads for every state")
        else:
            ids = [sid for sid, _, q in states if re.search(rf"\b{name}\b", q)] + REPLIES.get(name, [])
            report(path, ids, "states that load this fixture" if ids else
                   "the mock never loads it; check whether a state should")
        continue
    if path == "index.html" or path.endswith(".css"):
        report(path, "all", "page-wide markup or style")
        continue
    if not path.startswith("src/") or not path.endswith((".ts", ".tsx")):
        print(f"{path}\n  -> not rendered in the mock")
        continue
    if not (repo / path).is_file():
        print(f"{path}\n  -> deleted; check the states of the files that imported it at base")
        continue
    # BFS up the import graph, stopping at view files. The first hop follows only
    # importers of exports the change touched; further hops follow every importer.
    exports = None if path in view_to_states else changed_exports(path)
    seen, hits, q = {path: None}, {}, deque([path])
    while q:
        cur = q.popleft()
        if cur in view_to_states:
            hits[cur] = cur
            continue
        for parent, names in importers.get(cur, {}).items():
            if cur == path and exports is not None and "*" not in names and not names & exports:
                continue
            if parent not in seen:
                seen[parent] = cur
                q.append(parent)
    if exports is not None and not hits:
        print(f"{path}\n  -> none  (changed only {', '.join(sorted(exports)) or 'unexported code'}; no view uses it)")
        continue
    if not hits:
        report(path, "all", "reaches no catalogued view; read the code")
        continue
    for view in hits:
        chain, node = [], view
        while node is not None:
            chain.append(node.removeprefix("src/"))
            node = seen[node]
        via = " > ".join(reversed(chain[:-1]))
        label = f"{path} (changed: {', '.join(sorted(exports))})" if exports else path
        report(f"{label}, via {via}" if via else f"{path} (a view)", view_to_states[view], "import graph")

ids = [i for i in all_ids if i in selected]
if len(ids) > len(all_ids) // 2:
    print(f"BROAD: {len(ids)} of {len(all_ids)} states; read the diff and keep the states it can visibly change")
print("STATES:", " ".join(ids))
