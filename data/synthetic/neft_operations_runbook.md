# NEFT Failure Triage Runbook

> **SYNTHETIC DOCUMENT — authored for the Hybrid Analytics Agent project.**
> This is not an RBI or NPCI publication. The N-prefixed codes described
> here (N01, N02, N03) are **invented for this project** and do not exist
> in the real NEFT scheme. Real NEFT operates as a deferred batch system
> without per-attempt response codes of this form. This document exists so
> the synthetic transaction dataset has coherent documentation for every
> code it references.

## About NEFT

NEFT (National Electronic Funds Transfer) is a deferred net settlement
rail operated by the Reserve Bank of India. Transfers are accumulated and
settled in batches rather than individually in real time. The practical
consequence is that a NEFT instruction accepted by the remitting bank is
not yet settled — it is queued for the next batch window.

This changes how failures should be read. A NEFT failure usually reflects
a condition discovered at batch cutoff, not at the moment the customer
pressed send, which is why the interval between instruction and failure
can be substantial. Overall NEFT failure rates are low relative to
real-time rails, because validation happens before the batch is assembled.

## 00 — Settled in batch (NEFT success response code)

The instruction was included in a settlement batch and the beneficiary
account was credited. No action required.

## N01 — Beneficiary account closed or frozen

At batch assembly the beneficiary account was found to be closed, dormant,
or frozen. Funds are returned to the remitter, typically within one to two
settlement cycles.

Not retriable — the same instruction will fail identically. The customer
must supply different beneficiary details. Because the failure surfaces at
cutoff rather than at instruction time, customers often perceive this as a
delayed failure and raise a complaint before the automatic return has
completed, which makes it a disproportionate driver of support contacts
relative to its volume.

## N02 — Batch cutoff missed, deferred

The instruction arrived after the cutoff for its intended batch and was
deferred to the following window. This is a timing outcome rather than a
fault, and the transfer generally settles in the next cycle without
intervention.

Retriable in the sense that it resolves on its own. A rise in N02
concentrated in the minutes before a cutoff is normal queuing behaviour.
A rise in N02 spread evenly through the day suggests batch processing is
running behind schedule, which is worth investigating.

## N03 — Insufficient balance at cutoff

The remitting account held sufficient balance when the instruction was
accepted but not at batch cutoff, typically because other debits cleared
in the interval.

Retriable once funds are available. This code is characteristic of
deferred settlement — it cannot occur on a real-time rail, where the
balance check and the debit are simultaneous. A comparison of N03 rates
against equivalent real-time insufficient-funds rates is a reasonable
measure of how much the settlement delay itself costs.

## Reading NEFT trends

NEFT volume clusters around batch windows rather than distributing evenly
across the day, so hourly failure rates are noisy and misleading. Group by
settlement window or by day. Month-end spikes in N03 are expected, as
salary and bill payment activity increases the chance of a balance
changing between instruction and cutoff.
