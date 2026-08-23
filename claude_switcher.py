#!/usr/bin/env python3
"""claude-switcher — хранит несколько сетапов env (base-url + api-key) для
доступа к Claude и быстро переключает их в текущей сессии шелла.

Команды `use`/`unset` печатают в stdout shell-команды `export`/`unset`,
которые применяются к текущему шеллу через обёртку с `eval`
(см. `claude_switcher.py shell-init`). Все диалоги идут в stderr,
чтобы не попасть под `eval`.

`shell-init` заодно печатает автокомплит (`completions`): подкоманды и — для
`use`/`rm`/`add` — имена профилей, которые он берёт из `claude_switcher.py names`.
"""

import argparse
import getpass
import json
import os
import shlex
import sys
from pathlib import Path

CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "claude-switcher"
CONFIG_FILE = CONFIG_DIR / "profiles.json"

# Переменные, которыми управляет утилита.
ENV_BASE_URL = "ANTHROPIC_BASE_URL"
ENV_API_KEY = "ANTHROPIC_API_KEY"
ENV_AUTH_TOKEN = "ANTHROPIC_AUTH_TOKEN"
MANAGED_VARS = (ENV_BASE_URL, ENV_API_KEY, ENV_AUTH_TOKEN)

# Подкоманды: имя → (алиасы, описание). Один источник и для argparse, и для автокомплита.
COMMANDS: dict[str, tuple[tuple[str, ...], str]] = {
    "list": (("ls",), "список профилей"),
    "add": ((), "добавить/обновить профиль"),
    "rm": (("remove",), "удалить профиль"),
    "use": ((), "активировать профиль (печатает export)"),
    "unset": ((), "сбросить переменные Claude"),
    "current": (("cur",), "показать активный профиль"),
    "names": ((), "имена профилей по одному в строке (для автокомплита)"),
    "completions": ((), "код автокомплита для шелла"),
    "shell-init": ((), "код shell-обёртки для config.fish / .zshrc"),
}

# Подкоманды, у которых позиционный аргумент — имя профиля (включая алиасы).
PROFILE_ARG_COMMANDS = ("use", "rm", "remove", "add")

# Флаги, забирающие следующее слово: при подсчёте позиции аргумента его надо пропустить.
VALUE_FLAGS = ("--shell", "--base-url", "--key", "--token")


def eprint(*args, **kwargs):
    """Печать в stderr (безопасно при eval)."""
    print(*args, file=sys.stderr, **kwargs)


# --- работа с конфигом -------------------------------------------------------

def load_config() -> dict:
    if not CONFIG_FILE.exists():
        return {"active": None, "profiles": {}}
    try:
        with CONFIG_FILE.open(encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError) as e:
        eprint(f"Ошибка чтения конфига {CONFIG_FILE}: {e}")
        sys.exit(1)
    data.setdefault("active", None)
    data.setdefault("profiles", {})
    return data


