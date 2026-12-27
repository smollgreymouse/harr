# Harr 1.4.6

Хотфикс observe-моста OpenCode (1.4.5): мост падал до записи WAL — в живой сессии не появлялся `*.bridge-wal.json` и `bridge.observed`, диагностика отдавала `bridge.session-list-error: "{} is not iterable"`. Три дефекта, все до записи:

- `server/index.js` создавал мост без зависимости `canonicalize` — первый же reconcile падал с TypeError до WAL и снимка; теперь у моста есть встроенный дефолт `canonicalPath`, а `index.js` передаёт его явно.
- `session.list()` и `worktree.list()` отвечают обёрнутыми формами, а не голыми массивами — добавлена нормализация `{data}`/`{sessions}`/`{worktrees}`/массив с фильтрацией мусорных записей.
- Исключения `applyState` больше не всплывают в setup плагина: `refresh()` деградирует в `unavailable` + диагностику `bridge.apply-error`, следующий триггер восстанавливает полный поток.

Тесты: tests/opencode-workspace-plugin — 17/17 (новый регрессионный сьют покрывает все три дефекта: дефолтный canonicalize + обёрнутые формы + восстановление после сбоя).

Встроенный LeanCTX остаётся закреплённым на `harr-v3.11.0-unified.16`.
