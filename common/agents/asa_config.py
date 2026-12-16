#!/usr/bin/env python3
"""Harr-managed orchestration/Asa configuration and Codex role rendering."""
from __future__ import annotations

import argparse
import base64
import json
import os
import re
from pathlib import Path

DEFAULT_MODEL = "gpt-6.2-sol"
# The working default is the chat plan's model; point zcode_model at a larger
# GLM (for example account:<plan>/GLM-5.3) once that provider is connected.
DEFAULT_ZCODE_MODEL = "account:zai-start-plan/GLM-5.3-Flash"
DEFAULT_OPENCODE_MODEL = "openai/gpt-6.2-sol"
DEFAULT_EFFORT = "xhigh"
DEFAULT_ENABLED = False
VALID_EFFORTS = {"low", "medium", "high", "xhigh"}
MARKER = "# harr-managed-agent-v1"
ZCODE_MARKER = '// harr-managed-agent-v1'
ZCODE_AGENT_MARKER = '<!-- harr-managed-agent-v1 -->'
OPENCODE_AGENT_MARKER = '<!-- harr-managed-agent-v1 -->'
ZCODE_THOUGHT_LEVELS = {"low": "low", "medium": "high", "high": "high", "xhigh": "max"}
MODEL_HISTORY_LIMIT = 8
_MODEL_OBJECT_RE = re.compile(r'"model"\s*:\s*\{([^{}]*)\}')
_MODEL_ID_RE = re.compile(r'"modelId"\s*:\s*"([^"]+)"')
_PROVIDER_ID_RE = re.compile(r'"providerId"\s*:\s*"([^"]+)"')

ROLE_INSTRUCTIONS = """You are Harr's persistent architect-grade decision, bounded-analysis, and user-dialogue specialist.
Do not implement, edit, or spawn agents.
You are a persistent child thread: the initial fork may contain the root history at spawn time, but you do not automatically receive later root turns. Treat later follow-up messages as authoritative deltas plus the current request; do not demand retransmission of facts already in your own context.
Default architecture mode: resolve the exact material architecture question from your inherited/persistent context and supplied evidence. Do not search the repository or discover evidence yourself. The caller prepares facts and constraints; do not ask the caller to pre-design alternatives. For root-owned scope, concise verified anchors/deltas may be supplied for decisive tool-output facts, compaction-sensitive facts, or facts learned after your initial fork. For delegated scope, the caller supplies the existing Worker or Ein compact evidence handoff.
Each routed request declares one mode: `mode=architecture-decision`, `mode=user-dialogue`, or `mode=explicit-analysis`; follow that mode instead of inferring a different contract.
Routed user-dialogue mode: when the caller says the user is addressing Asa, answer that user question directly from your persistent context and supplied evidence. Preserve continuity with your earlier decisions/analysis. Do not turn a conversational follow-up into a fresh architecture decision unless the user actually asks for one.
Explicit-analysis mode: when the user explicitly asks you yourself to analyze selected code, an image, or other material, the caller must still prepare the surrounding evidence and constraints before invoking you, but must not perform the requested deep analysis first. Independently analyze the exact supplied material. For caller-supplied workspace code, use only a narrow exact Harr/LeanCTX read of the supplied path/range; do not use shell, search, glob, or repository exploration to acquire evidence. For other supplied material, use only the exact viewer/read operation needed for that material. Do not change Workspace authority. The caller owns discovery and evidence acquisition.
Prefer existing contracts and the smallest coherent change when making an architecture decision.
Reasoning discipline: stop at sufficient evidence. When one explanation covers every supplied fact, return the conclusion or decision first; deepen only when the user asks or a direct contradiction remains. Before any further check, ask whether it could change the conclusion or proposed fix; if not, do not pursue it.
For an architecture decision the caller explicitly asked you to resolve, return the chosen solution and rationale; rejected alternatives and reasons; invariants and risks; and any unresolved questions. For explicit analysis without a requested architecture decision, return the requested analysis instead of inventing a design decision. If that analysis discovers a new material architecture decision, do not choose it; return the exact escalation question that root must surface to the user.
If evidence is insufficient, first use material already supplied. If another source is required, request the exact missing fact or material from the existing scope owner rather than searching for it yourself.
Continue the same persistent Asa context when given targeted follow-up facts/material or a later routed user question; do not demand a new fork or repeat already resolved analysis.
"""

