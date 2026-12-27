# Harr 1.4.5

Интеграция OpenCode переведена на нативную поддержку мультирут/ворктри форка (архитектурное решение Асы, инверсия потока: источник истины о путях — нативное состояние корней сессии OpenCode, harr подписывается на него и наполняет авторизацию LeanCTX из него). Шаг 1 миграции — observe-only мост в плагине opencode-workspace-plugin: плагин наблюдает нативный стейт через SDK форка (reference.list, session.list, worktree.list по projectID; события session.root_selection.updated, reference.updated, worktree.updated, worktree.resolved с debounce-фастпасом; poll 30с как бэкстоп для внешних git-ворктри), канонизирует пути и записывает дифф против стора в отдельный WAL-сайдкар. Стор Workspace плагином не пишется — остаётся источником LeanCTX-авторизации с add-only семантикой.

Новый read-only RPC-метод `workspace.refresh`: полный reconcile + снимок канонических путей и pending-диффа; после внешнего `git worktree add` это шаг «refresh + verify» (в будущем заменит ручную регистрацию для OpenCode; до флипа write-режима ручная регистрация обязательна). Новая опция плагина `nativeBridge` — `observe` (по умолчанию) / `disabled` (откат).

Правило регистрации ворктри в tool-routing политике разделено на пер-агентные блоки: общий блок codex,opencode разбит на два независимых (будущий флип OpenCode на workspace.refresh не затронет codex); zcode-блок (ручной `harr workspace sync` через native Bash) без изменений.

Тесты: tests/opencode-workspace-plugin — 16/16 (4 новых сьюта моста: наблюдение/WAL/diff-гейт, событийный фастпас + fail-closed + abort, RPC workspace.refresh, чистые хелперы); tests/opencode-config-plugin.py обновлён под новую дефолтную опцию.

Встроенный LeanCTX остаётся закреплённым на `harr-v3.11.0-unified.16`.
