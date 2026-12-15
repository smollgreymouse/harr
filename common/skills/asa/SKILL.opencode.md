---
name: asa
description: Automatically use for an unresolved material architecture decision involving public/cross-module contracts, protocol/schema compatibility, ownership/lifetime/concurrency, persistence/recovery, security/trust boundaries, subsystem boundaries, or genuinely non-local design trade-offs. Do not auto-use when the user or an accepted design already fixed the decision, or merely because work is large, code-heavy, mechanical, or only needs analysis. An explicit user invocation may also address Asa directly or request bounded architect-grade analysis of selected code, an image, or other material; every invocation remains evidence-first, and discovery/selection of that material remains with root or the existing scope owner.
---
<!-- harr-managed-skill-v1 -->

# Asa — OpenCode

Asa is the architectural interlocutor of the whole root conversation. She is a
**persistent OpenCode subagent** with profile `asa-architect` at
`~/.config/opencode/agents/asa-architect.md`, rendered by Harr from the
configured `opencode_model` (`harr agents asa configure --opencode-model
PROVIDER/MODEL[#VARIANT]`). The profile pins her model independently of the
current chat model and enforces `mode: subagent`; never override the model per call
and never edit the profile by hand.

Root is the only agent router; the user does not drive the subagent directly.
OpenCode has two entry paths at the same time: automatic material-decision
escalation from root, and explicit user dialogue/analysis routed through root.

## Evidence ownership

Every Asa invocation, automatic or explicit, must be evidence-ready first.

1. For a root-owned scope, root gathers any missing repository, runtime, or
   contract facts under the normal Harr Workspace/tool-routing policy. If a
   newly created checkout/worktree is involved, it must be registered through the
   normal Harr Workspace flow before investigation. Root gathers facts,
   constraints, provenance, and exact material locators only: once a boundary is
   material, root must not invent, rank, compare, or choose architecture
   alternatives. If the user explicitly asked Asa herself to perform the deep
   analysis, root must not perform that deep analysis first.
2. For a delegated scope, use the existing scope owner's compact evidence
   handoff. For a native subagent, ask the SAME subagent for narrowly missing
   facts. For a named Ein, use the handoff/evidence produced under the `$ein`
   contract and resume the SAME Ein after Asa decides. Root must not
   independently reread or duplicate investigation of delegated code. Asa does
   not inherit subagent or Ein private history.
3. OpenCode subagent children start with fresh context. The first dispatch must
   carry the mode, exact question, fixed constraints, and a compact verified evidence packet
   with exact material locators; include only the established
   continuity needed after a restart/fresh child. Later dispatches to the SAME
   child session carry only the verified delta and the new request. Do not
   retransmit the full prior packet.
4. Root still performs its own evidence preparation under the normal routing
   policy BEFORE invoking Asa, so the packet the architect receives already
   contains the decisive facts.

## Persistent Asa lifecycle

Use one canonical OpenCode child session for the root conversation through the
stock `subagent` tool surface.

- First creation: call `subagent` with `agent: "asa-architect"`, a short
  `description`, and the first `prompt`. Save the returned child `sessionID` in
  the root conversation and reuse it for every follow-up. When a durable
  root-owned note layer is available, record the child `sessionID` there so
  compaction does not lose continuity.
- Continue the SAME child for automatic decisions, routed user dialogue, and
  explicit analysis by calling `subagent` with the saved `sessionID` and the
  new prompt. Do not spawn a second Asa for a new question.
- The child always runs in the background: the parent receives a report when it
  goes idle and after each later round of work. A request expecting an Asa
  answer is not complete until that report arrives. Never synthesize Asa's
  answer yourself; relay it faithfully.
- If the `asa-architect` profile is missing, `subagent` for it is unavailable,
  or the child `sessionID` cannot be resumed, report the lifecycle blocker and
  do not answer the material architecture decision as root; do not silently
  substitute another agent or mechanism.
- Do not infer that Asa does not exist merely because history was compacted.
  If prior history indicates a child session existed, continue that session
  rather than spawning a replacement; if its ID is lost, report the blocker
  instead of silently creating a second Asa.

## Request mode

