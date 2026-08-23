# CLAUDE.md

Guidance for Claude Code (claude.ai/code) в этом репозитории. Пользовательская документация —
`README.md`.

## Что это

`claude_switcher` — один файл `claude_switcher.py` (~470 строк, только stdlib): консольный
переключатель профилей доступа к Claude. Хранит наборы `ANTHROPIC_BASE_URL` +
`ANTHROPIC_API_KEY` / `ANTHROPIC_AUTH_TOKEN` и применяет выбранный к **текущей** сессии шелла.

Главный механизм: скрипт **печатает в stdout строки `export ...`**, а обёртка из `shell-init`
оборачивает вызов в `eval` (bash/zsh) или `| source` (fish). Отсюда инварианты:

- в stdout идут **только** shell-команды (`use`/`unset`, `shell-init`, `completions`) либо
  данные для машины (`names` — по имени на строку); всё для человека (подсказки, ошибки,
  интерактивный выбор профиля) — через `eprint()` / `input_stderr()` в stderr;
- поддерживаются оба синтаксиса — `export VAR=...` и `set -gx VAR ...`; любая новая команда
  должна корректно работать в обоих (`emit_export` / `emit_unset`, флаг `--shell`);
- `COMMANDS` — единственный источник имён подкоманд, алиасов и описаний: из него и argparse
  (`add_cmd()`), и автокомплит. Новая подкоманда добавляется туда, иначе не попадёт в `Tab`;
  подкоманда с аргументом-именем профиля — ещё и в `PROFILE_ARG_COMMANDS`, новый флаг со
  значением — в `VALUE_FLAGS` (иначе его значение сдвинет подсчёт позиции аргумента);
- автокомплит имён профилей ходит за ними через `ccs names`, поэтому эта команда должна
  оставаться быстрой и печатать в stdout только имена;
- fish-хелпер `__claude_switch_pos` опирается на то, что `commandline --cut-at-cursor
  --tokenize` **выбрасывает** недописанное слово под курсором: позиция аргумента = число
  завершённых слов. Логику менять только с проверкой через `complete -C`.

Профили: `~/.config/claude-switcher/profiles.json`, каталог `chmod 700`, файл `chmod 600`,
запись атомарная через `.json.tmp`. Секреты в выводе маскируются (`mask()`) — не снимать это.

Подкоманды: `list`, `add`, `rm`, `use`, `unset`, `current`, `names`, `completions`, `shell-init`.

Автокомплит: `completions` печатает скрипт для fish (`complete -c claude-switch …`, имена
профилей — динамически через `ccs names --desc`) или для bash/zsh (функция
`_claude_switch_complete` + `complete -F`, в zsh через `bashcompinit`, которому нужен уже
загруженный `compinit`). Тот же скрипт входит в вывод `shell-init`, поэтому у пользователя
(fish, `config.fish` делает `… shell-init | source`) автокомплит появляется сам после
перезапуска шелла.

## Команды

```bash
python3 claude_switcher.py list
python3 claude_switcher.py --shell fish shell-init
python3 -m compileall -q claude_switcher.py     # единственная быстрая проверка
```

Тестов, линтеров и зависимостей нет — stdlib и Python 3.10+ (используется `str | None`).

## Workflow: инструменты и коммиты

Общие правила — в `~/.claude/CLAUDE.md`. Специфика проекта:

- **Граф кода** — избыточен для одного файла, достаточно `Read`.
- **Skills** — `simplify` перед коммитом; новые зависимости не добавлять,
  проект намеренно stdlib-only. `claude-api` — если понадобится сверить реальные переменные
  окружения/эндпоинты Anthropic API вместо догадок.
- **Проверка перед коммитом**: `compileall` + вручную прогнать сценарий
  `add → list → use → current → unset` на тестовом профиле (не на реальном ключе, удобно через
  `XDG_CONFIG_HOME=$(mktemp -d)`) и проверить, что в stdout нет ничего, кроме shell-команд.
- **Автокомплит проверять реально**: `fish -c 'python3 claude_switcher.py --shell fish
  shell-init | source; complete -C "ccs use "'` — должны прийти имена профилей; плюс
  `complete -C "ccs "` (подкоманды), `complete -C "ccs use a"` (префикс),
  `complete -C "ccs use work "` (пусто). Для bash — прогнать функцию
  `_claude_switch_complete` с выставленными `COMP_WORDS`/`COMP_CWORD`.
- **Коммит** — один коммит на завершённую задачу; в репозитории пока одна ветка `master` и один
  коммит `init`.
- **Push не делать**: коммит остаётся локальным, `git push` — только по явной просьбе
  пользователя. (Плюс он и не пройдёт: remote называется `master`, не `origin`, и указывает на
  `https://github.com/APSS66/claude_switcher.git` — для активного `gh`-аккаунта
  `Nanolukindle14` там 403.) Не менять remote и не создавать новый репозиторий самому.
- **Никогда не коммитить**: реальные ключи и токены, `profiles.json`, что-либо из
  `~/.config/claude-switcher/`.
