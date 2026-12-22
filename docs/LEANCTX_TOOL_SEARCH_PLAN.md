# План: метрики и обратная связь для `ctx_tools find` (форк lean-ctx unified.13)

Финальная консолидация Асы (архитектора, 20.12.2026) + решения пользователя + замеры root.
База: **форк `smollgreymouse/lean-ctx` = `harr-v3.11.0-unified.13`**, чекаут `/home/nmkartsev/Projects/harr/_leanctx_fix` (рабочая ветка — от `feat/metering-session-tokens`). Апстрим **не втягивается** (решение пользователя). Хост-часть: `/home/nmkartsev/Projects/harr` (master).
Пути `rust/…` — от `/home/nmkartsev/Projects/harr/_leanctx_fix/rust/`. Якоря строк сверены с кодом 20.12.2026.

---

## 1. Зачем, как и что ожидаем (пояснение)

**Зачем.** Каталог гейтвея — 397 тулов на 8 серверов (gitlab 216, grafana 88, jira 61…), а `find` показывает 3 карточки (`top_n = 3` в managed-конфиге). Поиск — эфемерный BM25 по чужим downstream-описаниям: тул допускается по одному общему токену («path» в `verify_namespace`), snake_case-имена не режутся на слова («create_merge_request» — один токен, поиск «по глаголу и объекту» из политики мимо), отсечки шума нет, score модели не виден. Поверхность хоста усугубляет: downstream-тулы недостижимы иначе, чем через `find`, значит лексический промах = неверное направление всей работы. Правило политики «refresh и повторить тот же запрос» лексический промах не лечит — тот же запрос по тому же каталогу даёт тот же шум. Живой случай 20.12: «codegraph pin index repository path status» вернул нужный `codegraph::codegraph_explore` вперемешку с `gitlab::verify_namespace` и `grafana::search_dashboards`.

**Как.** Четыре механизма поверх лексического скелета (без замены BM25):
1. **надбавка за части имени тула** в запросе (детерминированная лексика) — чинит «глагол + объект» сразу и у всех;
2. **курируемые ключи поиска** (главный носитель улучшения) — ограниченная надбавка за совпадение, приём ключа только через `check`;
3. **семантическая надбавка** по эмбеддингам текстов тулов — покрывает класс «не найден», работает на новых формулировках;
4. **отсечка шума** после replay.

Обратная связь — **ручная, через mimir**: след `find`/`call` пишется пассивно (0 токенов модели), по явному запросу пользователя mimir считает метрики, относит промахи к 4 классам, предлагает ключи, проверяет их и правит файл ключей. Автоматических ритуалов нет.

**Что ожидаем.**
- Промах вида 20.12 ловится ключом `codegraph` (первый кейс suit) и частями имён — без переформулировок.
- Доля цепочек «find → ещё find → call» и refresh-после-find падает; взятый handle стабильно на позиции 1; «не найден» закрывается семантикой.
- Базовая линия T1–T3 появляется с первой фазы (сейчас след нигде не пишется; в host-логах за весь horizon — одна цепочка find→call).
- Стартовые цели (пересматриваются по replay, база n=1): refresh-после-find < 5% цепочек, win-с-первого ≥ 60%, медианная позиция взятого = 1.
- Цена (замерено): движок ≈ +160 МБ RSS на процесс (CLI 25 МБ → 190 МБ с MiniLM), векторы ≈ 0,55 МБ на 397 тулов; худший случай 7 процессов ≈ 1,1 ГБ при ~11 ГБ свободных → **семантика включается во всех профилях**.

---

## 2. Решения пользователя и статус

| Решение | Значение |
|---|---|
| База | форк unified.13; апстрим не втягивать |
| Выдача `find` | менять; `top_n = 3` до replay |
| ORT ≥ 1.24 | ставить, «если влезет» — влезло |
| Host-логи | прочитаны все 3 файла |
| AGENTS.md / шаблон политики | **не менять** (исключено из проекта) |
| Артефакт-файлы ключей | создавать |
| Обратная связь | mimir-ритуал по запросу |
| Вне проекта | `ctx_discover_tools` и собственные тулы lean-ctx |
| `trail_query` | **`full`** — полный текст запросов хранится в следе (решено 20.12) |
| Legacy | **живёт одновременно с новым**: v2 — надстройка над legacy-скелетом; чистый legacy-режим постоянен (решено 20.12) |

**Сделано 20.12 (root):** ORT 1.32.0 user-level в `~/.local/lib/python3.13/site-packages/onnxruntime/capi/` (34 МБ; PEP 668 обойдён `pip download` + распаковка wheel); `embeddings_reindex` — 23 факта, 6,9 с, index_entries=23 (файл 31 КБ); рецепты в память: `gotcha/tool-search-codegraph-explore`, `procedure/fix-leanctx-embeddings-ort-lib`, `diagnostics/why-knowledge-embeddings-empty-leanctx`. Синтаксис CLI: `lean-ctx call <tool> --project-root <path> --json '<json>'`.

---

## 3. Ранжир

**Аддитивность доведена до очков (поправка Асы):** текст чанка и BM25 в **обоих** режимах остаются как в unified.13 — закидывать части имени и ключи в текст чанка нельзя, это меняет idf и среднюю длину документа для всех тулов, то есть меняет legacy-очки. Новое — отдельные надбавки в `shortlist`:

```
lexical = BM25(текст unified.13) + структурный буст   — не меняется никогда
name    = 6 · доля частей имени тула в запросе (от 0.5)
key     = 16 при непрерывном вхождении ключа, иначе 8 · доля токенов лучшего ключа
sem     = 8 · max(cos(q, e(t)), 0)                    — только при полном покрытии векторами
score   = lexical + name + key + sem                  — сумма надбавок 30 < 32
```

