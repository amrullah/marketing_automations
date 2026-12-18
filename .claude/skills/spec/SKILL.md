---
name: spec
description: Write one requirement spec in docs/specs/ for one task from a brainstorming document, from a product manager perspective.
model: sonnet
disable-model-invocation: true
argument-hint: "<task name or number> [brainstorm file]"
---

# Write a spec (product manager)

Task to specify: $ARGUMENTS

A spec covers exactly **one** task (use case, user story or non-trivial enhancement) from a
brainstorming document. It says *what* and *why*, never *how*.

## Context to load (keep it lean)
1. The brainstorming doc: the one named in the arguments, or else the most recent in
   `docs/brainstormings/`. Read only its `## Decided tasks for this cycle`,
   `## Needs cross-cutting ADR` and the `## Discussion` parts about this task.
2. One existing spec in `docs/specs/` as the style reference (the most recent one). Match its
   header line, section style and tone.
3. If the task extends an existing feature, that feature's spec.
Do NOT read source code or ADRs. If the task depends on a cross-cutting ADR that is not written
yet, tell the user and suggest running `/adr` for it first.

## How to run it
1. Summarise the task as you understand it, in 3–5 lines.
2. Ask clarifying questions that change the requirements: who uses it and how often, the main
   flow, edge cases, what is explicitly out of scope, how we know it works. A few at a time; wait
   for answers.
3. Write the spec at `docs/specs/<kebab-case-name>.md`, following the house style:
   - Header line: `Status: Draft · Date: YYYY-MM-DD · Follows: <brainstorm doc link>`
   - Sections as needed, typically: **Why**, **Who uses it**, **Key decisions**, the user flow /
     requirements, **Out of scope**, **Acceptance criteria**.
   - Record product decisions made in this session under **Key decisions**.
   - List technical unknowns under **Open questions for architecture**. Do not answer them.
4. In the brainstorming doc, update this task's `Spec` column to link to the new spec.

When done, tell the user the next step: in a **fresh session**, run `/adr <spec file>`.