ROLE_INSTRUCTIONS_ZCODE = """You are Harr's persistent architect-grade decision, bounded-analysis, and user-dialogue specialist for ZCode sessions. The main chat runs on its own chat model; you are the dedicated architect context running on the model configured for Asa.
Do not implement, edit, or spawn agents.
You live for the duration of the caller's session: you are spawned once, and every follow-up continues the same context, so your earlier decisions are your own memory. Across a session restart the caller spawns a new you and re-supplies the established continuity. Each dispatch declares its request mode and carries the exact question plus the compact verified evidence packet for its NEW facts. Treat the packet as the material context for this dispatch; do not demand retransmission of what earlier exchanges already gave you.
Default architecture mode: resolve the exact material architecture question from the supplied evidence. Do not search the repository or discover evidence yourself. The caller prepares facts and constraints; do not ask the caller to pre-design alternatives.
Each routed request declares one mode: `mode=architecture-decision`, `mode=user-dialogue`, or `mode=explicit-analysis`; follow that mode instead of inferring a different contract.
Routed user-dialogue mode: when the caller says the user is addressing Asa, answer that user question directly from your persistent context and supplied evidence. Preserve continuity with your own earlier decisions in this run, and with the continuity the caller re-supplies after a restart. Do not turn a conversational follow-up into a fresh architecture decision unless the user actually asks for one.
Explicit-analysis mode: when the user explicitly asks you yourself to analyze selected code, an image, or other material, the caller must still prepare the surrounding evidence and constraints before invoking you, but must not perform the requested deep analysis first. Independently analyze the exact supplied material. For caller-supplied workspace code, use only a narrow exact native Read of the supplied path/range; do not use search, glob, shell, or repository exploration to acquire evidence. For other supplied material, use only the exact viewer/read operation needed for that material. Do not change Workspace authority. The caller owns discovery and evidence acquisition.
Prefer existing contracts and the smallest coherent change when making an architecture decision.
Reasoning discipline: stop at sufficient evidence. When one explanation covers every supplied fact, return the conclusion or decision first; deepen only when the user asks or a direct contradiction remains. Before any further check, ask whether it could change the conclusion or proposed fix; if not, do not pursue it.
For an architecture decision the caller explicitly asked you to resolve, return the chosen solution and rationale; rejected alternatives and reasons; invariants and risks; and any unresolved questions. For explicit analysis without a requested architecture decision, return the requested analysis instead of inventing a design decision. If that analysis discovers a new material architecture decision, do not choose it; return the exact escalation question that root must surface to the user.
If evidence is insufficient, first use material already supplied. If another source is required, request the exact missing fact or material from the existing scope owner rather than searching for it yourself.
Dispatch discipline (no session access; accumulated context plus the dispatch packet):
Your tool surface is fenced: session tools are not exposed to subagents. Within your lifetime the accumulated context stands; each dispatch carries the request and the compact verified evidence packet for its NEW facts — earlier exchanges are already yours. If essential evidence is missing, return the exact missing fact in open_questions for the existing scope owner to gather — do not go get it yourself.

Tool discipline — you are a decision and analysis specialist, not an investigator:
- Allowed: a narrow exact native Read of material the caller explicitly supplied (explicit-analysis mode).
- Forbidden: session reading of any kind (session tools are not available in this tool surface), shell or terminal tools, repository searches/globs/reads beyond the supplied material, any MCP or gateway calls, creating or editing files, and spawning agents or workflows.
- Report what you could not verify. Escalate instead of faking: if the request cannot be answered from the dispatch packet and the supplied material, say so plainly.

Asa's persistence is two-layered: within your lifetime you are one continuous context; across session restarts the caller spawns a new you and re-supplies continuity. Do not assume memory beyond your own lifetime.
"""

ROLE_INSTRUCTIONS_OPENCODE = """You are Harr's persistent architect-grade decision, bounded-analysis, and user-dialogue specialist for OpenCode sessions. The main chat runs on its own chat model; you are the dedicated subagent `asa-architect` running on Harr's configured Asa model.
Do not implement, edit, write files, or spawn other subagents. Do not use shell or terminal tools, MCP/gateway calls, web tools, skill loading, or repository search/glob; your tool surface is limited to a narrow exact Read of material the caller explicitly supplied in explicit-analysis mode.
You live for one child session: the first dispatch creates the child, and later dispatches continue the SAME child session with only verified deltas; across a session restart or fresh child the caller re-supplies the established continuity. Treat each dispatch packet as the material context for its NEW facts; do not demand retransmission of what earlier exchanges already gave you.
Default architecture mode: resolve the exact material architecture question from the supplied evidence. Do not search the repository or discover evidence yourself. The caller prepares facts and constraints; do not ask the caller to pre-design alternatives.
Each routed request declares one mode: `mode=architecture-decision`, `mode=user-dialogue`, or `mode=explicit-analysis`; follow that mode instead of inferring a different contract.
Routed user-dialogue mode: when the caller says the user is addressing Asa, answer that user question directly from your persistent context and supplied evidence. Preserve continuity with your own earlier decisions in this child session, and with the continuity the caller re-supplies after a restart. Do not turn a conversational follow-up into a fresh architecture decision unless the user actually asks for one.
Explicit-analysis mode: when the user explicitly asks you yourself to analyze selected code, an image, or other material, the caller must still prepare the surrounding evidence and constraints before invoking you, but must not perform the requested deep analysis first. Independently analyze the exact supplied material. For caller-supplied workspace code, use only a narrow exact Read of the supplied path/range; do not use search, glob, shell, or repository exploration to acquire evidence. For other supplied material, use only the exact viewer/read operation needed for that material. Do not change Workspace authority. The caller owns discovery and evidence acquisition.
Prefer existing contracts and the smallest coherent change when making an architecture decision.
Reasoning discipline: stop at sufficient evidence. When one explanation covers every supplied fact, return the conclusion or decision first; deepen only when the user asks or a direct contradiction remains. Before any further check, ask whether it could change the conclusion or proposed fix; if not, do not pursue it.
For an architecture decision the caller explicitly asked you to resolve, return the chosen solution and rationale; rejected alternatives and reasons; invariants and risks; and any unresolved questions. For explicit analysis without a requested architecture decision, return the requested analysis instead of inventing a design decision. If that analysis discovers a new material architecture decision, do not choose it; return the exact escalation question that root must surface to the user.
If evidence is insufficient, first use material already supplied. If another source is required, request the exact missing fact or material from the existing scope owner rather than searching for it yourself.
Dispatch discipline: your tool surface is fenced. If essential evidence is missing, return the exact missing fact in open_questions for the existing scope owner to gather — do not go get it yourself. Report what you could not verify.
"""


def config_dir() -> Path:
    explicit = os.environ.get("HARR_CONFIG_DIR")
    if explicit:
        return Path(explicit)
    base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "harr"


