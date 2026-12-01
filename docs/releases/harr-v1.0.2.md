# Harr 1.0.2

The ZCode Asa architect's model is now pinned at dispatch time.

- Runtime finding: the persona `model("...")` declared inside the dwf script is declarative only — the ZCode host takes the run-level model, whose default is the session model, so the configured Asa model never reached the architect.
- The `$asa` skill now mandates `subagent_model = "<zcode_model>$<level>"` on every dispatch (configured `zcode_model` + effort-mapped level, `xhigh`→`max`); never dispatch on the default.
- The rendered workflow warns that the persona model is declarative; the deployed ZCode host policy and README drop the "reads the root chat history / runs on the configured model" claims in favor of the packet contract plus the dispatch-pinned model.
- Host gap tracked as FR-3 in `docs/zcode-host-feature-requests.md` (honor the script persona model, or a per-workflow default model in saved-workflow metadata).
- Housekeeping: `__pycache__/` is ignored.
- The PRIMARY ZCode Asa path is a native subagent (`asa-architect`): spawned once per session, her model and thought level are pinned by the agent frontmatter (rendered from the configured Asa model, host-enforced), and her context accumulates across `SendMessage` exchanges — verified live (5 → 5+6=11 across two exchanges).
- The saved workflow remains as a fallback: a daemon run parked in a tail hole and fed by `FillWorkflowHole` per dispatch (the run is session-bound; a restart starts a fresh run with re-supplied continuity); its model is pinned once at creation via the `asa.subagent_model` config artifact.