def save_config(data: dict) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    os.chmod(CONFIG_DIR, 0o700)
    # Пишем во временный файл и атомарно переименовываем, чтобы не побить конфиг.
    tmp = CONFIG_FILE.with_suffix(".json.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.write("\n")
        os.replace(tmp, CONFIG_FILE)
        os.chmod(CONFIG_FILE, 0o600)
    finally:
        if tmp.exists():
            tmp.unlink()


def emit_export(var: str, value: str, shell: str) -> str:
    if shell == "fish":
        return f"set -gx {var} {shlex.quote(value)}"
    return f"export {var}={shlex.quote(value)}"


def emit_unset(shell: str) -> str:
    if shell == "fish":
        return f"set -e {' '.join(MANAGED_VARS)}"
    return f"unset {' '.join(MANAGED_VARS)}"


def mask(secret: str) -> str:
    if not secret:
        return "(пусто)"
    if len(secret) <= 8:
        return "…" + secret[-2:]
    return secret[:3] + "…" + secret[-4:]


# --- команды -----------------------------------------------------------------

def cmd_list(args, cfg) -> int:
    profiles = cfg["profiles"]
    active = cfg["active"]
    if not profiles:
        eprint("Профилей нет. Добавьте: claude-switch add <name>")
        return 0
    eprint("Профили:")
    for name in sorted(profiles):
        p = profiles[name]
        marker = "*" if name == active else " "
        secret = p.get("api_key") or p.get("auth_token") or ""
        kind = "key" if p.get("api_key") else ("token" if p.get("auth_token") else "—")
        eprint(f" {marker} {name:<16} {p.get('base_url', '(default)'):<40} {kind}:{mask(secret)}")
    return 0


def cmd_add(args, cfg) -> int:
    name = args.name
    base_url = args.base_url
    api_key = args.key
    auth_token = args.token

    if base_url is None:
        base_url = input_stderr(f"base-url [{'оставить дефолт' if not args.token else ''}]: ").strip()
        base_url = base_url or None

    if api_key is None and auth_token is None:
        use_token = input_stderr("Тип секрета — api-key (k) или auth-token (t)? [k]: ").strip().lower()
        prompt = "auth-token: " if use_token == "t" else "api-key: "
        secret = getpass.getpass(prompt, stream=sys.stderr)
        if use_token == "t":
            auth_token = secret
        else:
            api_key = secret

    profile = {}
    if base_url:
        profile["base_url"] = base_url
    if api_key:
        profile["api_key"] = api_key
    if auth_token:
        profile["auth_token"] = auth_token

    if not profile.get("api_key") and not profile.get("auth_token"):
        eprint("Нужен api-key или auth-token. Профиль не сохранён.")
        return 1

    existed = name in cfg["profiles"]
    cfg["profiles"][name] = profile
    save_config(cfg)
    eprint(f"Профиль '{name}' {'обновлён' if existed else 'добавлен'}.")
    return 0


def cmd_rm(args, cfg) -> int:
    name = args.name
    if name not in cfg["profiles"]:
        eprint(f"Профиль '{name}' не найден.")
        return 1
    del cfg["profiles"][name]
    if cfg["active"] == name:
        cfg["active"] = None
    save_config(cfg)
    eprint(f"Профиль '{name}' удалён.")
    return 0


def pick_profile_interactive(cfg) -> str | None:
    names = sorted(cfg["profiles"])
    if not names:
        eprint("Профилей нет. Добавьте: claude-switch add <name>")
        return None
    eprint("Выберите профиль:")
    for i, name in enumerate(names, 1):
        marker = "*" if name == cfg["active"] else " "
        eprint(f" {marker} {i}) {name}")
    choice = input_stderr("Номер: ").strip()
    if not choice.isdigit() or not (1 <= int(choice) <= len(names)):
        eprint("Отмена.")
        return None
    return names[int(choice) - 1]


def cmd_use(args, cfg) -> int:
    name = args.name or pick_profile_interactive(cfg)
    if name is None:
        return 1
    if name not in cfg["profiles"]:
        eprint(f"Профиль '{name}' не найден.")
        return 1

    p = cfg["profiles"][name]
    cfg["active"] = name
    save_config(cfg)

    # Сначала очищаем все управляемые переменные, потом выставляем нужные —
    # чтобы не остался ключ от прошлого профиля.
    lines = [emit_unset(args.shell)]
    if p.get("base_url"):
        lines.append(emit_export(ENV_BASE_URL, p["base_url"], args.shell))
    if p.get("api_key"):
        lines.append(emit_export(ENV_API_KEY, p["api_key"], args.shell))
    if p.get("auth_token"):
        lines.append(emit_export(ENV_AUTH_TOKEN, p["auth_token"], args.shell))
    print("\n".join(lines))
    eprint(f"Активирован профиль '{name}'.")
    return 0


def cmd_unset(args, cfg) -> int:
    cfg["active"] = None
    save_config(cfg)
    print(emit_unset(args.shell))
    eprint("Переменные Claude сброшены.")
    return 0


def cmd_current(args, cfg) -> int:
    active = cfg["active"]
    if not active or active not in cfg["profiles"]:
        eprint("Активный профиль не выбран.")
        return 0
    p = cfg["profiles"][active]
    eprint(f"Активный профиль: {active}")
    eprint(f"  base-url: {p.get('base_url', '(default)')}")
    secret = p.get("api_key") or p.get("auth_token") or ""
    kind = "api-key" if p.get("api_key") else "auth-token"
    eprint(f"  {kind}: {mask(secret)}")
    return 0


def cmd_names(args, cfg) -> int:
    """Имена профилей в stdout — источник для автокомплита и скриптов.

    С --desc строки вида 'name\\tbase-url kind': fish показывает часть после
    таба как описание кандидата.
    """
    for name in sorted(cfg["profiles"]):
        if args.desc:
            p = cfg["profiles"][name]
            kind = "key" if p.get("api_key") else ("token" if p.get("auth_token") else "—")
            active = " *" if name == cfg["active"] else ""
            print(f"{name}\t{p.get('base_url', '(default)')} {kind}{active}")
        else:
            print(name)
    return 0


# --- автокомплит -------------------------------------------------------------

def all_command_names() -> list[str]:
    return [name for cmd, (aliases, _) in COMMANDS.items() for name in (cmd, *aliases)]


def fish_completions(py: str, sp: str) -> str:
    """Скрипт автокомплита для fish. Алиас ccs наследует его через --wraps."""
    subs = " ".join(PROFILE_ARG_COMMANDS)
    value_flags = " ".join(VALUE_FLAGS)
    lines = [
        "# Автокомплит claude-switch: подкоманды и имена профилей.",
        "# Алиас ccs подхватывает его сам (alias/функция ставит --wraps claude-switch).",
        "function __claude_switch_words --description 'завершённые слова строки, без флагов'",
        "    # --cut-at-cursor выбрасывает недописанное слово под курсором, так что",
        "    # тут только то, что уже введено целиком; words[1] — имя команды.",
        "    set -l words",
        "    set -l skip 0",
        "    for token in (commandline --current-process --tokenize --cut-at-cursor)",
        "        if test $skip -eq 1",
        "            set skip 0    # это значение предыдущего флага, не позиционный аргумент",
        "            continue",
        "        end",
        f"        if contains -- $token {value_flags}",
        "            set skip 1",
        "            continue",
        "        end",
        "        string match -q -- '-*' $token; and continue",
        "        set -a words $token",
        "    end",
        "    printf '%s\\n' $words",
        "end",
        "",
        "function __claude_switch_pos --description 'номер позиционного аргумента под курсором'",
        "    set -l cur (commandline --current-token)",
        '    if string match -q -- \'-*\' "$cur"',
        "        echo 0    # дописывается флаг, а не позиционный аргумент",
        "    else",
        "        echo (count (__claude_switch_words))",
        "    end",
        "end",
        "",
        "function __claude_switch_sub --description 'подкоманда в текущей строке'",
        "    set -l words (__claude_switch_words)",
        "    test (count $words) -ge 2; and echo $words[2]",
        "end",
        "",
        "complete -c claude-switch -f",
    ]
    for cmd, (aliases, help_text) in COMMANDS.items():
        for name in (cmd, *aliases):
            lines.append(
                "complete -c claude-switch -n 'test (__claude_switch_pos) -eq 1' "
                f"-a {shlex.quote(name)} -d {shlex.quote(help_text)}"
            )
    lines.append(
        "complete -c claude-switch -n 'test (__claude_switch_pos) -eq 2; "
        f'and contains -- "$(__claude_switch_sub)" {subs}\' '
        f"-a '(command {py} {sp} names --desc)'"
    )
    return "\n".join(lines)


def posix_completions(py: str, sp: str) -> str:
    """Скрипт автокомплита для bash/zsh (в zsh — через bashcompinit)."""
    cmds = shlex.quote(" ".join(all_command_names()))
    subs = "|".join(PROFILE_ARG_COMMANDS)
    value_flags = "|".join(VALUE_FLAGS)
    return f"""# Автокомплит claude-switch: подкоманды и имена профилей.
_claude_switch_complete() {{
  local cur sub name i pos skip
  cur=${{COMP_WORDS[COMP_CWORD]}}
  # Позиция слова под курсором среди позиционных аргументов и первая подкоманда.
  sub=""; pos=1; skip=0
  for ((i = 1; i < COMP_CWORD; i++)); do
    if [ "$skip" = 1 ]; then
      # значение флага; '=' из '--shell=fish' bash отдаёт отдельным словом
      [ "${{COMP_WORDS[i]}}" = "=" ] || skip=0
      continue
    fi
    case ${{COMP_WORDS[i]}} in
      {value_flags}) skip=1; continue ;;
      -*) continue ;;
    esac
    pos=$((pos + 1))
    [ -n "$sub" ] || sub=${{COMP_WORDS[i]}}
  done

  COMPREPLY=()
  if [ "$pos" = 1 ]; then
    COMPREPLY=($(compgen -W {cmds} -- "$cur"))
    return
  fi
  [ "$pos" = 2 ] || return
  case "$sub" in
    {subs}) ;;
    *) return ;;
  esac
  # Имена читаем построчно: compgen -W побил бы кавычки и пробелы в имени.
  while IFS= read -r name; do
    case "$name" in "$cur"*) COMPREPLY+=("$name") ;; esac
  done < <(command {py} {sp} names 2>/dev/null)
}}
if [ -n "${{ZSH_VERSION-}}" ]; then
  autoload -Uz bashcompinit 2>/dev/null && bashcompinit 2>/dev/null
fi
complete -F _claude_switch_complete claude-switch ccs 2>/dev/null"""


def completions_for(shell: str) -> str:
    py = shlex.quote(sys.executable)
    sp = shlex.quote(str(Path(__file__).resolve()))
    return fish_completions(py, sp) if shell == "fish" else posix_completions(py, sp)


def cmd_completions(args, cfg) -> int:
    print(completions_for(args.shell))
    return 0


def cmd_shell_init(args, cfg) -> int:
    script_path = Path(__file__).resolve()
    py = shlex.quote(sys.executable)
    sp = shlex.quote(str(script_path))

    if args.shell == "fish":
        # В fish команды use/unset выводят `set -gx ...`; eval применяет их к шеллу.
        print(f"""function claude-switch
    switch "$argv[1]"
        case use unset
            eval (command {py} {sp} --shell fish $argv | string collect)
        case '*'
            command {py} {sp} $argv
    end
end
alias ccs=claude-switch""")
        print()
        print(completions_for("fish"))
        return 0

    print(f"""claude-switch() {{
  case "$1" in
    use|unset)
      eval "$(command {py} {sp} --shell posix "$@")"
      ;;
    *)
      command {py} {sp} "$@"
      ;;
  esac
}}
alias ccs=claude-switch""")
    print()
    print(completions_for("posix"))
    return 0


def input_stderr(prompt: str) -> str:
    """input(), но prompt идёт в stderr (важно при eval)."""
    eprint(prompt, end="")
    sys.stderr.flush()
    try:
        return sys.stdin.readline().rstrip("\n")
    except EOFError:
        return ""


# --- argparse ----------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="claude-switch",
        description="Переключатель сетапов env (base-url + api-key) для Claude.",
    )
    parser.add_argument(
        "--shell",
        choices=["posix", "fish"],
        default="posix",
        help="синтаксис для use/unset (posix=bash/zsh, fish). По умолчанию posix.",
    )
    sub = parser.add_subparsers(dest="command")

    def add_cmd(name: str) -> argparse.ArgumentParser:
        aliases, help_text = COMMANDS[name]
        return sub.add_parser(name, aliases=list(aliases), help=help_text)

    p_list = add_cmd("list")
    p_list.set_defaults(func=cmd_list)

    p_add = add_cmd("add")
    p_add.add_argument("name")
    p_add.add_argument("--base-url", dest="base_url", default=None)
    p_add.add_argument("--key", dest="key", default=None, help="api-key (иначе спросит без эха)")
    p_add.add_argument("--token", dest="token", default=None, help="auth-token вместо api-key")
    p_add.set_defaults(func=cmd_add)

    p_rm = add_cmd("rm")
    p_rm.add_argument("name")
    p_rm.set_defaults(func=cmd_rm)

    p_use = add_cmd("use")
    p_use.add_argument("name", nargs="?", default=None)
    p_use.set_defaults(func=cmd_use)

    p_unset = add_cmd("unset")
    p_unset.set_defaults(func=cmd_unset)

    p_cur = add_cmd("current")
    p_cur.set_defaults(func=cmd_current)

    p_names = add_cmd("names")
    p_names.add_argument("--desc", action="store_true",
                         help="дописать через таб base-url и тип секрета (описание для fish)")
    p_names.set_defaults(func=cmd_names)

    p_comp = add_cmd("completions")
    p_comp.set_defaults(func=cmd_completions)

    p_init = add_cmd("shell-init")
    p_init.set_defaults(func=cmd_shell_init)

    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "command", None):
        parser.print_help(sys.stderr)
        return 1
    cfg = load_config()
    return args.func(args, cfg)


if __name__ == "__main__":
    sys.exit(main())