- **Текст эмбеддинга свой** (не BM25-чанк): части имени, описание, ключи.
- **Части имени:** `create_merge_request` учитывается и как «create merge request»; части короче 2 символов отбрасываются.
- **Нормализация ключа:** lower-case, разрез по не-буквенно-цифровому; засчитывается один лучший ключ, надбавки не суммируются.
- **Закрепление точного имени:** тул, чьё bare-имя является термином запроса (правило +32), встаёт первым **отдельным правилом сортировки**; сумма новых надбавок (30) < 32.
- **Отсечка:** после сортировки отбрасываются тулы со score < `min_relative_score` × score первого; закреплённые не отбрасываются; по умолчанию выкл (при 3 карточках может оставить одну).
- **`legacy = true`** — дефолт в коде и в шаблоне: возвращает код и результат unified.13 дословно; новый режим включается только явной конфигурацией.
- **Наслоение, не замена (решение пользователя):** v2 строго аддитивен к legacy-скелету; чистый legacy-режим — постоянный first-class режим (не deprecated): побайтно равен unified.13, A/B-база каждой валидации и мгновенный откат флипом конфига без рестарта процессов.
- **`render_cards`** (`core/mcp_catalog/mod.rs:144-185`) не меняется — score не печатается.

## 4. Ключи

- Формат: до 8 ключей на handle, каждый до 6 токенов.
- **Статические запреты:** ключ отбрасывается при загрузке, если его нормализованная последовательность совпадает с именем другого тула; отброшенные видны в `status`.
- **Общие имена:** если bare-имя есть у тулов разных серверов — ключ включает имя сервера.
- **Сироты** (handle нет в каталоге) — игнорируются, перечисляются в `stats`.
- Формулировки — как их писал агент, en + ru.
- Ключи — **конфигурация**: рендерятся в managed `config.toml`, читаются при каждом вызове → применяются **без перезапуска процессов**.

## 5. Семантика

**Стор.** JSON по образцу `KnowledgeEmbeddingIndex` (`core/knowledge_embedding.rs:65-172`): `{model, dimensions, entries: [{handle, text_hash, quant: int8}]}`; общий для процессов; запись под fs2-локом (образец `core/events.rs:206-224`), атомарная замена (образец `knowledge_embedding.rs:162-171`); другая модель в поле `model` — весь стор перестраивается.

**Текст тула.** Части имени, сервер, обрезанное описание, ключи; всё ≤ 256 токенов модели; ключи входят всегда, описание режется по границе слова.

**Прогрев в процессе.**
- Запускается первым `find`, если семантика включена в эффективном профиле.
- В **отдельном `std::thread`**: обработчик создаёт Tokio runtime на каждый вызов (`tools/ctx_tools.rs:35-58`) — задача в этом runtime погибнет; CLI-`reindex` идёт в другом процессе, встраивание запроса должно случиться в обслуживающем.
- Шаги: загрузить движок → дочитать стор → встроить недостающие и изменившиеся тексты. Пока не готов — `find` отвечает лексикой.
- Состояния: `cold` / `warming` / `ready` / `failed(причина, время повтора)`; после ошибки повтор не раньше 60 с.
- **Дочастичное правило:** надбавка только при 100% покрытии каталога процесса; после apply изменившиеся ключи встраиваются в фоне, до готовности `find` идёт без семантики.
- `reindex` — ручной полный ребилд: блокирующе грузит движок, ошибку отдаёт наружу.

**Движок, две правки:**
- не кэшировать ошибку загрузки: сейчас `Err` остаётся в `OnceLock` до конца процесса (`core/embeddings/mod.rs:758-773`, `tools/ctx_knowledge/embeddings.rs:59-88`) — живой случай 20.12: MCP-процесс отравлен утренним фейлом, отказывает при рабочей модели;
- честное сообщение: «Embeddings model not available» при рабочей модели → настоящая причина (`tools/ctx_knowledge/embeddings.rs:90-114`, `core/embeddings/mod.rs:371-378`).

## 6. След и атрибуция

**Атрибуция.** В `ToolContext` (`server/tool_trait.rs:324-349`) — снимок на вызов `call_attribution {session_id, agent_id, profile}`. Источники те же, что у metering (`tools/server_metrics.rs:193-195`): `presence_agent_id` и `session.id`; точка сборки — `server/dispatch/mod.rs:249-276`. `ctx.agent_id` не использовать (у root `None`). Простые Option — без чтений под tokio-локами. `run_with_progress` получает снимок пятым параметром; CLI `oneshot_ctx` (`cli/call_cmd.rs:237`) — `None`. `agent_type` присоединяется по `agent_id` при расчёте метрик.

**Файл.** `tool-search.jsonl` рядом с `events.jsonl` (тот же `state_dir()`), + `.old`; дозапись строкой на событие, **UTC**, ротация по числу строк под fs2-локом (образец `events.rs:343-354`), лимит 4000 строк. Аргументы `call` не пишутся.

| `find` | атрибуция, `scope`, `query` (по `trail_query`, решено: `full`), `top_n`, `mode`, `model`, размер каталога, серверы/ошибки, `shown` (handle+score), `deep` (до 30), `exact` |
| `call` | атрибуция, `handle`, `ok`, грубый тип ошибки |
| `refresh` | атрибуция |

- `mode`: `legacy` | `lexical+keys` | `+semantic` | `warming` | `stale`.
- Пустой query не записывается как поиск.
- **Глубина 30 — собственный поиск следа** (поправка Асы): в legacy `deep` ограничен over-fetch (6), и класс «срезан» слился бы с «не найден» — след делает свой поиск глубиной 30, не трогающий возвращаемый результат; классы сравнимы до и после флипа.

