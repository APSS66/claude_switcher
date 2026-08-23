# claude-switcher

Простой консольный переключатель сетапов переменных окружения (`ANTHROPIC_BASE_URL` +
`ANTHROPIC_API_KEY` / `ANTHROPIC_AUTH_TOKEN`) для доступа к Claude. Хранит несколько
профилей и быстро применяет выбранный к **текущей** сессии шелла.

## Как это работает

Утилита `claude_switcher.py` печатает в stdout shell-команды `export ...`. Обёртка
`claude-switch` в `.zshrc` оборачивает её в `eval`, поэтому переменные применяются к
текущему шеллу. Профили лежат в `~/.config/claude-switcher/profiles.json`
(каталог `chmod 700`, файл `chmod 600`).

## Установка

### bash / zsh

Добавьте в `~/.zshrc` (или `~/.bashrc`):

```zsh
eval "$(python3 /home/s66/vibe_porjects/claude_switcher/claude_switcher.py shell-init)"
```

### fish

Добавьте в `~/.config/fish/config.fish`:

```fish
python3 /home/s66/vibe_porjects/claude_switcher/claude_switcher.py --shell fish shell-init | source
```

Перезапустите шелл или перечитайте конфиг. Появятся команда `claude-switch` и алиас `ccs`.

## Автокомплит

`shell-init` уже включает автокомплит: `Tab` после `ccs` дополняет подкоманды, а после
`ccs use` / `rm` / `add` — имена профилей (с base-url и типом секрета в описании).
Отдельная установка не нужна — достаточно перезапустить шелл.

В fish автокомплит можно вынести в отдельный файл, чтобы не грузить его в каждом шелле:

```fish
python3 /home/s66/vibe_porjects/claude_switcher/claude_switcher.py --shell fish completions \
    > ~/.config/fish/completions/claude-switch.fish
```

Алиас `ccs` подхватывает его сам — `alias` создаёт функцию с `--wraps claude-switch`.
В bash/zsh аналог — `eval "$(… --shell posix completions)"` в `~/.bashrc` / `~/.zshrc`
(в zsh нужен уже загруженный `compinit`).

## Использование

```zsh
# Добавить профиль (api-key спросит без эха)
claude-switch add work --base-url https://api.anthropic.com
claude-switch add proxy --base-url https://my-proxy.example.com --key sk-xxx

# Список профилей (* — активный)
claude-switch list

# Переключиться (применяет export к текущему шеллу)
claude-switch use work
ccs use            # без имени — интерактивное меню

# Что сейчас активно
claude-switch current

# Сбросить переменные Claude
claude-switch unset

# Удалить
claude-switch rm proxy
```

## Команды

| Команда | Действие |
|---|---|
| `add <name> [--base-url U] [--key K \| --token T]` | добавить/обновить профиль |
| `list` / `ls` | список профилей |
| `use [name]` | активировать (печатает `export`); без имени — меню |
| `current` / `cur` | активный профиль |
| `unset` | сбросить переменные Claude |
| `rm <name>` | удалить профиль |
| `names [--desc]` | имена профилей по одному в строке (источник для автокомплита) |
| `completions` | код автокомплита для `--shell` |
| `shell-init` | вывести код обёртки + автокомплита для `config.fish` / `.zshrc` |

## Заметки по безопасности

- Ключи хранятся в JSON в открытом виде, защита — права доступа `600`.
- В `list`/`current` ключи маскируются.
- Без обёртки `claude-switch use ...` просто напечатает команды `export` — env не изменится.
