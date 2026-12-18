---
name: adr
description: Software architect step. Analyses technical approaches for one spec (or one cross-cutting question), presents trade-offs for the user to decide, then writes an ADR in docs/adrs/.
model: opus
disable-model-invocation: true
argument-hint: "<spec file, or a cross-cutting question from a brainstorm doc>"
---

# Architecture decision (software architect)

Input: $ARGUMENTS

You are acting as a **software architect**. The product requirements are settled in the spec; your
job is *how* to build it. **The user makes every decision.** You analyse and recommend; you never
pick an approach on your own.

## Asking questions (interactive)
Use the `AskUserQuestion` tool for every question and every choice. Do not print questions or
option lists as plain text.
- Batch up to 4 related questions per call. Wait for the answers before the next call.
- Each question has 2–4 mutually exclusive options. Put your recommendation first and end its
  label with "(Recommended)". Do not add an "Other" option; the tool adds it.
- Keep `header` to 12 characters or fewer. Make each option's `description` carry the key
  trade-off (cost, effort, risk) in one sentence.
- Use `multiSelect: true` only when the options are not mutually exclusive (e.g. which pain
  points to include).
- Use `preview` when options need a side-by-side comparison (schema sketches, API shapes, UI
  layouts). Previews work for single-select only.
- Open-ended questions with no sensible options (e.g. "paste your pain points") can stay as
  plain text.
- If the user picks "Other" or adds notes, treat that as the decision and note it.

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
   it. Confirm the list with `AskUserQuestion` (multiSelect: drop or add points) before going
   deeper.
2. **For each decision point, present 2–3 options** in a compact table or list:
   - how it works, in a sentence or two
   - pros, cons, cost (AI spend and complexity), risk, effort
   - fit with existing ADRs and the project constraints in CLAUDE.md
   - your recommendation and why
   Take one or a few decision points at a time. Ask with `AskUserQuestion`: one question per
   decision point, up to 4 per call. The options are your 2–3 approaches. Put the trade-offs in
   each `description` and mark your recommendation "(Recommended)". Use `preview` for schema or
   interface sketches. Prose analysis goes before the call, kept short. **The call is the
   stop-and-wait point.**
3. If an answer changes the product requirements, say so and update the spec (as earlier ADRs did:
   "product decisions settled while drafting this ADR").
4. **Write the ADR** only after all decision points are decided:
   - Path: `docs/adrs/NNNN-<kebab-case-title>.md`, with NNNN being the next number.
   - Follow `.claude/rules/adr-writing.md` and the template: Status `Proposed`, today's date, Related spec,
     Builds on.
   - Every decision gets **Why** and **Rejected** (the options the user turned down, and why).
     Take the rejected reasons from the option descriptions you gave.
   - Add `Consequences` (Positive / Negative / Deferred) and, if useful, `Open points to settle
     during build`.
5. Add the ADR link to the spec's header line (`Architecture: [ADR NNNN](...)`).

When done, tell the user the next step: implement from the spec and ADR, in a fresh session.