**`trail_query` = `full` (решено 20.12):** на диск пишется полный текст запроса `find` — mimir подбирает ключи по формулировкам неудачных запросов; файл локальный, ротация 4000 строк.

## 7. Действия `ctx_tools` (новые; все read-only кроме `reindex`)

- **`stats`** `{"action":"stats","since":"<UTC ISO>","limit":"<=50"}` — цепочки по `(agent_id, session_id)`; классы промаха: *не узнал* (тул в `shown`), *срезан* (в `deep`, не в `shown`), *не найден* (вне `deep`), *ничего нет* (цепочка без `call`); вызов без предшествующего `find` — отдельно (`direct`). T1: доли сессий с взятым find / выигранных с первого раза, позиции, длины цепочек, refresh-после-find. T2: find-ы и карточки на взятие, доли мёртвых/пустых. T3: непоказанные тулы, сироты ключей, покрытие векторами, распределение режимов. Реестр промахов: запросы цепочки → итоговый handle.
- **`check`** `{"action":"check","cases":[{"query","expect"}],"keys":{…},"settings":{…},"compare":true}` — пробные ключи/настройки действуют только на этот вызов; на кейс: `ok|miss`, позиция ожидаемого, первый результат, число показанных; сводка hit@1, hit@n, MRR, режим, модель, размер каталога; **`compare` — legacy и v2 в одном вызове с дельтой позиций** (иначе A/B стоит двух вызовов). Движок грузит блокирующе.
- **`status`** — эффективные настройки, профиль, состояние семантики и движка, покрытие, ключи (загружено/сироты/отброшено; **пока действует legacy — как неактивные**), путь и размер следа.
- **`reindex`** `{"action":"reindex"}` — полный ребилд туловых векторов.
- Текст ошибки неизвестного действия дополнить (`tools/ctx_tools.rs:178-180`); enum в `tools/registered/ctx_tools.rs:29-33`; описание тула `:22-25`; `handle` `:48-90` пробрасывает снимок.

## 8. Ритуал mimir (только по запросу пользователя)

1. `stats` за окно.
2. Кандидаты ключей: до 3 на цепочку, для итогового handle.
3. `check` с пробными ключами по suit и новым парам; ключ принят ⟺ ожидаемый тул первый.
4. Запись принятых ключей в `~/.config/harr/tool-search-keys.toml`, новых кейсов в suit.
5. `harr leanctx apply` → `status`: ключи загрузились, семантика в нужном состоянии; при изменении ключей — `reindex` не нужен (ключи читаются на вызов), но тексты тулов изменились → фон-дoviстраивание; проверка покрытия в `status`.
6. Факты в комнату `metrics` (`tools-m1..m3`, `tools-keys`, ≤ 500 Б); рецепт успешного пути называет `server::tool`.
7. Чистка сирот; коммит/MR — только по отдельной просьбе.

Файлы: `common/skills/mimir/SKILL.md` (+зеркало `SKILL.zcode.md`) — trigger «user asks for tool-search analysis»; новая `common/skills/mimir/references/tool-search.md` (едет без правок деплоя); ссылка в `references/metrics.md` + EXACT COMMANDS T1–T3 (jq по `tool-search.jsonl`, окно по UTC-префиксу). Деплой `harr agents apply zcode`.

## 9. Конфигурация и доставка

```toml
config_profile = "harr-default"

[gateway.search]
legacy = true               # дефолт в коде И в шаблоне; флип — по гейту §11
key_phrase_bonus = 16.0
name_part_bonus = 6.0
semantic = "off"            # второй флип, после калибровки весов по replay
semantic_weight = 8.0
semantic_min_cos = 0.35
min_relative_score = 0.0
trail_query = "full"        # в шаблоне; дефолт в коде — "none"
trail_max_lines = 4000

[profiles.harr-default.gateway.search]
semantic = "off"            # все профили стартуют выключенными
[profiles.harr-zcode.gateway.search]
semantic = "off"
[profiles.harr-opencode.gateway.search]
semantic = "off"

[[gateway.search_keys]]
handle = "server::tool"
keys = ["…"]
```

- **`harr-default`** — профиль для процессов без селектора (Codex запускает lean-ctx без env — `~/.codex/config.toml:57-58`; CLI тоже); env zcode/opencode (`common/hosts/leanctx-mcp-host.py:10,21-22`) перекрывает.
- **Источники ключей:** дефолт `common/leanctx/tool-search-keys.toml`, пользовательский `~/.config/harr/tool-search-keys.toml` с приоритетом; запись пользователя заменяет список handle целиком.
- **Рендер:** слияние — `mcp_manager render-leanctx` (`common/mcp/manager.py`, точка `render_leanctx` :350); `common/shell/leanctx.sh:42-55` передаёт путь дефолта.
- **Пост-контроль:** `config validate` (`leanctx.sh:58-60`) не замечает ни старый бинарь, ни опечатку → ритуал обязан смотреть `status`.
- Профили накладываются на любые секции (`core/config/loader.rs:19-71`); `deny_unknown_fields` на секцию не ставить.

## 10. Файлы и точки врезки

