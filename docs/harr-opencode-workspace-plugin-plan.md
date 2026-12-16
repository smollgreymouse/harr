# План: Harr Workspace → OpenCode 2 multi-root plugin (ядро + будущая GUI)

Статус: **Phase 0–4 и полный Harr/LeanCTX multi-root harness проверены изолированно (2026-12-16); ревью Асой учтено**. Unit-тесты ядра/сервера, config/install-тесты, `tests/clean-harness.sh` и изолированная интеграционная проверка OpenCode 2.2.0 прошли: реальный `harr workspace sync/add/remove --expected-revision` store, watcher/hot reload, `<system-update>` в существующей сессии, symlink/Unicode/space, native read/glob/grep/edit/write, Plan, Review/diff отсутствие extra-правок, две Location, strict-mode hook (включая разделение Location), static `deny *` + exact allow. Дополнительно выполнен изолированный прогон на реальном multi-root проекте `performance-dsp` с копией его реального store (7 дополнительных проектов): native read/glob/grep и Plan-read по реальным соседним проектам, watcher hot-add временного root и edit/write в нём; реальные файлы проектов не изменялись. Полный Harr/LeanCTX synthetic multi-root: `harr-workspace` control MCP (`workspace_get/sync/owner_*` по extra root), `harr git -C extra`, LeanCTX `ctx_workspace_get/list/diagnose`, `ctx_shell` cwd extra + git/read, `ctx_tools` CodeGraph (primary и extra через `projectPath`, после `codegraph init`), `ctx_call ctx_search` и common-profile `ctx_read/search/glob` по extra root, блокировка forbidden path, live-add extra root; в OpenCode 2.2.0 через `execute` подтверждены вызовы `lean-ctx` MCP (`ctx_tools`, `ctx_shell`, `ctx_workspace_get`) и `harr-workspace` MCP. CodeGraph MCP является query-only (`codegraph_explore`), поэтому `codegraph` добавлен в rendered `shell_allowlist_extra`; рецепт `ctx_shell` (`cwd=<extra root>`, `codegraph init`) и запрос через `ctx_tools` с `projectPath` закреплены в `harr-workspace`/`codegraph` skill и README; проверено изолированным `ctx_shell codegraph init`. Реальные сетевые модели не проверены: изолированный free-route упёрся в лимит, а `opencode-go` route недоступен в изолированном HOME без рабочего провайдера.  
База: ветка `codex/release-1.1.0`, HEAD `b9b5871` (на момент проверок; line anchors ниже — по этому HEAD; обязательная сверка anchors — Phase 0)  
Область: Linux, существующая архитектура Harr; Codex/ZCode/LeanCTX сохраняют текущие контракты.

## 1. Цель и границы

### 1.1. Цель текущего PR

Реализовать поддержку нескольких рабочих корней OpenCode 2 через штатный механизм **References**, используя существующий Harr Workspace как единственный источник истины:

- открытый OpenCode-проект (Location) с primary-корнем Harr получает References на все дополнительные configured-корни Workspace;
- добавление/удаление корня через Harr Workspace CLI/MCP отражается в References без перезапуска OpenCode и без переписывания глобального `opencode.json(c)` при каждом изменении;
- пользовательские References, плагины, настройки и ограничения агентов сохраняются;
- в этом PR сразу закладываются: чистое transport-agnostic ядро, тонкий OpenCode server adapter, read-only RPC-контракт v1 и структура пакета под будущую GUI-часть OpenCode Desktop.

### 1.2. Явные не-цели текущего PR

- **GUI-панель для OpenCode не реализуется в этом PR.** Сейчас Workspace UI существует только для Codex (`common/mcp/workspace_app/` через `common/hosts/codex-config.py`). Для OpenCode в этом PR пользовательские пути: CLI `harr workspace ...` и MCP `harr-workspace` (`workspace_get`/`workspace_sync`/owner tools). В README/планах нельзя называть Workspace UI существующей возможностью OpenCode.
- Не добавляем write-операции в plugin RPC. Мутации Workspace остаются за `harr workspace` CLI / `workspace-admin` CAS.
- Не меняем LeanCTX-authority, MCP-контракты `harr-workspace` и Codex MCP App.
- Не обещаем единый multi-root git diff/status/LSP/Review: проверено, что OpenCode Review/diff API видят только primary Git-репозиторий.
- Не полагаемся на MCP Apps в OpenCode: поддержка не подтверждена; будущая GUI OpenCode — официальный GUI plugin + RPC.

### 1.3. Проверенная фактическая база

Проверки выполнялись на изолированных HOME/XDG с временными проектами и локальным mock OpenAI-compatible provider, без изменений репозитория:

