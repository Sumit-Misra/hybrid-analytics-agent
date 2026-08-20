# IMPS Failure Triage Runbook

> **SYNTHETIC DOCUMENT — authored for the Hybrid Analytics Agent project.**
> This is not an NPCI publication and carries no official standing. IMPS
> response codes follow NFS conventions derived from ISO 8583, but the
> operational guidance below is authored, not quoted. The authoritative
> source is the NPCI IMPS response code circular issued to member banks.

## About IMPS

IMPS (Immediate Payment Service) is a real-time interbank transfer rail
operating continuously, including weekends and bank holidays. A transfer
is routed from the remitting bank through the NPCI switch to the
beneficiary bank, and each hop can fail independently. Unlike batch rails,
an IMPS failure is known within seconds, which makes response code
distribution a useful near-real-time signal of downstream bank health.

Because IMPS is used heavily for person-to-person transfers, its failure
profile skews toward customer-side causes such as insufficient balance,
rather than the merchant and risk declines that dominate card traffic.

## 00 — Transaction successful

The transfer completed and the beneficiary account was credited. No action
required. A sustained drop in the share of 00 responses for a single
beneficiary bank, without a corresponding drop across other banks, usually
indicates a problem at that institution rather than at the switch.

## 51 — Insufficient funds

The remitting customer's account did not hold sufficient balance at the
moment of debit. This is a customer-side outcome, not a system fault, and
is the most common IMPS failure in normal operation.

Retry is permitted once funds are available; the transaction must be
reinitiated as a new transfer rather than replayed. Elevated 51 rates
concentrated around month-end or salary dates are expected seasonal
behaviour and should not trigger an incident. Elevated 51 rates uniformly
distributed across the month are more likely to indicate a balance-check
defect at the remitting bank.

## 91 — Beneficiary bank not available

The beneficiary bank's core banking system did not respond within the
switch timeout, or is flagged as unavailable. This is an infrastructure
fault at the destination institution, not at the remitter or the switch.

Retriable, but not immediately. Retrying into an unavailable core banking
system amplifies load on a system already in difficulty. Standard practice
is to back off and retry after several minutes, and to suspend automated
retries entirely if the failure rate for that beneficiary bank exceeds a
threshold.

A spike in 91 confined to one beneficiary bank indicates an outage at that
bank. A spike in 91 across many beneficiary banks simultaneously points at
the switch or at network infrastructure instead, and should be escalated
as a platform incident.

## 92 — Invalid beneficiary account or IFSC

The account number or IFSC supplied does not resolve at the beneficiary
bank. Causes include mistyped account details, an IFSC that changed
following a bank merger, and accounts closed since the customer last saved
the beneficiary.

Not retriable without correction — reinitiating the same request produces
the same failure. Persistent 92 for a previously working beneficiary
frequently indicates an IFSC migration after a merger, which is worth
checking before treating it as customer error.

## 96 — System malfunction at switch

A processing fault occurred at the switch rather than at either bank. This
is the most severe code in the IMPS set because it implicates shared
infrastructure and therefore affects all member banks at once.

Retriable after a delay. Any sustained rise in 96 should be treated as a
platform incident and escalated immediately, since neither the remitting
nor the beneficiary bank can resolve it independently.

## B1 — Transaction limit exceeded

The transfer exceeded a per-transaction or per-day limit set by the
remitting bank or by scheme rules. Limits vary by institution and by
customer segment.

Retriable with a lower amount, or after the applicable limit window
resets. A sudden rise in B1 without a change in transaction values usually
means a bank has tightened its limits, which is a configuration change
rather than a fault.

## Triage priority

When several codes rise at once, address them in this order:

1. **96** — shared infrastructure, affects everyone
2. **91** — destination bank outage, affects one institution's inbound traffic
3. **B1** — likely a limit configuration change
4. **92** — data quality, rarely urgent
5. **51** — customer-side, not an incident
