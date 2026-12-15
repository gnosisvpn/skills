<!-- Copy this section into a consuming repository's root AGENTS.md to make
     the Gnosis VPN skills discoverable without a client plugin installation. -->

## Shared Gnosis VPN skills

Before Gnosis VPN work, provision the shared skills from
[gnosisvpn/skills](https://github.com/gnosisvpn/skills). Reuse a sibling `skills`
checkout, or set `GNOSISVPN_SKILLS_DIR` to an existing checkout. From this
repository's root, clone only when that location is absent:

```sh
gnosisvpn_skills_dir="${GNOSISVPN_SKILLS_DIR:-../skills}"
if [ ! -e "$gnosisvpn_skills_dir" ] && [ ! -L "$gnosisvpn_skills_dir" ]; then
  git clone --depth 1 https://github.com/gnosisvpn/skills.git "$gnosisvpn_skills_dir"
fi
```

Preserve existing checkouts, including local edits; do not automatically pull or
reset them. Verify the required `SKILL.md` exists, then read it directly for the
current task, even if the agent's skill list has not discovered it:

| Task | File relative to the skills checkout |
|---|---|
| Diagnosing Gnosis VPN client, exit server or testenv incidents | `plugins/gnosisvpn/skills/debug/SKILL.md` |
| Measuring connect times across destinations (spends funds, ask first) | `plugins/gnosisvpn/skills/benchmark/SKILL.md` |
| Running, driving or screenshotting the desktop app UI, or showing what a PR changes in it | `plugins/gnosisvpn/skills/gui/SKILL.md` |

HOPR protocol questions belong to the `hopr` plugin from
[hoprnet/skills](https://github.com/hoprnet/skills). Read the selected skill's
referenced resources as needed. If cloning or reading is blocked, report the
missing skill and continue only work that does not depend on it.