| Репо | Файл | Правка |
|---|---|---|
| lean-ctx | `core/mcp_catalog/router.rs` | `entry_to_chunk` (`:74-97`) — **не меняется** (текст чанка = unified.13); `shortlist` (`:24-69`): ветка `legacy`, надбавки name/key/sem, закрепление, отсечка |
| lean-ctx | `core/mcp_catalog/config.rs` (`:350-394`) | `SearchConfig` + `search_keys`, serde-дефолты, без `deny_unknown_fields` |
| lean-ctx | `core/mcp_catalog/mod.rs` | `find()` (`:48-58`) пишет след; заглушка P5 (`:92-100`) убирается |
| lean-ctx | новые `core/mcp_catalog/search_keys.rs`, `search_trail.rs`, `search_stats.rs`, `tool_embeddings.rs` | ключи, след, метрики, стор и прогрев |
| lean-ctx | `tools/ctx_tools.rs` | `run_with_progress` (`:90-182`) + новые действия |
| lean-ctx | `server/tool_trait.rs` (`:324-349`), `tools/registered/ctx_tools.rs` (`:48-90`), `server/dispatch/mod.rs` (`:249-276`) | снимок атрибуции и передача |
| lean-ctx | `core/embeddings/mod.rs` (`:758-773`, `:371-378`), `tools/ctx_knowledge/embeddings.rs` (`:59-114`) | движок и диагностика |
| harr | `common/leanctx/tool-search-keys.toml`, `common/gateway/tool-search-suite.toml` | новые артефакты |
| harr | `common/leanctx/config.base.toml` | секция поиска, `config_profile`, overlay профилей |
| harr | `common/mcp/manager.py`, `common/shell/leanctx.sh` | второй источник ключей |
| harr | `common/skills/mimir/` | `SKILL.md`, `SKILL.zcode.md`, `references/tool-search.md`, ссылка в `references/metrics.md` |

## 11. Фазы и релизы

**Фаза 0 — хост, без кода.** (1) Выполнено: ORT 1.32.0 user-level, индекс памяти (23 факта). (2) **За пользователем:** перезапуск MCP-процессов lean-ctx (живые отравлены; `io.sessionLifecycleRestart`/переподключение). (3) Проверка: `embeddings_status` из MCP-процесса показывает движок. (4) Открыто: ORT в deb — бандл (34 МБ рядом с vendor lean-ctx + `ORT_DYLIB_PATH` в `linux/files/leanctx/lean-ctx-wrapper`) vs user-level (ломается молча при обновлении Python).

**Фаза 1 — PR-A, движок:** не кэшировать ошибку загрузки; честный статус.
**Фаза 2 — PR-B, лексика и след:** атрибуция, след, ключи, части имени, закрепление, `legacy`, `stats`, `status`, `check`.
**Фаза 3 — PR-C, семантика:** стор, прогрев, `reindex`, надбавка.
**Фаза 4 — PR-D, harr:** артефакты, рендер, шаблон, mimir, пин. Шаблон: **два флипа, а не один** (поправка Асы) — старт `legacy = true`, `semantic = "off"` везде. **Гейт первого флипа** (лексика: `legacy = false`, семантика всё ещё выключена): bare-имена 100% и ни один кейс не ухудшен, причём сравниваются и suit, **и кейсы реестра промахов**; включение поэтапное — сначала `[profiles.harr-zcode.gateway.search]`, остальные профили после ритуала. **Второй флип** — семантика, после калибровки её весов по replay. Решения фиксируются фактом `tools-keys`.
**Фаза 5 — настройка по replay** (§12).

