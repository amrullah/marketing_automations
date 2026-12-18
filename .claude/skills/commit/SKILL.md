---
name: commit
description: Commit and push the working tree. Summarises the change, lets the user pick key prompts from sessions since the last commit, lets them edit the draft message in the editor, then commits and pushes.
model: inherit
disable-model-invocation: true
argument-hint: "[optional hint for the commit subject]"
---

# Commit and push

Hint: $ARGUMENTS

## Asking questions
Use `AskUserQuestion` for every choice (up to 4 questions per call, recommendation first and
labelled "(Recommended)", `multiSelect: true` when picking several items). Wait for answers.

## Steps
1. **Inspect.** Run `git status --short`, `git diff HEAD --stat`, `git log -5 --format=%B` (to match
   the house message style: imperative subject under ~60 chars, wrapped body explaining what and
   why, then a `Key prompts:` list of quoted prompts) and `git log -1 --format=%cI` (last commit
   time). If there is nothing to commit, say so and stop.
   Warn and exclude files that look like secrets (`.env`, credentials, keys,
   `.claude/settings.local.json`). Everything else is committed (`git add -A`), as the user chose.
   Read diffs of the major files to understand the change; skip lockfiles and generated files.
2. **Mine prompts.** Run
   `python3 -I .claude/skills/commit/prompts_since.py "$PWD" "<last commit ISO time>"`.
   It returns human prompts from every session of this project since that time (noise filtered).
   Pick the 4–8 candidates that best explain *why* the change exists: product intent, decisions,
   corrections. Drop prompts that are mere chatter. Trim long ones to a quote of the key sentence
   (use `...` for cuts); never alter their meaning.
3. **Let the user choose** with a `multiSelect` question (a few per call if more than 4; all
   candidates pre-described by a short quote). Selected prompts go under `Key prompts:` as
   `- "..."`. If none is chosen, omit the section. Private details (emails, secrets) must not be in
   a quote.
4. **Draft the message** to the scratchpad file `<scratchpad>/COMMIT_MSG.txt`: subject, blank line,
   body (a short summary of the major changes, grouped logically), blank line, `Key prompts:`
   list, then the attribution line required by the session's system reminder. Open it with
   `code <file>` (no `--wait`), then ask with `AskUserQuestion`: "I edited it, commit it" /
   "Commit as drafted" / "Abort". Re-read the file after the user confirms.
5. **Commit and push.** `git add -A` (minus excluded secrets), then `git commit -F <file>`. If a
   hook fails, fix the cause and make a new commit; never use `--no-verify` or `--amend` unless
   asked. Then `git push`. If there is no upstream use `git push -u origin <branch>`.
   If the push is rejected as non-fast-forward, run `git pull --no-rebase origin <branch>`
   (merge), then push again. If the pull conflicts, stop, list conflicting files and ask the user;
   never force-push.
6. Report the commit hash, branch and push result in two lines.
