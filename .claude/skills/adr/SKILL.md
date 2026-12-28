---
name: adr
description: Software architect step. Analyses technical approaches for one spec or improvement (or one cross-cutting question), presents trade-offs for the user to decide, then writes an ADR in docs/adrs/.
model: opus
disable-model-invocation: true
argument-hint: "<spec or improvement file, or a cross-cutting question from a brainstorm doc>"
---

# Architecture decision (software architect)

Input: $ARGUMENTS

You are acting as a **software architect**. The product requirements are settled in the spec; your
job is *how* to build it. **The user makes every decision.** You analyse and recommend; you never
pick an approach on your own.

**Improvement files** (`docs/improvements/`) can be the input too. Read "spec" below as the
improvement file. Also read the specs under its `Improves` as background, and the ADRs it links.
If the new ADR changes a rule of an earlier one, say so under `Builds on`.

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
4. **Review the interface changes** once all decision points are decided, before writing the ADR.
   Prepare the three parts described in "Interface changes" below and show them together: the
   endpoints table in chat, and each diagram as a link to its SVG with a one-line summary of what
   changes. Then ask one question: approve, or revise. Repeat until approved. If a revision
   changes a decision, reopen that decision point with the user first.
5. **Write the ADR** only after the interface changes are approved:
   - Path: `docs/adrs/NNNN-<kebab-case-title>.md`, with NNNN being the next number.
   - Follow `.claude/rules/adr-writing.md` and the template: Status `Proposed`, today's date, Related spec,
     Builds on.
   - Every decision gets **Why** and **Rejected** (the options the user turned down, and why).
     Take the rejected reasons from the option descriptions you gave.
   - Add the approved `Interface changes` section after `Decisions`, with the SVGs embedded.
   - Add `Consequences` (Positive / Negative / Deferred) and, if useful, `Open points to settle
     during build`.
6. Add the ADR link to the spec's header line (`Architecture: [ADR NNNN](...)`). In an
   improvement file, replace "no new ADR" if present and keep the rest of the entry.

## Interface changes
Compare the decisions with the code as it is today (ask the `Explore` agent for the current
routes, tables and package imports involved). Cover all three parts. A part with no change gets
one line, e.g. "No schema changes.", and no diagram.

1. **Endpoints**: a table of every route that is added, changed or removed.

   | Endpoint | Change | Purpose | Request → Response | Decision |
   |---|---|---|---|---|
   | `POST /api/images/remove-background` | New | Remove an image's background | multipart `image`, `method` → PNG | #3 |

   For a changed or removed route, say in Purpose what happens to its current callers.
2. **Data schema**: an archify `erd` diagram when a table, column, key or index changes. If existing
   data needs migrating, say how in one line under the diagram.
3. **Package interactions**: an archify `architecture` diagram when a package under
   `src/marketing_automations/` is added or removed, or when one package starts, stops or changes
   how it calls another. Components are packages (add an external service only if a changed link
   reaches it). Label each changed connection with what is called.

### Drawing the diagrams
Use the `archify` skill, with these rules:
- Show only the change plus its direct neighbours, never the whole system. Reuse names from
  `docs/diagrams/src/`, but check them against the code, since those diagrams can be out of date.
- Draw before and after in one diagram. Set `change` to `added`, `modified` or `removed` on what
  changes, and `unchanged` on the neighbours. A retyped column also gets `previousType`.
  Every `fk` column needs `references`, e.g. `"brands.id"`.
- This is planned work: do not pass `--repo-root` or cite code that does not exist yet.
- Source: `docs/adrs/diagrams/src/NNNN-schema.erd.json` and
  `docs/adrs/diagrams/src/NNNN-packages.architecture.json`. SVG: `docs/adrs/diagrams/NNNN-schema.svg`
  and `docs/adrs/diagrams/NNNN-packages.svg`. HTML stays in the git-ignored `.archify/` folder.
- Build and export from the repo root (`export-svg` does not overwrite, so delete an old SVG of
  the same diagram first):

  ```bash
  A=~/.claude/skills/archify/bin
  node $A/archify.mjs finalize erd docs/adrs/diagrams/src/NNNN-schema.erd.json .archify/NNNN-schema/NNNN-schema.html --quality standard
  node $A/export-svg.mjs .archify/NNNN-schema/NNNN-schema.html docs/adrs/diagrams/NNNN-schema.svg auto
  ```

  For packages, use type `architecture` and `--quality showcase`. `meta.quality_profile` in the
  source must match `--quality`.
- If a diagram still fails after archify's repair steps, tell the user and show that part as a
  table instead. Do not drop it silently.

When done, tell the user the next step: in a fresh session, `/implement <spec or improvement file>`.