Каждый PR lean-ctx: ветка от `feat/metering-session-tokens` → CI (`cargo check --lib --tests` локально перед пушем — урок PR #27) → merge → аннотированный тег `harr-v3.11.0-unified.N` → пин в harr (`linux/files/harr-cli/components.sh` + `tests/clean-harness.sh` ассерт) → selftest → установка → перезапуск MCP → контроль `status`.

## 12. Валидация replay

Replay = `check` по кейсам реестра промахов и suit с пробными `settings`; каталог текущий, метка — handle, вызванный в конце цепочки.

| Что | Когда |
|---|---|
| Части имени: ложные срабатывания на `get`, `create`, `list` | сразу после накопления следа: `legacy` против умолчания |
| `key_phrase_bonus` | фаза 5 и после каждой партии ключей |
| `semantic_weight`, `semantic_min_cos` | перед включением семантики в профиле и в фазе 5 |
| `min_relative_score` (нужный тул не пропадает) | только по следу; известный промах — «не узнал» при двух шумовых карточках |
| `top_n` 3/4/5 | фаза 5 |
| Тулы, добавленные только семантикой | фаза 5: какая доля таких карточек берётся |
| Каждый новый ключ | каждый ритуал: ожидаемый первый, ни один кейс suit не ухудшен |
| Смена модели | полный suit и весь реестр |
| Выпуск тега | полный suit на живом каталоге, bare-имена 100%, сравнение legacy vs v2 (новое не хуже старого ни на одном кейсе) |

## 13. Инварианты

1. Ноль токенов модели в постоянном контуре; ритуал только по запросу.
2. **Наслоение, не замена, вплоть до очков:** текст чанка и BM25 не меняются ни в одном режиме (иначе меняются legacy-очки idf/длины для всех тулов); новое — только отдельные надбавки в `shortlist`; чистый `legacy = true` — постоянный режим (дефолт в коде и шаблоне), побайтно равен unified.13, живёт одновременно с v2 как A/B-база и мгновенный откат.
3. Bare-имя в запросе ставит тул первым при любых настройках.
4. Общий `BM25Index`, токенизатор (`core/bm25_index/chunking.rs`), структурный буст (`core/bm25_index/mod.rs:174-207`) не трогаются.
5. Ключи и векторы применяются только к handle из authority-ограниченного каталога (`tools/ctx_tools.rs:71-87`) и никогда не добавляют handle.
6. Пробные ключи и настройки действуют только внутри `check`.
7. `find` не блокируется на загрузке движка и всегда отвечает.
8. Семантика не применяется при неполном покрытии.
9. Нет тихой деградации: режим каждого `find` в следе, причина — в `status`.
10. Ресурсы ограничены: след ротируется (4000 строк), ≤ 8 ключей/handle, стор порядка числа тулов.
11. `MeterEntry.tool_name` остаётся `ctx_tools`.
12. Аргументы `call` в след не пишутся; текст запроса — по `trail_query`.
13. Тот же каталог, ключи, запрос и модель дают тот же вывод.
14. Текст тула изменился — перевстраивание.

## 14. Риски

- **User-level ORT хрупкий:** обновление Python меняет путь site-packages → молчаливая деградация к лексике (режим виден в `status`).
- **Всплеск CPU при прогреве:** reindex шёл на 934% CPU; прогрев в обслуживающем процессе фоновый; ограничение потоков движка — unconfirmed (проверить при реализации PR-C).
- **RAM × процессов:** 1,1 ГБ — худший случай; реальное число find-процессов unconfirmed.
- **MiniLM английская:** русские запросы семантикой слабо; русские ключи работают лексически.
- **Ошибки mimir в ключах:** лечится `check`, suit, `legacy`.
- **`top_n = 3`:** отсечка может оставить одну карточку — выкл по умолчанию.
- **Каталоги процессов различаются:** `check` печатает размер каталога и серверы.
- **Атрибуция root/сабагентов:** цифры — нижняя граница.
- **Базовая линия тонкая:** одна цепочка за horizon; пороги T1–T3 — после первых ритуалов.

## 15. Открытые вопросы

**Решено 20.12:** `trail_query = "full"`; legacy живёт одновременно с новым (наслоение + постоянный legacy-режим, дефолт поставляется с `legacy = true`, флип — после валидации suit).

1. **ORT в deb:** бандл vs user-level — решение на этапе релиза (§11, фаза 0).
2. **`top_n`:** остаётся 3; изменение — по replay в фазе 5.

## 16. Верификация (команды, проверенные 20.12)

```
/usr/lib/harr/linux/vendor/lean-ctx/lean-ctx embeddings status                    # exit 0 = ORT найден
/usr/lib/harr/linux/vendor/lean-ctx/lean-ctx call ctx_knowledge --project-root \
  /home/nmkartsev/Projects/harr --json '{"action":"embeddings_reindex"}'          # память: вектора
/usr/lib/harr/linux/vendor/lean-ctx/lean-ctx knowledge status                     # 21+ фактов
/usr/bin/time -v <cmd>                                                            # Max resident set size
python3 -I /tmp/harr-find-trace/trace.py /home/nmkartsev/.zcode/cli/rollout/*.jsonl   # базовая линия
```

После PR-B добавить: `ctx_tools {"action":"status"}`, `{"action":"stats",…}`, `{"action":"check",…}`; после PR-C — `{"action":"reindex"}`.

---

## 17. Журнал реализации

Формат: что сделано → найденные особенности/проблемы. Коммиты — по кускам, в ветках lean-ctx (`harr/_leanctx_fix`); этот файл (docs/) обновляется по ходу, в harr пока не коммитится.

### PR-A — движок (ветка `feat/tool-search-pra-engine`, от origin/main = merge #27)

- 20.12: ветка создана; base проверен (`merge-base --is-ancestor HEAD origin/main`; origin/main = `56eae9895` merge PR #27).
- `core/embeddings/mod.rs`: `SHARED_ENGINE` переведён с `OnceLock<anyhow::Result<…>>` (кэшировал `Err` навсегда) на `Mutex<Option<&'static EmbeddingEngine>>` + `SHARED_ENGINE_FAILURE{reason, Instant}` с кулдауном 60 с (`LOAD_RETRY_COOLDOWN_SECS`) + load-gate `SHARED_ENGINE_LOAD_GATE` от параллельного ONNX init. Успех → `Box::leak` → прежний контракт `&'static EmbeddingEngine` сохранён (31 вызывающий не тронут). Новое: `shared_engine_failure() -> Option<String>` — причина последнего фейла, пока движок не загружен.
- `tools/ctx_knowledge/embeddings.rs`: `engine_status_line` теперь различает «loaded» / «engine load failed: причина» / «model present, engine loads on first use (runtime: путь ORT)» / «off (model present, ONNX Runtime unavailable: …)» / отсутствие модели; `handle_embeddings_reindex` вместо «Embeddings model not available» печатает настоящую причину.
- `tests/suite/embeddings_shared_engine.rs`: +ассерт «нет закэшированного фейла до первой попытки загрузки».
- Особенность: в чекауте **нет** `tests/embeddings_shared_engine.rs`, на который ссылался старый комментарий в mod.rs — реальный файл `tests/suite/embeddings_shared_engine.rs` (путь в комментарии был неверный, поправлен).
- Кулдаун 60 с выбран по аналогии с окном повтора прогрева из проекта; гонять загрузку на каждый вызов нельзя (проба скачивания модели/ONNX init).
- **Ловушка #1 (машинная):** сериализация сборок через `pgrep -f "cargo (build|check|test)"` в background-джобе ждёт **саму себя** — паттерн совпадает с командной строкой wrapper-bash самой джобы, лог не создаётся, цикл вечен. Рабочая форма: `while pgrep -x cargo > /dev/null; do sleep 10; done` (точное имя процесса, wrapper не матчится). Старую джобу пришлось убивать TaskStop'ом.
- 20.12 (вечер): `cargo check --lib --tests -j 1` — **зелёный** (rc=0, 1m34s). Коммиты PR-A: `f84d9c8b6` (retryable движок) + `3904d9703` (честная диагностика + тест). Integration-тест запущен фоном.
- **Особенность #2 (структура тестов):** интеграционные тесты — не отдельные таргеты: `tests/main.rs` — «Single merged integration-test harness» (`mod suite;`), каждый файл `tests/suite/*.rs` — `mod` внутри (suite/mod.rs:42). Запуск одного теста: `cargo test --test main <имя_теста>`, НЕ `--test <файл>`.
- 20.12→21.12: integration-тест **зелёный** (`suite::embeddings_shared_engine::try_shared_engine_returns_none_when_not_initialized ... ok`, 973 отфильтровано). PR-A закрыт: коммиты `f84d9c8b6` + `3904d9703`.
- 21.12, PR-B кусок 1 (ранжир): `SearchConfig`+`SearchKeysEntry` в `config.rs` (derive `Eq` снят с `GatewayConfig` — f64; компиляция подтвердила, что `Eq` нигде не требовался), модуль `search_keys.rs` (нормализация, валидация: сироты/чужие bare-имена/капы, full/partial match), `router.rs` — `shortlist(..., &SearchConfig, &SearchKeys)`: legacy-ветка дословно unified.13 (сбор ровно top_n выживших как в оригинале — тай-брейки на границе), v2 = надбавки поверх НЕИЗМЕНЁННОГО текста чанка, pin точного имени отдельным правилом сортировки, отсечка `min_relative_score` с защитой pinned; `find()` строит `SearchKeys` из конфига, `FindOutcome.mode` = "legacy"|"lexical+keys". Юнит-тесты: legacy parity (игнор ключей), key full/partial, name-share 0.5→3.0/1.0→6.0, pin против надутого бонусом, отсечка с сохранением pinned. Проверка: `cargo check --lib` rc=0 (1m08s), юнит-тесты mcp_catalog — фоном.
- **Особенность #4 (парити):** наивный сбор 2×top_n с усечением после сортировки меняет набор на тай-брейках против unified.13 (оригинал собирал ровно top_n выживших в raw-порядке). Legacy-ветка повторяет оригинальный сбор точно; 2×top_n собирает только v2.
- 21.12, PR-B кусок 2 (след+атрибуция): `CallAttribution` определён в **core** (`search_trail.rs`) — server-слой импортирует его, не наоборот; `ToolContext.call_attribution: Option<CallAttribution>` (+Default), снимок в `dispatch/mod.rs` (session id + presence_agent_id + профиль: env `LEAN_CTX_CONFIG_PROFILE` → `Config::load().config_profile`); `search_trail.rs` — `tool-search.jsonl` рядом с events, компаньон-лок `fs2` + ротация 4000 строк, UTC-миллисекунды, query по `trail_query` (full/tokens/none), поле `exact` = точный bare-name среди shown, пустой query не пишется; `deep`-окно 30 — ВТОРОЙ shortlist-проход внутри `find()` (свой BM25 build, дёшево на 397 записях); P5-заглушка в `proxy_with_progress` заменена `record_call` (ok + error_kind: "downstream"|"transport"), сигнатура +`attribution` (только 2 вызова в коде); `run_with_progress` +5-й параметр, `registered/ctx_tools.rs` передаёт `ctx.call_attribution`. Ручные конструкторы ToolContext дополнены: dispatch, multi_path test_ctx (остальные через `..Default`).
- **Ловушка #2 (cargo):** юнит-тест-джоба, запущенная ДО завершения правок, компилирует снапшот на момент старта — «старые» ошибки E0063 при уже исправленном коде. Правило: проверять свежесть лога против времени правок, перезапускать.
- 21.12: OOM прервал сессию — фоновая тест-джоба убита на этапе компиляции (check успел пройти); состояние дерева цело, тест перезапущен. Инструкции сессии при прерывании не теряются.
- **Находка #5 (нормализация и подчёркивания):** `normalize()` держит `_` ВНУТРИ токена (`create_merge_request` = 1 токен), поэтому hijack-проверка ключей сравнивает и с `normalize(tool)` (однотокенные snake_case-имена), и с `name_parts(tool)` (spaced-ключи против snake_case-имени: «create merge request» должен бить рекет против `gitlab::create_merge_request`). Иначе grafana-ключ «create merge request» уцелел бы и статически перетягивал MR-запросы.
- **Находка #6 (дизайн подтверждён тестом):** pin точного имени действительно бьёт key-бонус — запрос «commit message» с ключом «commit message» на git::log всё равно возвращает git::commit первым (16 < 32). Это желаемое поведение (bare-name всегда непоколебим), первый тест ошибочно ожидал обратное; ключ поднимает тул на вторую позицию с записью в trail.
- **Находка #7 (exact в trail):** «codegraph» в запросе НЕ пиннит `codegraph_explore` — bare-name это `codegraph_explore`; серверное имя работает через BM25-лексику/ключи. Поле `exact` в trail пишется только при настоящем bare-name-совпадении.
- 21.12, PR-B кусок 3: `search_stats.rs` — реконструкция цепочек (**порядок важен: сначала finds строят/расширяют цепочки, потом calls закрывают** — обратный порядок оставляет все цепочки брошенными), классы unrecognized/cut_off/not_found/nothing, T1/T2/T3, реестр «цепочка → вызванный handle»; `status` (настройки, профиль, каталог, ключи с пометкой INACTIVE при legacy, trail-файл); `check` с пробными keys/settings и `compare: true` (legacy A/B в одном вызове + счётчик v2_worse_than_legacy). Enum `ctx_tools` расширен до 7 действий; описание тула обновлено. Юнит-тесты: 93/93 (свой синтетический trail в тесте stats). Коммит куска 3 — по зелёному.
- Статус PR-B на 21.12: код готов и протестирован (check --lib --tests зелёный; юнит 93/93); 4 коммита в ветке `feat/tool-search-pra-engine`. Пуш/PR — по команде пользователя (кроме локальных коммитов). Дальше PR-C (семантика) и PR-D (harr).
- 21.12, PR-C (семантика): `tool_embeddings.rs` — стор `gateway/tool_embeddings.json` `{model, dimensions, entries:[{handle, text_hash: blake3[:16], quant: int8}]}`, атомарная запись; смена модели сбрасывает стор целиком; текст эмбеддинга = части имени + сервер + описание ≤1000 симв с обрезом по границе слова + `keys: …` (ключи всегда влезают); прогрев — один detached `std::thread` с первого `find` при `semantic="on"` (per-call Tokio runtime умирает с вызовом), состояния cold/warming/ready/failed(причина, ретрай 60с); надбавка применяется только при ready + 100% покрытии (сверка text_hash по всему каталогу), `min_cos` отсекает слабые; trail-режимы `+semantic`/`warming`/`stale`/`lexical+keys`; `reindex` — ручной блокирующий ребилд с ошибками наружу. `shortlist` получил 6-й параметр `Option<&SemBonus>`; нашёлся и починен реальный баг-скупой протокол: `engine.dimensions` приватное поле → `dimensions()`; lifetimes let-chain (`sem_context` возвращает HashMap, query embedding отдельно — иначе заимствования из if-let блока). Юнит-тесты 97/97 (round-trip стора в isolated_data_dir, форма/обрез текста, порядок cosine-надбавки). Коммит `0fe17dd7c`.
- 21.12, PR-D (harr): `common/leanctx/tool-search-keys.toml` (базовая линия: codegraph_explore/gitlab create_merge_request/grafana search_dashboards/jira search), `common/gateway/tool-search-suite.toml` (suit из 5 кейсов, в репо-чекауте), `common/leanctx/config.base.toml` — `config_profile = "harr-default"` + `[profiles.harr-default]` + `[gateway.search]` (legacy=true, semantic off, trail_query=full, trail_max_lines=4000, бонусы 16/6/8), `common/mcp/manager.py` `render_leanctx` — `render_search_keys()`: база + пользовательский `~/.config/harr/tool-search-keys.toml` (per-handle override, user wins), печать `[[gateway.search_keys]]`; mimir: триггер ТОЛЬКО в `SKILL.zcode.md` (правило пользователя: тексты codex/opencode не менять), новый `references/tool-search.md` (ритуал, классы, EXACT COMMANDS, флипы, suit). Артефакт `~/.config/harr/tool-search-keys.toml` создан (пустой шаблон). Верификация: рендер в /tmp → `tomllib` даёт `harr-default`, 4 ключа, top_n=3, legacy=true, trail=full; `py_compile` manager.py ok.
- **Ловушка #3 (TOML):** `config_profile = "harr-default"` изначально легло ПОСЛЕ `[profiles.harr-opencode]` — TOML отнёс его внутрь этой таблицы, верхнеуровневая проверка показала `None`. Перенесено в шапку файла (до первого `[`). Правило: глобальные ключи — только до первого заголовка таблицы.
- **Ловушка #4 (sed vs Edit):** правки файла в `ctx_shell` (`sed -i`) рассинхронизируют редактируемый контекст Edit-тула («File has been modified since read») — перечитать перед следующей правкой.
- Деплой PR-D на живой хост НЕ выполнен: установленный harr 1.3.2 держит старый common (включая старый lean-ctx unified.13, который секцию `[gateway.search]` молча игнорирует и не имеет трейла) — нужен релиз lean-ctx (тег `harr-v3.11.0-unified.14`, пуш ветки + merge) и deb harr. `mimir` \\-обновление можно применить interim-копированием в `~/.zcode/skills/mimir/`. `harr apply`/`leanctx apply` — после установки нового бинаря.
- 22.12, РЕЛИЗ И УСТАНОВКА: lean-ctx PR #28 merged (`f145c06974f0`) → тег `harr-v3.11.0-unified.14` → релиз бинарей (6 ассетов); harr PR #119+#120 merged → тег `harr-v1.4.0` → релиз (6 ассетов, `leanctx.sha256` == бинарь). CI lean-ctx прошёл 3 раунда: r1 — 9 новых красных к baseline (fmt, `-Dwarnings` dead `top_n`, 14 clippy, no-embeddings cfg); r2 — `lock_ordering_check` (LOCK_ORDERING.md L123–128 для 6 новых static-мьютексов), `reference_docs_drift` (`gen_docs` → `mcp-tools.md`), rustdoc private-ссылки, clippy 1.100 `manual_is_variant_and`; r3 — только baseline-красные. Живой хост: `pkexec dpkg -i harr_1.4.0_amd64.deb` + `harr setup` + `harr leanctx apply` — `harr status` ok (leanctx `3.11.0-harr-unified.14`), `config validate` 143 ключа OK, `ctx_tools status` через обёртку: catalog **397/8, 0 ошибок**, ranker=legacy, profile=harr-default; `find "jira search issues"` → `jira::jira_search` #2 и живая запись в трейл.
- **Находка #8 (путь трейла):** `tool-search.jsonl` реально лежит в `~/.local/state/lean-ctx/` (`paths::state_dir()`), а не в `~/.local/share/lean-ctx/` — поправлено в mimir `references/tool-search.md` (2 места) и журнале.
- **Находка #9 (baseline ключей):** в артефактах был handle `jira::search` — сирота; реальный handle mcp-atlassian — `jira::jira_search` (исправлено в `tool-search-keys.toml` и suit). Прямой CLI-вызов `lean-ctx call ctx_tools` без harr-обёртки видит только 3/8 серверов (нет env-секретов) — пробы гейтвея гонять через `~/.local/bin/lean-ctx` (обёртка).
- **Находка #10 (полный своп v2 на живом каталоге):** прогнаны ВСЕ 397 тулов (791 кейс: bare-имя + snake_case с пробелами, `check` с `legacy=false, compare=true, verbose=true` через debug-бинарь ветки и harr-обёртку). Итог: bare 396/397 (99.7%; единственный промах `ein` — равные имена `zcode::ein` vs `gigacode::ein`, тай-брейк по handle, ключ должен включать сервер), spaced 324/394 (82.2%; промахи — сиблинги на pos 2–3 и ~20 generic-имён с `pos=-`), hit@n 771/791 (97.5%), MRR 0.940, `v2_worse_than_legacy_on=1` («create merge request thread»: baseline-ключ `create merge request` намеренно поднимает MR-тул выше thread-тула). Suit из 5 кейсов с исправленными ключами: hit@1 5/5, MRR 1.000, v2_worse 0.
- 22.12, ПРАВКИ ПО СВОПУ — lean-ctx PR #29 (ветка `fix/tool-search-v2-candidates`, коммит `d32e85c8c`): (1) `V2_LEXICAL_DEPTH = 30` — v2-короткий список тянет 30 лексических кандидатов (как deep-окно трейла), а не 2×top_n=6: `gitlab::create_merge_request` на позиции 12 лексики больше не отрезается до начисления key-бонуса; legacy-ветка сохраняет ровно `2*top_n` (парити); (2) семантика допускает zero-lexical кандидатов: при готовом сторе все неранжированные записи каталога получают нулевой лексический скор и проходят через бонусы, фильтр `score > 0 || pinned` оставляет только реально допущенных семантикой/ключами/именем; (3) `check` с `settings.semantic="on"` делает семантический прогон (движок blocking + стор с 100%-покрытием через `sem_context_from_index`, честные ошибки при отсутствии/неполноте), `compare`-legacy-плечо слой игнорирует; `verbose: true` печатает top-3; (4) `status handles: true` — дамп всех handle каталога (для sweep-харнесса). Юнит-тесты `mcp_catalog` 99/99 (2 новых: key-бонус поднимает тул из-за окна legacy; семантика допускает тул без лексического пересечения).
- 22.12, РЕЛИЗ 1.4.1: lean-ctx PR #29 merged (`8be85e5026c906eb5f2b6bcbac5d49fe1c8143ae`) → тег `harr-v3.11.0-unified.15` → релиз (6 ассетов). harr PR #121 merged (`2ed2eae`), PR #122 (release/v1.4.1) merged (`c2da1581ca563796bec19f758570adae51430479`) → тег `harr-v1.4.1` → релиз (6 ассетов; notes + поправлен путь трейла в notes 1.4.0). Установка на хост: `pkexec dpkg -i /tmp/harr-1.4.1-deb/harr_1.4.1_amd64.deb` (background-джоба native Bash — `dpkg`-команды через `ctx_shell` виснут до таймаута) → `harr setup` → `harr leanctx apply`. Проверено: `harr --version` 1.4.1, `harr status` leanctx `3.11.0-harr-unified.15 ok`, `config validate` 143 ключа OK, `ctx_tools status` через `~/.local/bin/lean-ctx`: 397/8, 0 ошибок, ranker=legacy, profile=harr-zcode, **4 ключа / 0 сирот / 0 rejected**, трейл 2 строки. **Suit на установленном unified.15: hit@1 5/5, MRR 1.000, v2_worse 0** (create_merge_request legacy pos=- → v2 pos=1, jira_search pos=1). Флипы `legacy=false`/`semantic="on"` не включены: гейт bare-имена 100% и «ни один кейс не хуже» формально не выполнен (ein-тай 396/397 и 1 key-объяснимый кейс `create merge request thread` в полном свопе) — решение за пользователем; поэтапный старт с `[profiles.harr-zcode.gateway.search]` (overlay-таблица профиля заменяет, а не кумулятивна). Рестарт MCP-процессов (старые Dec 18–21 держат unified.13/.14) — фаза 0, за пользователем.
- 22.12, ФЛИП 1 (решения пользователя «давай флип1», затем «надо включить для всех агентов! кодекс зкод опенкод»): базовый `[gateway.search]` в `common/leanctx/config.base.toml` переведён на `legacy = false` — v2-лексика + ключи для ВСЕХ профилей (`harr-default` = Codex/CLI, `harr-zcode`, `harr-opencode`); `semantic` остаётся `"off"`. Отдельный релиз не понадобился: флип применён на хосте прямой правкой `~/.config/lean-ctx/config.toml` (бэкап `config.toml.pre-flip1.20261222-200207`), `config validate` → 143 ключа OK; `status` для harr-default / harr-zcode / harr-opencode → все `ranker=lexical+keys`, 4 ключа активны (без INACTIVE); живой `find "create merge request for release"` → `gitlab::create_merge_request` #1. Откат — `legacy = true` в базовой таблице. Шаблон в репо обновлён для следующего релиза; при следующем `harr leanctx apply` из установленного common (старая версия) правка перетрётся — до нового deb не запускать apply или применить после обновления.
- **Находка #11 (version bump):** попытка оформить флип как релиз 1.4.2 отклонена пользователем — флип это конфиг, не код; правка шаблона фиксируется в репо без бампа VERSION.
