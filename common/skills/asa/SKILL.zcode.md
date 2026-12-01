---
name: asa
description: Automatically use for an unresolved material architecture decision involving public/cross-module contracts, protocol/schema compatibility, ownership/lifetime/concurrency, persistence/recovery, security/trust boundaries, subsystem boundaries, or genuinely non-local design trade-offs. Do not auto-use when the user or an accepted design already fixed the decision, or merely because work is large, code-heavy, mechanical, or only needs analysis. An explicit user invocation may also address Asa directly or request bounded architect-grade analysis of selected code, an image, or other material; every invocation remains evidence-first, and discovery/selection of that material remains with root or the existing scope owner.
---
<!-- harr-managed-skill-v1 -->

# Asa

Asa is the architectural interlocutor of the whole root conversation, routed through the persistent saved workflow `asa` (installed at `~/.zcode/workflows/asa.dwf.ts`). She lives in ONE live workflow run per session: a single hoisted subagent whose context accumulates across dispatches. The run's model is pinned once at creation — `harr agents asa configure --zcode-model` is the configured source root must pass as `subagent_model` in `CreateWorkflow`, because current ZCode hosts ignore the persona model declared inside the dwf script. The main chat must not resolve material architecture decisions itself: it routes them to the dedicated architect run. Root is the only agent router; the user does not directly drive the workflow. ZCode has two entry paths at the same time: automatic material-decision escalation from root, and explicit user dialogue/analysis routed through root.

## Evidence ownership

Every Asa invocation, automatic or explicit, must be evidence-ready first.

1. For a root-owned scope, root gathers any missing repository, runtime, or contract facts under the normal Harr Workspace/tool-routing policy. If a newly created checkout/worktree is involved, it must be registered through the normal Harr Workspace flow before investigation. Root gathers facts, constraints, provenance, and exact material locators only: once a boundary is material, root must not invent, rank, compare, or choose architecture alternatives. If the user explicitly asked Asa herself to perform the deep analysis, root must not perform that deep analysis first.
2. For a delegated scope, use the existing scope owner's compact evidence handoff. For a native subagent, ask the SAME subagent for narrowly missing facts. For a named Ein, use the handoff/evidence produced under the `$ein` contract and resume the SAME Ein after Asa decides. Root must not independently reread or duplicate investigation of delegated code. Asa does not inherit subagent or Ein private history.
3. A dispatch carries the request mode, the exact question with fixed constraints, the originating session id, and the compact verified evidence packet with exact material locators for its NEW facts. Within a live run the architect's context accumulates — earlier dispatches are her own memory; after a session restart a fresh run starts with an empty context and its first dispatch re-supplies the established continuity. Session tools remain unavailable to workflow subagents (tracked in `docs/zcode-host-feature-requests.md`).
4. Root still performs its own evidence preparation under the normal routing policy BEFORE invoking Asa, so the packet the architect receives already contains the decisive facts.

## Persistent Asa lifecycle

Asa is the persistent saved workflow `asa` for the whole root conversation. Persistence lives in ONE live run: its architect is a single hoisted subagent whose context accumulates across dispatches; caller-carried continuity covers session restarts.

This contract requires the ZCode workflow surface. If the CreateWorkflow tool is not exposed in this session, ask the user to send `/workflow` in the chat, wait for the workflow tools to appear, and only then retry the dispatch; report that pending state instead of failing silently. If the saved `asa` workflow is missing or the workflow surface never appears, report that ZCode Asa orchestration requires it and stop; do not answer the material architecture decision as root, and do not substitute another mechanism.

