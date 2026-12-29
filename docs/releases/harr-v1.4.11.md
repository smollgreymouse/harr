# Harr 1.4.11

Флип OpenCode-интеграции на нативное управление корнями (шаг D решения Асы): источник истины — нативное состояние корней сессии форка OpenCode, стор Harr Workspace — его зеркало. Харр больше не инжектирует References в хост.

- Режим моста `nativeBridge: "write"` (теперь дефолт managed-опций): pending-дифф нативных путей выгоняется штатным CLI — спавн `harr workspace sync <primary> <paths...>` (бинарь из опции `harrBin`, cwd = primary), после чего стор перечитывается для верификации. Успешные пути уходят в WAL-историю `applied`; провалы остаются в `pending` с диагностикой `bridge.flush-error`/`bridge.flush-verify-failed` и ретраятся на следующем триггере (poll/событие/refresh).
- Вывод инжекта: в write-режиме reference-sync работает с `inject: false` — без `ctx.reference.transform/reload`, без fs.watch стора; ownership-журнал отзывается один раз (`references.withdrawn`); allowlist/снапшот строятся из стора и собственных References хоста.
- Политика: блок `harr-host:opencode` переписан — мост зеркалит нативные корни автоматически; внешний `git worktree` (включая `harr git worktree add`) авторизуется на следующем цикле моста (ожидание ≤~35с) с подтверждением через `workspace_get`; ручной `workspace_sync` остался fallback'ом для стокового OpenCode без бриджа. Блоки codex/zcode не тронуты.
- Конфиг: `DEFAULT_PLUGIN_OPTIONS.nativeBridge = "write"`, валидация `observe|write|disabled`, `harrBin` подставляется из `which harr` (override `HARR_CLI_COMMAND`).
- RPC: enum режима `workspace.refresh` дополнен `write`; README описывает три режима.

Тесты: tests/opencode-workspace-plugin — 23/23 (write-flush + verify + applied, цепочка ретраев, inject=false с отзывом журнала); tests/opencode-config-plugin.py обновлён под новые дефолты; policy-render smoke (opencode перевёрнут, codex/zcode нетронуты, иглы clean-harness целы).

Встроенный LeanCTX остаётся закреплённым на `harr-v3.11.0-unified.17`.
