# Payments and funding

## PIX flow
The exit requests a deposit when the WG session opens. The worker pays from
the PIX pool through the Curvy relayer side-car; the exit serves once it sees
the deposit on chain. The exit is paid per downstream packet via deposits to
a stealth address, swept into its Safe. Mismatched pool or price between
client and exit means no settlement; a mismatched curve suite gives "refusing
a client offering a PIX curve suite"; `UnacceptablePixParams` is the exit
refusing the session's PIX terms (or requiring PIX the client did not offer);
the client log names only the reason, not the parameter. It also arrives
after establishment (`received post-establishment session error ...
reason=UnacceptablePixParams`), which closes the session and retries the
connect. In testenv only, a Curvy shield needs
`HOPRD_CURVY_SCOPE_AGGREGATOR` (set by `up-pix-curvy`), otherwise the first
shield fails with `NonExistentKey()`.

Pool funding is separate: `fundpixpool` shields wxHOPR from the Safe into the
pool (state-changing). The pool does not refill itself when it runs low
mid-session; an empty pool shows as `InsufficientFunds` or a deposit that
never goes out.

An exit claims a deposit only after serving most of its chunk. A session
that ends early leaves the deposit unclaimed by the exit: that is the
design, not lost funds.

## Observing it on the client
- `status`: `Connecting.step = Paying{Requested}` then `Paying{Sent}`;
  `phase=AwaitingPayment` is the hold; `connection.pix`
  (`PixChunkStats{phase,chunk_bytes,bytes_bought,bytes_left}`).
- `nerd-stats`: `PixCounters{chunks_committed,chunks_paid,chunks_failed,cost}`.
- "Payment arrived" has no log line of its own. It is the first successful
  tunnel ping after the hold. Lines: `exit holds the handshake until it
  confirms the payment`, `holding user traffic until the exit confirms the
  payment`, `ping through the tunnel failed - will retry`, `PIX deposit failed
  during payment hold - reconnecting`. Time from AwaitingPayment start to Connected is the
  practical payment latency; on-chain confirmation needs a chain query.

## Curvy fees and the smallest float
A direct shield nets `gross - gross * depositFee / 10000 -
pendingNoteCommitment` (wei); a "nets zero" shield error means the amount is
below that. Live values (deposit and withdrawal fee in bps, protocol fee,
wxHOPR gas, token 2 on Gnosis) come from Blokli:
[`scripts/blokli-curvy-fees.sh <network>`](https://github.com/gnosis/gnosis_vpn-client/blob/main/scripts/blokli-curvy-fees.sh)
in the client repo. `depositFee` is what the curvy-sdk calls
`depositFeeBps`; per-token gas lives on `curvyVaultToken(tokenId)`.

## Funding state
`status .data.run_mode.funding_status` has `traffic` and `gas`; both must be
`Good`. `ctl balance` shows balances.

## Safe balance and allowance
A `funding_status` other than `Good` means the Safe lacks wxHOPR balance or
allowance for the channels contract, or the node lacks xDAI for gas
(inferred; confirm with `ctl balance`). Funding and allowance changes are
state-changing and belong to the user: write the exact action, never run it.
Safe owner keys are secrets: never fetch them.
