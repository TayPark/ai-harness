# Discovery Protocol (Frontier Ordering & Hidden-Context Probes)

Load before Round 1 when the request involves branching decisions, multiple stakeholders, or an existing system with hidden constraints. Read-only pre-probe, question/round caps, and reversibility framing live in `../SKILL.md`.

## 1. Conditional Frontier Ordering

Ask only questions whose prerequisites are settled; defer dependent follow-ups to the next round:

1. **Goal & Success**: What problem is solved, for whom, and how is Slice 1 verified?
2. **Scope & Boundary**: What belongs in Slice 1 vs. Later Slices vs. Non-Goals?
3. **Policy & Authority**: Security, permissions, data handling, external contracts, and approval owner.
4. **Exceptions & Edge Cases**: Failure modes, empty/max bounds, concurrency, and rollback expectations.

## 2. Universal Hidden-Context Probe Checklist

Check read-only or during elicitation when relevant:
- Permissions and authority: Who triggers actions, approves policy exceptions, and what fails closed?
- Tacit workflows and shadow processes: What manual workarounds (spreadsheets, chat approvals, ad hoc scripts) do operators rely on outside official docs?
- Stakeholder conflict boundaries: Where do business operators, platform owners, and security/compliance hold competing priorities, and who breaks ties?
- Data integrity and lifecycle: Idempotency, partial failure, retention/deletion, and migration compatibility.
- Scale and bounds: Zero-item, single-item, upper-bound limits, timeouts, and backpressure.
- External interfaces and observability: Caller backward compatibility, error contract, and audit/log redaction.
