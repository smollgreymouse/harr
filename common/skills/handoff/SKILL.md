---
name: handoff
description: Write the current session's handoff to a file — task, decisions, exact point in code, next steps, blockers — so a fresh session can continue without re-reading this session's history. Use when the user says "handoff", "save context to file", "continue tomorrow", or before wrapping up a long task.
---
<!-- harr-managed-skill-v1 -->

# handoff — session handoff to a file

Goal: a new session must be able to continue the work **without re-reading this session's history**.
The file states where things stand; it is not an action log.

## Where to write

One file per handoff: `.handoff/handoff-YYYYMMDD-HHMM-<slug>.md` in the project directory
(the root of the repository or worktree the session worked in).
The slug is 2–4 lowercase, hyphen-separated words naming the task.
Create `.handoff/` if it does not exist.

`.handoff/` is session-local: by default keep it out of commits (gitignore it); versioning handoffs in the repository is a valid alternative — that is the user's choice, so leave ignore rules alone unless asked.

## Contents (required sections, in this order)

Replace every `<...>` placeholder with real content; no placeholder text may remain in the file.

```markdown
# handoff: <task in one line>
<Date; repository or worktree (absolute path); branch.>

## Task and requirements
<What the user asked for — the key wording verbatim. Constraints and explicit "do not" items.>

## Decisions
<Decisions made, and why. Rejected alternatives, one line each, so that a new session does not reopen them.>

## Point in code
<Branch. SHAs of the last relevant commits. Uncommitted changes: which files and their intent, not the diff. The exact files and lines where work stopped. Pointers only, no retelling.>

## Next step
<ONE concrete next step that can be started as-is.>
<Then the remaining steps, as a list.>

## Open questions and blockers
<What is waiting for an answer, and from whom: the user, CI, a pending architecture decision, external services.>

## Session gotchas
<Only pitfalls that surfaced in this session and are not already in persistent memory. Omit this section if there is nothing.>

## Links
<PR/MR, threads, dashboards, external documents.>
```

## Reading side

When the user asks to continue from a handoff in a fresh session, read the newest
file in `.handoff/` (or the exact path pasted from the previous session) and start
from its "Next step" section. Legacy `mun-*` and newer `handoff-*` files share the
same `.handoff/` directory.

## What not to write

- Action logs and dumps of command output.
- Retelling of code that git or the repository already shows.
- Anything already recorded in the agent's persistent memory or in the repository's persistent instruction files.
- Secrets, tokens or credentials.

## Chat output format (strict)

On success, the chat reply is exactly two parts:

1. The file path, absolute, alone on one line.
2. The mini-prompt, ready to paste as-is:

```text
Read <path> and continue the work from there.
Do not re-read the previous session's history; start from the "Next step" section.
```

File length — usually 40–80 lines. If it runs longer, compress; never drop sections.