- Установленный CLI: `opencode --version` = `v2.2.0`; установленный OpenCode Desktop CLI: `~/.config/ai.opencode.desktop/cli/2.5.1-x64/opencode-cli` = `v2.5.1`.
- В v2.2.0 server plugin загружается глобальным `plugins: ["/abs/plugin-dir"]`; `ctx.reference` имеет ровно `list`, `transform`, `reload`; `ctx.permission` — `hook`, `list`, `get`, `reply`, `assert` (transform отсутствует); `ctx.rpc` — `register`; dynamic `import("@opencode/plugin/rpc")` в server plugin резолвится и экспортирует `Rpc`; `@opencode/plugin/gui` в server plugin не резолвится (GUI SDK — только Desktop-часть).
- `ctx.reference.list()` возвращает `{location:{directory}, data:[{name,path,description?,source:{type:"local",path}}]}`; `editor.list()` внутри transform возвращает массив `[name, source]` и **не видит** статические config-references; static config-reference с тем же именем выигрывает у добавления плагина; cleanup/dispose плагина сохраняет static user References.
- Один OpenCode server обслуживает несколько Location; у каждого Location свой plugin instance и свой reference-состояние (подтверждено на projA/projB). Есть гонка готовности: первый запрос к только что поднятой Location может вернуть `data:[]` до завершения async `setup`.
- `fs.watch`/timer → `ctx.reference.reload()` обновляет References без restart; битый state → fail-closed сохраняет последнее валидное состояние. В существующей сессии на следующем prompt приходит `<system-update>` с new/changed/removed References; новые сессии видят актуальный `<available_references>` (только при наличии `description`).
- Permissions: при дефолтном `external_directory=allow` нативные `read/glob/grep/edit/write` работают и на Reference, и на постороннем каталоге; References не дают и не ограничивают права. `external_directory * deny` блокирует и Reference-путь; `deny *` + точный `allow /root/*` работает; Plan edit-ограничения сохраняются; `ctx.permission.hook("evaluate", ...)` может менять effect для allow/ask, но явный configured `deny` финален и hook не вызывается.
- В OpenCode CLI v2.2.0 `ctx.rpc.register` доступен; в Desktop CLI 2.5.1 в бинаре присутствуют строки `gui-experimental`, `@opencode/plugin/rpc`, `rpc.register`, `MCP App`, `_meta.ui`, `ui/resourceUri`. Реальная загрузка GUI-плагина в Desktop не проверялась.
- `GET /api/session/{id}/diff` и `GET /api/vcs/diff?mode=working` / `vcs/status` показывают только изменения primary Git-репозитория; `edit`/`write` в extra-корне в diff/Review не попадают.

## 2. Архитектура

### 2.1. Источник истины и границы

Источник истины — существующий revisioned Harr Workspace store (`$XDG_CONFIG_HOME/harr/workspaces/<digest>.json`, `digest = sha256(canonical primary)[:24]`, см. `common/mcp/manager.py:447-460`). Мутации store — только через существующий `harr workspace`/`workspace-admin` CAS; plugin никогда не пишет store и не вызывает `harr workspace show` (он может создать/reconcile store, см. `ensure_workspace_store` и `workspace_command`).

Plugin работает только для Location, чей canonical primary совпадает с primary выбранного store. Для остальных Location — no-op. Primary остаётся основным проектом OpenCode; дополнительные configured roots из `additional` становятся локальными References.

### 2.2. Слои пакета `common/hosts/opencode-workspace-plugin/`

```text
common/hosts/opencode-workspace-plugin/
  package.json              # name: "harr-workspace" (стабильная идентичность); exports "." + "./rpc"
  core/                     # transport-agnostic, без импортов OpenCode
    identity.js             # canonical project → digest → store path; XDG resolver
    store-reader.js         # read-only JSON, fail-closed, schema check
    snapshot.js             # WorkspaceSnapshot DTO, canonical paths, states
    aliases.js              # deterministic alias derivation/sanitization/hash fallback
    ownership.js            # sidecar journal, atomic write, schema version
    reconcile.js            # pure snapshot + merged refs + journal → actions
    permissions.js          # pure strict-mode decision (allowlist + event → decision); без OpenCode
    diagnostics.js          # LogEvent без секретов/содержимого
  server/
    index.js                # Plugin.define(server): setup(ctx), adapter OpenCode→core
    references.js           # ctx.reference transform/list/reload adapter + watcher
    permissions.js          # тонкая guarded-обвязка ctx.permission.hook; вызывает core/permissions
    rpc.js                  # guarded ctx.rpc.register(HarrWorkspace, ...)
  rpc/
    index.js                # Rpc.define (id: "harr-workspace") + DTO JSON schemas
    README.md               # контракт v1, live-only/all-Location, mutation CAS rule, id uniqueness
  # future (не в этом PR): gui-experimental/ — prebuilt CJS bundle
```

