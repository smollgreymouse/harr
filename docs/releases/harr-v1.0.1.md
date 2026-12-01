# Harr 1.0.1

The ZCode Asa workflow runs on the self-contained packet contract.

- Workflow subagents start with an empty context and have no session tools, so the rendered role and dispatch text no longer promise `ReadSession` or cross-run memory: root carries the compact verified evidence packet and the continuity, every follow-up re-supplies context plus deltas, and `open_questions` trigger a root fact-gathering follow-up (user consent only for material decisions).
- Saved-workflow metadata drops the loader-rejected `name:`/`scope:` keys.
- The ZCode skill variant gains the `/workflow` prerequisite step (CreateWorkflow absent → ask the user to enable workflow tools, then retry) and the open-questions loop.
- Host gaps behind the interim contract are tracked as requirements in `docs/zcode-host-feature-requests.md` (FR-1 read-only session tools for workflow subagents, FR-2 persistence semantics for saved-workflow subagents).