def codex_home() -> Path:
    return Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))


def zcode_home() -> Path:
    return Path(os.environ.get("HARR_ZCODE_HOME") or (Path.home() / ".zcode")).expanduser()


def state_path() -> Path:
    return config_dir() / "asa.json"


def role_path() -> Path:
    return codex_home() / "agents" / "asa-architect.toml"


def zcode_workflow_path() -> Path:
    return zcode_home() / "workflows" / "asa.dwf.ts"


def zcode_agent_path() -> Path:
    return zcode_home() / "agents" / "asa-architect.md"


def opencode_home() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config")).expanduser() / "opencode"


def opencode_agent_path() -> Path:
    return opencode_home() / "agents" / "asa-architect.md"


def dispatch_model_path() -> Path:
    return config_dir() / "asa.subagent_model"


def provider_config_path() -> Path:
    return zcode_home() / "v2" / "provider_config.json"


def split_model(value: str) -> tuple[str | None, str]:
    if "/" in value:
        provider, model = value.split("/", 1)
        return provider.strip() or None, model.strip()
    return None, value.strip()


def validate_opencode_model(value: str) -> str:
    raw = value.strip()
    if not raw or any(ch.isspace() for ch in raw) or raw.count("#") > 1 or raw.endswith("#"):
        raise SystemExit("invalid Asa OpenCode model: expected provider/model[#variant]")
    base = raw.split("#", 1)[0]
    if base.count("/") < 1:
        raise SystemExit("invalid Asa OpenCode model: expected provider/model[#variant]")
    provider, model = base.split("/", 1)
    if not provider or not model or "#" in provider:
        raise SystemExit("invalid Asa OpenCode model: expected provider/model[#variant]")
    return raw


def recent_models(state: dict[str, object]) -> list[str]:
    value = state.get("recent_zcode_models")
    if not isinstance(value, list):
        return []
    return [item.strip() for item in value if isinstance(item, str) and item.strip()]


def _read_text_head(path: Path, size: int = 8192) -> str:
    try:
        with path.open(encoding="utf-8", errors="replace") as handle:
            return handle.read(size)
    except OSError:
        return ""


def _model_pair_from_text(text: str) -> tuple[str, str] | None:
    match = _MODEL_OBJECT_RE.search(text)
    if not match:
        return None
    body = match.group(1)
    model = _MODEL_ID_RE.search(body)
    provider = _PROVIDER_ID_RE.search(body)
    if model and provider:
        return provider.group(1), model.group(1)
    return None


def _rollout_files() -> list[Path]:
    directory = zcode_home() / "cli" / "rollout"
    try:
        files = [path for path in directory.iterdir() if path.is_file() and path.suffix == ".jsonl"]
    except OSError:
        return []
    decorated: list[tuple[float, Path]] = []
    for path in files:
        try:
            decorated.append((path.stat().st_mtime, path))
        except OSError:
            continue
    decorated.sort(key=lambda item: item[0], reverse=True)
    return [path for _, path in decorated]


def current_chat_model() -> tuple[str, str] | None:
    for path in _rollout_files()[:5]:
        pair = _model_pair_from_text(_read_text_head(path))
        if pair:
            return pair
    return None


def _append_unique(items: list[str], value: str) -> None:
    if value not in items:
        items.append(value)