`package.json` exports в этом PR: `"." -> "./server/index.js"`, `"./rpc" -> "./rpc/index.js"`. `name: "harr-workspace"` не менять в будущем — это стабильная идентичность пакета (резолв через `name`+`exports`). `./tui` part не планируется. Внутренние импорты server-части — относительными путями. Будущий `./gui-experimental` добавляется отдельным export/bundle без изменения `core/` и `server/` логики; prebuilt CJS-бандл коммитится в tree при релизе (install = file copy без node-toolchain).

### 2.3. Инварианты

1. `core/` не содержит импортов OpenCode и не знает про transport; fs/logger/clock/config инжектируются.
2. Plugin никогда не пишет в `$XDG_CONFIG_HOME/harr/` и не вызывает `workspace-admin`/мутации store; только чтение store-файла.
3. Identity gate до любых действий: canonical project → digest → store; нет store/несовпадение primary → no-op.
4. Fail-closed: ошибка чтения/парсинга store не удаляет References и не трактуется как пустой Workspace; удаление Reference — только по валидно прочитанному `additional`.
5. Пользовательские References (включая static config) не удаляются и не перезаписываются; совпадение имени/префикса — не доказательство владения.
6. Все сравнения/dedupe путей — по canonical realpath.
7. Sidecar ownership — единственный источник «мы это создавали»; атомарная запись tmp+rename; schemaVersion.
8. RPC v1 только read-only; будущие мутации обязаны идти через `harr workspace ... --expected-revision` CAS.
9. Каждое RPC-сообщение/событие несёт `location`; сервер подставляет только собственный Location; клиенты фильтруют и компенсируют live-only events свежим snapshot.
10. Plugin не управляет permissions по умолчанию; strict mode — opt-in и только ужесточает.
11. `package.json name == "harr-workspace"` — стабильная идентичность пакета; менять только осознанным breaking-решением.
12. Future `./gui-experimental` добавляется без изменения `core/` и `server/` (только export/bundle).

### 2.4. Алгоритм идентификации и reconcile

- Identity: opencode project canonical directory (`ctx.location.project.directory`/`canonical`, fallback `ctx.location.directory`; проверить на подкаталоге/worktree) → resolve → sha256[:24] → `$XDG_CONFIG_HOME/harr/workspaces/<digest>.json`. Проверить parity с Python `Path.resolve()` (`common/mcp/manager.py:457-460`) на симлинках/subdir/worktree (unconfirmed runtime).
- Store read/schema: проверить фактическую форму `additional` по реальному store/фикстурам (в доступном реальном store наблюдалось `additional: [string, ...]`, `id` — UUID, не равный digest filename). Валидировать: JSON object; непустой `id` (workspaceId UUID, записывается в sidecar/снапшот, **не** сравнивается с digest filename); `revision` целое; `primary` — canonical-путь, совпадает с вычисленным primary; `additional` — список canonical-строк. Identity файла = `<digest>.json` + `primary`; mismatch/parse error → fail-closed. Inactive/missing configured roots остаются в списке (без churn; warning в лог/диагностику).
- Desired: для каждого canonical `additional` (dedupe, исключая primary) — References.
- Alias: `harr-ws:<sanitized-basename>-<hash6(canonical path)>`; sanitize запрещённые символы OpenCode alias (`/ \ whitespace backtick comma`; `:` runtime принят); при конфликте — hash lengthening 6→8→10; alias стабилен, фиксируется в sidecar. Обнаружение конфликтов — через внешний `await ctx.reference.list()` (merged static+dynamic) до transform; `editor.list()` внутри transform не видит config-refs.
- Ownership sidecar: `$XDG_STATE_HOME/harr/opencode-refs/<digest>.json`:
  `{schemaVersion, storeId/digest, workspaceId?, revision, managed:[{alias, canonicalPath, state:"managed"|"covered-by-user"}], appliedAt}`.
- Reconcile:
  - pre-check merged refs: если canonical path уже покрыт пользовательским Reference с другим алиасом — не дублировать, пометить `covered-by-user`, чужую запись не трогать;
  - если алиас занят чужой записью — выбрать следующий hash; никогда не перезаписывать static/user запись;
  - добавить/обновить только свои записи через `ctx.reference.transform`;
  - удалить только запись из sidecar, если canonical path исчез из валидного `additional` и merged view всё ещё показывает нашу запись (alias+path); `editor.remove` только для алиасов из sidecar;
  - `reconcile` возвращает `ReconcileActions {added, removed, unchanged, warnings}`; при отсутствии изменений — no-op (short-circuit по revision+content hash).
- Watcher: `fs.watch` каталога store (atomic rename) + fallback timer (`pollIntervalMs`, default 30000; option `strictWorkspaceAccess` default false); событие → перечитать → diff → `ctx.reference.reload()`. Cleanup закрывает watcher/timer и вызывает `registration.dispose()`.

