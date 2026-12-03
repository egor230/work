# Запуск Python-скриптов через `myvenv` из Nemo

## Задача

При клике по `.py` скриптам в `/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/Project` запускать их через виртуальное окружение:

```bash
PYTHON_EXECUTABLE="/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/Project/myvenv/bin/python"
```

Пример целевого запуска для `рамка.py`:

```bash
PYTHON_EXECUTABLE="/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/Project/myvenv/bin/python" # Путь к скрипту
SCRIPT_PATH="/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/Project/рамка.py"; # Команда для запуска:
"$PYTHON_EXECUTABLE" "$SCRIPT_PATH";
```

## Симптомы

- При клике по `рамка.py` появлялся «крестик»/ощущение зависания.
- В логах wrapper после клика пользователя не было новых записей — значит запуск шёл не через MIME-обработчик `.desktop`.

## Причины

1. **Nemo запускает исполняемые текстовые файлы напрямую**  
   Проверка:
   ```bash
   gsettings get org.nemo.preferences executable-text-activation
   # 'launch'
   ```
   `рамка.py` был исполняемым (`chmod 755`) и без корректного shebang, поэтому Nemo пытался выполнить файл напрямую, а не через ассоциацию MIME.

2. **Пробелы в пути к Python ломают обычный shebang ядра**  
   Путь содержит пробелы: `.../linux must have/...`. Ядро Linux разбивает строку shebang по пробелам, поэтому обычный:
   ```python
   #!/mnt/.../linux must have/.../myvenv/bin/python
   ```
   не работает как ожидается. При прямом запуске файл уходил в shell и падал с ошибками вида `from: not found`.

3. **Поведение самого `рамка.py` похоже на «зависание»**  
   `рамка.py` — полноэкранный прозрачный PyQt6 overlay (`FramelessWindowHint + WA_TranslucentBackground`). Он ждёт действия мыши:
   - ЛКМ — выбрать область (2 клика: начало/конец рамки), затем создаётся скриншот;
   - ПКМ — скриншот всего экрана.

   Это нормальное поведение, а не зависание.

## Что сделано

### 1. Исправлен `рамка.py` для прямого запуска из Nemo

Файл: `/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/Project/рамка.py`

Добавлен polyglot-shebang, который корректно работает при пробелах в пути и запускает именно venv Python:

```python
#!/bin/sh
"exec" "/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/Project/myvenv/bin/python" "$0" "$@"
import json, os, pyautogui, subprocess, sys, time
...
```

Как это работает:
- Ядро запускает `/bin/sh` (без пробелов в пути).
- `sh` выполняет `exec` и заменяет процесс на venv Python со скриптом и аргументами.
- Для Python первые строки безопасны: `#!/bin/sh` — комментарий, строка `"exec" ...` — просто строковый литерал.

### 2. Создан wrapper с активацией venv и логированием

Файл: `/home/egor/.local/bin/project-myvenv-python`

```bash
#!/bin/bash
VENV_DIR="/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/Project/myvenv"
PYTHON_EXECUTABLE="$VENV_DIR/bin/python"
LOG="/tmp/opencode/project-myvenv-python.log"

{
  echo "=== $(date '+%F %T') ==="
  echo "PWD: $PWD"
  echo "ARGS: $#"
  for a in "$@"; do echo "  [$a]"; done
} >> "$LOG"

# Activate venv for scripts that rely on VIRTUAL_ENV/PATH
if [ -f "$VENV_DIR/bin/activate" ]; then
  # shellcheck disable=SC1091
  source "$VENV_DIR/bin/activate"
fi

if [ $# -lt 1 ]; then
  exec "$PYTHON_EXECUTABLE"
fi

target="$1"
if [ -e "$target" ]; then
  cd "$(dirname "$target")" || exit 1
fi

"$PYTHON_EXECUTABLE" "$@" >>"$LOG" 2>&1
rc=$?
echo "EXIT:$rc" >> "$LOG"

if [ $rc -ne 0 ]; then
  if [ -t 0 ]; then
    echo
    echo "[project-myvenv-python] Exit code: $rc (see $LOG)"
    echo "Press Enter to close..."
    read -r
  fi
fi
exit $rc
```

