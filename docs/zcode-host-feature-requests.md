# ZCode host feature requests (Harr requirements)

Harr's ZCode Asa orchestration runs the architect through a dynamic saved workflow
(`asa.dwf.ts`, rendered by `common/agents/asa_config.py`). The current dynamic-workflows
surface forces an interim contract (self-contained dispatch packets); these are the host
capabilities that would let Harr restore the intended one-persistent-architect semantics.
Both requests stay read-only and strictly scoped.

## FR-1: read-only session tools for workflow subagents

Workflow-subagent tool facades currently expose only files/world tools; session tools are
absent, so a workflow architect cannot read the root chat she is anchored to. This is a
surface limitation of ZCode dynamic-workflows, not a Harr configuration bug.

Request: expose `ReadSession`/`read_session` to dynamic-workflow subagent facades:

- read-only (summary + message paging, as the root-side tool);
- callable only on the session id supplied at workflow dispatch time (`args.root_session_id`);
- any other session id must be rejected by the host itself, not by agent discipline alone.

With FR-1, the Asa role can honestly promise "the architect re-reads the root session
history herself" and the root passes a pointer instead of a packet.

## FR-2: persistence semantics for workflow subagents

Each workflow run creates a fresh subagent context; nothing carries over between runs of
the same saved workflow. Harr's Codex host solves this with Multi-Agent V2 semantics
(fork with inherited history at spawn + `followup_task` to one live child).

Request: an optional persistence mode for saved-workflow subagents, e.g.:

- spawn-with-context (the workflow declares an initial context source), plus
- a follow-up/resume primitive targeting the SAME live child between runs,

so a workflow can keep one persistent architect across dispatches instead of re-priming an
empty context on every run.

## FR-3: honor the script persona model (or a per-workflow default model)

The `model("...")` persona declaration inside a dwf script is declarative only: at run
time the host takes the run-level model, whose default is the session model, so the
configured Asa model never reaches the architect.

Request: either apply the script persona model to the workflow's subagents at run time,
or support a per-workflow default model in saved-workflow metadata (the
description/whenToUse/args header, or a dedicated key). Until then, callers must pass
`subagent_model` explicitly on every dispatch — harr's ZCode skill mandates it.

## Interim status

The PRIMARY Asa path is now the native subagent: her model and thought level come from the agent-definition frontmatter (documented, host-enforced) and her context accumulates across SendMessage exchanges — no host change needed for the architect. FR-1/FR-2/FR-3 therefore scope to the WORKFLOW fallback only: session tools and cross-session persistence for saved-workflow subagents (runs are session-bound), and honoring the script persona model or a per-workflow default model for them. Until they ship, `common/skills/asa/SKILL.zcode.md` and the rendered
`asa.dwf.ts` role text use the self-contained packet contract; they must not promise
session reading or cross-run memory, and every dispatch pins `subagent_model` explicitly.
Live verification after reinstalling the workflow: the ZCode host's saved-workflow
listing must show `asa`, a dispatch must complete without session-access refusals in
`open_questions`, and the run's model report must match the pinned `subagent_model`.
