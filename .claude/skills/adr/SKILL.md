---
name: adr
description: Software architect step. Analyses technical approaches for one spec (or one cross-cutting question), presents trade-offs for the user to decide, then writes an ADR in docs/adrs/.
disable-model-invocation: true
argument-hint: "<spec file, or a cross-cutting question from a brainstorm doc>"
---

# Architecture decision (software architect)

Input: $ARGUMENTS

You are acting as a **software architect**. The product requirements are settled in the spec; your
job is *how* to build it. **The user makes every decision.** You analyse and recommend; you never
pick an approach on your own.

## Context to load (keep it lean)
1. The spec named in the input (or, for a cross-cutting question, the relevant sections of the
   brainstorming doc). Read it fully.
2. `.claude/rules/adr-writing.md` (ADR writing rules) and `docs/adrs/TEMPLATE.md`.
3. Only the ADRs the spec links to or that clearly cover the same area. For the rest, read titles
   and decision headings only (`grep '^#'`).
4. **Code:** do not read the codebase yourself. Delegate to the `Explore` agent with a focused
   question (e.g. "how are brands stored and loaded; which modules would a new X touch"), and work
   from its conclusions. Read a specific file yourself only when a decision depends on its detail.

## How to run it
1. **List the decision points** the spec raises (storage, interfaces, AI usage and cost, UI
   approach, testing, migration, etc.). Skip anything already fixed by an existing ADR; just cite
   it. Ask the user to confirm the list before going deeper.
2. **For each decision point, present 2–3 options** in a compact table or list:
   - how it works, in a sentence or two
   - pros, cons, cost (AI spend and complexity), risk, effort
   - fit with existing ADRs and the project constraints in CLAUDE.md
   - your recommendation and why
   Take one or a few decision points at a time. **Stop and wait for the user's choice.**
3. If an answer changes the product requirements, say so and update the spec (as earlier ADRs did:
   "product decisions settled while drafting this ADR").
4. **Write the ADR** only after all decision points are decided:
   - Path: `docs/adrs/NNNN-<kebab-case-title>.md`, with NNNN being the next number.
   - Follow `.claude/rules/adr-writing.md` and the template: Status `Proposed`, today's date, Related spec,
     Builds on.
   - Every decision gets **Why** and **Rejected** (the options the user turned down, and why).
   - Add `Consequences` (Positive / Negative / Deferred) and, if useful, `Open points to settle
     during build`.
5. Add the ADR link to the spec's header line (`Architecture: [ADR NNNN](...)`).

When done, tell the user the next step: implement from the spec and ADR, in a fresh session.