Назначение:
- активирует `myvenv` (`source .../activate`);
- переходит в каталог скрипта (удобно для относительных путей);
- запускает скрипт через `myvenv/bin/python`;
- пишет аргументы/вывод/код выхода в `/tmp/opencode/project-myvenv-python.log`.

### 3. Создан `.desktop`-обработчик для MIME-ассоциации `.py`

Файл: `/home/egor/.local/share/applications/project-myvenv-python.desktop`

```ini
[Desktop Entry]
Version=1.0
Type=Application
Name=Python (Project myvenv)
Name[ru]=Python (myvenv проекта)
Comment=Run Python scripts with Project myvenv
Comment[ru]=Запуск Python-скриптов через myvenv проекта
Exec=/home/egor/.local/bin/project-myvenv-python %f
Icon=python
Terminal=false
Categories=Development;
MimeType=text/x-python;text/x-python3;application/x-python-code;text/x-python2;
StartupNotify=true
NoDisplay=false
```

Почему `Terminal=false`: для GUI-скриптов (в т.ч. overlay `рамка.py`) лишнее окно терминала мешает. Ошибки пишутся в лог.

### 4. Назначен обработчик по умолчанию для Python MIME-типы

Файл: `~/.config/mimeapps.list`

В `[Default Applications]` добавлено:

```ini
text/x-python=project-myvenv-python.desktop
text/x-python3=project-myvenv-python.desktop
application/x-python-code=project-myvenv-python.desktop
```

В `[Added Associations]` добавлено:

```ini
text/x-python=project-myvenv-python.desktop;org.x.editor.desktop;
text/x-python3=project-myvenv-python.desktop;org.x.editor.desktop;
application/x-python-code=project-myvenv-python.desktop;org.x.editor.desktop;
```

Обновление базы desktop-файлов:

```bash
update-desktop-database /home/egor/.local/share/applications
```

## Проверка

### Проверка MIME

```bash
xdg-mime query default text/x-python
xdg-mime query default text/x-python3
xdg-mime query default application/x-python-code
```

Ожидаемый результат: `project-myvenv-python.desktop`.

### Проверка wrapper

```bash
/home/egor/.local/bin/project-myvenv-python --version
```

Ожидаемый результат: `Python 3.12.3` из `/mnt/.../Project/myvenv/bin/python`.

### Проверка прямого запуска `рамка.py`

```bash
timeout 8 "/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/Project/рамка.py"
ps aux | grep 'рамка.py' | grep -v grep
```

Ожидаемый процесс: `/mnt/.../Project/myvenv/bin/python /mnt/.../Project/рамка.py`.

### Проверка через MIME/desktop handler

```bash
gio launch /home/egor/.local/share/applications/project-myvenv-python.desktop \
  "/mnt/807EB5FA7EB5E954/soft/Virtual_machine/linux must have/python_linux/Project/рамка.py"
tail -n 40 /tmp/opencode/project-myvenv-python.log
```

В логе должен быть запуск с аргументом `рамка.py`.

## Диагностика при проблемах

1. Проверить, через что Nemo запускает исполняемые текстовые файлы:
   ```bash
   gsettings get org.nemo.preferences executable-text-activation
   ```
   Если `'launch'`, для исполняемых `.py` без корректного shebang будет прямой запуск файла.

2. Проверить лог wrapper:
   ```bash
   tail -n 60 /tmp/opencode/project-myvenv-python.log
   ```

3. Проверить shebang у конкретного `.py`:
   ```bash
   head -n 2 /path/to/script.py
   ```
   Если путь к интерпретатору содержит пробелы, обычный shebang `#!... python` ненадёжен; использовать polyglot через `/bin/sh` + `exec`.

4. Проверить права на файл:
   ```bash
   ls -la /path/to/script.py
   ```
   Исполняемый файл (`+x`) при `executable-text-activation='launch'` может запускаться напрямую, минуя MIME-ассоциацию.

## Итог

Рабочая схема для `рамка.py` и `.py`-файлов проекта:
- MIME-ассоциация `.py` → `project-myvenv-python.desktop` → wrapper → активация `myvenv` → запуск через `myvenv/bin/python`.
- Для прямого запуска исполняемых `.py` в Nemo (`executable-text-activation='launch'`) используется polyglot-shebang с абсолютным путём к `myvenv/bin/python`.