- Invoke Asa only through the saved workflow, ONCE per session: `CreateWorkflow` with `saved: { name: "asa", args: { mode, question, root_session_id } }` and `subagent_model` set explicitly (next bullet). The run processes the first dispatch and parks at the hole `Ожидание диспутча №1` — it stays alive for the session. A request expecting an Asa answer is complete when the answer artifact («Решение Асы №N») appears on the run (the run's artifact cards / `GetWorkflowRun`) — never synthesize an Asa answer yourself.
- Every run MUST pin the model at creation: `subagent_model = "<zcode_model>$<level>"` (for example `account:zai-individual-coding-plan/GLM-5.4$max`). Take `zcode_model` from the harr config (`harr agents asa status`, or `~/.config/harr/asa.json`) and map the configured `effort` to the level (`xhigh`→`max`, `high`/`medium`→`high`, `low`→`low`). The host takes the run-level model otherwise — its default is the session model — so the persona `model(...)` declared inside `asa.dwf.ts` is declarative only, and a run created without `subagent_model` runs Asa on the wrong model for her whole lifetime. Never dispatch on the default. A fill cannot change the model: a fill body may only name models the run was launched with.
- `root_session_id` is THIS root chat's session id: the newest `~/.zcode/cli/rollout/model-io-sess_<id>.jsonl`. It is carried as a context pointer only: current ZCode hosts do not expose session tools to workflow subagents, so the architect cannot read the session — the accumulated run context plus each dispatch packet is her evidence base.
- Follow-up dispatches go INTO the live run: write the dispatch file (`mode` header + verified packet + question) under `~/.zcode/asa-dispatches/`, then `FillWorkflowHole` with the run's current hole id and the body `await onDispatchFile("<abs path>"); return await hole<string>("Ожидание диспутча №N+1", "<the same parking instruction with the next number>");` — hole names must stay unique, so increment N every time. The answer arrives as the next «Решение Асы №N+1» artifact. Shut Asa down with a fill body of `return;` (the run settles). A run is session-bound: a new session cannot fill another session's run — start a new daemon run and re-supply the established continuity in its first dispatch.
- Every automatic decision, follow-up, and explicit user message goes to the SAME live run; do not substitute other mechanisms per decision.
- If the configured Asa model is unavailable (provider error), report that transport state instead of answering the material decision as root.

## Architect tool discipline

The workflow architect runs on a narrow tool surface: no session tools, no shell or terminal, no gateway or MCP calls, no file edits, no spawning. Her evidence base is the accumulated run context plus each dispatch packet, and, in explicit-analysis mode, a narrow exact native Read of the material the caller explicitly supplied with a locator. The packet contract replaces session reading: the caller decides what is decisive and supplies it with exact locators — root does not dump raw history into the packet either. Missing essential evidence comes back as explicit open_questions for the existing scope owner to gather. The decision report cites what the architect relied on and marks what it could not verify; anything it could not confirm arrives as `unconfirmed` rather than silently assumed.

## Request mode

Every message sent to Asa must state the mode explicitly so the persistent role applies the correct output contract:

- `mode=architecture-decision` for automatic material decisions;
- `mode=user-dialogue` when the user is directly addressing/continuing with Asa;
- `mode=explicit-analysis` when the user asked Asa herself to deeply analyze selected material.

The mode label is routing metadata, not a substitute for the exact user question, evidence delta, fixed constraints, or delegated-scope handoff.

## Automatic material-decision route

When an unresolved material architecture decision arises, root must not choose it.

1. Make the decision evidence-ready under the ownership rules above.
2. Ask the exact question to resolve and state the fixed constraints. Include alternatives only when they were already supplied by the user, an accepted contract/design, or verified evidence; root must not manufacture or evaluate alternatives before Asa.
3. Dispatch the request to the SAME persistent Asa using the lifecycle rules above with `mode=architecture-decision`, carrying the verified evidence packet. For root-owned scope, include only the necessary verified delta/anchors. For delegated scope, include the existing subagent/Ein compact evidence handoff.
4. Asa returns the chosen solution and rationale; rejected alternatives and why; invariants and risks the implementation owner must preserve; and explicit unresolved questions, if any.
5. Return the decision to the existing implementation owner. The SAME owner continues the work.

## Open questions loop

Asa's `open_questions` are a work order for root, not a question to relay to the user: root gathers the exact missing facts itself (or routes them to the existing scope owner), then continues the SAME live run with a follow-up dispatch carrying the new verified delta (the accumulated context is already hers) — and notes the follow-up in the chat. User consent is required for material decisions, not for fact-gathering.

## Explicit user dialogue and analysis

If the user addresses Asa directly, asks to ask/continue with Asa, or explicitly asks Asa herself to analyze selected code, an image, or other material, root is a transparent router after evidence preparation.

Explicit invocation does not waive evidence preparation. Root, or the existing subagent for its owned scope, first gathers the relevant surrounding facts/constraints, identifies and locates the correct material, and distinguishes known facts from open questions. Evidence preparation may be a no-op when the needed facts are already carried in Asa's caller-side continuity (re-supplied established decisions) and no newer root/subagent facts are relevant.

Preserve the user's intent and relevant wording. Send the user's question to the SAME Asa with `mode=user-dialogue` or `mode=explicit-analysis` as appropriate and any required verified delta; root must not answer for Asa or perform the requested deep analysis first. Relay Asa's answer faithfully to the user, adding root commentary only when needed to distinguish transport/status or implementation consequences from Asa's own answer.

For caller-supplied material not already carried in the dispatch continuity, provide the material itself or an exact locator such as file/path/range or artifact reference. Asa may independently inspect and analyze that supplied material, including using an exact native read/view operation on a caller-supplied locator, but must not broaden the task into repository discovery or gather missing surrounding evidence herself. Discovery and evidence acquisition remain with the scope owner.

For explicit analysis, Asa returns the analysis the user requested. If the user also asked Asa to resolve an architecture question, it returns the normal decision/rationale/invariants output above. If the analysis instead discovers a new material architecture decision that the user did not ask Asa to resolve, Asa must not choose it: return the analysis plus the exact escalation question for the user. Root surfaces that question to the user; if the user asks to continue, continue the SAME Asa with the answered escalation.

## Missing evidence

For a default architecture decision, if essential evidence is missing, the existing scope owner gathers only the exact missing facts (root for root-owned scope; SAME subagent or SAME Ein for delegated scope), then root continues the SAME live run with a follow-up dispatch carrying the new verified delta. For explicit user-directed analysis/dialogue, Asa may derive facts from material already supplied; if another source is required, request that exact missing fact/material and let the scope owner locate it before the same follow-up. Do not spawn a speculative replacement Asa.

Persistence means reuse Asa whenever she is the intended architectural interlocutor; it does not mean routing unrelated implementation review through her.
