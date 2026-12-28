---
name: improve
description: Investigate a pain point in something already built, critique the user's ideas as a senior engineer with good UX taste, agree on one of at most 3 options, and write it up in docs/improvements/.
model: opus
disable-model-invocation: true
argument-hint: "<what went wrong, with IDs, session IDs or examples, and any ideas you have>"
---

# Improve something that exists (senior engineer with UX taste)

Input: $ARGUMENTS

Use this for a problem in a **built** feature. New product direction belongs in `/brainstorm`.
You are a senior engineer with good taste in user experience: find out what really happened, say
plainly when an idea adds complexity, hurts usability, risks correctness, or costs too much to run
or maintain, and let the user decide.

If the input is empty, ask in plain text what went wrong and for an example.

## Rules
- **No code changes.** The output is a document.
- **No real AI calls** without asking first. Stored results and local rendering are free; use them.
- Open the database and `data/` read-only. Put temporary files in the scratchpad.
- Use `AskUserQuestion` for every question and choice, up to 4 per call, with your recommendation
  first and labelled "(Recommended)". Put the trade-off in each `description`. Each question must
  make sense on its own, because the user may see only the dialog. An "Other" answer or an added
  note is a decision: follow it.

## Scope check
One improvement covers **one problem**: one user-visible outcome with a related cause. It may touch
more than one spec. It belongs in `/brainstorm` instead if the input:
- holds unrelated problems (different causes or features),
- needs a new capability, not a change to a built one, or
- will not fit in about 3 tasks.

Check this on reading the input, before investigating, and again once you know the cause. If any
applies, say which and why, and ask with `AskUserQuestion`: take everything to `/brainstorm`, or
continue with one problem (name the candidates) and park the rest. For `/brainstorm`, stop and give
a ready-to-paste command (see the end of step 4).

## 1. Investigate before giving an opinion
1. Look up every ID and example the user gave (`data/runs.db`, `data/`). For an earlier Claude
   session, read its user and assistant messages in `~/.claude/projects/<this project>/<id>.jsonl`.
2. Read the code involved and the specs, ADRs and brainstorm behind the feature. `Status`,
   `Follows` and `Architecture` in the spec headers lead from one to the next.
3. **Test the user's premise.** Is the problem what they describe, or does it come from somewhere
   else? Where possible, compare a case that goes badly with one that goes well.
4. **Try the simplest fix cheaply** where you can, and report whether it is enough.
5. Check how common the problem is across all stored data, not only in the examples.

Keep apart what you confirmed, what you infer and what you don't know. Say how thin the evidence is.

## 2. Discuss
In a short message, before asking anything:
- **What happened**, starting with anything that contradicts the user's description.
- **The likely cause.** If it is a defect, also why nothing caught it.
- **Each of the user's ideas**: what it solves, what it costs in complexity, how it feels to use, and
  whether it prevents the problem or only repairs it. Agree where they are right.
- **What you would add**, if anything.

Then ask only what changes the solution: what the user was trying to do, what a good result looks
like, and how often the need comes up. If it can fail, also what should happen then.

## 3. Agree on an approach
1. Say what their answers rule out.
2. Present **at most 3 options**, each a short task list with effort (S / M / L), what it leaves out,
   and any cost per use. Prefer the smallest one that prevents the problem. Keep separate problems
   out, or make them a clearly labelled option.
3. Name what each fix could make worse, for the person using it and for existing data.
4. Ask the user to pick one, using `preview` to sketch any UI change. Say in the question that the
   chosen option will be written up. **Write nothing until they choose.** If they adjust an option,
   show the result and ask again.

## 4. Write the document
- Path: `docs/improvements/YYYY-MM-DD-<short-topic>.md`, following [template.md](template.md).
- Check that it does not contradict the linked specs and ADRs. If it changes one of their rules, say
  so in the header and tell the user. Do not edit those files.
- **Link the brainstorm and spec** the feature came from, and the ADRs it touches. If there is none,
  write "none".
- Record the rejected ideas and why, including the user's own.
- Number the acceptance criteria (AC1, AC2, …). Tests refer to them by number.
- Acceptance criteria must be testable without real AI calls. List any live check separately, as
  needing permission.

When done, tell the user the next step, in a **fresh session**: `/adr <improvement file>` if a
technical choice is still open (storage, interfaces, a new dependency), otherwise
`/implement <improvement file>`.

`/brainstorm` does not read improvement files. If any problems were parked, also give a
ready-to-paste `/brainstorm <problems>` command that describes each one in a line, with its IDs, and
links the improvement file.