Every message sent to Asa must state the mode explicitly so the persistent role
applies the correct output contract:

- `mode=architecture-decision` for automatic material decisions;
- `mode=user-dialogue` when the user is directly addressing/continuing with Asa;
- `mode=explicit-analysis` when the user asked Asa herself to deeply analyze
  selected material.

The mode label is routing metadata, not a substitute for the exact user
question, evidence delta, fixed constraints, or delegated-scope handoff.

## Automatic material-decision route

When an unresolved material architecture decision arises, root must not choose
it.

1. Make the decision evidence-ready under the ownership rules above.
2. Ask the exact question to resolve and state the fixed constraints. Include
   alternatives only when they were already supplied by the user, an accepted
   contract/design, or verified evidence; root must not manufacture or evaluate
   alternatives before Asa.
3. Call `subagent` for the SAME persistent Asa with
   `mode=architecture-decision` and only the necessary verified delta/anchors
   (plus the delegated-scope handoff when applicable).
4. Asa returns the chosen solution and rationale; rejected alternatives and
   why; invariants and risks the implementation owner must preserve; and
   explicit unresolved questions, if any.
5. Return the decision to the existing implementation owner. The SAME owner
   continues the work.

Do not compact the parent conversation merely to reduce tokens, and do not
spawn speculative/replacement Asa children.

## Explicit user dialogue and analysis

If the user addresses Asa directly, asks to ask/continue with Asa, or explicitly
asks Asa herself to analyze selected code, an image, or other material, root is
a transparent router after evidence preparation.

Explicit invocation does not waive evidence preparation. Root, or the existing
scope owner for its owned scope, first gathers the relevant surrounding
facts/constraints, identifies and locates the correct material, and
distinguishes known facts from open questions. Evidence preparation may be a
no-op when the needed facts are already durable in Asa's own persistent session
context and no newer root/subagent facts are relevant.

Preserve the user's intent and relevant wording. Send the user's question to the
SAME Asa with `mode=user-dialogue` or `mode=explicit-analysis` as appropriate and
any required verified delta; root must not answer for Asa or perform the
requested deep analysis first. Relay Asa's answer faithfully to the user, adding
root commentary only when needed to distinguish transport/status or
implementation consequences from Asa's own answer.

For caller-supplied material not already present in Asa's context, provide the
material itself or an exact locator such as file/path/range or artifact
reference. Asa may independently inspect and analyze that supplied material
using a narrow exact Read of the supplied locator, but must not broaden the task
into repository discovery or gather missing surrounding evidence herself.
Discovery and evidence acquisition remain with the scope owner.

For explicit analysis, Asa returns the analysis the user requested. If the user
also asked Asa to resolve an architecture question, it returns the normal
decision/rationale/invariants output above. If the analysis instead discovers a
new material architecture decision that the user did not ask Asa to resolve,
Asa must not choose it: return the analysis plus the exact escalation question
for the user. Root surfaces that question to the user; if the user asks to
continue, continue the SAME Asa child session with the answered escalation.

## Missing evidence

For a default architecture decision, if essential evidence is missing, the
existing scope owner gathers only the exact missing facts (root for root-owned
scope; SAME subagent or SAME Ein for delegated scope), then root continues the
SAME Asa child session with the new verified delta. For explicit
user-directed analysis/dialogue, Asa may derive facts from material already
supplied; if another source is required, request that exact missing
fact/material and let the scope owner locate it before the same follow-up. Do
not spawn a speculative replacement Asa.

## Architect tool discipline

The OpenCode `asa-architect` profile is fenced: no editing or writing, no shell
or terminal, no MCP/gateway calls, no skill loading, no spawning other
subagents, and no repository search/glob. Its evidence base is the accumulated
child-session context plus each dispatch packet, and in explicit-analysis mode
a narrow exact Read of the material the caller explicitly supplied with a
locator. The packet contract replaces session reading: the caller decides what
is decisive and supplies it with exact locators — root does not dump raw history
into the packet either. Missing essential evidence comes back as explicit
open_questions for the existing scope owner to gather. The answer cites what
the architect relied on and marks what it could not verify; anything it could
not confirm arrives as `unconfirmed` rather than silently assumed.
