# skills

GnosisVPN agent skills

The `gnosisvpn` plugin holds skills for working with Gnosis VPN: the client
(`root`, `worker`, `ctl`), the exit server and the desktop app. HOPR protocol
questions belong to the `hopr` plugin from
[hoprnet/skills](https://github.com/hoprnet/skills); these skills link to it
instead of repeating it.

| Skill | Purpose |
| --- | --- |
| `debug` | Diagnose Gnosis VPN incidents across the client, exit server, desktop app interplay and testenv. Hands HOPR protocol issues to `hopr:debug`. |
| `benchmark` | Connect to each destination several times and report min/max/avg connect time, retries, setup time and payment wait. Spends funds: asks first. |
| `gui` | Run, drive and screenshot the desktop app UI from the repo's own mock, and show what a PR changes in it. No client and no funds. |

Related: [`hopr:debug`](https://github.com/hoprnet/skills/tree/main/plugins/hopr/skills/debug),
the hoprnet-side debugging skill.

## Install and use

Client-specific install steps follow the
[hoprnet/skills README](https://github.com/hoprnet/skills#install-and-use), with
`gnosisvpn` in place of `hopr` and `gnosisvpn/skills` as the repository. To make
the skills discoverable from another repository without a plugin install, copy
[`templates/gnosisvpn-skills-agents.md`](templates/gnosisvpn-skills-agents.md)
into its `AGENTS.md`.
