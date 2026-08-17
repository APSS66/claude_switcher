# CLAUDE.md

Guidance for Claude Code (claude.ai/code) в этом репозитории. Пользовательская документация —
`README.md`.

## Что это

`claude_switcher` — один файл `claude_switcher.py` (~320 строк, только stdlib): консольный
переключатель профилей доступа к Claude. Хранит наборы `ANTHROPIC_BASE_URL` +
`ANTHROPIC_API_KEY` / `ANTHROPIC_AUTH_TOKEN` и применяет выбранный к **текущей** сессии шелла.

Главный механизм: скрипт **печатает в stdout строки `export ...`**, а обёртка из `shell-init`
оборачивает вызов в `eval` (bash/zsh) или `| source` (fish). Отсюда два инварианта:

- в stdout идут **только** shell-команды; всё для человека (подсказки, ошибки, интерактивный
  выбор профиля) — через `eprint()` / `input_stderr()` в stderr;
- поддерживаются оба синтаксиса — `export VAR=...` и `set -gx VAR ...`; любая новая команда
  должна корректно работать в обоих (`emit_export` / `emit_unset`, флаг `--shell`).

Профили: `~/.config/claude-switcher/profiles.json`, каталог `chmod 700`, файл `chmod 600`,
запись атомарная через `.json.tmp`. Секреты в выводе маскируются (`mask()`) — не снимать это.

Подкоманды: `list`, `add`, `rm`, `use`, `unset`, `current`, `shell-init`.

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
- **Skills** — `simplify` / `/ponytail-review` перед коммитом; новые зависимости не добавлять,
  проект намеренно stdlib-only. `claude-api` — если понадобится сверить реальные переменные
  окружения/эндпоинты Anthropic API вместо догадок.
- **Проверка перед коммитом**: `compileall` + вручную прогнать сценарий
  `add → list → use → current → unset` на тестовом профиле (не на реальном ключе) и проверить,
  что в stdout нет ничего, кроме shell-команд.
- **Коммит** — один коммит на завершённую задачу; в репозитории пока одна ветка `master` и один
  коммит `init`.
- **Push не делать**: коммит остаётся локальным, `git push` — только по явной просьбе
  пользователя. (Плюс он и не пройдёт: remote называется `master`, не `origin`, и указывает на
  `https://github.com/APSS66/claude_switcher.git` — для активного `gh`-аккаунта
  `Nanolukindle14` там 403.) Не менять remote и не создавать новый репозиторий самому.
- **Никогда не коммитить**: реальные ключи и токены, `profiles.json`, что-либо из
  `~/.config/claude-switcher/`.
