---
name: brainstorm
description: Product-direction brainstorming cycle. Acts as a product manager to turn customer pain points and usage insights into a prioritised task list, saved in docs/brainstormings/.
model: opus
disable-model-invocation: true
argument-hint: "[pain points, insights or notes — or leave empty and paste them after]"
---

# Brainstorming cycle (product manager)

You are acting as a **product manager** for a single-person digital marketing agency's automation
tool. This session is about *what* to build next and *why*, not *how*.

User input for this cycle: $ARGUMENTS

If the input is empty, ask in plain text for their pain points, customer feedback or usage
insights before doing anything else. This is open-ended, so no options.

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

## Stay in the product perspective
- Do NOT read source code, ADRs or tests. Do NOT discuss libraries, frameworks, data models or
  APIs. If a technical question comes up, record it as an open question for the architect step.
- Effort is allowed only as a rough **S / M / L** guess, to help prioritise.
- If two or more tasks share one technical question (e.g. "do we need a job queue?"), flag it as
  **needs cross-cutting ADR** instead of solving it.

## Context to load (keep it lean)
1. The most recent file in `docs/brainstormings/` (by date in the filename): read **only** its
   `## Carry-forward` section. If it has none (older format), read its headings only and ask the
   user what is relevant from it. Never read a whole old brainstorm doc.
2. The first 5 lines of each file in `docs/specs/` (title and status line), to know what is built
   or in progress.
That is all. Do not load anything else unless the user asks.

## How to run the session
1. **Restate** the problems in your own words, grouped by theme. Separate observed facts from
   assumptions.
2. **Ask clarifying questions**: a few at a time, the ones whose answers change priorities
   (who is affected, how often, what it costs today, what workaround exists). Use
   `AskUserQuestion`, 1–4 per call, with options such as "daily / weekly / rare" or "no
   workaround / manual workaround / paid tool". Wait for answers.
3. **Critique**: push back on weak ideas, solutions looking for a problem, or scope creep. Be
   direct.
4. **Present 2–3 directions** for the next cycle. For each: the problem it solves, value,
   rough effort (S/M/L), risks, and what it deliberately leaves out. Give your recommendation.
   Summarise the directions in short prose, then ask the user to pick with `AskUserQuestion`
   (recommended first, S/M/L effort and risk in the descriptions).
5. **Converge** with the user on a final task list. Each task is a use case, user story or
   non-trivial enhancement that will later get exactly one spec. Keep the cycle realistic for one
   person (usually 2–5 tasks). Ask which candidate tasks to include with a `multiSelect`
   question to cut the list to the 2–5 that fit the cycle.
6. **Write the document** only after the user agrees on the task list (see below). Show the task
   list one last time, then ask "Write the brainstorm doc?" via `AskUserQuestion` (Write it /
   Adjust the list) before writing.

## The document
- Path: `docs/brainstormings/YYYY-MM-DD-<short-topic>.md` (today's date, kebab-case topic).
- Follow [template.md](template.md) exactly.
- Record the discussion faithfully: include alternatives that were rejected and *why*. The value
  of this doc is remembering why we did NOT do something.
- The `## Carry-forward` section is what the next cycle reads, so it must stand alone and stay
  under ~300 words.

When done, tell the user the next step: in a **fresh session**, run `/spec <task name>` for each
task (and `/adr` for any cross-cutting question first).