### 2.5. Permissions

- **Default (strictWorkspaceAccess=false):** plugin не регистрирует permission hook и не меняет permissions. README обязан явно описать: References не дают/не ограничивают права; при default `external_directory=allow` посторонние пути доступны; пользователь может настроить статические правила `permissions` (проверено: `deny *` + точный `allow root/*`).
- **Optional strict mode (strictWorkspaceAccess=true, off by default):** чистое правило решения вынесено в `core/permissions.js` (unit-тестируется сразу: allowlist + `event{action,resources,effect,source?}` → `{effect,message}`); `server/permissions.js` — только guarded `ctx.permission.hook("evaluate", ...)`-обвязка, вызывающая pure-функцию:
  - обрабатывать только `action === "external_directory"`; менять только `allow → deny` (+ `event.message`); никогда не повышать `ask`/`deny`;
  - allowlist = canonical primary ∪ canonical пути всех References Location из merged-снапшота `ctx.reference.list()`; после удаления root из store и reload следующий evaluate уже deny;
  - явный configured `deny` до hook не доходит и остаётся финальным; `ask` не обходится; `shell` не покрывается; явные user allow вне References отклоняются по контракту strict mode;
  - **блокер до объявления strict mode включённой фичей:** runtime-проверка скоупа hook по Location (события не должны приходить из чужих Location) и матрица тестов §7.3.
- Регистрация hook guarded; при version API отсутствии — skip + лог.

## 3. RPC v1 (read-only) и задел под GUI

### 3.1. Контракт

`rpc/index.js` через `Rpc.define` (импорт `@opencode/plugin/rpc`) с **`id: "harr-workspace"`** (уникальность id фиксируется в `rpc/README.md`) и JSON Schema для input/output/events. В этом PR регистрируется в server `setup(ctx)` guarded: `if (ctx.rpc?.register) await ctx.rpc.register(...)`, иначе лог и продолжение работы. Схемы/DTO/имена фиксируются в Phase 1 (`rpc/README.md`), реализация регистрации — Phase 3.

**Методы v1 (только чтение):**
- `workspace.getSnapshot()` → `WorkspaceSnapshot` для Location вызывающего (Location определяет серверный adapter, клиент не выбирает чужой Location).
- `workspace.getDiagnostics()` → последние `LogEvent` (отфильтрованные, без содержимого файлов/секретов).

**Событие v1:**
- `workspace.changed` → `{location, storeId?, revision?, added:[], removed:[], error?}` на каждое успешное reconcile-изменение и на fail-closed с error-флагом.

**DTO:**
```text
WorkspaceSnapshot {
  location: string,
  storeId?: string,
  workspaceId?: string,
  revision?: number,
  primary?: string,
  roots: [{canonicalPath, alias?, description, state: "configured"|"missing"|"covered-by-user"}],
  status: "active"|"no-store"|"error",
  error?: string
}
LogEvent {ts, level, code, message, location}
```

Правило будущих мутаций (фиксируется в `rpc/README.md` сейчас): `requestAddRoot`/`requestRemoveRoot` в будущем PR обязаны вызывать `harr workspace add|remove <path> --expected-revision <rev>` (CAS) через Harr control; никогда не писать store напрямую. Плагин не становится новой базой корней.

### 3.2. Будущая GUI-панель (проекция, не реализация)

- Отдельный export `./gui-experimental` (prebuilt CJS bundle, Vite preset `@opencode/plugin/gui/vite`, собирается в CI/релизе; бандл коммитится в tree при релизе, не собирается на машине пользователя). Тот же package/managed `plugins` entry и общие `options`; при падении server part GUI не загружается. `./tui` part не планируется.
- GUI часть OpenCode Desktop: панель/настройки/команды (`Panel`, `SettingsPage`, `Slot`, commands) вызывают `ctx.client.rpc(HarrWorkspace)`.
- Панель получает snapshot для своего Location; подписывается на `workspace.changed`, фильтрует события по `event.location`; live-only события компенсирует свежим `getSnapshot()` при reconnect/старте.
- Add/remove из панели — через будущий mutation RPC → `harr workspace` CAS; после мутации ядро plugin само подхватит store watcher'ом и среконцилит References; GUI не знает про alias/sidecar/reconcile.
- Codex MCP App (`common/mcp/workspace_app/`) и OpenCode GUI — независимые adapters над одним store; общий только доменный контракт, не код/рантайм. MCP Apps в OpenCode не использовать как основу.

## 4. User workflow и документация

### 4.1. Сейчас (текущий PR)