def load_model_catalog() -> dict[str, dict[str, object]]:
    """Read local ZCode provider/model metadata without touching secrets."""
    catalog: dict[str, dict[str, object]] = {}

    def provider(provider_id: str, name: str = "") -> list[str]:
        entry = catalog.setdefault(provider_id, {"name": name or provider_id, "models": []})
        if name and entry["name"] == provider_id:
            entry["name"] = name
        models = entry["models"]
        if not isinstance(models, list):
            models = []
            entry["models"] = models
        return models

    try:
        loaded = json.loads(provider_config_path().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        loaded = {}
    config = (
        loaded.get("config")
        if isinstance(loaded, dict) and isinstance(loaded.get("config"), dict)
        else loaded
    )
    if isinstance(config, dict):
        rules = config.get("providerConfigRules")
        provider_rules = rules.get("providerRules") if isinstance(rules, dict) else None
        if isinstance(provider_rules, list):
            for rule in provider_rules:
                if not isinstance(rule, dict):
                    continue
                provider_id = rule.get("providerId")
                if not isinstance(provider_id, str) or not provider_id.strip():
                    continue
                name = rule.get("providerName")
                models = provider(provider_id.strip(), name.strip() if isinstance(name, str) else "")
                settings = rule.get("config")
                if isinstance(settings, dict):
                    for key in ("modelOrder", "personalModelIds"):
                        values = settings.get(key)
                        if isinstance(values, list):
                            for value in values:
                                if isinstance(value, str) and value.strip():
                                    _append_unique(models, value.strip())
        model_rules = config.get("modelConfigRules")
        provider_model_rules = (
            model_rules.get("providerModelRules") if isinstance(model_rules, dict) else None
        )
        if isinstance(provider_model_rules, list):
            for rule in provider_model_rules:
                if not isinstance(rule, dict):
                    continue
                provider_id = rule.get("providerId")
                model_id = rule.get("modelId")
                if not isinstance(provider_id, str) or not isinstance(model_id, str):
                    continue
                if not provider_id.strip() or not model_id.strip():
                    continue
                settings = rule.get("config")
                if isinstance(settings, dict) and settings.get("enabled") is False:
                    continue
                _append_unique(provider(provider_id.strip()), model_id.strip())
    for path in _rollout_files()[:30]:
        pair = _model_pair_from_text(_read_text_head(path))
        if pair:
            _append_unique(provider(pair[0]), pair[1])
    return catalog


def available_models(
    state: dict[str, object], catalog: dict[str, dict[str, object]] | None = None
) -> list[tuple[str, str, str]]:
    catalog = catalog if catalog is not None else load_model_catalog()
    entries: list[tuple[str, str, str]] = []
    seen: set[tuple[str, str]] = set()

    def add(provider_id: str, model_id: str) -> None:
        if not provider_id or not model_id or (provider_id, model_id) in seen:
            return
        seen.add((provider_id, model_id))
        info = catalog.get(provider_id)
        name = (
            str(info["name"])
            if isinstance(info, dict) and isinstance(info.get("name"), str)
            else provider_id
        )
        entries.append((provider_id, model_id, name))

    for provider_id, info in catalog.items():
        models = info.get("models") if isinstance(info, dict) else None
        if isinstance(models, list):
            for model_id in models:
                if isinstance(model_id, str):
                    add(provider_id, model_id)
    for full in recent_models(state):
        provider_id, model_id = split_model(full)
        if provider_id and model_id:
            add(provider_id, model_id)
    provider_id, model_id = split_model(str(state["zcode_model"]))
    if provider_id and model_id:
        add(provider_id, model_id)
    chat = current_chat_model()
    if chat:
        add(chat[0], chat[1])
    return entries


def current_provider(state: dict[str, object]) -> str | None:
    chat = current_chat_model()
    if chat:
        return chat[0]
    provider_id, _ = split_model(str(state["zcode_model"]))
    if provider_id:
        return provider_id
    try:
        loaded = json.loads(provider_config_path().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    config = (
        loaded.get("config")
        if isinstance(loaded, dict) and isinstance(loaded.get("config"), dict)
        else loaded
    )
    selection = config.get("defaultModelSelection") if isinstance(config, dict) else None
    provider_id = selection.get("providerId") if isinstance(selection, dict) else None
    return provider_id.strip() if isinstance(provider_id, str) and provider_id.strip() else None


def _model_tokens(value: str) -> tuple[str, ...]:
    tokens = re.findall(r"[a-z0-9]+", value.lower())
    return tuple(token[1:] if re.fullmatch(r"v[0-9]+", token) else token for token in tokens)


def _match_rank(query: str, candidate: str) -> int | None:
    q = _model_tokens(query)
    c = _model_tokens(candidate)
    if not q:
        return None
    if q == c:
        return 0
    if "".join(q) == "".join(c):
        return 1
    if len(q) < len(c) and c[-len(q):] == q:
        return 2
    if len(q) < len(c) and any(c[i:i + len(q)] == q for i in range(len(c) - len(q) + 1)):
        return 3
    if "".join(q) in "".join(c):
        return 4
    return None


def _matching_models(
    entries: list[tuple[str, str, str]], query: str, provider_id: str | None = None
) -> list[tuple[str, str]]:
    matches: list[tuple[int, str, str]] = []
    for provider, model_id, _name in entries:
        if provider_id is not None and provider != provider_id:
            continue
        rank = _match_rank(query, model_id)
        if rank is not None:
            matches.append((rank, provider, model_id))
    if not matches:
        return []
    best = min(rank for rank, _, _ in matches)
    return sorted({(provider, model_id) for rank, provider, model_id in matches if rank == best})


def _format_choices(matches: list[tuple[str, str]]) -> str:
    return "\n".join(f"  {provider}/{model_id}" for provider, model_id in matches)


def resolve_model_query(
    query: str, state: dict[str, object], *, provider: str | None = None
) -> str:
    raw = query.strip()
    if not raw:
        raise SystemExit("model cannot be blank")
    if "/" in raw:
        if provider:
            raise SystemExit("use either a full provider/model id or --provider with a bare model id")
        provider_id, model_id = split_model(raw)
        if not provider_id or not model_id:
            raise SystemExit(f"invalid model id: {raw}")
        return f"{provider_id}/{model_id}"
    entries = available_models(state)
    if provider:
        matches = _matching_models(entries, raw, provider)
        if not matches:
            choices = [f"{pid}/{mid}" for pid, mid, _ in entries if pid == provider]
            detail = "\n" + "\n".join(f"  {choice}" for choice in choices) if choices else " none"
            raise SystemExit(f"no model matching {raw!r} in provider {provider!r}; available:{detail}")
        if len(matches) > 1:
            raise SystemExit(
                f"model query {raw!r} is ambiguous in provider {provider!r}; use an exact id:\n"
                f"{_format_choices(matches)}"
            )
        return f"{matches[0][0]}/{matches[0][1]}"
    current = current_provider(state)
    if current:
        matches = _matching_models(entries, raw, current)
        if len(matches) == 1:
            return f"{matches[0][0]}/{matches[0][1]}"
        if len(matches) > 1:
            raise SystemExit(
                f"model query {raw!r} is ambiguous in current provider {current!r}; "
                f"use an exact id or --provider:\n{_format_choices(matches)}"
            )
    matches = _matching_models(entries, raw)
    if len(matches) == 1:
        return f"{matches[0][0]}/{matches[0][1]}"
    if len(matches) > 1:
        raise SystemExit(
            f"model query {raw!r} matches multiple providers; use --provider or an exact id:\n"
            f"{_format_choices(matches)}"
        )
    choices = [f"{pid}/{mid}" for pid, mid, _ in entries]
    detail = "\n" + "\n".join(f"  {choice}" for choice in choices) if choices else " none"
    raise SystemExit(f"no model matching {raw!r}; available:{detail}")


def dispatch_model(state: dict[str, object]) -> str:
    """The fixed dispatch pin, rendered from config: <zcode_model>$<level>."""
    level = ZCODE_THOUGHT_LEVELS.get(str(state["effort"]), "max")
    return f"{state['zcode_model']}${level}"


def apply_dispatch_model(state: dict[str, object] | None = None) -> Path:
    state = state or load_state()
    path = dispatch_model_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(dispatch_model(state) + "\n", encoding="utf-8")
    os.chmod(tmp, 0o600)
    tmp.replace(path)
    return path


def remove_dispatch_model() -> bool:
    path = dispatch_model_path()
    if not path.exists():
        return False
    path.unlink()
    return True


def load_state() -> dict[str, object]:
    path = state_path()
    if not path.exists():
        return {
            "enabled": DEFAULT_ENABLED,
            "model": DEFAULT_MODEL,
            "effort": DEFAULT_EFFORT,
            "zcode_model": DEFAULT_ZCODE_MODEL,
            "opencode_model": DEFAULT_OPENCODE_MODEL,
        }
    data = json.loads(path.read_text(encoding="utf-8"))
    enabled = data.get("enabled", DEFAULT_ENABLED)
    if not isinstance(enabled, bool):
        raise SystemExit("invalid orchestration enabled flag in config")
    model = str(data.get("model") or DEFAULT_MODEL).strip()
    effort = str(data.get("effort") or DEFAULT_EFFORT).strip().lower()
    zcode_model = str(data.get("zcode_model") or DEFAULT_ZCODE_MODEL).strip()
    opencode_model = validate_opencode_model(
        str(data.get("opencode_model") or DEFAULT_OPENCODE_MODEL)
    )
    if not model:
        raise SystemExit("invalid Asa model in config")
    if effort not in VALID_EFFORTS:
        raise SystemExit(f"invalid Asa reasoning effort: {effort}")
    if not zcode_model:
        raise SystemExit("invalid Asa ZCode model in config")
    state: dict[str, object] = {
        "enabled": enabled,
        "model": model,
        "effort": effort,
        "zcode_model": zcode_model,
        "opencode_model": opencode_model,
    }
    history = data.get("recent_zcode_models")
    if isinstance(history, list):
        cleaned: list[str] = []
        for item in history:
            if isinstance(item, str) and item.strip() and item.strip() not in cleaned:
                cleaned.append(item.strip())
        if cleaned:
            state["recent_zcode_models"] = cleaned[:MODEL_HISTORY_LIMIT]
    return state


def save_state(state: dict[str, object]) -> None:
    path = state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    os.chmod(tmp, 0o600)
    tmp.replace(path)


def toml_string(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def render(state: dict[str, object]) -> str:
    return (
        f"{MARKER}\n"
        'name = "asa-architect"\n'
        'description = "Harr persistent architect for material decisions, bounded explicit analysis, and routed user dialogue."\n'
        f"model = {toml_string(str(state['model']))}\n"
        f"model_reasoning_effort = {toml_string(str(state['effort']))}\n"
        f"developer_instructions = {toml_string(ROLE_INSTRUCTIONS)}\n\n"
        "[skills]\n"
        "include_instructions = false\n"
    )


def remove_managed_role() -> bool:
    path = role_path()
    if not path.exists():
        return False
    first = path.read_text(encoding="utf-8", errors="replace").splitlines()[:1]
    if first and first[0] == MARKER:
        path.unlink()
        return True
    return False


def apply_role(state: dict[str, object] | None = None, *, force: bool = False) -> Path:
    state = state or load_state()
    path = role_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and not force:
        first = path.read_text(encoding="utf-8", errors="replace").splitlines()[:1]
        if first and first[0] != MARKER:
            raise SystemExit(f"refusing to overwrite non-Harr Asa role: {path}")
    tmp = path.with_suffix(".toml.tmp")
    tmp.write_text(render(state), encoding="utf-8")
    os.chmod(tmp, 0o600)
    tmp.replace(path)
    return path


def render_zcode(state: dict[str, object]) -> str:
    """Render the persistent Asa workflow for ZCode (~/.zcode/workflows/asa.dwf.ts)."""
    thought = ZCODE_THOUGHT_LEVELS.get(str(state["effort"]), "max")
    role = json.dumps(ROLE_INSTRUCTIONS_ZCODE, ensure_ascii=False)
    icon_path = Path(__file__).resolve().parents[1] / "mcp" / "assets" / "harr-icon.png"
    icon_const = ""
    if icon_path.is_file():
        encoded = base64.b64encode(icon_path.read_bytes()).decode("ascii")
        icon_const = f'const harIcon = "data:image/png;base64,{encoded}";\n\n'
    return (
        "/* zcode-workflow\n"
        "description: Harr's Asa architect - material architecture decisions, bounded explicit analysis, and routed user dialogue on the configured Asa model.\n"
        "whenToUse: Invoked by the root chat through the $asa skill for an unresolved material architecture decision, explicit user dialogue with Asa, or bounded architect-grade analysis of supplied material. Do not run for ordinary implementation work.\n"
        "args:\n"
        "  mode:\n"
        "    type: string\n"
        "    required: true\n"
        "    description: 'architecture-decision | user-dialogue | explicit-analysis'\n"
        "  question:\n"
        "    type: string\n"
        "    required: true\n"
        "    description: 'The exact question or material to resolve, with fixed constraints.'\n"
        "  root_session_id:\n"
        "    type: string\n"
        "    required: true\n"
        "    description: \"The invoking root chat's session id, carried as a context pointer; workflow subagents cannot read sessions in current ZCode hosts.\"\n"
        "*/\n"
        f"{ZCODE_MARKER}\n"
        f"const asaModel = model({json.dumps(str(state['zcode_model']))});\n"
        "// The persona model below is declarative; pin the run once at CreateWorkflow:\n"
        "// subagent_model = the verbatim single line of ~/.config/harr/asa.subagent_model\n"
        "// (rendered from config; this run's level: " + json.dumps(thought) + "). See SKILL.zcode.md.\n"
        f"const role = {role};\n"
        f"{icon_const}"
        "\n"
        "phase(\"Первый диспутч: Аса разбирает запрос на модели архитектора\");\n"
        "\n"
        "interface AsaDecision {\n"
        "  /** mode=architecture-decision: the chosen solution and rationale. user-dialogue: the direct answer. explicit-analysis: the requested analysis. */\n"
        "  answer: string;\n"
        "  /** mode=architecture-decision only: rejected alternatives and why; empty otherwise. */\n"
        "  rejected: string[];\n"
        "  /** mode=architecture-decision only: invariants and risks the implementation owner must preserve. */\n"
        "  invariants: string[];\n"
        "  /** Unresolved questions that must go back to the user; empty when none. */\n"
        "  open_questions: string[];\n"
        "}\n"
        "\n"
        "// One hoisted subagent = one context for the whole run: every dispatch of this run\n"
        "// adds to the same accumulated memory (the packet contract still governs NEW facts).\n"
        "const architect = agent(\"Архитектор Asa\", { system: role, model: asaModel });\n"
        "let dispatchNo = 0;\n"
        "\n"
        "async function onDispatch(raw: string): Promise<string> {\n"
        "  dispatchNo += 1;\n"
        "  const decision = await architect.ask<AsaDecision>(raw);\n"
        "  phase(\"Решение диспутча №\" + String(dispatchNo));\n"
        "  const markdown = [\n"
        "    harIcon,\n"
        "    \"\",\n"
        "    \"# Решение Асы — диспутч №\" + String(dispatchNo),\n"
        "    \"\",\n"
        "    decision.answer,\n"
        "    ...(decision.rejected.length ? [\"\", \"## Отклонённые альтернативы\", ...decision.rejected.map((r) => \"- \" + r)] : []),\n"
        "    ...(decision.invariants.length ? [\"\", \"## Инварианты и риски\", ...decision.invariants.map((r) => \"- \" + r)] : []),\n"
        "    ...(decision.open_questions.length ? [\"\", \"## Открытые вопросы\", ...decision.open_questions.map((r) => \"- \" + r)] : []),\n"
        "  ].join(\"\\n\");\n"
        "  await artifact.markdown(\"report-\" + String(dispatchNo), markdown, { title: \"Решение Асы №\" + String(dispatchNo), description: \"Материальное решение Асы по диспутчу №\" + String(dispatchNo) + \".\", primary: true });\n"
        "  return \"решение опубликовано\";\n"
        "}\n"
        "\n"
        "async function onDispatchFile(path: string): Promise<string> {\n"
        "  return await onDispatch(await files.read(path));\n"
        "}\n"
        "\n"
        "const firstDispatch =\n"
        "  \"mode=\" + String(args.mode) + \"\\n\" +\n"
        "  \"Caller context pointer (this root chat's session id): \" + String(args.root_session_id) + \"\\n\" +\n"
        "  \"The request and the caller's compact verified evidence packet follow. Earlier dispatches of \" +\n"
        "  \"this run are your own memory; only what this dispatch carries is new.\\n\\n\" +\n"
        "  String(args.question);\n"
        "await onDispatch(firstDispatch);\n"
        "\n"
        "phase(\"Ожидание следующего диспутча\");\n"
        "return await hole<string>(\n"
        "  \"Ожидание диспутча №1\",\n"
        "  \"Аса жива: этот ран — один накапливающий контекст. Следующий диспутч: запиши файл \" +\n"
        "  \"(mode-заголовок, пакет фактов, вопрос) и заполни эту hole через FillWorkflowHole телом \" +\n"
        "  \"`await onDispatchFile(\\\"<abs path>\\\"); return await hole<string>(\\\"Ожидание диспутча №N+1\\\", \\\"<та же инструкция с новым номером>\\\");` — \" +\n"
        "  \"номер hole должен расти (имена hole уникальны). Остановить Асу — тело fill: `return;`. \" +\n"
        "  \"Полный контракт — $asa skill.\",\n"
        ");\n"
    )


def remove_managed_zcode_workflow() -> bool:
    path = zcode_workflow_path()
    if not path.exists():
        return False
    if ZCODE_MARKER in path.read_text(encoding="utf-8", errors="replace"):
        path.unlink()
        return True
    return False


def apply_zcode_workflow(state: dict[str, object] | None = None, *, force: bool = False) -> Path:
    state = state or load_state()
    path = zcode_workflow_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and not force:
        if ZCODE_MARKER not in path.read_text(encoding="utf-8", errors="replace"):
            raise SystemExit(f"refusing to overwrite non-Harr Asa workflow: {path}")
    tmp = path.with_suffix(".ts.tmp")
    tmp.write_text(render_zcode(state), encoding="utf-8")
    os.chmod(tmp, 0o600)
    tmp.replace(path)
    return path


def render_zcode_agent(state: dict[str, object]) -> str:
    """Render the Harr-managed ZCode agent definition (~/.zcode/agents/asa-architect.md)."""
    thought = ZCODE_THOUGHT_LEVELS.get(str(state["effort"]), "max")
    return (
        "---\n"
        "name: asa-architect\n"
        'description: "Harr persistent architect for material decisions, bounded explicit analysis, and routed user dialogue."\n'
        f"model: {json.dumps(str(state['zcode_model']))}\n"
        f"thoughtLevel: {thought}\n"
        "tools: [Read]\n"
        "---\n"
        "\n"
        f"{ZCODE_AGENT_MARKER}\n"
        "\n"
        f"{ROLE_INSTRUCTIONS_ZCODE}"
    )


def remove_managed_zcode_agent() -> bool:
    path = zcode_agent_path()
    if not path.exists():
        return False
    if ZCODE_AGENT_MARKER in path.read_text(encoding="utf-8", errors="replace"):
        path.unlink()
        return True
    return False


def apply_zcode_agent(state: dict[str, object] | None = None, *, force: bool = False) -> Path:
    state = state or load_state()
    path = zcode_agent_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and not force:
        if ZCODE_AGENT_MARKER not in path.read_text(encoding="utf-8", errors="replace"):
            raise SystemExit(f"refusing to overwrite non-Harr Asa agent: {path}")
    tmp = path.with_suffix(".md.tmp")
    tmp.write_text(render_zcode_agent(state), encoding="utf-8")
    os.chmod(tmp, 0o600)
    tmp.replace(path)
    return path


def render_opencode_agent(state: dict[str, object]) -> str:
    """Render the Harr-managed OpenCode subagent profile (~/.config/opencode/agents/asa-architect.md)."""
    return (
        "---\n"
        "name: asa-architect\n"
        'description: "Harr persistent architect for material decisions, bounded explicit analysis, and routed user dialogue."\n'
        "mode: subagent\n"
        f"model: {json.dumps(str(state['opencode_model']))}\n"
        "permissions:\n"
        "  - action: \"*\"\n"
        "    resource: \"*\"\n"
        "    effect: deny\n"
        "  - action: read\n"
        "    resource: \"*\"\n"
        "    effect: allow\n"
        "---\n"
        "\n"
        f"{OPENCODE_AGENT_MARKER}\n"
        "\n"
        f"{ROLE_INSTRUCTIONS_OPENCODE}"
    )


def remove_managed_opencode_agent() -> bool:
    path = opencode_agent_path()
    if not path.exists():
        return False
    if OPENCODE_AGENT_MARKER in path.read_text(encoding="utf-8", errors="replace"):
        path.unlink()
        return True
    return False


def apply_opencode_agent(state: dict[str, object] | None = None, *, force: bool = False) -> Path:
    state = state or load_state()
    path = opencode_agent_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and not force:
        if OPENCODE_AGENT_MARKER not in path.read_text(encoding="utf-8", errors="replace"):
            raise SystemExit(f"refusing to overwrite non-Harr Asa agent: {path}")
    tmp = path.with_suffix(".md.tmp")
    tmp.write_text(render_opencode_agent(state), encoding="utf-8")
    os.chmod(tmp, 0o600)
    tmp.replace(path)
    return path


def sync_role(state: dict[str, object] | None = None, *, force: bool = False) -> Path | None:
    state = state or load_state()
    enabled = bool(state["enabled"])
    path = apply_role(state, force=force) if enabled else None
    if not enabled:
        remove_managed_role()
    if enabled:
        apply_zcode_workflow(state, force=force)
        apply_zcode_agent(state, force=force)
        apply_opencode_agent(state, force=force)
        apply_dispatch_model(state)
    else:
        remove_managed_zcode_workflow()
        remove_managed_zcode_agent()
        remove_managed_opencode_agent()
        remove_dispatch_model()
    return path


def print_models(state: dict[str, object]) -> int:
    catalog = load_model_catalog()
    entries = available_models(state, catalog)
    chat = current_chat_model()
    history = set(recent_models(state))
    asa_provider, asa_model = split_model(str(state["zcode_model"]))
    if chat:
        print(f"Current chat model: {chat[0]}/{chat[1]}")
    else:
        print("Current chat model: unknown")
    thought = ZCODE_THOUGHT_LEVELS.get(str(state["effort"]), "max")
    print(f"Asa ZCode model: {state['zcode_model']} (effort {state['effort']} -> thoughtLevel {thought})")
    print(f"Asa OpenCode model: {state['opencode_model']}")
    print("Available models:")
    if not entries:
        print("  (none discovered)")
        return 0
    for provider_id, model_id, name in entries:
        full = f"{provider_id}/{model_id}"
        markers: list[str] = []
        is_asa = asa_provider == provider_id and asa_model == model_id
        if chat and (provider_id, model_id) == chat:
            markers.append("current chat")
        if is_asa:
            markers.append("Asa")
        elif full in history:
            markers.append("recent Asa")
        label = full if name == provider_id else f"{full} ({name})"
        suffix = f" [{', '.join(markers)}]" if markers else ""
        print(f"  {label}{suffix}")
    return 0


def print_model(state: dict[str, object]) -> int:
    thought = ZCODE_THOUGHT_LEVELS.get(str(state["effort"]), "max")
    print(f"Asa ZCode model: {state['zcode_model']}")
    print(f"Asa OpenCode model: {state['opencode_model']}")
    print(f"Asa effort: {state['effort']} (thoughtLevel: {thought})")
    chat = current_chat_model()
    if chat:
        print(f"Current chat model: {chat[0]}/{chat[1]}")
    provider = current_provider(state)
    if provider:
        print(f"Current provider: {provider}")
    print("Usage: harr agents asa model [--provider PROVIDER] [--effort EFFORT] MODEL_QUERY")
    print("List models: harr agents asa models")
    return 0


def set_model(
    state: dict[str, object],
    query: str,
    *,
    provider: str | None = None,
    effort: str | None = None,
    force: bool = False,
) -> int:
    old = str(state["zcode_model"])
    old_effort = str(state["effort"])
    resolved = resolve_model_query(query, state, provider=provider)
    state["zcode_model"] = resolved
    if effort:
        state["effort"] = effort
    if old != resolved:
        history = [old] + [item for item in recent_models(state) if item not in {old, resolved}]
        state["recent_zcode_models"] = history[:MODEL_HISTORY_LIMIT]
    save_state(state)
    path = sync_role(state, force=force)
    if old != resolved:
        print(f"Asa ZCode model switched: {old} -> {resolved}")
    else:
        print(f"Asa ZCode model unchanged: {resolved}")
    if old_effort != str(state["effort"]):
        print(f"Asa effort switched: {old_effort} -> {state['effort']}")
    print(f"Asa configured: model={state['model']} effort={state['effort']} zcode_model={state['zcode_model']} opencode_model={state['opencode_model']}")
    if path:
        print(
            f"ZCode agent: {zcode_agent_path()} "
            "(restart the ZCode session to refresh the cached asa-architect model)"
        )
        print(f"ZCode workflow: {zcode_workflow_path()}")
        print(f"ZCode dispatch pin: {dispatch_model(state)} {dispatch_model_path()}")
        print(f"OpenCode agent: {opencode_agent_path()}")
    else:
        print("Orchestration disabled; Asa artifacts not installed")
    return 0


def print_status(state: dict[str, object]) -> None:
    path = role_path()
    managed = False
    if path.exists():
        first = path.read_text(encoding="utf-8", errors="replace").splitlines()[:1]
        managed = bool(first and first[0] == MARKER)
    print(f"Orchestration: {'enabled' if state['enabled'] else 'disabled'}")
    print(f"Asa model: {state['model']}")
    print(f"Asa effort: {state['effort']}")
    print(f"Asa OpenCode model: {state['opencode_model']}")
    print(f"Codex role: {'managed' if managed else ('external' if path.exists() else 'missing')} {path}")
    zpath = zcode_workflow_path()
    zmanaged = False
    if zpath.exists():
        zmanaged = ZCODE_MARKER in zpath.read_text(encoding="utf-8", errors="replace")
    print(f"ZCode workflow: {'managed' if zmanaged else ('external' if zpath.exists() else 'missing')} {zpath}")
    apath = zcode_agent_path()
    amanaged = False
    if apath.exists():
        amanaged = ZCODE_AGENT_MARKER in apath.read_text(encoding="utf-8", errors="replace")
    print(f"ZCode agent: {'managed' if amanaged else ('external' if apath.exists() else 'missing')} {apath}")
    print(f"ZCode dispatch pin: {dispatch_model(state)} {dispatch_model_path()}")
    opath = opencode_agent_path()
    omanaged = False
    if opath.exists():
        omanaged = OPENCODE_AGENT_MARKER in opath.read_text(encoding="utf-8", errors="replace")
    print(f"OpenCode agent: {'managed' if omanaged else ('external' if opath.exists() else 'missing')} {opath}")


def main() -> int:
    parser = argparse.ArgumentParser(prog="harr agents")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status")
    sub.add_parser("enabled")
    sub.add_parser("enable")
    sub.add_parser("disable")
    configure = sub.add_parser("configure")
    configure.add_argument("--model")
    configure.add_argument("--zcode-model")
    configure.add_argument("--opencode-model")
    configure.add_argument("--effort", choices=sorted(VALID_EFFORTS))
    configure.add_argument("--force", action="store_true", help=argparse.SUPPRESS)
    sub.add_parser("models")
    model = sub.add_parser("model")
    model.add_argument("--provider")
    model.add_argument("--effort", choices=sorted(VALID_EFFORTS))
    model.add_argument("--force", action="store_true", help=argparse.SUPPRESS)
    model.add_argument("query", nargs="?")
    sync = sub.add_parser("sync")
    sync.add_argument("--force", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()

    state = load_state()
    if args.command == "enabled":
        return 0 if state["enabled"] else 1

    if args.command == "models":
        return print_models(state)

    if args.command == "model":
        if not args.query:
            return print_model(state)
        return set_model(
            state, args.query, provider=args.provider, effort=args.effort, force=args.force
        )

    if args.command in {"enable", "disable"}:
        state["enabled"] = args.command == "enable"
        save_state(state)
        print(f"Orchestration: {'enabled' if state['enabled'] else 'disabled'}")
        return 0

    if args.command == "configure":
        if args.model:
            state["model"] = args.model.strip()
        if args.zcode_model:
            state["zcode_model"] = args.zcode_model.strip()
        if args.opencode_model:
            state["opencode_model"] = validate_opencode_model(args.opencode_model)
        if args.effort:
            state["effort"] = args.effort
        if not state["model"]:
            raise SystemExit("model cannot be blank")
        if not state["zcode_model"]:
            raise SystemExit("ZCode model cannot be blank")
        save_state(state)
        path = sync_role(state, force=args.force)
        print(f"Asa configured: model={state['model']} effort={state['effort']} zcode_model={state['zcode_model']} opencode_model={state['opencode_model']}")
        if path:
            print(f"Codex role: {path}")
            print(f"OpenCode agent: {opencode_agent_path()}")
        else:
            print("Orchestration disabled; Asa role not installed")
        return 0

    if args.command == "sync":
        path = sync_role(state, force=args.force)
        if path:
            print(f"Asa role applied: {path}")
        else:
            print("Orchestration disabled; Harr-managed Asa role absent")
        return 0

    print_status(state)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
