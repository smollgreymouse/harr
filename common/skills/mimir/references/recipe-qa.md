# mimir reference — recipe quality gates and hygiene (stages 3–4)

Load only when writing, validating, or pruning memory records.

## Quality gates for a recipe (all must hold before `remember`)

1. Executed as written: every step was run verbatim in this or the source
   task, without reading code to interpret it.
2. Self-sufficient: steps and success check are complete in the text; no
   "source: README", no "see ticket".
3. Ordered by diagnosis: step 1 answers "is it even this?" — the most
   diagnostic, cheapest check; later steps ordered by descending probability.
4. Exception ladder present: at least the top "looks like it but isn't" trap
   and the one-step way to rule it out.
5. Success check is runnable and binary (exit code, exact output, version
   string — not "works").
6. ≤1 КБ. Anything over: split into a recipe + a `links`/`events` fact.

## Dry-run recall test (mandatory after every `remember`)

- Query with the words a future agent would type: `verb object system`
  (e.g. `rebind rootless leanctx zcode`).
- Pass = the recipe returns first and complete. Fail = fix the key or the
  first two lines (BM25/lexical weight the beginning), re-test, then
  `feedback` up.

## Diagnostics recipes (room `diagnostics`, ≤2 КБ)

Answer "how to find out WHY", not "how to do": the query is a symptom
question, the record is the investigation plan. Distinct from procedure
(how), gotcha (trap), events (how it flowed). Record after the first
confirmed interpretation pass of a multi-source cause hunt (stages 1–2).

Template:

category: diagnostics
key: why-<symptom-slug>-<system>       # english key, stable id
Question: <the verbatim question, as users ask it> | aliases: <other phrasings>
Applies: <symptom signature; how it DIFFERS from look-alike symptoms>
Sources: <ordered: code file:line / config / kibana index+field / grafana /
          k8s object — short coordinate inline; full path under link-* keys>
Checks: <ordered: what to look at + where + what counts as normal>
Correlate: <pairs: A from source1 vs B from source2; what match means,
           what mismatch means>
Interpret: <outcome → probable cause → next step (procedure/gotcha key, or
           "→ mimir stage 1/2 for more checks)">; always include the
           "still unclear" branch
Except: <when NOT to apply / classic false trails>

Rules: the first two lines of the fact carry the loudest symptom words (the
fact never starts with category/key meta) — lexical recall weights the
beginning. Dry-run both queries: the verbatim question AND the english key
must each return the recipe first and complete.

Example (structure only; domain terms are the user's own):

key: why-rk23-perfdsp
Question: почему рк 23 не обидится? | aliases: рк23 завис, rk23 не срабатывает
Applies: только рк 23 не меняет состояние после штатного запуска; без ошибок
        в логе старта — этим отличается от общего сбоя
Sources: worker.py:180-220 | config [rk23] | kibana perfdsp-* rk_id=23 |
        k8s deploy perfdsp pod rk23
Checks: 1. порог в конфиге == манифесту (норма: равны) 2. в логах "rk step"
        после старта (норма: ≥1/мин) 3. pod ready, restarts=0
Correlate: "rk step" ↔ время старта: совпал → цикл жив, нет → обрыв до цикла;
        конфиг ↔ фактическое значение: совпал → условие срабатывания,
        разошёлся → конфиг не доехал
Interpret: обрыв до цикла → gotcha rk23-init-race; конфиг не доехал →
        procedure apply-rk23-config; всё норм + не срабатывает → читать
        worker.py:200 → procedure fix-rk23-condition; restarts>0 → крэш-лог →
        gotcha rk23-oom; осталось неясно → mimir stage 2 заново с узким окном
Except: не применять при сбое всех рк сразу (общий upstream — events
        path-upstream-outage); не для холодного старта

## Rewriting prose procedures (one-time migration)

- Take the existing record's source (it names it, e.g. a README section or a
  workflow file), not the prose itself; re-derive steps from the source.
- Preserve the original key; `remember` with the same category/key updates
  in place; verify with a category listing that no duplicate appeared, and
  `judge supersedes` if it did.

## Hygiene rituals (stage 4, periodic)

- `ctx_knowledge health`: keep avg quality ≥0.7; archive facts never
  retrieved after 30 days unless they are constraints.
- Rooms balance: `procedure` and `gotcha` are the value rooms; `code_health`
  noise (auto-generated complexity notes) is prunable wholesale when its
  share exceeds a third of the store.
- Status records (release logs, "merged/pruned/cleaned" notes) do not belong
  in memory — they live in git history, tags, and release notes. Merge the
  recent ones into one line at most.
- `consolidate` for decay/compaction; `restore` is the only recovery path.
  Never hand-edit live stores.

## Limits

Recipe ≤1 КБ | fact ≤500 Б | link ≤300 Б | gotcha ≤300 Б | pattern (ctx_memory)
≤1 КБ with the BM25 keywords in the first two lines.