- Установка: `harr hosts apply` / штатная установка (через существующий `common/shell/hosts.sh:19-27`; OpenCode helper).
- Открыть OpenCode в primary-корне Harr (резолв `workspace_root`, `common/mcp/manager.py:417-422`: ближайший `.git`, иначе cwd).
- Добавить корень: `harr workspace add /abs/path` или `harr workspace sync /abs/path` (add-only), либо MCP `harr-workspace::workspace_sync` / Workspace UI Codex (не OpenCode).
- Plugin подхватывает store и обновляет References; в существующей сессии `<system-update>` на следующем prompt, без restart; новый prompt нового/существующего сеанса получает guidance при `description`.
- Удалить: `harr workspace remove /abs/path` (файлы не удаляются; Reference исчезает; strict allowlist обновляется).
- Missing/inactive roots: остаются configured Reference, warning в лог/`harr workspace show`; удаление только явное.
- Конфликт имён: static config-reference выигрывает; plugin выбирает удлинённый hash-алиас; пользовательские записи не удаляются.
- Диагностика: `harr workspace show` (пользователю; plugin не вызывает), `opencode-config.py status`, `$XDG_STATE_HOME/harr/opencode-workspace-plugin.log`.

### 4.2. Skill и README

- `common/skills/harr-workspace/SKILL.md` (и `SKILL.zcode.md` остаётся осознанным variant): обновить раздел для OpenCode — после sync корни становятся References; явно указать текущие CLI/MCP пути, отсутствие OpenCode GUI-панели в этом PR, будущую GUI-цель; не удалять/не менять References вручную; не обещать, что References дают file permissions.
- `README.md`: раздел Workspace/OpenCode: source of truth, permissions/References ограничение, Review/diff ограничение, strict mode, будущая GUI-схема, команды.
- `rpc/README.md`: контракт v1, DTO schemas, live-only/events all-Location, mutation CAS rule, future GUI package requirement.
- Тесты/инструкции установки: не добавлять `.plans` каталог; план хранится в `docs/`.

## 5. Точки привязки к коду проекта

| Область | Файл/функция (HEAD b9b5871) | Что менять/учитывать |
|---|---|---|
| OpenCode config apply/status | `common/hosts/opencode-config.py:42-124` `strip_jsonc/load_active`; `:151-159` `workspace_control_enabled`/`expected_workspace_entry`; `:162-200` `build_harr_config` (вставка managed `plugins` после `config["mcp"] = mcp`, `:198-199`); `:203-214` `apply`; `:217-256` `status`; `:259-267` `main` subcommands | `plugin_dir = Path(__file__).resolve().parent / "opencode-workspace-plugin"` (symlink-safe для package-mode); сохранять shallow-copy/user keys; managed `plugins` (v2 plural) элемент; version probe `subprocess [opencode, --version]` + semver parse, отсутствие/непарсинг → skip entry + status reason; `apply` идемпотентен и удаляет только managed entry при disabled; добавить subcommand `uninstall` (удаляет только managed entry); ошибки разбора не теряют файл; v1/v2 fixtures. |
| OpenCode host apply | `common/shell/hosts.sh:19-27` `cmd_hosts_apply`; `common/shell/agents.sh:148-168` `cmd_agents_harness` enable/disable (`:158,166` вызывают `cmd_hosts_apply`) | Disable/apply вызывают helper; удаляется только managed plugin entry; пользовательские plugins остаются. |
| Установка/распространение | `linux/install.sh:127-146` `install_runtime_files` (source копирует `common/`; package симлинкует `common/`); `linux/files/harr-cli/components.sh:35-50` `install_node_mcp_stack` (npm ставит только MCP-runtime из registry) | В source/package plugin-файлы попадают через `common/`; в npm-only режиме при отсутствии `plugin_dir/package.json` — не прописывать managed entry, `status` показывает skip reason; проверить Windows/macOS пути отдельно (§9). |
| Workspace store/path | `common/mcp/manager.py:447-460` `workspace_store_dir`/`workspace_store_path`; `:463-469` `workspace_admin`; `:621-647` `ensure_workspace_store`; `:1271-1315` `read_workspace_state`/`workspace_warnings`; `:1868-2001` `workspace_command`; `:417-422` `workspace_root` | Plugin читает store по той же формуле, без вызова `show`; не создавать/reconcile store; canonical parity; `additional` configured roots; missing warnings только диагностика. Store filename digest + `primary` — identity; `id` в store — UUID/workspaceId, не сравнивать с digest. |
| Workspace MCP control | `common/mcp/workspace_control/server.py:70-102` `workspace_get`/`validate_sync_paths`/`workspace_sync`; `:105-170` tools; `:262-316` `dispatch` | Контракты не менять; `workspace_sync` остаётся add-only; plugin его не вызывает для чтения. |
| Codex Workspace UI | `common/mcp/workspace_app/server.py:19,75-169`; `common/hosts/codex-config.py:335,588-630`; `README.md:267` | Только Codex MCP App; не переносить в OpenCode; не смешивать с будущей OpenCode GUI. |
| Workspace skill | `common/skills/harr-workspace/SKILL.md`, `SKILL.zcode.md`; `common/shell/agents.sh:69-92` `install_one_skill`, `:273-311` `cmd_agents_apply`, `:316-355` `skill_state`; `common/shell/leanctx.sh:23-37` allow paths | Обновить инструкции для OpenCode; сохранить variant contract/tests `tests/clean-harness.sh:564-616`. |
| Existing OpenCode tests | `tests/clean-harness.sh:69-90` (v1 fixture), `:390-460,600-616` (assertions); `tests/macos-clean-harness.sh:47+`; `tests/windows-clean-harness.ps1:39+` | Добавить проверки managed plugin entry, preservation/uninstall/idempotence; обновить v2 fixtures (`plugins`) при необходимости; не ломать v1 cleanup tests. |
| Workspace tests | `tests/workspace-cli.sh`, `tests/workspace-control-mcp.py`, `tests/workspace-live-update.py`, `tests/workspace-manager.py` (store fixture `:26` + owner store `:308-320`), `tests/workspace-mcp-app/` | Использовать как контрактные образцы store/CAS/primary binding/warnings; проверить форму `additional`; не ломать. |
| Docs | `README.md:225-268` Workspace; `docs/harr-workspace-multiroot-plan.md` (исторический план) | Новый план в `docs/`; обновить README/ссылки; не путать старый план с новым PR. |

