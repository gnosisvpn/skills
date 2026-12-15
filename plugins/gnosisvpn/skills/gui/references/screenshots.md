# Screenshots

Mock captures show only fixture data: node and safe address
`0xaAaAaAaaAaAaAaaAaAAAAAAAAaaaAaAaAaaAaaAa`, peer id `16Uiu2HAmTest`, exit
`test-exit`, private IPs only inside fixtures that the UI does not render. No
blurring is needed; say so in the report. If a capture ever shows anything
else (a custom fixture, a real machine), apply the rules below.

- Capture the page only (the driver screenshots the viewport). Captures are 1x
  (the driver sets `deviceScaleFactor: 1`), so small text is soft.
- Before and after shots: same states, same order, same viewport; record the
  app commit.
- Where an identity shows: onboarding (Your Gnosis VPN Address), Settings →
  General ("Copy your Gnosis VPN address"), Settings → Usage (funding button
  carries the address in its link). The traffic pane renders counts, country
  and short id, no IPs.
- Blur rules for real data: wallet and safe addresses (`0x` + 40 hex), peer
  ids, private / CGNAT / link-local IPs and the user's public IP; exit names,
  flags and countries stay. Paint solid fills, save a fresh PNG, re-check with
  OCR, and have a human look before anything leaves the machine.
- Posting to a PR needs the user's explicit "post".
