# mun reference — session, summary, and package layers

## `ctx_session` — current session (CCP)

- Cross-Session Context Protocol: "what I was doing".
- Actions include `status`, `load`, `save`, `task`, `finding`, `decision`,
  `snapshot`, `restore`, `resume`, `diff`, and `verify`.
- When resuming work, `load`/`status`; record findings/decisions/tasks after
  milestones; `save` at meaningful checkpoints.
- Snapshots are per-project under `sessions/<id>.json` with `latest.json`.
  Auto-restore depends on host integration; do not assume it happened. Session
  state is not durable project truth — promote verified facts to `ctx_knowledge`.

## `ctx_summary` — compact task digests

- Actions: `recall`, `record`, `list`; fields: task, files, decisions, next
  steps, and tool calls; bounded per-project store.
- Record after tasks; recall for "what did I change last time?".
- Anti-pattern: structured facts and decisions go to `ctx_knowledge`, not
  summaries.

## Episodes, archive, packages

- Episodes record past actions/outcomes automatically in `memory/episodes/`
  (bounded); do not hand-edit them.
- `memory/archive/` is lossless overflow for facts/history/procedures/patterns;
  recover with `ctx_knowledge` `restore`/`consolidate`, not by editing files.
- `ctx_package` (`save|resume|list|info`) is for portable context packages or
  handoff bundles when available; file handoff stays in the `handoff` skill.