## 6. Этапы реализации (рекомендуемый порядок)

### Phase 0 — Сверка anchors и фиксация решений (обязательно до кода)

1. Пересчитать/подтвердить все line anchors таблицы §5 на HEAD `b9b5871` (при расхождении исправить план, не подгонять код).
2. Проверить фактическую форму `additional` в реальном store/фикстурах (`tests/workspace-manager.py` и изолированный store) до написания schema store-reader; подтвердить `additional: string[]`, `id` UUID vs digest filename.
3. Зафиксировать значения по умолчанию: `pollIntervalMs=30000`, `strictWorkspaceAccess=false`, inactive/missing configured roots включаются в References с warning, RPC contract `id: "harr-workspace"`, methods/event names/DTO из §3.1.
4. Зафиксировать путь плагина: `Path(__file__).resolve().parent / "opencode-workspace-plugin"`; путь uninstall/disable (`apply` reconcile + helper subcommand `uninstall`); npm-mode skip-правило.
5. **Требует подтверждения пользователя:** включать ли strict-mode код в этот PR (рекомендация Асы: да — pure decision + guarded hook, default off, с README-пометкой «не включать до проверки scope»; альтернатива — отдельный PR).

### Phase 1 — Core + контракт/скилл (без OpenCode runtime)

1. Создать структуру plugin package `core/` и `rpc/` с DTO/schema-заглушками/контрактом v1; `package.json` exports `.`/`./rpc`; `rpc/README.md` с финальными id/именами/схемами/правилами.
2. Реализовать `core/identity`, `store-reader`, `snapshot`, `aliases`, `ownership`, `reconcile`, `permissions` (pure strict decision), `diagnostics` с инъекцией зависимостей.
3. Unit-тесты core без OpenCode: `node --test` в `tests/opencode-workspace-plugin/` + shell-wrapper `tests/opencode-workspace-plugin.sh` с graceful skip при отсутствии `node`.
4. Обновить `common/skills/harr-workspace/SKILL.md` (OpenCode workflow; явно без UI) и черновой README/contract README; проверить `agents.sh` установку скилла.
5. Acceptance: core tests зелёные; DTO-схемы валидированы; contract README фиксирует финальные имена/опции; skill tests/clean-harness согласованы; никаких изменений в runtime OpenCode пока.

### Phase 2 — Server adapter + Harr install/status

1. `server/index.js`/`references.js`: setup(ctx), identity gate, transform, watcher/timer, cleanup, guarded RPC registration.
2. `server/permissions.js`: тонкая guarded-обвязка над `core/permissions.js`; strict mode default off; hook включается опцией `strictWorkspaceAccess`; README-пометка о непроверенном scope; runtime-матрица §7.3 — гейт перед объявлением активным.
3. `common/hosts/opencode-config.py`: managed `plugins` element с `plugin_dir`; `apply` reconcile/idempotent/disable-removal; new `uninstall` subcommand; `status()` checks package/entry/rpc export/version probe/skip reasons; version probe `opencode --version` + semver parse; npm/missing-plugin-dir skip; preserve user entries/config; tests.
4. Update README/skill/docs; acceptance: clean-harness apply/idempotent/preserve/uninstall passes; status reports managed/skipped reasons; no changes when plugin unavailable/unsupported; реальная минимальная загрузка плагина в OpenCode 2.2.0 smoke без ошибок.

