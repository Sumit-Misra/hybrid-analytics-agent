# RTGS Failure Triage Runbook

> **SYNTHETIC DOCUMENT — authored for the Hybrid Analytics Agent project.**
> This is not an RBI publication. The R-prefixed codes described here
> (R01, R02, R03) are **invented for this project** and do not exist in the
> real RTGS scheme. Real RTGS settles individually and continuously through
> RBI without per-attempt response codes of this form. This document exists
> so the synthetic transaction dataset has coherent documentation for every
> code it references.

## About RTGS

RTGS (Real Time Gross Settlement) settles high-value transfers individually
and irrevocably through the Reserve Bank of India, rather than netting them
into batches. Two properties dominate its failure profile.

First, **there is a minimum transaction value** — RTGS is reserved for
high-value transfers, conventionally two lakh rupees and above. Instructions
below that threshold are rejected outright rather than downgraded to another
rail.

Second, **settlement is gross rather than net**, so the remitting bank must
hold sufficient balance in its settlement account at the instant of
transfer. There is no netting against incoming funds to soften a shortfall.

RTGS carries the lowest transaction volume and the lowest failure rate of
any rail, but the highest value per transaction. A single RTGS failure can
represent more value than thousands of UPI failures, so failure *rate* is
the wrong headline metric here — failed *value* is the one that matters.

## 00 — Settled in real time

The transfer settled individually through RBI and is irrevocable. No action
required.

## R01 — Below RTGS minimum threshold

The instruction value fell below the RTGS minimum. This is a routing error
rather than a payment failure: the instruction should have been submitted
over NEFT or IMPS.

Not retriable on RTGS at the same value. A sustained rise in R01 almost
always indicates a defect in upstream rail-selection logic rather than
anything wrong with RTGS itself, and should be investigated at the
originating system.

## R02 — Settlement window closed

The instruction arrived outside RTGS operating hours, or during a scheduled
maintenance window. Unlike a fault, this is a calendar condition.

Retriable when the window reopens. R02 clustering immediately after a
window closes is expected. R02 appearing during published operating hours
is not, and indicates either an unscheduled closure or a clock
synchronisation problem at the originating system — the latter is easy to
overlook and worth ruling out early.

## R03 — Insufficient settlement balance

The remitting bank's settlement account with RBI lacked sufficient funds at
the moment of transfer. This is an institutional liquidity condition, not a
customer account balance problem, which distinguishes it sharply from
insufficient-funds codes on other rails.

Retriable once the settlement position is replenished. Any sustained rise
in R03 is a treasury matter rather than a technology incident and should be
escalated to liquidity management. Because gross settlement offers no
netting, R03 tends to cluster at times of day when outgoing high-value
flow peaks before incoming flow arrives.

## Reading RTGS trends

Rank RTGS failures by total value, not by count. With volumes in the
thousands rather than the hundreds of thousands, percentage failure rates
move sharply on a handful of transactions and read as alarming when they
are not. Any RTGS trend claim should carry the underlying counts alongside
the percentage.
