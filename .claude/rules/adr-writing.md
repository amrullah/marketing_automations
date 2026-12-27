---
paths:
  - "docs/adrs/**"
---

# ADR Writing Rules

Every ADR (Architecture Decision Record) must follow this structure:

## Frontmatter
- **Status:** Proposed | Accepted | Deprecated | Superseded
- **Date:** YYYY-MM-DD (use today's date when creating)
- **Related spec:** Link to `docs/specs/` file, or N/A
- **Builds on:** Link to related ADR(s), or N/A

## Required Sections

### Context
Problem statement, constraints, or the decision point being addressed. What is the situation that prompted this decision?

### Decisions
Numbered decisions with rationale. For each:
- State the decision clearly
- Explain **Why** it was chosen
- Note what was **Rejected** and why (optional but helpful)
- Include trade-offs or accepted risks

### Interface changes
What the decisions add, change or remove, in three parts. A part with no change gets one line
(e.g. "No schema changes.") and no diagram. ADRs up to 0010 predate this section; leave them as is.
- **Endpoints:** table of new, changed and removed routes with purpose, request → response, and
  the decision number
- **Data schema:** archify ERD of the changed tables and their direct neighbours
- **Package interactions:** archify architecture diagram of new, changed and removed links between
  packages

Diagrams live in `docs/adrs/diagrams/` (sources in `src/`), named `NNNN-schema` and `NNNN-packages`.

### Consequences
Expected outcomes of these decisions:
- **Positive:** benefits, what works well
- **Negative:** costs, limitations, complexity added
- **Deferred:** work pushed to future ADRs or phases

## Writing Style
- Use decision-focused language: "we decided", "we reject", "we accept"
- Link to related docs with `[text](path)` markdown links
- Keep decisions atomic and focused
- Cross-reference related ADRs with `[[ADR name]]` or explicit links