### Phase 3 — Read-only RPC v1 + future GUI seam

1. `rpc/index.js` contract (id `harr-workspace`, методы/события/схемы из Phase 1) + `server/rpc.js` guarded registration; `workspace.getSnapshot`, `workspace.getDiagnostics`, event `workspace.changed` with location; contract README mutation CAS rule.
2. Unit tests on mock ctx; integration test on OpenCode CLI 2.2.0 confirming plugin loads and RPC registration doesn't break references flow; Desktop GUI runtime remains future.
3. Acceptance: DTO schemas validated; no mutations; no config rewrite; future GUI README says implemented vs unconfirmed.

### Phase 4 — Runtime integration checks (OpenCode 2.2.0, explicit permission)

1. Real-store mandatory scenario: изолированный XDG, store создаётся через `harr workspace sync` (не руками), watcher ловит CAS-запись `workspace-admin` (add/remove → `additional`/revision), plugin обновляет References; real isolated project + extra roots + symlink/Unicode/space cases; native tools read/glob/grep/edit/write; fail-closed; two locations isolation; existing session `<system-update>`.
2. Permissions matrix: default allow, explicit deny, deny+narrow allow, Plan read/write; strict mode scope (blocker) and ask/user allow behavior.
3. Acceptance: all documented behavior confirmed; any unconfirmed moved to README limitations.

### Phase 5 — Future GUI PR (not now)

- Add `gui-experimental/` prebuilt CJS bundle built/committed at release, package export, Desktop panel/settings/commands, `ctx.client.rpc(HarrWorkspace)`, event location filter + reconnect snapshot, future mutation RPC via `harr workspace` CAS. Tests listed in §7.4.

## 7. Тестовый план

### 7.1. Core unit (Node `node --test`, без OpenCode)

Запуск: `node --test tests/opencode-workspace-plugin/` (без внешних зависимостей) + wrapper `tests/opencode-workspace-plugin.sh` с graceful skip при отсутствии Node.

- identity/store path parity with Python formula; XDG/XDG_STATE_HOME fallback; symlink/canonical; moved primary mismatch; digest filename vs non-digest UUID `id` (не путать), mismatch primary → fail-closed.
- store reader: valid, missing, malformed JSON, partial read/rename, wrong engine schema; fail-closed preserves last state; `additional` shape.
- alias derivation: same basename different paths hash collision; forbidden chars (`/ \ space backtick comma`; colon accepted runtime); hash 6→8→10; stable across sync.
- reconcile: add/remove/unchanged/duplicates/primary skip/missing/covered-by-user/user collision; no delete without sidecar; deletion only vanished from valid `additional`.
- sidecar: atomic write, schema version, reload/restart recovery.
- strict decision pure function: allow/ask/deny/no-op matrix, never raises effect, user deny not overridden, allowlist from snapshot; diagnostics without secrets.
- DTO/schema validation for WorkspaceSnapshot/ReconcileActions/LogEvent.

### 7.2. Config/install tests (Python/shell)

Existing anchors `tests/clean-harness.sh:69-90` (v1 fixture), `:390-460,600-616` (assertions), `tests/macos-clean-harness.sh:47+`, `tests/windows-clean-harness.ps1:39+`, plus new focused test (suggest `tests/opencode-workspace-plugin.py`):
- apply adds exactly one managed plugins entry, preserves user plugins/objects/providers/permissions/references/mcp;
- repeated apply idempotent; uninstall/disable removes only managed entry; malformed config no file loss; v1/v2 key forms;
- `status` managed/missing/stale/unsupported version/npm-mode skip reason;
- `plugin_dir` resolution path/symlink-safe; missing package dir skip;
- skill install/status preserved (`common/shell/agents.sh`).

### 7.3. Strict mode (before enabling/documenting as active)

1. Two locations: strict on only Harr-location — hook events of other location never pass through our hook.
2. read/glob/grep/edit/write matrix: inside roots allow; outside deny; user config-reference allow; explicit user allow behavior; ask preserved; explicit deny final/no hook.
3. Plan under hook: edit/write outside Plan dir denied, read inside roots allowed.
4. Remove root: immediate deny without restart/reload; strict allowlist excludes removed root.
5. `event.source` semantics for default vs user-configured allow.

### 7.4. Integration with real OpenCode 2.2.0 (only with explicit user permission per project rules)

- **Real Harr store integration (mandatory):** isolated XDG; store создаётся через `harr workspace sync`; `harr workspace add/remove --expected-revision` (`workspace-admin` CAS) меняет store; plugin watcher ловит и обновляет References; проверка canonical/symlink/XDG parity.
- isolated HOME/XDG + mock provider: global `plugins` absolute path; reference add/remove/hot reload; existing session system-update; fail-closed; two locations; missing path; colon alias; static config collision preservation; Plan restrictions.
- permissions: default allow external (document), explicit deny, deny+narrow allow; strict mode scope.
- review/diff limitation: verify extra-root edits absent from session diff/vcs diff/status.
- future GUI PR: Desktop 2.5.1 prebuilt CJS load, panel/settings, options reload, server failure disables GUI, `client.rpc`, `workspace.changed` location filtering with two projects, live-only reconnect snapshot, mutation CAS via `harr workspace`.

## 8. Диагностика

- Plugin log `$XDG_STATE_HOME/harr/opencode-workspace-plugin.log` or state path: `LogEvent` JSON lines with location, store digest/revision, actions (alias/path adds/removes/skip), warnings (missing/inactive root, collision, covered-by-user, fail-closed error); never contents/secrets.
- `common/hosts/opencode-config.py status`: managed plugin entry present/valid, package/entry/rpc export, version probe, skip reason.
- `harr workspace show` remains user diagnostic/control; plugin never invokes it.
- RPC diagnostics method returns bounded LogEvent list filtered to own Location; no file contents.

## 9. Открытые вопросы и unconfirmed

**Блокеры/safety до объявления strict mode:** scope permission hook по Location; `event.source` default vs user allow; strict matrix; shell coverage (не покрывается).

**Проверено в изолированной интеграции (OpenCode 2.2.0):** real Harr store через `harr workspace sync/add/remove --expected-revision`/`workspace-admin`; canonical parity/symlink/Unicode/space; watcher/hot reload; `<system-update>` существующей сессии; native read/glob/grep/edit/write; Plan read/edit; session/vcs diff отсутствие extra-правок; две Location с отдельными store; strict-mode hook (Location-scoped по логам/поведению, allow inside/deny outside, root removal revokes) и static `external_directory * deny` + exact allow.

**Нужно проверить в реализации/интеграции:**
- реальные сетевые модели vs mock: изолированный free-route упёрся в лимит, `opencode-go` route недоступен в изолированном HOME без рабочего провайдера; поведение модели с References не подтверждено;
- минимальная версия OpenCode с `ctx.reference`/`ctx.rpc.register`/`ctx.permission.hook` (runtime проверен только CLI v2.2.0; Desktop 2.5.1 строки без GUI runtime);
- RPC behavior on Desktop: `ctx.client.rpc`, events all-Location/live-only, reconnect; prebuilt CJS bundle в file-copy-install;
- MCP Apps в OpenCode не подтверждены (не опора); web/TUI GUI не подтверждены;
- несколько одновременных сессий/окон одного primary: гонки transform/sidecar (последовательные Location/сессии проверены, конкурентный stress — нет);
- установка/пути plugin на Windows/macOS (формат absolute path в `plugins`, copy vs symlink) — Linux подтверждён, другие ОС не проверены;
- перезагрузка/применение `apply` при уже запущенном OpenCode (config watch/reload plugin) — не проверено.

**Решения, зафиксированные в Phase 0 (не открытые):** `pollIntervalMs=30000`; `strictWorkspaceAccess=false` default; inactive/missing configured roots включаются в References с warning; RPC `id: "harr-workspace"`, methods `workspace.getSnapshot`/`workspace.getDiagnostics`, event `workspace.changed`; `plugin_dir` resolver и uninstall/disable путь.

**Открытый вопрос, требующий подтверждения пользователя:** strict-mode код уже включён в этот PR по умолчанию выключенным (`strictWorkspaceAccess=false`) и проверен в изолированной матрице; остаётся решение, считать ли strict mode поддерживаемой пользовательской опцией в этом релизе или оставить experimental-пометку до Desktop/GUI-проверок.

## 10. Definition of Done (текущий PR без GUI)

- Phase 0 anchors проверены; core выделен и покрыт unit-тестами (`node --test`); `server/` тонкий; `./rpc` read-only контракт и guarded регистрация; пакет exports/установка идемпотентны; `plugin_dir`/uninstall/disable/version probe работают.
- OpenCode получает References только для своего primary store; пользовательские References/config/permissions/plugins сохраняются; hot reload/fail-closed/removal работают; real-store сценарий через `harr workspace sync`/CAS подтверждён (с явного разрешения); Codex/ZCode/LeanCTX не затронуты.
- Permissions по умолчанию не изменены; strict mode opt-in и не объявляется активным до прохождения scope/matrix проверок; pure decision покрыт unit-тестами.
- README/skill/rpc README отражают реальность: UI только Codex, OpenCode CLI/MCP, GUI — будущая цель; Review/diff ограничение; permissions/References ограничение.
- Runtime-проверки с OpenCode 2.2.0 выполнены с явного разрешения; невыполнимые/непроверенные пункты честно перечислены в README/открытых вопросах.
