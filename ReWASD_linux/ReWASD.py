#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Сгенерировано сборщиком build_3files.py из оригинальных исходников.
# Логика не изменена — убраны только межмодульные импорты и блоки __main__.
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ReWASD Linux — единая программа в визуальном стиле reWASD 9.3.
Дизайн: панели #2E2E33, акцент #F8C000, шрифт Barlow, line-art иллюстрации.
Функционал: эмуляция геймпада (evdev/uinput) + настройки мыши и клавиатуры
из существующих проектов пользователя (mouse/ и Editor_settings_for_Xbox360.py).
"""
import os
import sys
import json
import copy
import re
import subprocess
import math
import collections
import traceback
import time as time_module
from pynput import keyboard as pynput_keyboard
import mss
from datetime import datetime
from PIL import Image
from pathlib import Path

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QFrame, QLabel, QPushButton, QComboBox,
    QListWidget, QListWidgetItem, QStackedWidget, QVBoxLayout, QHBoxLayout,
    QGridLayout, QTableWidget, QTableWidgetItem, QCheckBox, QRadioButton,
    QButtonGroup, QSlider, QDialog, QFileDialog, QMessageBox, QScrollArea,
    QProgressBar, QSizePolicy, QHeaderView, QSplitter, QAbstractItemView, QSpinBox,
    QStyledItemDelegate, QStyleOptionViewItem, QGraphicsView, QGraphicsScene,
    QGraphicsProxyWidget, QTextEdit, QSystemTrayIcon, QMenu, QInputDialog,
    QFormLayout, QLineEdit, QDoubleSpinBox,
)
from PyQt6.QtCore import Qt, QSize, QRect, QRectF, QPointF, QPoint, pyqtSignal, QTimer, QEvent, QThread
from PyQt6.QtGui import QPixmap, QFont, QFontMetrics, QIcon, QColor, QPainter, QPen, QBrush, QTextCursor

HERE = Path(__file__).resolve().parent
CORE = HERE  # данные проектов лежат в корне — отдельная папка core/ не нужна
ASSETS = HERE / "assets"
sys.path.insert(0, str(HERE))
# Каталог исходного голосового скрипта: модули подключаются только при
# запуске голоса, чтобы не тормозить старт программы тяжёлыми библиотеками.
VOICE_PROJECT_DIR = HERE.parent.parent / "Project"


def voice_sys_path():
    path = str(VOICE_PROJECT_DIR)
    if path not in sys.path:
        sys.path.insert(0, path)
    return path

# --- функционал из исходных проектов ---
# Импорты из двух других файлов сборки
from appearance import (
    GamepadWidget, InteractiveZone, ZONE_DEFINITIONS, KEY_MAPPER,
    VirtualKeyboard, InteractiveMouse, KeyboardWidget,
)
from library import (LIST_MOUSE_BUTTONS, Worker, GAMEPAD_EC, MouseSettingApp,
                     dict_save, add_text_pytq5, defaut_list_mouse_buttons,
                     cleanup_empty_script_entries, scripts_to_text,
                     check_current_active_window, sync_paths_from_profiles, gp_log)

SETTINGS_FILE = HERE / "settings.json"
LOCK_FILE = Path("/tmp/rewasd_linux_single_instance.lock")


def acquire_single_instance():
    """Не дать запуститься второму экземпляру программы.

    Без рекурсии: при битом lock-файле делается ровно одна повторная попытка.
    """
    def _create():
        fd = os.open(str(LOCK_FILE), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        try:
            os.write(fd, str(os.getpid()).encode())
        finally:
            os.close(fd)
        return True

    try:
        return _create()
    except FileExistsError:
        try:
            pid = int(LOCK_FILE.read_text().strip())
        except (ValueError, OSError):
            pid = None
        if pid is not None:
            try:
                os.kill(pid, 0)  # живой процесс — действительно второй запуск
                return False
            except ProcessLookupError:
                pass            # процесс мёртв — lock устарел
            except PermissionError:
                return False    # процесс есть, сигналы запрещены — не пускаем второй
            except OSError:
                pass
        try:
            LOCK_FILE.unlink(missing_ok=True)  # мёртвый/битый lock — чистим
        except Exception:
            return False                       # не смогли убрать — лучше не запускать
        try:
            return _create()                   # одна повторная попытка
        except FileExistsError:
            return False
        except Exception:
            return True
    except Exception:
        return True  # lock-файл недоступен — не мешаем запуску


def release_single_instance():
    try:
        LOCK_FILE.unlink()
    except Exception:
        pass


def _migrate_json_files():
    """Собрать данные старых JSON в единый settings.json.

    Исходные файлы НЕ удаляются: если пользователь позже правит профиль в
    редакторе Xbox 360, данные остаются доступными для сверки/переноса.
    """
    try:
        data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"), strict=False) \
            if SETTINGS_FILE.exists() else {}
    except Exception:
        data = {}
    changed = False
    for key, filename in (("mouse_data", "settings control mouse buttons.json"),
                          ("gamepad_data", "editor_for_Xbox360_app_settings.json"),
                          ("voice_data", "settings_voice_game_control_linux.json")):
        if key not in data:
            old = HERE / filename
            if not old.exists() and key == "voice_data":
                old = VOICE_PROJECT_DIR / filename  # файл голосового скрипта
            if old.exists():
                try:
                    raw = old.read_bytes()
                    try:
                        text = raw.decode("utf-8")
                    except UnicodeDecodeError:
                        text = raw.decode("cp1251")  # у голосового файла cp1251
                    imported = json.loads(text, strict=False)
                    if key == "voice_data":
                        # Приводим к схеме единых настроек программы.
                        imported = {
                            "Gamer": imported.get("Gamer", {}),
                            "last_pfofile": imported.get("last_pfofile", "vosk"),
                            "start_startup": bool(imported.get("start_startup", False)),
                        }
                    data[key] = imported
                    changed = True
                except Exception:
                    pass
    if changed:
        SETTINGS_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2),
                                 encoding="utf-8")
    # Раньше здесь старые JSON удалялись. Из-за этого правки, сделанные в
    # редакторе Xbox 360 после первого запуска, становились недоступны.
    # Оставляем файлы на месте — автоматический импорт по-прежнему только
    # один раз, но исходные данные не теряются.


def _normalize_scripts_file():
    """Однократно убрать старые отступы continuation-строк в скриптах."""
    try:
        if not SETTINGS_FILE.exists():
            return
        data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"), strict=False)
        before = json.dumps(data, sort_keys=True, ensure_ascii=False)
        scripts_to_text(data.get("mouse_data", {}))
        after = json.dumps(data, sort_keys=True, ensure_ascii=False)
        if before != after:
            SETTINGS_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2),
                                     encoding="utf-8")
    except Exception:
        pass


def _normalize_voice_keys():
    """Однократная нормализация голосовых команд: key1 → 1."""
    try:
        if not SETTINGS_FILE.exists():
            return
        data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"), strict=False)
        gamer = (data.get("voice_data") or {}).get("Gamer") or {}
        changed = False
        for phrase, key in list(gamer.items()):
            if isinstance(key, str) and key.lower().startswith("key") and key[3:].isdigit():
                gamer[phrase] = key[3:]
                changed = True
        if changed:
            SETTINGS_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2),
                                     encoding="utf-8")
    except Exception:
        pass


_migrate_json_files()
_normalize_voice_keys()
_normalize_scripts_file()

GAMEPAD_IMAGE = ASSETS / "gamepad_minimal.png"
SCREENSHOT = HERE / "screenshot.png"
BANNER_SEND_INPUT = ASSETS / "Resources_011.png"
ILLUS_SELECT = ASSETS / "Resources_000.png"
ILLUS_DARK = ASSETS / "Resources_010.png"
PROFILE_SHOT = ASSETS / "Resources_062.png"

ACCENT = "#F8C000"
BLUE = "#09518A"
MUTED = "#999999"

# Клавиши для выпадающих списков
KEY_LIST = sorted(set(list(KEY_MAPPER.default_mapping().values()) + [
    "KEY_SPACE", "KEY_ENTER", "KEY_ESC", "KEY_BACKSPACE", "KEY_TAB",
    "KEY_LEFTSHIFT", "KEY_RIGHTSHIFT", "KEY_LEFTCTRL", "KEY_RIGHTCTRL",
    "KEY_LEFTALT", "KEY_RIGHTALT", "KEY_UP", "KEY_DOWN", "KEY_LEFT", "KEY_RIGHT",
    "KEY_W", "KEY_A", "KEY_S", "KEY_D", "KEY_Q", "KEY_E", "KEY_R", "KEY_F",
    "KEY_1", "KEY_2", "KEY_3", "KEY_4", "KEY_5", "KEY_6", "KEY_7", "KEY_8", "KEY_9", "KEY_0",
    "KEY_KP8", "KEY_KP2", "KEY_KP4", "KEY_KP6", "KEY_KPENTER",
]))
# Порядок, который задал пользователь:
# левая, правая, колесо вверх, средняя, колесо вниз, 1 боковая, 2 боковая.
MOUSE_BUTTONS = ["LBUTTON", "RBUTTON", "WHEEL_UP", "MBUTTON", "WHEEL_DOWN",
                 "SIDE_BUTTON", "EXTRA_BUTTON"]
MOUSE_BUTTON_LABELS = ["Левая кнопка", "Правая кнопка", "Колесо вверх",
                       "Средняя кнопка", "Колесо вниз", "1 боковая", "2 боковая"]
# Имена кнопок в секции script_mouse движка.
ENGINE_BUTTON_NAMES = {"LBUTTON": "LBUTTON", "RBUTTON": "RBUTTON",
                       "MBUTTON": "WHEEL_MOUSE_BUTTON", "SIDE_BUTTON": "XBUTTON1",
                       "EXTRA_BUTTON": "XBUTTON2", "WHEEL_UP": "SCROLL_UP",
                       "WHEEL_DOWN": "SCROLL_DOWN"}
# Порядок кнопок в мышином движке другой: ...MBUTTON, WHEEL_UP, WHEEL_DOWN,
# SIDE1, SIDE2. Без преобразования привязки колеса и боковых кнопок
# записывались не в те слоты.
MOUSE_INDEX_TO_ENGINE = [0, 1, 3, 2, 4, 5, 6]

# Кнопки мыши в списках назначения (вкладки «Геймпад» и «Мышь»).
# Идут первыми, чтобы их не приходилось искать в конце списка KEY_*.
ASSIGN_MOUSE_ACTIONS = [
    ("Left button", "LBUTTON"),
    ("Right button", "RBUTTON"),
    ("Middle button", "MBUTTON"),
    ("Side button left (back)", "XBUTTON1"),
    ("Side button right (forward)", "XBUTTON2"),
    ("Wheel up", "SCROLL_UP"),
    ("Wheel down", "SCROLL_DOWN"),
]


def enable_combo_scroll(combo):
    """Видимая полоса прокрутки в длинном выпадающем списке."""
    try:
        combo.setMaxVisibleItems(12)
        combo.view().setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
    except Exception:
        pass


def add_assign_items(combo):
    """Порядок: мышь → стрелки → буквы → остальные. Без префиксов в подписях."""
    used = set()
    for label, value in ASSIGN_MOUSE_ACTIONS:
        combo.addItem(label, value)
        used.add(value)
    for label in ("Up", "Down", "Left", "Right"):
        value = "KEY_" + label.upper()
        combo.addItem(label, value)
        used.add(value)
    for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        value = "KEY_" + letter
        combo.addItem(letter, value)
        used.add(value)
    for key in KEY_LIST:
        if key in used:
            continue
        combo.addItem(key.replace("KEY_", ""), key)
        used.add(key)
    enable_combo_scroll(combo)


def assign_value(combo):
    """Сохраняемое значение: itemData мыши или текст клавиши."""
    return combo.currentData() or combo.currentText()


def set_assign_combo(combo, value):
    """Восстановить назначение по значению или старому тексту."""
    if combo is None or not value:
        return
    idx = combo.findData(value)
    if idx < 0 and str(value).startswith("KEY_"):
        idx = combo.findText(str(value)[4:])   # старый текст без префикса
    if idx < 0:
        idx = combo.findText(value)
    if idx >= 0:
        combo.setCurrentIndex(idx)
    else:
        combo.addItem(value, value)
        combo.setCurrentIndex(combo.count() - 1)


# Кнопки геймпада в выпадающих списках сгруппированы как на самом геймпаде
# (левый стик, правый стик, всё по порядку), а не по алфавиту.
GAMEPAD_BUTTON_GROUPS = [
    ("Основные кнопки", ("A", "B", "X", "Y")),
    ("Бамперы и триггеры", ("LEFT_SHOULDER", "RIGHT_SHOULDER",
                           "LEFT_TRIGGER", "RIGHT_TRIGGER")),
    ("D-pad", ("DPAD_UP", "DPAD_DOWN", "DPAD_LEFT", "DPAD_RIGHT")),
    ("Левый стик", ("LEFT_THUMB_PRESSED", "LEFT_THUMB_UP", "LEFT_THUMB_DOWN",
                    "LEFT_THUMB_LEFT", "LEFT_THUMB_RIGHT")),
    ("Правый стик", ("RIGHT_THUMB_PRESSED", "RIGHT_THUMB_UP", "RIGHT_THUMB_DOWN",
                     "RIGHT_THUMB_LEFT", "RIGHT_THUMB_RIGHT")),
    ("Меню", ("BACK", "START", "GUIDE")),
]


def add_gamepad_button_items(combo, friendly=None):
    """Заполнить список кнопок геймпада по группам.

    Заголовок группы — невыбираемый (disabled) элемент без данных,
    поэтому `currentData()` никогда не вернёт заголовок, а поиск
    `findData("A")` и сохранение привязок работают как раньше.
    """
    friendly = friendly or {}
    known = {z[1] for z in ZONE_DEFINITIONS}
    seen = set()
    for title, logicals in GAMEPAD_BUTTON_GROUPS:
        items = [lg for lg in logicals if lg in known and lg not in seen]
        if not items:
            continue
        combo.addItem("── %s ──" % title, None)
        item = combo.model().item(combo.count() - 1)
        if item is not None:
            item.setEnabled(False)   # заголовок нельзя выбрать
        for lg in items:
            combo.addItem(friendly.get(lg, lg), lg)
            seen.add(lg)
    # Страховка: кнопка из ZONE_DEFINITIONS, забытая в группах, не пропадёт.
    for z in ZONE_DEFINITIONS:
        if z[1] not in seen:
            combo.addItem(friendly.get(z[1], z[1]), z[1])
    # Первым выбран настоящий пункт, а не заголовок группы.
    for i in range(combo.count()):
        if combo.itemData(i) is not None:
            combo.setCurrentIndex(i)
            break


# Клавиши для голосовых команд. Берём без импорта libs_voice: тот модуль тянет
# torch/whisper и тормозил бы запуск программы. Список покрывает команды из
# исходного файла настроек (key1..key4, E, C, R, F, G, F5, F8).
# Имена, которые реально понимает work_key из libs_voice.
VOICE_WORK_KEY_NAMES = {
    "SPACE": "space", "RETURN": "Return", "ESC": "Escape",
    "BACK": "BackSpace", "TAB": "Tab", "HOME": "Home", "END": "End",
    "INSERT": "Insert", "DELETE": "Delete", "SHIFT": "Shift_L",
    "CONTROL": "Control_L", "ALT": "Alt_L",
}

VOICE_KEYS = (
    # Стрелки сразу после мыши, затем буквы, потом цифры и служебные клавиши.
    ["Up", "Down", "Left", "Right"] +
    [chr(c) for c in range(ord("A"), ord("Z") + 1)] +
    [str(i) for i in range(10)] +
    [f"F{i}" for i in range(1, 13)] +
    ["SPACE", "RETURN", "ESC", "BACK", "TAB",
     "HOME", "END", "INSERT", "DELETE", "SHIFT", "CONTROL", "ALT"]
)
# Действия мыши в выпадающем списке голосовых команд: видимая подпись и
# внутреннее значение, которое сохраняется в JSON и обрабатывается движком.
VOICE_MOUSE_ACTIONS = [
    ("No action", "NONE"),
    ("Left button", "LBUTTON"),
    ("Right button", "RBUTTON"),
    ("Middle button", "MBUTTON"),
    ("Side button left (back)", "XBUTTON1"),
    ("Side button right (forward)", "XBUTTON2"),
    ("Wheel up", "SCROLL_UP"),
    ("Wheel down", "SCROLL_DOWN"),
]

# Зоны поверх контура геймпада из реWASD (координаты относительно картинки 600x530)
# Зоны подсветки берём из единого списка appearance.py — они совпадают
# с интерактивными зонами и с новым рисунком геймпада.
PAD_ZONES = [tuple(z) for z in ZONE_DEFINITIONS]


class PaddedItemDelegate(QStyledItemDelegate):
    """Небольшой отступ текста ячеек от левой границы колонки."""
    def paint(self, painter, option, index):
        opt = QStyleOptionViewItem(option)
        opt.rect.adjust(8, 0, 0, 0)
        super().paint(painter, opt, index)


class PadWidget(GamepadWidget):
    """Геймпад без обрезки: рисунок и зоны масштабируются вместе с окном."""
    def __init__(self, image_path, parent=None):
        super().__init__(image_path, parent)
        self._source_pixmap = QPixmap(image_path)
        # снимаем фиксированный размер, заданный в GamepadWidget
        self.setMinimumSize(300, 200)
        self.setMaximumSize(QSize(16777215, 16777215))
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._image_rect = QRect(0, 0, self.width(), self.height())
        self._zoom = 1.0          # масштаб картинки колесом мыши
        self._pan = QPointF(0, 0)  # смещение картинки при перетаскивании
        self._pan_drag_start = None
        self._pan_start = QPointF(0, 0)

    def _load_and_crop_image(self, path):
        # весь рисунок, без обрезки; дальнейший масштаб — в resizeEvent
        return QPixmap(path)

    def _layout_image(self):
        """Прямоугольник картинки с сохранением пропорций внутри виджета."""
        w, h = self.width(), self.height()
        if self._source_pixmap.isNull() or w <= 0 or h <= 0:
            return QRect(0, 0, max(w, 1), max(h, 1))
        sw, sh = self._source_pixmap.width(), self._source_pixmap.height()
        scale = min(w / sw, h / sh) * self._zoom
        nw, nh = max(1, int(sw * scale)), max(1, int(sh * scale))
        cx, cy = w / 2 + self._pan.x(), h / 2 + self._pan.y()
        return QRect(int(cx - nw / 2), int(cy - nh / 2), nw, nh)

    def _refresh_image(self):
        self._image_rect = self._layout_image()
        self.bg_pixmap = self._source_pixmap.scaled(
            self._image_rect.size(), Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation)
        self.update()

    def resizeEvent(self, event):
        self._refresh_image()
        super().resizeEvent(event)

    def wheelEvent(self, event):
        # В режиме правки колесо масштабирует картинку (зум к курсору).
        if not self._edit_enabled:
            return super().wheelEvent(event)
        cursor = event.position()
        r = self._image_rect
        nx = (cursor.x() - r.left()) / max(r.width(), 1)
        ny = (cursor.y() - r.top()) / max(r.height(), 1)
        factor = 1.12 if event.angleDelta().y() > 0 else 1 / 1.12
        new_zoom = max(1.0, min(6.0, self._zoom * factor))
        if new_zoom == self._zoom:
            return
        self._zoom = new_zoom
        self._refresh_image()
        r2 = self._image_rect
        self._pan += QPointF(cursor.x() - (r2.left() + nx * r2.width()),
                             cursor.y() - (r2.top() + ny * r2.height()))
        self._refresh_image()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            zone = self._zone_at(event.position())
            # пустое место — перетаскиваем саму картинку
            if self._edit_enabled and zone is None:
                self._pan_drag_start = event.position()
                self._pan_start = QPointF(self._pan)
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
                return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if self._pan_drag_start is not None:
            self._pan_drag_start = None
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            return
        super().mouseReleaseEvent(event)

    def _zone_rect(self, z, rect=None):
        r = rect if rect is not None else self._image_rect
        return QRectF(r.left() + z.rx * r.width(), r.top() + z.ry * r.height(),
                      z.rw * r.width(), z.rh * r.height())

    def _zone_at(self, pos):
        r = self._image_rect
        local = QPointF(pos.x() - r.left(), pos.y() - r.top())
        for z in reversed(self.zones):
            if z.contains(local, r.width(), r.height()):
                return z
        return None

    def mouseMoveEvent(self, event):
        if self._pan_drag_start is not None:
            pos = event.position()
            self._pan = self._pan_start + QPointF(
                pos.x() - self._pan_drag_start.x(),
                pos.y() - self._pan_drag_start.y())
            self._refresh_image()
            return
        if self._edit_mode and self._drag_zone and self._drag_start_pos:
            r = self._image_rect
            pos = event.position()
            dx = (pos.x() - self._drag_start_pos.x()) / max(r.width(), 1)
            dy = (pos.y() - self._drag_start_pos.y()) / max(r.height(), 1)
            z = self._drag_zone
            z.rx = max(0.0, min(1.0 - z.rw, self._drag_start_rx + dx))
            z.ry = max(0.0, min(1.0 - z.rh, self._drag_start_ry + dy))
            self.update()
            return
        super().mouseMoveEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = self._image_rect
        p.drawPixmap(r, self.bg_pixmap)
        for z in self.zones:
            rect = self._zone_rect(z)
            if z.current_binding:
                p.setPen(QPen(QColor(255, 255, 255, 90), 1, Qt.PenStyle.DashLine))
                p.setBrush(QBrush(QColor(255, 255, 255, 15)))
                if z.shape == "ellipse":
                    p.drawEllipse(rect)
                else:
                    p.drawRoundedRect(rect, 4, 4)
                self._paint_label(p, z, rect)
            if z.hovered and not z.pressed:
                self._paint_highlight(p, z, rect, 140, is_hover=True)
                self._paint_label(p, z, rect)
            if z.pressed:
                self._paint_highlight(p, z, rect, 200, is_hover=False)
                self._paint_label(p, z, rect)
        p.end()


class KeyboardImageWidget(QWidget):
    """Клавиатура, вписанная в виджет; кнопки подсвечиваются жёлтым при наведении."""
    def __init__(self, pixmap, buttons, parent=None):
        super().__init__(parent)
        self._pixmap = pixmap
        self._buttons = list(buttons)  # [(QRect, текст)] в координатах исходной картинки
        self._hovered = -1
        self._dest = QRect(0, 0, 1, 1)
        self.setMinimumSize(400, 140)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setStyleSheet("background:#302E2C;")
        self.setMouseTracking(True)

    def _map_to_source(self, pos):
        r = self._dest
        if r.width() <= 0 or r.height() <= 0:
            return QPointF(-1, -1)
        sw, sh = self._pixmap.width(), self._pixmap.height()
        return QPointF((pos.x() - r.left()) * sw / r.width(),
                       (pos.y() - r.top()) * sh / r.height())

    def mouseMoveEvent(self, event):
        src = self._map_to_source(event.position())
        found = -1
        for i, (rect, _text) in enumerate(self._buttons):
            if rect.contains(src.toPoint()):
                found = i
                break
        if found != self._hovered:
            self._hovered = found
            self.setCursor(Qt.CursorShape.PointingHandCursor if found >= 0
                           else Qt.CursorShape.ArrowCursor)
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        if self._hovered != -1:
            self._hovered = -1
            self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#302E2C"))
        if not self._pixmap.isNull():
            scaled = self._pixmap.scaled(
                self.size(), Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation)
            x = (self.width() - scaled.width()) // 2
            y = (self.height() - scaled.height()) // 2
            self._dest = QRect(x, y, scaled.width(), scaled.height())
            p.drawPixmap(x, y, scaled)

            if 0 <= self._hovered < len(self._buttons):
                rect, text = self._buttons[self._hovered]
                sw, sh = self._pixmap.width(), self._pixmap.height()
                hi = QRectF(self._dest.left() + rect.left() * self._dest.width() / sw,
                            self._dest.top() + rect.top() * self._dest.height() / sh,
                            rect.width() * self._dest.width() / sw,
                            rect.height() * self._dest.height() / sh)
                # только подсветка существующей клавиши — без новой кнопки и текста
                p.setPen(QPen(QColor("#F8C000"), 2))
                p.setBrush(QBrush(QColor(248, 192, 0, 70)))
                p.drawRoundedRect(hi.adjusted(1, 1, -1, -1), 2, 2)
        p.end()


class ScreenshotWidget(QWidget):
    """Скриншот с выделением oblastи мышью (рамка эмблемы)."""
    selection_changed = pyqtSignal(dict)

    def __init__(self, path, parent=None):
        super().__init__(parent)
        self._pixmap = QPixmap(str(path))
        self._rect = None       # рамка, которую рисуют прямо сейчас
        self._rects = []        # все сохранённые квадраты эмблем
        self._active_rect = -1  # квадрат выбранной строки таблицы (-1 = нет)
        self._drag_start = None
        self._zoom = 1.0   # масштаб скриншота, меняется кнопками +/−
        self.setMinimumHeight(200)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setStyleSheet("background:#1C1C20;")
        self.setMouseTracking(True)

    def _sync_size(self):
        """Минимальный размер = масштабированная картинка; иначе stretch на весь экран."""
        if self._pixmap.isNull():
            self.setMinimumSize(200, 150)
        else:
            self.setMinimumSize(max(200, int(self._pixmap.width() * self._zoom)),
                                max(150, int(self._pixmap.height() * self._zoom)))
        self.updateGeometry()

    def set_active_rect(self, index):
        """Подсветить квадрат выбранной строки таблицы (-1 = снять)."""
        try:
            index = int(index)
        except (TypeError, ValueError):
            index = -1
        if index != self._active_rect:
            self._active_rect = index
            self.update()

    def set_pixmap(self, path):
        pm = QPixmap(str(path))
        if not pm.isNull():
            self._pixmap = pm
            self._rect = None
            self._rects = []
            self._active_rect = -1
            self._zoom = 1.0
            self._sync_size()
            self.update()

    def clear_pixmap(self):
        """Пустое место вместо скриншота: у профиля его нет."""
        self._pixmap = QPixmap()
        self._rect = None
        self._rects = []
        self._active_rect = -1
        self._zoom = 1.0
        self._sync_size()
        self.update()

    def zoom_by(self, factor):
        """Приближение/отдаление с ограничением диапазона."""
        self._zoom = max(0.5, min(4.0, self._zoom * factor))
        self._sync_size()
        self.update()
        return self._zoom

    def _display_rect(self):
        if self._pixmap.isNull():
            return QRect(0, 0, max(self.width(), 1), max(self.height(), 1))
        target = QSize(max(1, int(self._pixmap.width() * self._zoom)),
                       max(1, int(self._pixmap.height() * self._zoom)))
        scaled = self._pixmap.scaled(
            target, Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation)
        return QRect((self.width() - scaled.width()) // 2,
                     (self.height() - scaled.height()) // 2,
                     scaled.width(), scaled.height())

    def _to_image(self, pos):
        r = self._display_rect()
        x = (pos.x() - r.left()) * self._pixmap.width() / max(r.width(), 1)
        y = (pos.y() - r.top()) * self._pixmap.height() / max(r.height(), 1)
        return QPoint(max(0, min(self._pixmap.width(), int(x))),
                      max(0, min(self._pixmap.height(), int(y))))

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and not self._pixmap.isNull():
            self._drag_start = self._to_image(event.position())
            self._rect = QRect(self._drag_start, self._drag_start)
            self.update()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_start is not None:
            self._rect = QRect(self._drag_start, self._to_image(event.position())).normalized()
            self.update()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._drag_start is not None and self._rect is not None:
            r = self._rect
            if r.width() > 2 and r.height() > 2:
                # Новый квадрат ДОБАВЛЯЕТСЯ к уже нарисованным: у каждого
                # своя эмблема и своя клавиша (нужно для QTE).
                self._rects.append(r)
                data = {"left": r.left(), "top": r.top(), "right": r.right(),
                        "bottom": r.bottom(), "width": r.width(), "height": r.height()}
                self.selection_changed.emit(data)
        self._drag_start = None
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#1C1C20"))
        if not self._pixmap.isNull():
            r = self._display_rect()
            p.drawPixmap(r.left(), r.top(), self._pixmap.scaled(
                r.size(), Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.SmoothTransformation))
            def draw_square(ir, index, active):
                disp = QRect(r.left() + int(ir.left() * r.width() / self._pixmap.width()),
                             r.top() + int(ir.top() * r.height() / self._pixmap.height()),
                             max(1, int(ir.width() * r.width() / self._pixmap.width())),
                             max(1, int(ir.height() * r.height() / self._pixmap.height())))
                p.setPen(QPen(QColor("#e74c3c"), 3 if active else 2,
                              Qt.PenStyle.SolidLine))
                p.setBrush(QBrush(QColor(231, 76, 60, 60)) if active
                           else Qt.BrushStyle.NoBrush)
                p.drawRect(disp)
                # Номер квадрата = номер строки в таблице макросов.
                p.drawText(disp.adjusted(4, 2, 0, 0),
                           Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop,
                           str(index))

            # Квадраты показываются только для активированной (выбранной)
            # строки таблицы: так сразу видно, где какая эмблема.
            if 0 <= self._active_rect < len(self._rects):
                draw_square(self._rects[self._active_rect],
                            self._active_rect + 1, True)
            if self._rect is not None:
                # Рамка, которую рисуют прямо сейчас.
                draw_square(self._rect, len(self._rects) + 1, True)
        else:
            p.setPen(QColor("#777777"))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter,
                       "Нет скриншота — нажмите «Добавить»")
        p.end()


def macro_log(message):
    """Единый лог цепочки макроса: скриншот → эмблема → действие."""
    try:
        with open(HERE / "macro_runtime.log", "a", encoding="utf-8") as out:
            out.write("%s %s\n" % (
                datetime.now().isoformat(timespec="milliseconds"), message))
    except Exception:
        pass


# Действия мыши в макросе. В COD3 RT/LT на клавиатуре соответствуют
# ЛКМ/ПКМ, поэтому макрос должен уметь нажимать кнопки мыши, а не только
# клавиши: {"ВИДИМОЕ_ИМЯ": (код, подпись для выбора)}.
MACRO_MOUSE_ACTIONS = [
    ("LBUTTON", "ЛКМ"), ("RBUTTON", "ПКМ"), ("MBUTTON", "СКМ"),
    ("XBUTTON1", "Боковая 1"), ("XBUTTON2", "Боковая 2"),
    ("SCROLL_UP", "Колесо ↑"), ("SCROLL_DOWN", "Колесо ↓"),
]


def macro_entry_regions(entry):
    """Все эмблемы записи: новый список regions или старая одиночная рамка.

    Старый формат (left/top/right/bottom прямо в записи) читается как один
    квадрат, поэтому существующие настройки продолжают работать.
    """
    if not isinstance(entry, dict):
        return []
    regions = []
    raw = entry.get("regions")
    if isinstance(raw, list):
        for item in raw:
            if isinstance(item, dict) and all(
                    key in item for key in ("left", "top", "right", "bottom")):
                regions.append(item)
    if not regions and all(key in entry for key in
                           ("left", "top", "right", "bottom")):
        regions.append({key: entry.get(key) for key in
                        ("left", "top", "right", "bottom", "width", "height",
                         "key", "script") if key in entry})
    return regions


def macro_region_action(region):
    """(клавиша, скрипт) одного квадрата."""
    if not isinstance(region, dict):
        return "", ""
    return (str(region.get("key", "") or "").strip(),
            str(region.get("script", "") or "").strip())


class MacroWatcher(QThread):
    """Ищет эмблему на экране и выполняет привязанное действие."""

    error_sig = pyqtSignal(str)

    def __init__(self, profile, shot, entry, threshold=0.65,
                 search_in_region=True, parent=None):
        super().__init__(parent)
        self.profile = profile
        self.shot = shot
        self.entry = dict(entry or {})
        try:
            self.threshold = min(0.99, max(0.30, float(threshold)))
        except (TypeError, ValueError):
            self.threshold = 0.65
        self.search_in_region = bool(search_in_region)
        self.running = True
        self.temp_dir = HERE / "macro_temp"
        self._last_trigger = 0.0
        self._last_log = 0.0

    def run(self):
        try:
            self._loop()
        except Exception as exc:
            macro_log("ERROR watcher: %s" % exc)
            self.error_sig.emit(str(exc))

    def _prepare_targets(self, cv2, template):
        """Шаблоны и действия каждого квадрата: список словарей."""
        targets = []
        for index, region in enumerate(macro_entry_regions(self.entry)):
            x1 = int(region.get("left", 0)); y1 = int(region.get("top", 0))
            x2 = int(region.get("right", 0)); y2 = int(region.get("bottom", 0))
            if x2 <= x1 or y2 <= y1:
                continue
            part = template[y1:y2, x1:x2]
            if part.size == 0:
                continue
            # Полный фрагмент и два центральных: фон вокруг эмблемы меняется,
            # а центральная часть иконки остаётся стабильной.
            ph, pw = part.shape[:2]
            crops = [(part, 0, 0),
                     (part[int(ph * 0.15):int(ph * 0.85),
                           int(pw * 0.15):int(pw * 0.85)], int(ph * 0.15), int(pw * 0.15)),
                     (part[int(ph * 0.3):int(ph * 0.7),
                           int(pw * 0.3):int(pw * 0.7)], int(ph * 0.3), int(pw * 0.3))]
            # Однотонные фрагменты дают вырожденный matchTemplate (ложные 1.0
            # в любом месте экрана) - такие варианты шаблона выбрасываем.
            # Яркость, а не цвет: у сплошного цветного фрагмента std по
            # каналам большой, а вариативности для поиска нет.
            crops = [c for c in crops
                     if c[0].size and float(
                         cv2.cvtColor(c[0], cv2.COLOR_BGR2GRAY).std()) >= 2.0]
            if not crops:
                macro_log("REGION #%d: однотонный шаблон пропущен" % (index + 1))
                continue
            key, script = macro_region_action(region)
            targets.append({"index": index, "key": key, "script": script,
                            "crops": crops, "last": 0.0,
                            "box": (x1, y1, x2, y2)})
        return targets

    def _loop(self):
        import cv2
        from PIL import Image
        import mss
        if not self.running:
            return
        os.makedirs(self.temp_dir, exist_ok=True)
        macro_log("START profile=%s shot=%s" % (self.profile, self.shot))
        template = cv2.imread(str(self.shot))
        if template is None:
            macro_log("STOP: шаблон не читается")
            return
        targets = self._prepare_targets(cv2, template)
        if not targets:
            macro_log("STOP: нет координат эмблемы")
            return
        macro_log("TEMPLATES ready=%d" % len(targets))
        with mss.mss() as grabber:
            while self.running:
                out = str(self.temp_dir / "current.png")
                raw = grabber.grab(grabber.monitors[1])
                Image.frombytes("RGB", raw.size, raw.rgb).save(out)
                frame = cv2.imread(out)
                if frame is None:
                    macro_log("WARN: frame not read")
                    self.msleep(600)
                    continue
                now = time_module.monotonic()
                fired = []
                best_all = (-1.0, 0)
                for target in targets:
                    best_score, bx, by, bw, bh = -1.0, 0, 0, 0, 0
                    # Ищем внутри квадрата (+40 px запас): значок там и появляется,
                    # а HUD в других местах больше не даёт ложных срабатываний.
                    if self.search_in_region:
                        x1, y1, x2, y2 = target["box"]
                        # Запас по координатам: значок при анимации может
                        # смещаться внутри области и чуть за её края.
                        margin = 80
                        sx1 = max(0, x1 - margin); sy1 = max(0, y1 - margin)
                        sx2 = min(frame.shape[1], x2 + margin)
                        sy2 = min(frame.shape[0], y2 + margin)
                        search = frame[sy1:sy2, sx1:sx2]
                    else:
                        sx1 = sy1 = 0
                        search = frame
                    if search.size:
                        for crop, oy, ox in target["crops"]:
                            if (crop.shape[0] > search.shape[0] or
                                    crop.shape[1] > search.shape[1]):
                                continue
                            result = cv2.matchTemplate(search, crop, cv2.TM_CCOEFF_NORMED)
                            _, score, _, loc = cv2.minMaxLoc(result)
                            if score > best_score:
                                best_score = score
                                bx, by = loc[0] - ox + sx1, loc[1] - oy + sy1
                                bw, bh = crop.shape[1], crop.shape[0]
                    if best_score > best_all[0]:
                        best_all = (best_score, target["index"], bx, by)
                    if (best_score >= self.threshold and now - target["last"] > 1.0 and
                            (target["key"] or target["script"])):
                        target["last"] = now
                        cv2.rectangle(frame, (bx, by), (bx + bw, by + bh),
                                      (0, 0, 255), 2)
                        cv2.imwrite(out, frame)
                        macro_log("FOUND #%d score=%.3f at=%s,%s key=%r" %
                                  (target["index"] + 1, best_score, bx, by,
                                   target["key"]))
                        fired.append(target)
                if fired:
                    # Несколько кнопок QTE нажимаются ОДНОВРЕМЕННО.
                    self._act_batch([(t["key"], t["script"]) for t in fired])
                if now - self._last_log > 5:
                    macro_log("SCAN best=%.3f region=#%d frame=%sx%s" %
                              (best_all[0], best_all[1] + 1,
                               frame.shape[1], frame.shape[0]))
                    self._last_log = now
                # Внутри квадрата поиск дешёвый - опрашиваем чаще, чтобы
                # не пропустить короткое окно QTE (225 мс = 250 - 10%).
                self.msleep(225 if self.search_in_region else 600)
        macro_log("LOOP END")

    @staticmethod
    def _mouse_button(name):
        """Кнопка pynput по имени действия (x1/x2 либо button8/button9 на X11)."""
        from pynput import mouse as pynput_mouse
        names = {
            "LBUTTON": ("left",),
            "RBUTTON": ("right",),
            "MBUTTON": ("middle",),
            "XBUTTON1": ("x1", "button8"),
            "XBUTTON2": ("x2", "button9"),
        }.get(name, ())
        for candidate in names:
            if hasattr(pynput_mouse.Button, candidate):
                return getattr(pynput_mouse.Button, candidate)
        return None

    def _act(self, key, script):
        """Действие одной эмблемы (совместимость со старым вызовом)."""
        self._act_batch([(key, script)])

    def _act_batch(self, actions):
        """Нажать все кнопки ОДНОВРЕМЕННО, удержать 150 мс и отпустить.

        QTE требует «две кнопки разом»: при последовательных нажатиях первая
        кнопка уже отпущена, когда начинается вторая, и комбинация не
        засчитывается.
        """
        try:
            from pynput import mouse as pynput_mouse
            from pynput import keyboard as pynput_keyboard
            mouse_ctl = pynput_mouse.Controller()
            kb_ctl = pynput_keyboard.Controller()
            held_mouse, held_keys, scripts, xte_keys = [], [], [], []
            for raw_key, raw_script in actions:
                key = str(raw_key or "").strip()
                script = str(raw_script or "").strip()
                if key:
                    upper = key.upper()
                    if upper in dict(MACRO_MOUSE_ACTIONS):
                        if upper == "SCROLL_UP":
                            mouse_ctl.scroll(0, 1)
                        elif upper == "SCROLL_DOWN":
                            mouse_ctl.scroll(0, -1)
                        else:
                            button = self._mouse_button(upper)
                            if button is None:
                                macro_log("KEY ERROR кнопка мыши не найдена: " + upper)
                            elif button not in held_mouse:
                                held_mouse.append(button)
                    else:
                        special = getattr(pynput_keyboard.Key, key.lower(), None)
                        target = special if special is not None else (
                            key if len(key) == 1 else None)
                        if target is None:
                            xte_keys.append(key)
                        elif target not in held_keys:
                            held_keys.append(target)
                if script:
                    scripts.append(script)
            if not (held_mouse or held_keys or scripts or xte_keys):
                macro_log("WARN: эмблема найдена, но действие не задано")
                return
            try:
                for button in held_mouse:
                    mouse_ctl.press(button)
                for key in held_keys:
                    kb_ctl.press(key)
                if held_mouse or held_keys:
                    # Короткое удержание: мгновенный клик в 0 мс игра на
                    # 60 fps могла не увидеть.
                    time_module.sleep(0.15)
            finally:
                for key in held_keys:
                    try:
                        kb_ctl.release(key)
                    except Exception:
                        pass
                for button in held_mouse:
                    try:
                        mouse_ctl.release(button)
                    except Exception:
                        pass
            if held_mouse:
                macro_log("MOUSE %s" % "+".join(
                    str(b).split(".")[-1] for b in held_mouse))
            if held_keys:
                macro_log("KEY %s" % "+".join(
                    str(k).split(".")[-1] for k in held_keys))
            for key in xte_keys:
                subprocess.run(["xte", "key " + key], check=False)
                macro_log("KEY %s" % key)
            for script in scripts:
                subprocess.Popen(["bash", "-c", script], start_new_session=True,
                                 stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL)
                macro_log("SCRIPT started")
        except Exception as exc:
            macro_log("ACT ERROR %s" % exc)

    def stop(self):
        self.running = False
        macro_log("STOP watcher")
        self.wait(2000)


class KeyboardView(QGraphicsView):
    """Настоящая клавиатура в масштабирующем контейнере: hover работает штатно."""
    def __init__(self, keyboard_widget, parent=None):
        super().__init__(parent)
        self._keyboard = keyboard_widget
        self._scene = QGraphicsScene(self)
        self._proxy = self._scene.addWidget(keyboard_widget)
        self.setScene(self._scene)
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        # Пустое место вокруг вписанной клавиатуры должно сливаться с фоном
        # вкладки — иначе оно выглядит как отдельный тёмный виджет.
        self.setStyleSheet("background:#2E2E33; border:0;")
        self.setMinimumSize(400, 140)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMouseTracking(True)

    def _place_keyboard(self):
        # Вид занимает ровно высоту вписанной клавиатуры: лишнего места
        # сверху/снизу нет, а отступ задаётся компоновкой страницы.
        rect = self._proxy.sceneBoundingRect()
        if rect.width() <= 0 or self.width() <= 0:
            return
        h = max(self.minimumHeight(),
                int(self.width() * rect.height() / rect.width()) + 4)
        if self.height() != h:
            self.setFixedHeight(h)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.fitInView(self._proxy, Qt.AspectRatioMode.KeepAspectRatio)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._place_keyboard()

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(0, self._place_keyboard)


def scaled_label(path, w, h):
    lab = QLabel()
    if Path(path).exists():
        pm = QPixmap(str(path))
        if not pm.isNull():
            lab.setPixmap(pm.scaled(w, h, Qt.AspectRatioMode.KeepAspectRatio,
                                    Qt.TransformationMode.SmoothTransformation))
    lab.setAlignment(Qt.AlignmentFlag.AlignCenter)
    lab.setStyleSheet("background:transparent;")
    return lab


class KeySelectDialog(QDialog):
    """Компактный выбор клавиши в стиле реWASD."""
    def __init__(self, parent=None, current=""):
        super().__init__(parent)
        self.setWindowTitle("Выбор клавиши")
        self.setStyleSheet(open(HERE / "style.qss", encoding="utf-8").read())
        self.chosen = current
        lay = QVBoxLayout(self)
        title = QLabel("ВЫБЕРИТЕ КЛАВИШУ")
        title.setObjectName("h2")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(title)
        grid = QGridLayout()
        items = [(k.replace("KEY_", ""), k) for k in KEY_LIST if len(k) < 12]
        items += [(label, value) for label, value in ASSIGN_MOUSE_ACTIONS]
        for i, (display, value) in enumerate(items):
            b = QPushButton(display)
            b.setObjectName("secondary")
            b.setFixedHeight(30)
            b.clicked.connect(lambda _, v=value: self.accept_key(v))
            grid.addWidget(b, i // 8, i % 8)
        wrap = QWidget()
        wrap.setLayout(grid)
        sc = QScrollArea()
        sc.setWidget(wrap)
        sc.setWidgetResizable(True)
        sc.setFixedSize(700, 340)
        lay.addWidget(sc)
        cancel = QPushButton("Отмена")
        cancel.setObjectName("secondary")
        cancel.clicked.connect(self.reject)
        lay.addWidget(cancel, alignment=Qt.AlignmentFlag.AlignRight)

    def accept_key(self, key):
        self.chosen = key
        self.accept()


class ProfileListWidget(QListWidget):
    """Список профилей: переименование двумя способами.

    1) двойной клик левой кнопкой по профилю;
    2) клик правой кнопкой по профилю.
    В обоих случаях открывается отдельное окно «Переименовать профиль».
    Редактирование внутри ячейки отключено в месте создания.
    """
    rename_requested = pyqtSignal(object)   # QListWidgetItem

    def __init__(self, parent=None):
        super().__init__(parent)

    def _item_at(self, event):
        try:
            pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
        except Exception:
            return None
        return self.itemAt(pos)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            item = self._item_at(event)
            if item is not None:
                self.setCurrentRow(self.row(item))
                self.rename_requested.emit(item)
                event.accept()
                return
        super().mouseDoubleClickEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.RightButton:
            item = self._item_at(event)
            if item is not None:
                event.accept()
                QTimer.singleShot(0, lambda it=item: self.rename_requested.emit(it))
                return
        super().mousePressEvent(event)


class VoiceControlThread(QThread):
    """Голосовое управление из pytq6 volce game contol.py.

    Поддерживает оффлайн-распознавание GigaAM с микрофона и онлайн-режим
    speechtexter. Тяжёлые модули импортируются только при запуске потока.
    """

    error_sig = pyqtSignal(str)
    status_sig = pyqtSignal(str)
    ready_sig = pyqtSignal()   # движок загружен и готов принимать команды

    def __init__(self, profile, commands, parent=None):
        super().__init__(parent)
        self.profile = profile
        self.words = {}
        for phrase, key in (commands or {}).items():
            for part in [p.strip().lower() for p in str(phrase).split(",") if p.strip()]:
                self.words[part] = key
        self.running = True
        self.driver = None
        self._pres12 = None

    def _press(self, text):
        text = (text or "").strip().lower()
        key = self.words.get(text)
        if not key:
            return
        raw = str(key).strip()
        action = raw.upper()
        try:
            if action == "NONE":
                self.status_sig.emit(f"Распознано: {text} → без действия")
                return
            if action in ("LBUTTON", "RBUTTON", "MBUTTON", "XBUTTON1", "XBUTTON2",
                          "SCROLL_UP", "SCROLL_DOWN"):
                # Кнопки мыши и колесо — через pynput, а не через xte:
                # work_key.key_press умеет только клавиатурные клавиши.
                from pynput import mouse
                ctl = mouse.Controller()
                if action == "LBUTTON":
                    ctl.click(mouse.Button.left)
                elif action == "RBUTTON":
                    ctl.click(mouse.Button.right)
                elif action == "MBUTTON":
                    ctl.click(mouse.Button.middle)
                elif action in ("XBUTTON1", "XBUTTON2"):
                    names = (("x1", "button8") if action == "XBUTTON1"
                             else ("x2", "button9"))
                    btn = None
                    for name in names:
                        btn = getattr(mouse.Button, name, None)
                        if btn is not None:
                            break
                    if btn is not None:
                        ctl.click(btn)
                    else:
                        self.error_sig.emit(f"Кнопка {action} недоступна в системе")
                        return
                elif action == "SCROLL_UP":
                    ctl.scroll(0, 1)
                else:
                    ctl.scroll(0, -1)
                self.status_sig.emit(f"Распознано: {text} → {action}")
                return
            voice_sys_path()
            from libs_voice import work_key
            if self._pres12 is None:
                self._pres12 = work_key()
            key_name = raw[3:] if raw.upper().startswith("KEY") else raw
            key_name = VOICE_WORK_KEY_NAMES.get(key_name, key_name)
            self._pres12.key_press(key_name)
            self.status_sig.emit(f"Распознано: {text} → {key_name}")
        except Exception as e:
            self.error_sig.emit(f"Ошибка выполнения команды: {e}")

    def run(self):
        try:
            if self.profile == "internet":
                self._run_internet()
            else:
                self._run_microphone()
        except Exception as e:
            self.error_sig.emit(f"Голосовой движок: {e}")

    def _run_microphone(self):
        # Сначала добавляем каталог Project в sys.path: модули GigaAM и
        # libs_voice лежат там, импорт до этого шага падал с ModuleNotFoundError.
        voice_sys_path()
        import numpy as np
        import sounddevice as sd
        from ctc_sber_gegaam_without_cuda import load_model
        cache_dir = str(VOICE_PROJECT_DIR.parent / "work" / "cache" / "gigaam")
        self.status_sig.emit("Загрузка модели GigaAM v1_ctc…")
        # v1_ctc (md5 f027f199e590a391d015aeede2e66174) быстрее, чем v3_ctc,
        # который раньше подставлялся коротким именем "ctc".
        model = load_model("v1_ctc", cache_dir)
        if model is None:
            raise RuntimeError("не удалось загрузить модель GigaAM")
        self.ready_sig.emit()   # можно включить кнопку «Стоп»
        self.status_sig.emit("Слушаю микрофон…")
        buffer = collections.deque()
        with sd.InputStream(samplerate=16000, channels=1, dtype="float32") as stream:
            while self.running:
                chunk, _ = stream.read(7096)
                amp = math.ceil(float(np.mean(np.abs(chunk))) * 100)
                if amp > 5:
                    buffer.append(np.asarray(chunk, dtype="float32").flatten())
                elif buffer and amp < 6:
                    array = np.concatenate(list(buffer))
                    buffer.clear()
                    try:
                        self._press(model.transcribe(array))
                    except Exception as e:
                        self.error_sig.emit(f"Распознавание: {e}")

    def _run_internet(self):
        voice_sys_path()   # на случай локальных модулей из каталога Project
        from selenium import webdriver
        from selenium.webdriver.chrome.service import Service
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support.ui import WebDriverWait
        from selenium.webdriver.support import expected_conditions as EC
        from webdriver_manager.chrome import ChromeDriverManager
        options = webdriver.ChromeOptions()
        options.add_argument("--use-fake-ui-for-media-stream")
        options.add_argument("--disable-popup-blocking")
        options.add_argument("--user-data-dir=" + str(VOICE_PROJECT_DIR / "google-chrome"))
        options.binary_location = "/usr/bin/google-chrome"
        self.driver = webdriver.Chrome(
            service=Service(ChromeDriverManager().install()), options=options)
        self.driver.get("https://www.speechtexter.com")
        WebDriverWait(self.driver, 15).until(EC.element_to_be_clickable((By.ID, "mic")))
        self.driver.find_element(By.ID, "mic").click()
        self.ready_sig.emit()   # можно включить кнопку «Стоп»
        self.status_sig.emit("Интернет-распознавание активно")
        while self.running:
            try:
                el = WebDriverWait(self.driver, 1).until(
                    EC.presence_of_element_located((By.ID, "speech-text")))
                text = (el.get_attribute("value") or el.text or "").strip().lower()
                if text:
                    self._press(text)
                    el.clear()
                    time_module.sleep(1.5)
            except Exception:
                pass
            self.msleep(200)

    def stop(self):
        self.running = False
        if self.driver is not None:
            # НЕ делаем pkill chrome — это убило бы браузер пользователя.
            try:
                self.driver.quit()
            except Exception:
                pass
            self.driver = None
        self.quit()
        self.wait(3000)



# ======================================================================
# Улучшения, взятые как ИДЕИ из OpenMouse (без копирования кода):
#  1) отложенные изменения (stage → preview → group → apply/revert, owner),
#  2) разреженные снапшоты игровых профилей с обратимым применением,
#  4) валидация макросов: каждое keydown обязано иметь keyup,
#  7) self-test с честными статусами pass/fail/skip.
# Реализовано локально для ReWASD, без WebHID/CLI-зависимостей.
# ======================================================================

class PendingChange:
    """Одно отложенное изменение (аналог идеи `PendingChange` из OpenMouse).

    `before`/`after` — снимки затронутой секции настроек; `apply` и
    `revert` — callables. `key` уникален; повторный stage того же ключа
    сохраняет самый первый `before`, чтобы отмена вернула исходное состояние.
    """

    def __init__(self, key, label, owner=None, group=None, priority=0,
                 before=None, after=None, apply=None, revert=None):
        self.key = str(key)
        self.label = str(label)
        self.owner = owner
        self.group = group
        self.priority = int(priority)
        self.before = copy.deepcopy(before) if before is not None else None
        self.after = copy.deepcopy(after) if after is not None else None
        self.apply = apply
        self.revert = revert


class PendingChangeStore:
    """Минимальная очеред изменений с группировкой и проверкой владельца."""

    def __init__(self):
        self._changes = collections.OrderedDict()

    def stage(self, change):
        old = self._changes.get(change.key)
        if old is not None:
            # исходное состояние терять нельзя: иначе отмена вернёт
            # промежуточное значение, а не то, что было до всех правок
            if old.before is not None:
                change.before = old.before
            if old.group is not None and change.group is None:
                change.group = old.group
        self._changes.pop(change.key, None)
        self._changes[change.key] = change

    def count(self):
        return len(self._changes)

    def has(self):
        return bool(self._changes)

    def clear(self):
        self._changes.clear()

    def summary(self):
        return [c.label for c in self._changes.values()]

    def batches(self):
        """Группы пишутся один раз — последним участником группы."""
        batches = []
        by_group = {}
        for change in self._changes.values():
            if change.group is None:
                batches.append([change])
                continue
            if change.group in by_group:
                by_group[change.group].append(change)
                continue
            batch = [change]
            by_group[change.group] = batch
            batches.append(batch)
        return sorted(batches, key=lambda b: b[0].priority)

    def apply_all(self, owner=None):
        applied = []
        failed = []
        stale = False
        for batch in self.batches():
            writer = batch[-1]
            if owner is not None and writer.owner is not None and writer.owner != owner:
                stale = True
                break
            try:
                if writer.apply is not None:
                    writer.apply()
                for change in batch:
                    self._changes.pop(change.key, None)
                applied.extend(c.key for c in batch)
            except Exception as exc:
                failed.append("%s: %s" % (writer.label, str(exc)[:120]))
                break
        if stale:
            self._changes.clear()
        return {"applied": applied, "failed": failed, "stale": stale}

    def revert_all(self):
        reverted = []
        for change in reversed(list(self._changes.values())):
            try:
                if change.revert is not None:
                    change.revert()
                reverted.append(change.key)
            except Exception:
                pass
        self._changes.clear()
        return reverted


# Разреженный снапшот профиля игры: только поля, которые реально можно
# записать обратно (xinput, маппинги, скрипты). НЕ включаем пути/окна —
# их восстановление было бы обманом.
GAME_PROFILE_FIELDS = (
    "sens", "accel", "click_mode", "y_down", "y_delay_step", "y_delay_sec",
    "key_value", "mouse_press", "mouse_repeat", "mouse_hold_repeat_seconds",
    "script_mouse", "keyboard_script",
)

GAME_PROFILE_DEFAULTS = {
    "sens": 100, "accel": 0, "click_mode": "single", "y_down": 0,
    "y_delay_step": 5, "y_delay_sec": 0.003,
    "key_value": [], "mouse_press": [], "mouse_repeat": [],
    "mouse_hold_repeat_seconds": [], "script_mouse": {}, "keyboard_script": {},
}


def sanitize_game_snapshot(obj):
    """Вернуть только валидные поля; битый/чужой снапшот не применяется."""
    if not isinstance(obj, dict):
        return {}
    out = {}
    for name in GAME_PROFILE_FIELDS:
        if name not in obj:
            continue
        value = obj[name]
        if name in ("sens", "accel", "y_down", "y_delay_step"):
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                out[name] = int(value)
        elif name in ("y_delay_sec",):
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                out[name] = float(value)
        elif name == "click_mode":
            if isinstance(value, str):
                out[name] = value
        elif isinstance(value, (list, dict)):
            out[name] = copy.deepcopy(value)
    return out


def game_snapshot_identity(obj):
    """Канонический ключ снапшота: порядок ключей не важен."""
    try:
        return json.dumps(sanitize_game_snapshot(obj), sort_keys=True,
                          ensure_ascii=False, default=str)
    except Exception:
        return ""


def diff_game_snapshot(current, base=None):
    """Только отличающиеся от базы поля — снапшот, а не весь профиль."""
    base = base or GAME_PROFILE_DEFAULTS
    cur = sanitize_game_snapshot(current)
    out = {}
    for name, value in cur.items():
        try:
            if json.dumps(value, sort_keys=True, ensure_ascii=False, default=str) != \
                    json.dumps(base.get(name), sort_keys=True, ensure_ascii=False, default=str):
                out[name] = value
        except Exception:
            out[name] = value
    return sanitize_game_snapshot(out)


def merge_game_snapshot(target, snapshot):
    """Наложить снапшот на секцию mouse_data, не трогая остальные ключи."""
    result = copy.deepcopy(target) if isinstance(target, dict) else {}
    for name, value in sanitize_game_snapshot(snapshot).items():
        result[name] = copy.deepcopy(value)
    return result


_XTE_KEYDOWN_RE = re.compile(r'xte\s+["\']?keydown\s+(?:"|\')?(.+?)(?:"|\')?\s*["\']?$')
_XTE_KEYUP_RE = re.compile(r'xte\s+["\']?keyup\s+(?:"|\')?(.+?)(?:"|\')?\s*["\']?$')


def macro_script_issues(text):
    """Проверить сбалансированность xte keydown/keyup в скрипте.

    Возвращает список проблем (пусто = OK). Проверяем именно текст скрипта,
    а не состояние клавиатуры: дубль down, up без down и незакрытые нажатия —
    главные причины «залипших» клавиш после обрезанного макроса.
    """
    issues = []
    held = set()
    for raw in str(text or "").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        m_down = _XTE_KEYDOWN_RE.search(line)
        m_up = _XTE_KEYUP_RE.search(line)
        if m_down and m_up:
            issues.append("неоднозначная строка: " + line[:70])
            continue
        if m_down:
            key = m_down.group(1).strip().strip('"\'')
            if key in held:
                issues.append("повторный keydown без keyup: " + key)
            held.add(key)
        elif m_up:
            key = m_up.group(1).strip().strip('"\'')
            if key not in held:
                issues.append("keyup без keydown: " + key)
            else:
                held.discard(key)
    if held:
        issues.append("не отпущены: " + ", ".join(sorted(held)))
    return issues


class RewasdApp(QMainWindow):
    # Сигнал для доставки глобальных хоткеев из потока pynput в GUI-поток.
    hotkey_sig = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.setWindowTitle("ReWASD Linux — Ultimate gaming experience")
        self.setWindowIcon(QIcon(str(ASSETS / "window_icon.png")))
        style = (HERE / "style.qss").read_text(encoding="utf-8")
        # QSS ищет картинку относительно cwd. Подставляем абсолютный путь,
        # чтобы стрелка выпадающих списков была видна при любом запуске.
        style = style.replace("assets/arrow_down.png", str(ASSETS / "arrow_down.png"))
        self.setStyleSheet(style)
        self.worker = None
        self._gp_expected_stop = True
        self._gp_unexpected_restarts = 0
        self._gp_auto_restarting = False
        self._gp_restart_timer = None
        self.mouse_window = None
        self.script_editor = None
        self._hotkey_listener = None
        self.data = self.load_settings()
        # Отложенные изменения ( stage -> preview/group -> apply/revert ).
        # По умолчанию включён старый автоприменение через 180 мс;
        # галочка «Авто» позволяет готовить несколько правок и применять их
        # одной пачкой через кнопку «Применить».
        self._pending = PendingChangeStore()
        self._snapshot_undo = {}
        # Снимок вложенных секций: позволяет не затирать правки, сделанные
        # мышиным движком в отдельном окне, при автосохранении из ReWASD.
        self._loaded_nested = copy.deepcopy({
            k: self.data.get(k) for k in ("mouse_data", "gamepad_data", "macro_data", "voice_data")})
        # Восстанавливаем размер И положение окна с прошлого запуска
        geom = self.data.get("window_geometry")
        if geom and len(geom) == 4:
            self.resize(int(geom[2]), int(geom[3]))
            self.move(int(geom[0]), int(geom[1]))
        else:
            win_size = self.data.get("window_size", [1280, 820])
            self.resize(int(win_size[0]), int(win_size[1]))
        self.init_ui()
        self.apply_data_to_ui()
        self._baseline_data = None
        self._baseline_text = ""
        self._closing = False
        # Любое изменение настроек применяется «на лету» внутренним
        # перезапуском движков — выходить из программы не нужно.
        self._live_apply_timer = QTimer(self)
        self._live_apply_timer.setSingleShot(True)
        self._live_apply_timer.timeout.connect(self.apply_settings_live)
        # Чувствительность/ускорение мыши не требуют перезапуска движков.
        # Их применение откладывается отдельным коротким таймером, чтобы
        # перетаскивание ползунка не блокировало интерфейс.
        self._tuning_apply_timer = QTimer(self)
        self._tuning_apply_timer.setSingleShot(True)
        self._tuning_apply_timer.timeout.connect(self._apply_mouse_tuning_debounced)
        self._applying_live = False
        self.mouse_engine = None
        self.start_mouse_engine()
        # Эмуляция геймпада НЕ запускается при открытии программы.
        # Пользователь запускает её явно кнопкой «Запустить эмуляцию»
        # (или вызовом `start_emulation()`). `auto_start_gamepad()` оставлен
        # только как совместимый helper, но при старте не вызывается.
        self.apply_mouse_tuning()
        self.disable_mouse_dpi_backlight()
        # Если у активной игры есть макрос со скриншотом — поднять цепочку.
        self.refresh_macro_view()
        self.start_voice_if_startup()
        self._last_macro_game = ""
        self._macro_game_timer = QTimer(self)
        self._macro_game_timer.setInterval(2000)
        self._macro_game_timer.timeout.connect(self._check_macro_game)
        self._macro_game_timer.start()
        self.install_hotkeys()

    # ---------- данные ----------
    def load_mouse_profiles(self):
        """Профили и привязки: имена и пути берём из единого словаря profiles."""
        try:
            root = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"), strict=False)
            data = root.get("mouse_data", {})
            pairs = root.get("profiles", {})
            if isinstance(pairs, dict):
                path_to_name = {str(path): str(name)
                                for name, path in pairs.items()}
            else:  # старый формат двух массивов
                names = list(root.get("profiles", []) or [])
                paths = list(root.get("profile_paths", []) or [])
                path_to_name = {
                    str(paths[i] if i < len(paths) else ""): str(names[i])
                    for i in range(len(names))}
            profiles = [p for p in path_to_name
                        if data.get("games_checkmark", {}).get(p, False)]
            if not profiles:
                profiles = list(path_to_name.keys())
            current = data.get("current_app", "")
            bindings = {}
            vals = data.get("key_value", {}).get(current, [])
            for i, btn in enumerate(MOUSE_BUTTONS[:7]):
                if i < len(vals):
                    bindings[btn] = str(vals[i])
            return profiles, current, bindings, path_to_name
        except Exception:
            return [], "", {}, {}

    def load_gamepad_config(self):
        """Профили геймпада — по именам, из отдельного JSON редактора Xbox 360."""
        try:
            root = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"), strict=False)
            d = root.get("gamepad_data", {})
            return (d.get("profiles", {}), d.get("last_profile", ""),
                    d.get("trigger_modes", {}),
                    {k: d.get(k) for k in ("mouse_on", "sens", "sens_x", "sens_y", "smooth", "grab")})
        except Exception:
            return {}, "", {}, {}

    def profile_display(self, path, paths=None):
        """Имя профиля мыши — значение из 'paths' JSON; fallback — имя файла."""
        if paths and str(path) in paths:
            return str(paths[str(path)])
        return Path(str(path)).name or str(path)

    def load_settings(self):
        # значения по умолчанию + сохранённые пользователем = рабочие данные
        mouse_profiles, mouse_current, mouse_bindings, mouse_paths = self.load_mouse_profiles()
        gp_profiles, gp_last, gp_triggers, gp_common = self.load_gamepad_config()
        default_mouse = {b: (mouse_bindings.get(b) or KEY_LIST[i % len(KEY_LIST)]) for i, b in enumerate(MOUSE_BUTTONS)}
        gp_names = list(gp_profiles.keys()) or ["Default"]
        gp_current = gp_last if gp_last in gp_profiles else gp_names[0]
        default = {
            "profiles": [mouse_paths.get(p, Path(str(p)).name)
                         for p in mouse_profiles] or
                        ["По умолчанию", "Empty Profile (2)", "Empty Profile (3)"],
                        "current_profile": max(0, mouse_profiles.index(mouse_current)) if mouse_current in mouse_profiles else 0,
            # геймпад: profiles by NAME (отдельный JSON)
            "gamepad_profile_names": gp_names,
            "gamepad_profiles": gp_profiles,
            "trigger_modes": gp_triggers,
            # Комбо: одна клавиша клавиатуры -> две кнопки геймпада.
            # Хранится по профилям: {profile: {"key": "KEY_F", "buttons": ["A","B"]}}
            "gamepad_combos": {},
            "current_gamepad_profile": gp_current,
            "gamepad_map": gp_profiles.get(gp_current, KEY_MAPPER.default_mapping()),
            "mouse_map": default_mouse,
            # мышь: удержание / повтор / длительность повтора (по кнопкам)
            "mouse_hold": {b: False for b in MOUSE_BUTTONS},
            "mouse_repeat": {b: False for b in MOUSE_BUTTONS},
            "mouse_repeat_sec": {b: "" for b in MOUSE_BUTTONS},
            "mouse_splitter_sizes": [260, 400],
            "kb_split_sizes": [330, 340],
            "macro_splitter_sizes": [330, 340],
            "macro_threshold": 0.65,   # порог совпадения эмблемы макроса
            "macro_search_in_region": True,   # искать только внутри квадрата
            "macro_data": {},
            # Голосовое управление (перенесено из pytq6 volce game contol.py)
            "voice_data": {"Gamer": {}, "last_pfofile": "vosk", "start_startup": False},
            "macro_column_widths": [260, 160, 300],
            "kb_column_widths": [560, 417],
            "gamepad_split_sizes": [700, 300],
            "mouse_tuning_split_sizes": [80, 80, 220],
            "gamepad_zoom": 1.0,
            "gamepad_pan": [0, 0],
            "window_size": [1280, 820],
            "script_editor_size": [1100, 600],   # окно записи макроса
            "window_geometry": [80, 80, 1280, 820],
            "main_splitter_sizes": [258, 1022],
            "profile_split_sizes": [125, 109],
            "profile_vertical_sizes": [340, 420],
            "mouse_column_widths": [270, 220, 100, 100, 160, 100],
            "sens_x": int(gp_common.get("sens_x") or gp_common.get("sens") or 6),
            "sens_y": int(gp_common.get("sens_y") or gp_common.get("sens") or 6),
            "smooth": bool(gp_common.get("smooth", True)),
            "grab": bool(gp_common.get("grab", False)),
            "mouse_on": bool(gp_common.get("mouse_on", False)),
        }
        if SETTINGS_FILE.exists():
            try:
                saved = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
                default.update(saved)
            except Exception:
                pass
        # Разреженные снимки игровых профилей: битые/лишние поля не применяем.
        snaps = default.get("game_profile_snapshots")
        default["game_profile_snapshots"] = (
            {k: sanitize_game_snapshot(v) for k, v in snaps.items()}
            if isinstance(snaps, dict) else {})
        # Настройки мыши по профилям (чувствительность, ускорение, клики, Y).
        md = default.setdefault("mouse_data", {})
        md.setdefault("mouse_tuning", {})
        # Имена/пути профилей хранятся в одном словаре profiles — дубль не нужен.
        md.pop("paths", None)
        # Миграция старых глобальных hold/repeat в массивы конкретной игры.
        game = md.get("current_app", "")
        for dest, src, fallback in (("mouse_press", "mouse_hold", False),
                                    ("mouse_repeat", "mouse_repeat", False),
                                    ("mouse_hold_repeat_seconds", "mouse_repeat_sec", "")):
            container = md.setdefault(dest, {})
            if game and game not in container:
                old = default.get(src, {}) or {}
                container[game] = [old.get(b, fallback) for b in MOUSE_BUTTONS]
        # gamepad_data — источник профилей и триггеров. Верхние ключи могли
        # устареть, поэтому сверяем копии. Активные привязки из прошлой сессии
        # сохраняем и записываем в текущий профиль, чтобы ничего не пропало.
        gp = default.get("gamepad_data", {}) or {}
        # Комбо-привязки могли сохраниться только внутри gamepad_data
        # (старый формат/внешний редактор) — поднимаем их наверх.
        if not default.get("gamepad_combos") and isinstance(gp.get("combos"), dict):
            default["gamepad_combos"] = gp["combos"]
        if not isinstance(default.get("gamepad_combos"), dict):
            default["gamepad_combos"] = {}
        nested_profiles = gp.get("profiles") or {}
        if nested_profiles:
            default["gamepad_profiles"] = nested_profiles
            if gp.get("trigger_modes") is not None:
                default["trigger_modes"] = gp["trigger_modes"]
            cur = gp.get("last_profile") or default.get("current_gamepad_profile")
            if cur not in nested_profiles:
                cur = default.get("current_gamepad_profile")
            if cur not in nested_profiles:
                cur = next(iter(nested_profiles), "Default")
            default["current_gamepad_profile"] = cur
            default["gamepad_profile_names"] = list(nested_profiles.keys())
            active = default.get("gamepad_map") or {}
            if active:
                nested_profiles[cur] = dict(active)
            default["gamepad_map"] = dict(nested_profiles.get(cur, KEY_MAPPER.default_mapping()))
            gp["last_profile"] = cur
        # «По умолчанию» — обязательный первый профиль; восстанавливаем его,
        # если он пропал из-за старого сохранённого списка.
        # Единый словарь «имя профиля → путь игры». Старые два списка
        # автоматически объединяются, ключ profile_paths удаляется.
        profiles = default.get("profiles", {})
        if not isinstance(profiles, dict):
            names = list(profiles or [])
            paths = list(default.get("profile_paths", []) or [])
            profiles = {name: (paths[i] if i < len(paths) else "")
                        for i, name in enumerate(names)}
            default["profiles"] = profiles
        default.pop("profile_paths", None)
        if "По умолчанию" not in profiles:
            ordered = {"По умолчанию": "C:/Windows/explorer.exe"}
            ordered.update(profiles)
            default["profiles"] = ordered
            default["current_profile"] = min(
                int(default.get("current_profile", 0)) + 1, len(ordered) - 1)
        return default

    def save_settings(self, live=True):
        """Записать текущие данные в JSON.

        Важно: здесь НЕ обновляем снимок настроек. save_settings() вызывают
        многие обработчики (смена профиля, ползунки, разделители, параметры
        геймпада). Если сбрасывать снимок при каждом таком автосохранении, то
        при закрытии окна всегда получается «изменений нет» и диалог
        «Сохранить изменения?» не появляется. Снимок обновляется только при
        открытии окна и при явном подтверждении сохранения в confirm_unsaved().
        """
        try:
            self._sync_gamepad_data_nested()   # профили/триггеры геймпада -> gamepad_data
            merged = dict(self.data)
            try:
                disk = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"), strict=False)
            except Exception:
                disk = {}
            keys = ("mouse_data", "gamepad_data", "macro_data", "voice_data")
            loaded = getattr(self, "_loaded_nested", {})
            for key in keys:
                # Секцию не меняли в интерфейсе — берём свежую с диска: её мог
                # записать мышиный движок из своего окна.
                if self.data.get(key) == loaded.get(key) and key in disk:
                    merged[key] = disk[key]
            if isinstance(merged.get("mouse_data"), dict):
                merged["mouse_data"].pop("paths", None)
            SETTINGS_FILE.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")
            # НЕ обновляем _loaded_nested: это «точка отсчёта» загрузки. Если
            # обновлять здесь, вторая сохранённая правка затрёт внешний файл.
            self.status("Настройки сохранены")
        except Exception as e:
            self.status("Ошибка сохранения: " + str(e))
        if live:
            self._schedule_live_apply()

    def _schedule_live_apply(self):
        """Отложенное применение изменений, чтобы не дёргать движки на каждом тике."""
        timer = getattr(self, "_live_apply_timer", None)
        if timer is not None and not getattr(self, "_closing", False) and \
                not getattr(self, "_applying_live", False):
            timer.start(400)

    def apply_settings_live(self):
        # единая точка «живого» применения без выхода из программы
        """Перезапустить движки с новыми настройками без выхода из программы."""
        if getattr(self, "_closing", False) or getattr(self, "_applying_live", False):
            return
        self._applying_live = True
        try:
            if self.worker is not None and self.worker.isRunning():
                self.start_emulation()   # геймпад: новая карта/триггеры/параметры
            else:
                self.save_settings()     # эмуляция остановлена — просто сохраняем
            self.sync_engine_settings()  # мышь: свежий mouse_data и рантайм
            self.apply_mouse_tuning()    # CTM/ускорение xinput
            self._restart_voice_live()   # голос: новые команды, если он идёт
        finally:
            self._applying_live = False
        self.status("Изменения применены без перезапуска")

    def _restart_voice_live(self):
        old = getattr(self, "voice_thread", None)
        if old is None or not old.isRunning():
            return
        commands = {}
        for edit, cb in getattr(self, "voice_rows", []):
            phrase = edit.text().strip()
            key = (cb.currentData() or cb.currentText()).strip()
            if phrase and key:
                commands[phrase] = key
        if not commands:
            self.stop_voice()
            return
        thread = VoiceControlThread(
            self.voice_profile.currentData(), commands, self)
        self.voice_thread = thread
        thread.status_sig.connect(self._voice_status)
        thread.error_sig.connect(lambda msg, src=thread: self._voice_error(src, msg))
        thread.ready_sig.connect(lambda src=thread: self._voice_ready(src))
        thread.finished.connect(lambda src=thread: self._voice_finished(src))
        self.voice_start_btn.setEnabled(False)
        self.voice_start_btn.setText("Загрузка…")
        self.voice_status.setText("Голосовой движок перезапускается…")
        old.stop()   # сначала закрыть старый Chrome/микрофон, потом стартовать новый
        thread.start()

    def _take_baseline(self):
        """Снимок настроек в момент открытия окна — с чем сравнивать при выходе.

        Сравниваем с данными в памяти, а не с файлом: при загрузке часть
        ключей нормализуется (сверка копий gamepad_data), и сравнение с файлом
        давало бы ложный вопрос о сохранении сразу после открытия окна.
        Текст файла запоминается отдельно — для кнопки «Не сохранять».
        """
        try:
            self._baseline_text = SETTINGS_FILE.read_text(encoding="utf-8")
        except Exception:
            self._baseline_text = ""
        self._baseline_data = copy.deepcopy(self.data)

    def has_changes(self):
        """Любое изменение данных/виджетов относительно снимка."""
        if getattr(self, "_baseline_data", None) is None:
            return False
        try:
            current = json.dumps(self.data, sort_keys=True, ensure_ascii=False)
            saved = json.dumps(self._baseline_data, sort_keys=True, ensure_ascii=False)
            return current != saved
        except Exception:
            return False

    def confirm_unsaved(self):
        # снимок в памяти + текст файла для кнопки «Не сохранять»
        """Сравнить состояние с JSON и спросить про сохранение при закрытии."""
        if not self.has_changes():
            return True
        box = QMessageBox(self)
        box.setWindowTitle("Выход")
        box.setText("Вы хотите сохранить изменения перед выходом?")
        box.setStandardButtons(QMessageBox.StandardButton.Save |
                               QMessageBox.StandardButton.Discard |
                               QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(QMessageBox.StandardButton.Save)
        answer = box.exec()
        if answer == QMessageBox.StandardButton.Cancel:
            return False
        if answer == QMessageBox.StandardButton.Save:
            self.save_settings()
            self._take_baseline()
        else:  # Не сохранять — возвращаем и файл, и данные к состоянию открытия
            # Иначе последующий вызов save_settings() в closeEvent/quit_app
            # записал бы обратно уже изменённые self.data, и «Не сохранять»
            # фактически сохраняла бы правки.
            try:
                self.data = json.loads(json.dumps(self._baseline_data))
                self._loaded_nested = copy.deepcopy({
                    k: self.data.get(k)
                    for k in ("mouse_data", "gamepad_data", "macro_data", "voice_data")})
                SETTINGS_FILE.write_text(self._baseline_text, encoding="utf-8")
            except Exception:
                pass
            # Живые xinput-свойства тоже откатываем: иначе чувствительность
            # останется изменённой, хотя файл настроек восстановлен.
            self.load_mouse_tuning()
            self.apply_mouse_tuning()
        return True

    # ---------- каркас ----------
    def init_ui(self):
        central = QWidget()
        central.setObjectName("central")
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # левая панель
        side = QFrame()
        side.setObjectName("sidebar")
        side.setMinimumWidth(180)
        slay = QVBoxLayout(side)
        slay.setContentsMargins(12, 12, 12, 12)
        slay.setSpacing(10)
        # Верхняя часть сайдбара: логотип и навигация
        top_widget = QWidget()
        top_widget.setMinimumHeight(260)
        tlay = QVBoxLayout(top_widget)
        tlay.setContentsMargins(0, 0, 0, 0)
        tlay.setSpacing(10)
        logo = QLabel("⚡  reWASD")
        logo.setObjectName("appTitle")
        logo.setStyleSheet("color:#F8C000;font-size:22px;font-weight:800;")
        tlay.addWidget(logo)
        sub = QLabel("LINUX EDITION · 9.3")
        sub.setObjectName("appSub")
        tlay.addWidget(sub)

        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        self.nav.setFixedHeight(252)
        for name in ["Мышь", "Настройка мыши", "Клавиатура", "Геймпад", "Макросы", "Голос"]:
            self.nav.addItem(QListWidgetItem(name))
        self.nav.setCurrentRow(0)
        self.nav.currentRowChanged.connect(self.on_nav)
        tlay.addWidget(self.nav)
        tlay.addStretch()  # лишняя высота — пустое место внизу, а не растяжение текста

        # Нижняя часть: текущий профиль, список и кнопки — ОДИН виджет,
        # его высоту можно менять за границу вертикального разделителя.
        profile_block = QWidget()
        profile_block.setMinimumHeight(190)
        pbl = QVBoxLayout(profile_block)
        pbl.setContentsMargins(0, 0, 0, 0)
        pbl.setSpacing(6)

        label_widget = QWidget()
        lw = QHBoxLayout(label_widget)
        lw.setContentsMargins(0, 0, 0, 0)
        pl = QLabel("ТЕКУЩИЙ ПРОФИЛЬ:")
        pl.setObjectName("muted")
        lw.addWidget(pl)

        self.ms_profile = QComboBox()
        self.ms_profile.addItems(self.profile_names())
        self.ms_profile.currentIndexChanged.connect(self.on_profile_combo)
        self.ms_profile.installEventFilter(self)

        self.profile_split = QSplitter(Qt.Orientation.Horizontal)
        self.profile_split.addWidget(label_widget)
        self.profile_split.addWidget(self.ms_profile)
        saved_ps = self.data.get("profile_split_sizes")
        if saved_ps and len(saved_ps) == 2:
            self.profile_split.setSizes([int(saved_ps[0]), int(saved_ps[1])])
        self.profile_split.splitterMoved.connect(self.on_profile_split_moved)
        pbl.addWidget(self.profile_split)

        # Список всех профилей с перемещением вверх/вниз
        self.profile_list = ProfileListWidget()
        self.profile_list.addItems(self.profile_names())
        self.profile_list.setCurrentRow(min(self.data.get("current_profile", 0),
                                            len(self.profile_names()) - 1))
        self.profile_list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.profile_list.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.profile_list.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.profile_list.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.profile_list.currentRowChanged.connect(self.on_profile_list_row)
        self.profile_list.rename_requested.connect(self.rename_profile)
        # запасной путь Qt: если система сама пришлёт itemDoubleClicked
        self.profile_list.itemDoubleClicked.connect(self.rename_profile)
        from PyQt6.QtGui import QShortcut, QKeySequence
        _f2 = QShortcut(QKeySequence(Qt.Key.Key_F2), self.profile_list)
        _f2.activated.connect(
            lambda: self.rename_profile(self.profile_list.currentItem()))
        self.profile_list.model().rowsMoved.connect(self.on_profiles_reordered)
        pbl.addWidget(self.profile_list, 1)
        # Профиль активной игры должен быть виден и в списке: движок
        # переключается сам, а окно раньше продолжало показывать старый
        # профиль. При появлении игры выбираем её профиль, при выходе
        # возвращаем тот, что пользователь выбрал вручную.
        self._auto_profile_row = None
        self._manual_profile_row = int(self.data.get("current_profile", 0))
        self._last_active_game = ""
        self._game_profile_timer = QTimer(self)
        self._game_profile_timer.setInterval(1000)
        self._game_profile_timer.timeout.connect(self._sync_profile_with_game)
        self._game_profile_timer.start()

        move_row = QHBoxLayout()
        b_up = QPushButton("▲")
        b_down = QPushButton("▼")
        b_up.clicked.connect(lambda: self.move_profile(-1))
        b_down.clicked.connect(lambda: self.move_profile(1))
        move_row.addWidget(b_up)
        move_row.addWidget(b_down)
        move_row.addStretch()
        pbl.addLayout(move_row)

        self.profile_vertical_split = QSplitter(Qt.Orientation.Vertical)
        self.profile_vertical_split.addWidget(top_widget)
        self.profile_vertical_split.addWidget(profile_block)
        saved_pv = self.data.get("profile_vertical_sizes")
        if saved_pv and len(saved_pv) == 2:
            self.profile_vertical_split.setSizes([int(saved_pv[0]), int(saved_pv[1])])
        self.profile_vertical_split.splitterMoved.connect(self.on_profile_vertical_moved)
        slay.addWidget(self.profile_vertical_split, 1)

        # рабочая область
        right_widget = QWidget()
        right = QVBoxLayout(right_widget)
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(0)
        top = QFrame()
        top.setObjectName("topbar")
        top.setFixedHeight(64)
        tl = QHBoxLayout(top)
        tl.setContentsMargins(20, 6, 20, 6)
        tl.addWidget(scaled_label(BANNER_SEND_INPUT, 360, 52))
        title = QLabel("SEND INPUT  →  GAMEPAD / MOUSE / KEYBOARD")
        title.setObjectName("gold")
        tl.addWidget(title)
        tl.addStretch()
        self.btn_add = QPushButton("Добавить")
        self.btn_add.setObjectName("primary")
        self.btn_add.clicked.connect(self.on_add_clicked)
        tl.addWidget(self.btn_add)
        self.btn_del = QPushButton("Удалить")
        self.btn_del.setObjectName("secondary")
        self.btn_del.clicked.connect(self.on_delete_clicked)
        tl.addWidget(self.btn_del)
        right.addWidget(top)

        # Компактная панель отложенных изменений. Не меняет старые виджеты,
        # появляется только когда есть что применять.
        self.pending_bar = QFrame()
        self.pending_bar.setObjectName("pendingBar")
        pbl = QHBoxLayout(self.pending_bar)
        pbl.setContentsMargins(18, 2, 18, 2)
        self.pending_label = QLabel("")
        self.pending_label.setObjectName("muted")
        pbl.addWidget(self.pending_label, 1)
        self.pending_auto = QCheckBox("Авто")
        self.pending_auto.setChecked(True)
        self.pending_auto.setToolTip("Автоматически применять через 180 мс; снимите галочку, чтобы готовить пачку")
        pbl.addWidget(self.pending_auto)
        self.pending_revert = QPushButton("Отменить")
        self.pending_revert.setObjectName("secondary")
        self.pending_revert.clicked.connect(self.revert_pending_changes)
        pbl.addWidget(self.pending_revert)
        self.pending_apply = QPushButton("Применить")
        self.pending_apply.setObjectName("primary")
        self.pending_apply.clicked.connect(self.flush_pending_changes)
        pbl.addWidget(self.pending_apply)
        self.pending_bar.setVisible(False)
        right.addWidget(self.pending_bar)

        self.stack = QStackedWidget()
        self.stack.addWidget(self.page_mouse())
        self.stack.addWidget(self.page_mouse_tuning())
        self.stack.addWidget(self.page_keyboard())
        self.stack.addWidget(self.page_gamepad())
        self._macro_page = self.page_macros()
        self.stack.addWidget(self._macro_page)
        self.stack.addWidget(self.page_voice())
        right.addWidget(self.stack, 1)

        # Статус-бар («Готово» и индикатор с %) убран из окна.
        # Виджеты оставляем скрытыми: методы status()/эмуляции по-прежнему
        # обращаются к ним, поэтому логика не ломается.
        self.status_label = QLabel(self)
        self.status_label.setVisible(False)
        self.progress = QProgressBar(self)
        self.progress.setVisible(False)
        self.progress.setValue(0)

        # Разделитель: тяни границу меню/контент, чтобы менять ширину меню
        self.main_splitter = QSplitter(Qt.Orientation.Horizontal)
        self.main_splitter.addWidget(side)
        self.main_splitter.addWidget(right_widget)
        self.main_splitter.setStretchFactor(0, 0)
        self.main_splitter.setStretchFactor(1, 1)
        saved_main = self.data.get("main_splitter_sizes")
        if saved_main and len(saved_main) == 2:
            self.main_splitter.setSizes([int(saved_main[0]), int(saved_main[1])])
        self.main_splitter.splitterMoved.connect(self.on_main_splitter_moved)
        root.addWidget(self.main_splitter)

    # ---------- страницы ----------
    def page_frame(self):
        f = QFrame(); f.setObjectName("page")
        return f

    def page_profiles(self):
        page = self.page_frame()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(22, 20, 22, 20)
        h = QLabel("ПРОФИЛИ")
        h.setObjectName("h1")
        lay.addWidget(h)
        sub = QLabel("Выберите профиль и назначьте управление")
        sub.setObjectName("muted")
        lay.addWidget(sub)
        body = QHBoxLayout()
        body.addWidget(scaled_label(ILLUS_SELECT, 560, 360), 3)
        info = QVBoxLayout()
        info.addWidget(scaled_label(PROFILE_SHOT, 420, 210))
        t = QLabel("SEND INPUT")
        t.setObjectName("gold")
        info.addWidget(t)
        d = QLabel("Нажмите кнопку мыши или клавиатуры, затем выберите\n"
                   "действие геймпада на вкладке «Геймпад».")
        d.setObjectName("muted")
        info.addWidget(d)
        b = QPushButton("Настроить геймпад →")
        b.setObjectName("primary")
        b.clicked.connect(lambda: self.nav.setCurrentRow(1))
        info.addWidget(b, alignment=Qt.AlignmentFlag.AlignLeft)
        body.addLayout(info, 2)
        lay.addLayout(body, 1)
        return page

    def page_gamepad(self):
        page = self.page_frame()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(18, 16, 18, 16)
        head = QHBoxLayout()
        h = QLabel("ГЕЙМПАД")
        h.setObjectName("h1")
        head.addWidget(h)
        head.addSpacing(28)
        pl = QLabel("ПРОФИЛЬ ГЕЙМПАДА:")
        pl.setObjectName("muted")
        head.addWidget(pl)
        self.gp_profile = QComboBox()
        self.gp_profile.setFixedWidth(250)
        self.gp_profile.addItems(self.data["gamepad_profile_names"])
        cur = self.data["current_gamepad_profile"]
        if cur in self.data["gamepad_profile_names"]:
            self.gp_profile.setCurrentText(cur)
        self.gp_profile.currentTextChanged.connect(self.on_gamepad_profile)
        head.addWidget(self.gp_profile)
        # Управление профилями геймпада (как в эталонном редакторе Xbox 360:
        # СОЗДАТЬ / УДАЛИТЬ / СБРОС). Ничего существующего не перекрашиваем —
        # просто добавляем кнопки тем же стилем.
        self.gp_new = QPushButton("Создать профиль")
        self.gp_new.setObjectName("secondary")
        self.gp_new.setToolTip("Создать новый профиль геймпада (копия текущего)")
        self.gp_new.clicked.connect(self.new_gamepad_profile)
        head.addWidget(self.gp_new)
        self.gp_delete = QPushButton("Удалить профиль")
        self.gp_delete.setObjectName("secondary")
        self.gp_delete.setToolTip("Удалить текущий профиль геймпада")
        self.gp_delete.clicked.connect(self.delete_gamepad_profile)
        head.addWidget(self.gp_delete)
        self.gp_reset = QPushButton("Сброс")
        self.gp_reset.setObjectName("secondary")
        self.gp_reset.setToolTip("Сбросить привязки и триггерные режимы текущего профиля")
        self.gp_reset.clicked.connect(self.reset_gamepad_profile)
        head.addWidget(self.gp_reset)
        head.addStretch()
        self.btn_start = QPushButton("▶  Запустить эмуляцию")
        self.btn_start.setObjectName("secondary")   # остановленное состояние: обычная кнопка
        self.btn_start.setToolTip("Запустить эмуляцию геймпада")
        self.btn_start.clicked.connect(self.toggle_emulation)
        head.addWidget(self.btn_start)
        # Совместимость со старым кодом: `btn_stop` существует, но НЕ показывается.
        # В интерфейсе ровно одна кнопка: `btn_start` → «Запустить»/«Остановить».
        self.btn_stop = QPushButton("■  Остановить", self)
        self.btn_stop.setObjectName("secondary")
        self.btn_stop.clicked.connect(self.stop_emulation)
        self.btn_stop.setEnabled(False)
        self.btn_stop.setVisible(False)
        lay.addLayout(head)

        body = QHBoxLayout()
        # Интерактивный контур геймпада: зоны подсвечиваются при наведении
        self.gamepad = PadWidget(str(GAMEPAD_IMAGE))
        self.gamepad.zone_clicked.connect(lambda name: self.status("Геймпад: " + name))

        right_widget = QWidget()
        right = QVBoxLayout(right_widget)
        rh = QLabel("НАЗНАЧЕНИЕ КЛАВИШ")
        rh.setObjectName("h2")
        right.addWidget(rh)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        gridw = QWidget()
        grid = QGridLayout(gridw)
        grid.setContentsMargins(4, 4, 4, 4)
        self.gamepad_combos = {}
        for i, z in enumerate(ZONE_DEFINITIONS):
            label, logical = z[0], z[1]
            lb = QLabel(f"{label}  ·  {logical}")
            lb.setObjectName("muted")
            cb = QComboBox()
            add_assign_items(cb)
            cb.setMinimumWidth(160)
            cb.currentTextChanged.connect(
                lambda v, lg=logical, c=cb: self.on_key_changed(lg, assign_value(c)))
            self.gamepad_combos[logical] = cb
            grid.addWidget(lb, i, 0)
            grid.addWidget(cb, i, 1)
        scroll.setWidget(gridw)
        # Панель «Назначение клавиш» меняет ширину через `gamepad_split`.
        # НЕ `setFixedWidth`: раньше `QScrollArea` всегда оставалась 330 px.
        scroll.setMinimumWidth(120)
        scroll.setMaximumWidth(16777215)
        scroll.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        right.addWidget(scroll, 1)
        self.log_label = QLabel("Лог эмуляции: ожидание")
        self.log_label.setObjectName("muted")
        self.log_label.setWordWrap(True)
        right.addWidget(self.log_label)

        # Ширина картинки и панели назначения клавиш меняется разделителем
        self.gamepad_split = QSplitter(Qt.Orientation.Horizontal)
        self.gamepad_split.addWidget(self.gamepad)
        self.gamepad_split.addWidget(right_widget)
        saved_gp = self.data.get("gamepad_split_sizes")
        if saved_gp and len(saved_gp) == 2:
            self.gamepad_split.setSizes([int(saved_gp[0]), int(saved_gp[1])])
        else:
            self.gamepad_split.setSizes([700, 300])
        self.gamepad_split.splitterMoved.connect(self.on_gamepad_split_moved)
        body.addWidget(self.gamepad_split)
        lay.addLayout(body, 1)

        # параметры эмуляции — под геймпадом (вкладка «Настройки» убрана)
        srow = QHBoxLayout()
        srow.addWidget(QLabel("Чувств. X"))
        self.sx = QSlider(Qt.Orientation.Horizontal); self.sx.setRange(1, 15); self.sx.setFixedWidth(100)
        srow.addWidget(self.sx)
        srow.addWidget(QLabel("Чувств. Y"))
        self.sy = QSlider(Qt.Orientation.Horizontal); self.sy.setRange(1, 15); self.sy.setFixedWidth(100)
        srow.addWidget(self.sy)
        self.chk_mouse_mode = QCheckBox("Мышь")
        self.chk_mouse_mode.setToolTip("Правый стик управляется мышью, как в редакторе Xbox 360")
        self.chk_mouse_mode.toggled.connect(self.on_gamepad_option_changed)
        srow.addWidget(self.chk_mouse_mode)
        self.chk_smooth = QCheckBox("Сглаживание")
        self.chk_smooth.setToolTip("Сглаживание движения мыши по осям правого стика")
        self.chk_smooth.toggled.connect(self.on_gamepad_option_changed)
        srow.addWidget(self.chk_smooth)
        self.chk_grab = QCheckBox("Захват клавиатуры")
        self.chk_grab.setToolTip("Перехват физической клавиатуры через evdev (grab)")
        self.chk_grab.toggled.connect(self.on_gamepad_option_changed)
        srow.addWidget(self.chk_grab)
        # Дребезг: при перетаскивании ползунка valueChanged приходит на каждом
        # шаге. Без задержки каждое движение пересоздавало Worker и UInput.
        self._gp_apply_timer = QTimer(self)
        self._gp_apply_timer.setSingleShot(True)
        self._gp_apply_timer.setInterval(400)
        self._gp_apply_timer.timeout.connect(self._apply_gamepad_options)
        self.sx.valueChanged.connect(self.on_gamepad_option_changed)
        self.sy.valueChanged.connect(self.on_gamepad_option_changed)
        srow.addStretch()
        # Ручная настройка зон: включил — двигаешь зоны и колесом меняешь размер,
        # выключил — новые координаты сохраняются в settings.json.
        self.btn_edit_zones = QPushButton("Редактировать зоны")
        self.btn_edit_zones.setObjectName("secondary")
        self.btn_edit_zones.setCheckable(True)
        self.btn_edit_zones.toggled.connect(self.on_edit_zones)
        srow.addWidget(self.btn_edit_zones)
        lay.addLayout(srow)

        # ---- Панель триггерных режимов (как в эталонном редакторе Xbox 360) ----
        # Обычные привязки и hold/repeat хранятся ОТДЕЛЬНО, по профилям:
        # trigger_modes[профиль][кнопка] = {"key": "KEY_X", "mode": "hold"|"repeat"}.
        trow = QHBoxLayout()
        # Строка «Триггер | Комбо» должна помещаться в окно даже при ширине
        # 1280 px, поэтому фиксированные ширины заменены на гибкие
        # (минимальная … максимальная), а отступы уменьшены.
        trow.setSpacing(4)
        trow.addWidget(QLabel("Триггер:"))
        self.trigger_button_combo = QComboBox()
        self.trigger_button_combo.setMinimumWidth(100)
        self.trigger_button_combo.setMaximumWidth(170)
        _trigger_friendly = {
            "A": "A", "B": "B", "X": "X", "Y": "Y",
            "LEFT_SHOULDER": "LB (левый бампер)", "RIGHT_SHOULDER": "RB (правый бампер)",
            "LEFT_TRIGGER": "LT (левый триггер)", "RIGHT_TRIGGER": "RT (правый триггер)",
            "GUIDE": "Guide", "BACK": "Back", "START": "Start",
            "DPAD_UP": "D-pad ↑", "DPAD_DOWN": "D-pad ↓",
            "DPAD_LEFT": "D-pad ←", "DPAD_RIGHT": "D-pad →",
            "LEFT_THUMB_UP": "Левый стик ↑", "LEFT_THUMB_DOWN": "Левый стик ↓",
            "LEFT_THUMB_LEFT": "Левый стик ←", "LEFT_THUMB_RIGHT": "Левый стик →",
            "LEFT_THUMB_PRESSED": "LS (нажатие левого стика)",
            "RIGHT_THUMB_UP": "Правый стик ↑", "RIGHT_THUMB_DOWN": "Правый стик ↓",
            "RIGHT_THUMB_LEFT": "Правый стик ←", "RIGHT_THUMB_RIGHT": "Правый стик →",
            "RIGHT_THUMB_PRESSED": "RS (нажатие правого стика)",
        }
        add_gamepad_button_items(self.trigger_button_combo, _trigger_friendly)
        self.trigger_button_combo.currentIndexChanged.connect(self.on_trigger_button_changed)
        trow.addWidget(self.trigger_button_combo)

        self.trigger_mode_combo = QComboBox()
        self.trigger_mode_combo.setFixedWidth(90)
        self.trigger_mode_combo.addItem("Удержать", "hold")
        self.trigger_mode_combo.addItem("Повтор", "repeat")
        self.trigger_mode_combo.currentIndexChanged.connect(self.on_trigger_mode_changed)
        trow.addWidget(self.trigger_mode_combo)

        self.trigger_key_btn = QPushButton("Клавиатура")
        self.trigger_key_btn.setObjectName("secondary")
        self.trigger_key_btn.clicked.connect(self.on_trigger_key_clicked)
        trow.addWidget(self.trigger_key_btn)

        self.trigger_clear_btn = QPushButton("Очистить")
        self.trigger_clear_btn.setObjectName("secondary")
        self.trigger_clear_btn.clicked.connect(self.on_trigger_clear)
        trow.addWidget(self.trigger_clear_btn)

        # Разделитель: слева — триггер, справа — комбо, строго на одной линии.
        # Раньше комбо стояло отдельной строкой ниже; пользователь просил
        # расположить его справа от триггера на том же уровне.
        trow.addSpacing(6)
        tsep = QFrame()
        tsep.setFrameShape(QFrame.Shape.VLine)
        tsep.setFrameShadow(QFrame.Shadow.Sunken)
        trow.addWidget(tsep)
        trow.addSpacing(6)

        # ---- Комбо: одна клавиша клавиатуры нажимает ДВЕ кнопки геймпада ----
        # Сохраняется в профиль геймпада (`gamepad_combos`). Привязка
        # применяется сразу после выбора клавиши и кнопок.
        trow.addWidget(QLabel("Комбо:"))
        self.combo_key_btn = QPushButton("Клавиатура")
        self.combo_key_btn.setObjectName("secondary")
        self.combo_key_btn.setToolTip(
            "Выбрать клавишу, которая нажмёт две кнопки геймпада одновременно")
        self.combo_key_btn.clicked.connect(self.on_combo_key_clicked)
        trow.addWidget(self.combo_key_btn)
        self.combo_button1 = QComboBox()
        self.combo_button1.setMinimumWidth(100)
        self.combo_button1.setMaximumWidth(170)
        self.combo_button2 = QComboBox()
        self.combo_button2.setMinimumWidth(100)
        self.combo_button2.setMaximumWidth(170)
        for _cb in (self.combo_button1, self.combo_button2):
            add_gamepad_button_items(_cb, _trigger_friendly)
            enable_combo_scroll(_cb)
            _cb.currentIndexChanged.connect(self.on_combo_choice_changed)
        trow.addWidget(self.combo_button1)
        plus = QLabel("+")
        plus.setObjectName("muted")
        trow.addWidget(plus)
        trow.addWidget(self.combo_button2)
        self.combo_clear_btn = QPushButton("Очистить")
        self.combo_clear_btn.setObjectName("secondary")
        self.combo_clear_btn.setToolTip("Удалить комбо-привязку текущего профиля")
        self.combo_clear_btn.clicked.connect(self.on_combo_clear)
        trow.addWidget(self.combo_clear_btn)
        trow.addStretch(1)
        lay.addLayout(trow)
        return page

    # -------------------- настройка мыши по профилям --------------------
    def page_mouse_tuning(self):
        """Вкладка «Настройка мыши»: параметры отдельно для каждого профиля."""
        page = self.page_frame()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(22, 20, 22, 20)
        h = QLabel("НАСТРОЙКА МЫШИ")
        h.setObjectName("h1")
        lay.addWidget(h)
        sub = QLabel("Настройки сохраняются отдельно для каждого профиля мыши.")
        sub.setObjectName("muted")
        lay.addWidget(sub)
        snap_row = QHBoxLayout()
        self.snap_capture = QPushButton("Сохранить снимок")
        self.snap_capture.setObjectName("secondary")
        self.snap_capture.setToolTip("Сохранить только изменённые поля текущего профиля игры")
        self.snap_capture.clicked.connect(self.capture_game_profile_snapshot)
        snap_row.addWidget(self.snap_capture)
        self.snap_apply = QPushButton("Применить снимок")
        self.snap_apply.setObjectName("secondary")
        self.snap_apply.setToolTip("Наложить снимок с возможностью отката")
        self.snap_apply.clicked.connect(self.apply_game_profile_snapshot)
        snap_row.addWidget(self.snap_apply)
        self.snap_undo = QPushButton("Откатить снимок")
        self.snap_undo.setObjectName("secondary")
        self.snap_undo.setToolTip("Вернуть значения, бывшие до применения снимка")
        self.snap_undo.clicked.connect(self.undo_game_profile_snapshot)
        snap_row.addWidget(self.snap_undo)
        snap_row.addStretch()
        lay.addLayout(snap_row)

        # Выбор профиля убран: список профилей уже есть слева в блоке
        # «Текущий профиль», настройки привязаны к его current_app.
        # Каждый параметр — отдельный виджет в вертикальном QSplitter.
        self.tune_split = QSplitter(Qt.Orientation.Vertical)
        self.tune_split.setObjectName("mouseTuningSplit")
        self._tuning_sizes_loading = False

        def section(title, min_h=70):
            box = QWidget()
            bl = QHBoxLayout(box)
            bl.setContentsMargins(6, 6, 6, 6)
            bl.setSpacing(14)
            name = QLabel(title)
            name.setObjectName("h2")
            name.setMinimumWidth(210)
            bl.addWidget(name)
            box.setMinimumHeight(min_h)
            self.tune_split.addWidget(box)
            return box, bl

        # 1. Чувствительность
        w, bl = section("Чувствительность")
        self.tune_sens = QSlider(Qt.Orientation.Horizontal)
        self.tune_sens.setRange(25, 300)   # максимум 3,00×
        self.tune_sens.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.tune_sens.setToolTip("Стрелки ←/→ меняют чувствительность")
        self.tune_sens.valueChanged.connect(self.save_mouse_tuning)
        bl.addWidget(self.tune_sens, 1)
        self.tune_sens_lbl = QLabel("1.00×")
        bl.addWidget(self.tune_sens_lbl)
        b_reset = QPushButton("1×")
        b_reset.setObjectName("secondary")
        b_reset.clicked.connect(lambda: self.tune_sens.setValue(100))
        bl.addWidget(b_reset)

        # 2. Ускорение
        w, bl = section("Ускорение")
        self.tune_accel = QSlider(Qt.Orientation.Horizontal)
        self.tune_accel.setRange(-100, 100)
        self.tune_accel.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.tune_accel.setToolTip("Стрелки ←/→ меняют ускорение")
        self.tune_accel.valueChanged.connect(self.save_mouse_tuning)
        bl.addWidget(self.tune_accel, 1)
        self.tune_accel_lbl = QLabel("0.00")
        bl.addWidget(self.tune_accel_lbl)

        # 3. ЛКМ: режим клика и вертикальный ползунок Y — ОДИН виджет,
        # потому что оба параметра относятся к поведению левой кнопки.
        w, bl = section("ЛКМ: клик и сдвиг по Y", 190)
        bl.addWidget(QLabel("Клик:"))
        self.tune_click = QComboBox()
        self.tune_click.addItem("Один клик", "single")
        self.tune_click.addItem("Двойной клик", "double")
        self.tune_click.addItem("Тройной клик", "triple")
        self.tune_click.currentIndexChanged.connect(self.save_mouse_tuning)
        bl.addWidget(self.tune_click)
        bl.addWidget(QLabel("Сдвиг по Y:"))
        self.tune_y = QSlider(Qt.Orientation.Vertical)
        self.tune_y.setRange(-30, 30)    # диапазон уменьшён ещё в 2 раза
        self.tune_y.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.tune_y.setToolTip("Стрелки ↑/↓ меняют сдвиг по Y")
        self.tune_y.setInvertedAppearance(True)  # вниз = положительный сдвиг
        self.tune_y.setInvertedControls(True)    # стрелка вниз увеличивает сдвиг
        self.tune_y.setFixedHeight(158)   # ещё ~на 20% длиннее
        self.tune_y.valueChanged.connect(self.save_mouse_tuning)
        bl.addWidget(self.tune_y)
        self.tune_y_lbl = QLabel("0 px")
        bl.addWidget(self.tune_y_lbl)

        # Справа — горизонтальный ползунок задержки между сдвигами по Y.
        # 20 делений: 2 мкс … 2 с (логарифмическая шкала, 6 десятичных разрядов).
        delay_box = QWidget()
        dbl = QVBoxLayout(delay_box)
        dbl.setContentsMargins(0, 0, 0, 0)
        drow = QHBoxLayout()
        drow.addWidget(QLabel("Задержка между сдвигами:"))
        self.tune_ydelay = QSlider(Qt.Orientation.Horizontal)
        self.tune_ydelay.setRange(0, 19)
        self.tune_ydelay.setMinimumWidth(850)    # примерно в 7 раз длиннее
        self.tune_ydelay.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.tune_ydelay.setToolTip("20 делений: от 2 мкс до 2 с; стрелки ←/→")
        self.tune_ydelay.valueChanged.connect(self.save_mouse_tuning)
        drow.addWidget(self.tune_ydelay, 1)
        self.tune_ydelay_lbl = QLabel("3 мс")
        drow.addWidget(self.tune_ydelay_lbl)
        dbl.addLayout(drow)
        bl.addWidget(delay_box, 1)

        self.tune_split.splitterMoved.connect(self.save_tuning_sizes)
        lay.addWidget(self.tune_split, 1)
        sizes = self.data.get("mouse_tuning_split_sizes") or []
        if len(sizes) >= self.tune_split.count():
            self._tuning_sizes_loading = True
            self.tune_split.setSizes([int(x) for x in sizes[:self.tune_split.count()]])
            self._tuning_sizes_loading = False

        self._tuning_loading = False
        self.load_mouse_tuning()
        return page

    def save_tuning_sizes(self, *_args):
        """Высоты отдельных виджетов сохраняются в общих настройках."""
        if getattr(self, "_tuning_sizes_loading", False):
            return
        self.data["mouse_tuning_split_sizes"] = [
            int(x) for x in self.tune_split.sizes()]
        self.save_settings(live=False)

    def _sync_tune_profile(self):
        """Под списком «Настройка мыши» следовать текущему профилю мыши."""
        combo = getattr(self, "tune_profile", None)
        if combo is None:
            return
        path = (self.data.get("mouse_data", {}) or {}).get("current_app", "")
        idx = combo.findData(path)
        if idx >= 0:
            combo.blockSignals(True)
            combo.setCurrentIndex(idx)
            combo.blockSignals(False)

    def current_mouse_tuning(self):
        md = self.data.get("mouse_data", {}) or {}
        combo = getattr(self, "tune_profile", None)
        path = (combo.currentData() if combo is not None and combo.currentIndex() >= 0
                else md.get("current_app", ""))
        return (md.get("mouse_tuning", {}) or {}).get(path, {}) or {}

    def on_tune_profile_changed(self):
        self.load_mouse_tuning()

    def load_mouse_tuning(self):
        if getattr(self, "_tuning_loading", False):
            return
        self._tuning_loading = True
        try:
            t = self.current_mouse_tuning()
            self.tune_sens.setValue(max(25, min(300, int(t.get("sens", 100)))))
            self.tune_accel.setValue(int(t.get("accel", 0)))
            self.tune_y.setValue(max(-30, min(30, int(t.get("y_down", 0) or 0))))
            step = int(t.get("y_delay_step", 5) or 0)   # ~3 мс по умолчанию
            self.tune_ydelay.setValue(max(0, min(19, step)))
            idx = self.tune_click.findData(t.get("click_mode", "single"))
            if idx >= 0:
                self.tune_click.setCurrentIndex(idx)
            self._update_tuning_labels()
        finally:
            self._tuning_loading = False

    @staticmethod
    def y_delay_seconds(step):
        # кусочно-логарифмическая шкала: середина = 1 секунда
        """20 делений: 2 мкс … 1 с … 2 с; середина — ровно 1 секунда."""
        step = max(0, min(19, int(step)))
        if step <= 9:
            # 0…9: 2 мкс → 1 с (логарифмически)
            return 2e-6 * (500000 ** (step / 9.0))
        # 10…19: 1 с → 2 с
        return 2.0 ** ((step - 9) / 10.0)

    @staticmethod
    def format_delay(seconds):
        if seconds < 0.001:
            return f"{seconds * 1e6:.0f} мкс"
        if seconds < 1.0:
            return f"{seconds * 1000:.1f} мс"
        return f"{seconds:.2f} с"

    def _update_tuning_labels(self):
        self.tune_sens_lbl.setText(f"{self.tune_sens.value() / 100.0:.2f}×")
        self.tune_accel_lbl.setText(f"{self.tune_accel.value() / 100.0:.2f}")
        self.tune_y_lbl.setText(f"{self.tune_y.value()} px")
        self.tune_ydelay_lbl.setText(
            self.format_delay(self.y_delay_seconds(self.tune_ydelay.value())))

    def save_mouse_tuning(self, *_args):
        if getattr(self, "_tuning_loading", False):
            return
        md = self.data.setdefault("mouse_data", {})
        path = md.get("current_app", "")
        if not path:
            return
        tuning = md.setdefault("mouse_tuning", {})
        before = copy.deepcopy(tuning.get(path, {}))
        tuning[path] = {
            "sens": int(self.tune_sens.value()),
            "accel": int(self.tune_accel.value()),
            "click_mode": self.tune_click.currentData(),
            "y_down": int(self.tune_y.value()),
            "y_delay_step": int(self.tune_ydelay.value()),
            "y_delay_sec": self.y_delay_seconds(self.tune_ydelay.value()),
        }
        after = copy.deepcopy(tuning[path])
        self._update_tuning_labels()
        self._stage_tuning_change(path, before, after)
        # Раньше здесь были save_settings() и apply_mouse_tuning(): на каждом
        # тике ползунка перезапускались геймпад, движок мыши и голос — окно
        # зависало. Теперь один раз за паузу срабатывает лёгкий таймер;
        # сняв галочку «Авто», можно готовить пачку и нажать «Применить».
        timer = getattr(self, "_tuning_apply_timer", None)
        auto = getattr(self, "pending_auto", None)
        if (timer is not None and not getattr(self, "_closing", False)
                and (auto is None or auto.isChecked())):
            timer.start(180)
        else:
            self._update_pending_bar()

    def _game_profile_path(self):
        return (self.data.get("mouse_data", {}) or {}).get("current_app", "")

    def _game_profile_section(self, path):
        """Собрать разреженную секцию профиля игры из mouse_data."""
        md = self.data.get("mouse_data", {}) or {}
        section = {}
        tuning = (md.get("mouse_tuning", {}) or {}).get(path, {}) or {}
        for name in ("sens", "accel", "click_mode", "y_down",
                     "y_delay_step", "y_delay_sec"):
            section[name] = copy.deepcopy(tuning.get(name, GAME_PROFILE_DEFAULTS.get(name)))
        for name in ("key_value", "mouse_press", "mouse_repeat",
                     "mouse_hold_repeat_seconds"):
            section[name] = copy.deepcopy(
                (md.get(name, {}) or {}).get(path, []))
        section["script_mouse"] = copy.deepcopy(
            (md.get("script_mouse", {}) or {}).get(path, {}) or {})
        section["keyboard_script"] = copy.deepcopy(
            (md.get("keyboard_script", {}) or {}).get(path, {}) or {})
        return section

    def _restore_game_section(self, path, section):
        """Наложить сохранённую секцию обратно в mouse_data."""
        md = self.data.setdefault("mouse_data", {})
        tuning = md.setdefault("mouse_tuning", {}).setdefault(path, {})
        for name in ("sens", "accel", "click_mode", "y_down",
                     "y_delay_step", "y_delay_sec"):
            if name in section:
                tuning[name] = copy.deepcopy(section[name])
        for name in ("key_value", "mouse_press", "mouse_repeat",
                     "mouse_hold_repeat_seconds"):
            if name in section:
                md.setdefault(name, {})[path] = copy.deepcopy(section[name])
        for name in ("script_mouse", "keyboard_script"):
            if name in section:
                md.setdefault(name, {})[path] = copy.deepcopy(section[name])

    def capture_game_profile_snapshot(self):
        """Сохранить ТОЛЬКО отличающиеся от базы поля текущего профиля."""
        path = self._game_profile_path()
        if not path:
            self.status("Нет активного профиля игры для снимка")
            return
        snap = diff_game_snapshot(self._game_profile_section(path), GAME_PROFILE_DEFAULTS)
        self.data.setdefault("game_profile_snapshots", {})[path] = snap
        self.save_settings(live=False)
        self.status("Снимок профиля сохранён: %s (%d полей)" %
                    (self.profile_display(path), len(snap)))

    def apply_game_profile_snapshot(self):
        """Применить снимок с сохранением предыдущих значений для отката."""
        path = self._game_profile_path()
        snap = sanitize_game_snapshot(
            (self.data.get("game_profile_snapshots", {}) or {}).get(path, {}))
        if not path or not snap:
            self.status("Для этого профиля нет сохранённого снимка")
            return
        self._snapshot_undo[path] = self._game_profile_section(path)
        self._restore_game_section(path, snap)
        self.save_settings(live=False)
        self.load_mouse_tuning()
        self.apply_mouse_tuning()
        self.sync_engine_settings(restart=True, source=self.data.get("mouse_data", {}))
        self.status("Снимок применён: %s (%d полей)" %
                    (self.profile_display(path), len(snap)))

    def undo_game_profile_snapshot(self):
        """Вернуть значения, которые были до применения снимка."""
        path = self._game_profile_path()
        before = self._snapshot_undo.pop(path, None)
        if not path or before is None:
            self.status("Нет применённого снимка для отката")
            return
        self._restore_game_section(path, before)
        self.save_settings(live=False)
        self.load_mouse_tuning()
        self.apply_mouse_tuning()
        self.sync_engine_settings(restart=True, source=self.data.get("mouse_data", {}))
        self.status("Снимок откачен: " + self.profile_display(path))

    def _stage_tuning_change(self, path, before, after):
        """Отложить правку тюнинга как `PendingChange` (key/group/owner)."""
        store = getattr(self, "_pending", None)
        if store is None:
            return

        store.stage(PendingChange(
            key="tuning:" + str(path), label="Настройка мыши: " + self.profile_display(path),
            owner=str(path), group="xinput", priority=0,
            before=before, after=after, apply=lambda: None, revert=None))
        stored = store._changes.get("tuning:" + str(path))

        def _revert(p=path, change=stored):
            md = self.data.setdefault("mouse_data", {})
            source = getattr(change, "before", before) if change is not None else before
            md.setdefault("mouse_tuning", {})[p] = copy.deepcopy(source)
            self.load_mouse_tuning()

        if stored is not None:
            stored.revert = _revert
        self._update_pending_bar()

    def _update_pending_bar(self):
        bar = getattr(self, "pending_bar", None)
        if bar is None:
            return
        store = getattr(self, "_pending", None)
        count = store.count() if store is not None else 0
        labels = store.summary() if store is not None else []
        self.pending_label.setText(
            "Отложено: %d — %s" % (count, "; ".join(labels[:2])) if count else "")
        bar.setVisible(count > 0)

    def flush_pending_changes(self):
        """Применить отложенные правки одной пачкой, проверив владельца."""
        store = getattr(self, "_pending", None)
        if store is None or not store.has():
            return {"applied": [], "failed": [], "stale": False}
        path = (self.data.get("mouse_data", {}) or {}).get("current_app", "")
        result = store.apply_all(owner=str(path))
        if result["stale"]:
            self.status("Отложенные правки устарели (сменился профиль)")
        elif result["failed"]:
            self.status("Ошибка применения: " + result["failed"][0])
        elif result["applied"]:
            self.save_settings(live=False)
            self.apply_mouse_tuning()
            try:
                md = self.data.get("mouse_data", {}) or {}
                tuning = (md.get("mouse_tuning", {}) or {}).get(path, {})
                jn = dict_save.return_jnson()
                if isinstance(jn, dict) and path and tuning:
                    jn.setdefault("mouse_tuning", {})[path] = copy.deepcopy(tuning)
            except Exception:
                pass
            self.status("Применено отложенных правок: " + str(len(result["applied"])))
        self._update_pending_bar()
        return result

    def revert_pending_changes(self):
        """Откатить отложенные правки к первому исходному состоянию."""
        store = getattr(self, "_pending", None)
        if store is None or not store.has():
            return
        reverted = store.revert_all()
        if reverted:
            self.save_settings(live=False)
            self.apply_mouse_tuning()
            self.status("Отменено отложенных правок: " + str(len(reverted)))
        self._update_pending_bar()

    def _apply_mouse_tuning_debounced(self):
        """Один раз после движения ползунка: записать файл и применить xinput."""
        if getattr(self, "_closing", False):
            return
        auto = getattr(self, "pending_auto", None)
        if auto is not None and not auto.isChecked():
            return   # пользователь готовит пачку — жмёт «Применить»
        self.flush_pending_changes()
        # Движок читает click_mode / Y / задержку из своей памяти. Обновляем
        # только эту секцию: prepare() и смена current_app не нужны и дают
        # задержку/сбой автоопределения активной игры.
        try:
            md = self.data.get("mouse_data", {}) or {}
            path = md.get("current_app", "")
            tuning = (md.get("mouse_tuning", {}) or {}).get(path, {})
            jn = dict_save.return_jnson()
            if isinstance(jn, dict) and path and tuning:
                jn.setdefault("mouse_tuning", {})[path] = copy.deepcopy(tuning)
        except Exception:
            pass

    def _xinput_mouse_id(self):
        """xinput-id мыши по имени; 6 — запасное значение для этой машины."""
        try:
            out = subprocess.check_output(
                ["xinput", "list"], stderr=subprocess.DEVNULL, text=True)
            for line in out.splitlines():
                if "USB OPTICAL MOUSE" in line:
                    found = re.search(r"id=(\d+)", line)
                    if found:
                        return int(found.group(1))
        except Exception:
            pass
        return 6

    def apply_mouse_tuning(self):
        # CTM (180) и Accel Speed (313) пишутся сразу в xinput
        """CTM (чувствительность) и libinput Accel Speed — сразу, без перезапуска."""
        t = self.current_mouse_tuning()
        mult = max(25, min(300, int(t.get("sens", 100)))) / 100.0
        accel = max(-100, min(100, int(t.get("accel", 0)))) / 100.0
        try:
            dev = str(self._xinput_mouse_id())
            subprocess.run(
                ["xinput", "set-prop", dev, "180", str(mult), "0", "0", "0",
                 str(mult), "0", "0", "0", "1"],
                check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            subprocess.run(
                ["xinput", "set-prop", dev, "313", str(accel)],
                check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass

    def disable_mouse_dpi_backlight(self):
        """Отключение подсветки/DPI мыши по HID-рецепту из отчёта (в фоне)."""
        script = HERE / "mouse_hid_disable.py"
        if not script.exists():
            return
        log_path = HERE / "mouse_hid_disable.log"
        try:
            with open(log_path, "a", encoding="utf-8") as out:
                out.write("\n--- %s ---\n" % datetime.now().isoformat(timespec="seconds"))
                out.flush()
                subprocess.Popen(
                    ["sudo", "-n", sys.executable, str(script), "disable"],
                    cwd=str(HERE), stdout=out, stderr=subprocess.STDOUT,
                    start_new_session=True)
            self.status("Отключение подсветки/DPI мыши запущено в фоне")
        except Exception as exc:
            self.status("HID-отключение недоступно: " + str(exc)[:80])

    def page_keyboard(self):
        page = self.page_frame()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(22, 20, 22, 20)
        h = QLabel("КЛАВИАТУРА")
        h.setObjectName("h1")
        lay.addWidget(h)
        sub = QLabel("Виртуальная клавиатура — откройте редактор скрипта для клавиши")
        sub.setObjectName("muted")
        lay.addWidget(sub)
        # Таблица «Действие | Клавиша» убрана по просьбе пользователя:
        # привязки действий геймпада задаются на вкладке «Геймпад».
        self.kw = KeyboardWidget(self._on_keyboard_key)
        self.kb_image = KeyboardView(self.kw, self)
        self.kb_buttons = {}  # совместимость с обновлениями привязок (пусто)
        # Опустить клавиатуру примерно на 15% высоты области.
        lay.addSpacing(68)
        lay.addWidget(self.kb_image, 0)
        QTimer.singleShot(0, self.kb_image._place_keyboard)
        return page

    def page_mouse(self):
        page = self.page_frame()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(22, 20, 22, 20)
        h = QLabel("МЫШЬ")
        h.setObjectName("h1")
        lay.addWidget(h)
        self.mouse_art = InteractiveMouse()
        self.mouse_art.setMinimumHeight(140)
        self.mouse_art.zone_clicked.connect(self.on_mouse_zone)
        self.mouse_art.zone_hovered.connect(self.on_mouse_zone_hover)

        self.mouse_table = QTableWidget(len(MOUSE_BUTTONS), 6)
        pad_delegate = PaddedItemDelegate(self.mouse_table)
        self.mouse_table.setItemDelegateForColumn(0, pad_delegate)
        self.mouse_table.setItemDelegateForColumn(5, pad_delegate)
        self.mouse_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectItems)
        self.mouse_table.currentCellChanged.connect(self.on_mouse_table_cell)
        self.mouse_table.setMouseTracking(True)
        self.mouse_table.itemEntered.connect(self.on_mouse_table_entered)
        self.mouse_table.itemClicked.connect(self.on_mouse_table_item_clicked)
        self.mouse_table.viewport().installEventFilter(self)
        self.mouse_table.installEventFilter(self)
        self.mouse_table.setHorizontalHeaderLabels([
            "Кнопка мыши", "Клавиша", "Удерживать", "Повторять", "Время повторения", "Скрипты"
        ])
        # заголовок «Время повторения» выравниваем по левому краю, чтобы не обрезался
        self.mouse_table.horizontalHeaderItem(4).setTextAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        hdr = self.mouse_table.horizontalHeader()
        # Все колонки можно тянуть мышью за границу; ширины хранятся в JSON.
        saved_widths = self.data.get("mouse_column_widths")
        widths = saved_widths if saved_widths and len(saved_widths) == 6 \
            else [270, 220, 100, 100, 160, 100]
        self._restoring_columns = True
        for c in range(6):
            hdr.setSectionResizeMode(c, QHeaderView.ResizeMode.Interactive)
            self.mouse_table.setColumnWidth(c, int(widths[c]))
        self._restoring_columns = False
        # Последний столбец «Скрипты» занимает ВСЁ оставшееся место справа —
        # пустого пространства после него быть не должно.
        hdr.setStretchLastSection(True)
        hdr.sectionResized.connect(self.on_mouse_column_resized)
        self.mouse_table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        QTimer.singleShot(0, self.normalize_mouse_columns)
        # строки одинаковой высоты и заполняют таблицу без пустого места внизу
        vh = self.mouse_table.verticalHeader()
        vh.setVisible(False)  # убираем циферки 1,2,3... слева от кнопок
        vh.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.mouse_hold_boxes = {}
        self.mouse_repeat_boxes = {}
        self.mouse_sec_combos = {}
        self.mouse_key_combos = {}
        self.mouse_mode_groups = {}
        for i, btn in enumerate(MOUSE_BUTTONS):
            label = MOUSE_BUTTON_LABELS[i] if i < len(MOUSE_BUTTON_LABELS) else btn
            self.mouse_table.setItem(i, 0, QTableWidgetItem(label))
            cb = QComboBox(); add_assign_items(cb)
            key = self.data["mouse_map"].get(btn, "")
            if key:
                set_assign_combo(cb, key)
            cb.currentTextChanged.connect(
                lambda v, b=btn, idx=i, c=cb: self.on_mouse_key_changed(b, idx, assign_value(c)))
            self.mouse_key_combos[btn] = cb
            self.mouse_table.setCellWidget(i, 1, cb)

            # «Удерживать / Повторять» — радиокнопки: только одно положение
            hold_on = bool(self._get_mouse_mode("mouse_press", btn, False))
            repeat_on = bool(self._get_mouse_mode("mouse_repeat", btn, False)) and not hold_on
            hold = QRadioButton()
            hold.setToolTip("Удерживать нажатой")
            hold.toggled.connect(
                lambda on, b=btn: self._set_mouse_mode("mouse_press", b, bool(on)))
            repeat = QRadioButton()
            repeat.setToolTip("Повторять")
            repeat.toggled.connect(
                lambda on, b=btn: self._set_mouse_mode("mouse_repeat", b, bool(on)))
            group = QButtonGroup(self)
            group.setExclusive(True)
            group.addButton(hold, 0)
            group.addButton(repeat, 1)
            hold.setChecked(hold_on)
            repeat.setChecked(repeat_on)
            self.mouse_mode_groups[btn] = group
            self.mouse_hold_boxes[btn] = hold
            self.mouse_repeat_boxes[btn] = repeat
            # радиокнопки по центру ячейки
            hold_cell = QWidget()
            hold_cell.setLayout(QHBoxLayout())
            hold_cell.layout().setContentsMargins(0, 0, 0, 0)
            hold_cell.layout().addWidget(hold, alignment=Qt.AlignmentFlag.AlignCenter)
            repeat_cell = QWidget()
            repeat_cell.setLayout(QHBoxLayout())
            repeat_cell.layout().setContentsMargins(0, 0, 0, 0)
            repeat_cell.layout().addWidget(repeat, alignment=Qt.AlignmentFlag.AlignCenter)
            self.mouse_table.setCellWidget(i, 2, hold_cell)
            self.mouse_table.setCellWidget(i, 3, repeat_cell)

            sec = QComboBox()
            sec.addItems(["", "5", "10", "20", "30"])  # по умолчанию пусто
            sec.setToolTip("Время повторения")
            sec.setCurrentText(str(self._get_mouse_mode("mouse_hold_repeat_seconds", btn, "")))
            sec.currentTextChanged.connect(
                lambda v, b=btn: self._set_mouse_mode("mouse_hold_repeat_seconds", b, str(v)))
            self.mouse_sec_combos[btn] = sec
            self.mouse_table.setCellWidget(i, 4, sec)

            # Столбец «Скрипты» — названия такие же, как в «Кнопка мыши»
            self.mouse_table.setItem(i, 5, QTableWidgetItem(label))
        # Разделитель: тяни границу мышь/таблица мышью — размеры сохраняются в JSON
        self.mouse_table.setMinimumHeight(280)  # шапка таблицы не прячется при перетаскивании
        self.mouse_splitter = QSplitter(Qt.Orientation.Vertical)
        self.mouse_splitter.addWidget(self.mouse_art)
        self.mouse_splitter.addWidget(self.mouse_table)
        self.mouse_splitter.setStretchFactor(0, 1)
        self.mouse_splitter.setStretchFactor(1, 1)
        saved_sizes = self.data.get("mouse_splitter_sizes")
        if saved_sizes and len(saved_sizes) == 2:
            self.mouse_splitter.setSizes([int(saved_sizes[0]), int(saved_sizes[1])])
        self.mouse_splitter.splitterMoved.connect(self.on_mouse_splitter_moved)
        lay.addWidget(self.mouse_splitter, 1)
        return page

    def page_macros(self):
        page = self.page_frame()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(22, 20, 22, 20)
        h = QLabel("МАКРОСЫ")
        h.setObjectName("h1")
        lay.addWidget(h)
        sub = QLabel("Скриншот и макросы клавиатуры текущего профиля")
        sub.setObjectName("muted")
        lay.addWidget(sub)

        # Скриншотов у игры может быть несколько — список справа над картинкой.
        shots_row = QHBoxLayout()
        shots_row.addWidget(QLabel("Скриншот:"))
        self.macro_shot_combo = QComboBox()
        self.macro_shot_combo.currentIndexChanged.connect(self.on_macro_shot_selected)
        shots_row.addWidget(self.macro_shot_combo, 1)
        lay.addLayout(shots_row)

        # Скриншот в QScrollArea: при зуме появляются горизонтальная и
        # вертикальная полосы прокрутки.
        self.macro_shot = ScreenshotWidget("", self)
        self.macro_shot.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.macro_shot.selection_changed.connect(self.on_macro_selection)
        self.macro_scroll = QScrollArea()
        self.macro_scroll.setWidgetResizable(True)
        self.macro_scroll.setWidget(self.macro_shot)
        self.macro_scroll.setMinimumHeight(200)

        # Кнопки +/− справа от картинки.
        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(4, 4, 4, 4)
        b_zoom_in = QPushButton("+")
        b_zoom_in.setObjectName("secondary")
        b_zoom_in.setFixedWidth(44)
        b_zoom_in.clicked.connect(lambda: self.zoom_macro(1.25))
        b_zoom_out = QPushButton("−")
        b_zoom_out.setObjectName("secondary")
        b_zoom_out.setFixedWidth(44)
        b_zoom_out.clicked.connect(lambda: self.zoom_macro(1 / 1.25))
        self.macro_zoom_lbl = QLabel("100%")
        self.macro_zoom_lbl.setObjectName("muted")
        rv.addWidget(b_zoom_in)
        rv.addWidget(b_zoom_out)
        rv.addWidget(self.macro_zoom_lbl)
        # Порог совпадения эмблемы: ниже - чувствительнее (QTE ловится раньше).
        rv.addSpacing(8)
        th_lbl = QLabel("Порог")
        th_lbl.setObjectName("muted")
        rv.addWidget(th_lbl)
        self.macro_threshold_box = QDoubleSpinBox()
        self.macro_threshold_box.setRange(0.30, 0.99)
        self.macro_threshold_box.setSingleStep(0.05)
        self.macro_threshold_box.setDecimals(2)
        self.macro_threshold_box.setFixedWidth(64)
        self.macro_threshold_box.setValue(float(self.data.get("macro_threshold", 0.65)))
        self.macro_threshold_box.setToolTip(
            "Порог совпадения эмблемы. Ниже - чувствительнее (QTE ловится раньше), "
            "но больше ложных срабатываний.")
        self.macro_threshold_box.valueChanged.connect(self.on_macro_threshold_changed)
        rv.addWidget(self.macro_threshold_box)
        self.macro_region_only = QCheckBox("Только в квадрате")
        self.macro_region_only.setToolTip(
            "Искать эмблему только внутри нарисованного квадрата (+40 px запас), "
            "а не по всему экрану: меньше ложных срабатываний")
        self.macro_region_only.setChecked(
            bool(self.data.get("macro_search_in_region", True)))
        self.macro_region_only.toggled.connect(self.on_macro_region_only_changed)
        rv.addWidget(self.macro_region_only)
        rv.addStretch(1)

        shot_area = QWidget()
        sa = QHBoxLayout(shot_area)
        sa.setContentsMargins(0, 0, 0, 0)
        sa.addWidget(self.macro_scroll, 1)
        sa.addWidget(right)

        self.macro_info = QLabel("")
        self.macro_info.setObjectName("muted")
        lay.addWidget(self.macro_info)

        # Нижний виджет — таблица макросов
        self.macro_table = QTableWidget(0, 3)
        self.macro_table.setHorizontalHeaderLabels(["Координаты", "Клавиша", "Скрипт"])
        mh = self.macro_table.horizontalHeader()
        mh.setMinimumSectionSize(60)  # минимум считаем по тексту заголовка ниже
        self.macro_table.horizontalHeaderItem(2).setTextAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        for c in range(3):
            mh.setSectionResizeMode(c, QHeaderView.ResizeMode.Interactive)
        mh.sectionResized.connect(self.on_macro_column_resized)
        QTimer.singleShot(0, self.normalize_macro_columns)
        self.macro_table.verticalHeader().setVisible(False)
        self.macro_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectItems)
        self.macro_table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.macro_table.itemClicked.connect(self.on_macro_item_clicked)
        self.macro_table.itemSelectionChanged.connect(self.on_macro_row_selected)
        self.macro_table.installEventFilter(self)
        self.refresh_macro_table()

        self.macro_split = QSplitter(Qt.Orientation.Vertical)
        self.macro_split.addWidget(shot_area)
        self.macro_split.addWidget(self.macro_table)
        saved = self.data.get("macro_splitter_sizes")
        if saved and len(saved) == 2:
            self.macro_split.setSizes([int(saved[0]), int(saved[1])])
        self.macro_split.splitterMoved.connect(self.on_macro_split_moved)
        lay.addWidget(self.macro_split, 1)
        return page

    # -------------------- голосовое управление --------------------
    def page_voice(self):
        """Пятая вкладка: голосовые команды из pytq6 volce game contol.py."""
        page = self.page_frame()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(18, 16, 18, 16)
        h = QLabel("ГОЛОСОВОЕ УПРАВЛЕНИЕ")
        h.setObjectName("h1")
        lay.addWidget(h)
        sub = QLabel("Фразы перечисляются через запятую — каждая станет командой. "
                     "Источник: GigaAM с микрофона (оффлайн) или speechtexter (интернет).")
        sub.setObjectName("muted")
        sub.setWordWrap(True)
        lay.addWidget(sub)

        top = QHBoxLayout()
        top.addWidget(QLabel("Режим:"))
        self.voice_profile = QComboBox()
        self.voice_profile.addItem("Онлайн", "internet")
        self.voice_profile.addItem("Оффлайн", "vosk")
        self.voice_profile.setToolTip(
            "Онлайн — speechtexter через браузер; Оффлайн — GigaAM с микрофона")
        enable_combo_scroll(self.voice_profile)
        self.voice_profile.currentIndexChanged.connect(self.save_voice_settings)
        top.addWidget(self.voice_profile)
        self.voice_start_cb = QCheckBox("Старт при запуске")
        self.voice_start_cb.toggled.connect(self.save_voice_settings)
        top.addWidget(self.voice_start_cb)
        top.addStretch()
        self.voice_start_btn = QPushButton("▶ Старт")
        self.voice_start_btn.setObjectName("primary")
        self.voice_start_btn.clicked.connect(self.toggle_voice)
        top.addWidget(self.voice_start_btn)
        lay.addLayout(top)

        self.voice_scroll = QScrollArea()
        self.voice_scroll.setWidgetResizable(True)
        # Фразы и клавиши — два виджета в одном QSplitter: граница меняет
        # ширину колонки фраз сразу для всех строк и сохраняется в JSON.
        self.voice_split = QSplitter(Qt.Orientation.Horizontal)
        self.voice_phrases_widget = QWidget()
        self.voice_phrases_layout = QVBoxLayout(self.voice_phrases_widget)
        self.voice_phrases_layout.setContentsMargins(2, 2, 2, 2)
        self.voice_keys_widget = QWidget()
        self.voice_keys_layout = QVBoxLayout(self.voice_keys_widget)
        self.voice_keys_layout.setContentsMargins(2, 2, 2, 2)
        self.voice_split.addWidget(self.voice_phrases_widget)
        self.voice_split.addWidget(self.voice_keys_widget)
        self.voice_split.setStretchFactor(0, 3)
        self.voice_split.setStretchFactor(1, 1)
        self.voice_split.splitterMoved.connect(self.save_voice_settings)
        self.voice_scroll.setWidget(self.voice_split)
        self.voice_scroll.setMinimumHeight(220)
        lay.addWidget(self.voice_scroll, 1)

        btns = QHBoxLayout()
        b_add = QPushButton("Добавить команду")
        b_add.setObjectName("secondary")
        b_add.clicked.connect(self.add_voice_row)
        b_del = QPushButton("Удалить команду")
        b_del.setObjectName("secondary")
        b_del.clicked.connect(self.del_voice_row)
        btns.addWidget(b_add)
        btns.addWidget(b_del)
        btns.addStretch()
        lay.addLayout(btns)

        self.voice_recognized_lbl = QLabel("Распознано: —")
        self.voice_recognized_lbl.setObjectName("gold")
        self.voice_recognized_lbl.setWordWrap(True)
        lay.addWidget(self.voice_recognized_lbl)
        self.voice_status = QLabel("Голосовой движок остановлен")
        self.voice_status.setObjectName("muted")
        self.voice_status.setWordWrap(True)
        lay.addWidget(self.voice_status)

        self.voice_rows = []
        self.voice_thread = None
        self._voice_loading = True
        self._load_voice_rows()
        self._voice_loading = False
        return page

    def _add_voice_row_widget(self, phrase="", key=""):
        """Фраза — в левом виджете, выпадающий список клавиш — в правом."""
        edit = QLineEdit(phrase)
        edit.setPlaceholderText("например: вперёд, один, 1")
        edit.setFixedHeight(30)
        cb = QComboBox()
        cb.setObjectName("voiceKey")
        cb.setToolTip("Клавиша, кнопка мыши или колесо прокрутки")
        cb.setFixedHeight(30)
        # Мышь и «без действия» — в начале списка, их не надо искать внизу.
        for label, value in VOICE_MOUSE_ACTIONS:
            cb.addItem(label, value)
        cb.addItems(VOICE_KEYS)
        enable_combo_scroll(cb)
        # Старые записи key1/key2 приводим к новым значениям 1/2.
        if isinstance(key, str) and key.lower().startswith("key") and key[3:].isdigit():
            key = key[3:]
        if key:
            idx = cb.findData(key)
            if idx < 0:
                idx = cb.findText(key)   # старые записи без itemData
            if idx >= 0:
                cb.setCurrentIndex(idx)
            else:
                cb.addItem(key, key)
                cb.setCurrentIndex(cb.count() - 1)
        edit.textChanged.connect(self.save_voice_settings)
        cb.currentTextChanged.connect(self.save_voice_settings)
        self.voice_phrases_layout.addWidget(edit)
        self.voice_keys_layout.addWidget(cb)
        self.voice_rows.append((edit, cb))

    def _load_voice_rows(self):
        for layout in (self.voice_phrases_layout, self.voice_keys_layout):
            while layout.count():
                item = layout.takeAt(0)
                if item.widget():
                    item.widget().deleteLater()
        self.voice_rows.clear()
        data = self.data.get("voice_data", {}) or {}
        for phrase, key in (data.get("Gamer") or {}).items():
            self._add_voice_row_widget(str(phrase), str(key))
        idx = self.voice_profile.findData(data.get("last_pfofile", "vosk"))
        if idx >= 0:
            self.voice_profile.setCurrentIndex(idx)
        self.voice_start_cb.blockSignals(True)
        self.voice_start_cb.setChecked(bool(data.get("start_startup", False)))
        self.voice_start_cb.blockSignals(False)
        sizes = data.get("split_sizes") or []
        if len(sizes) == 2:
            self.voice_split.setSizes([int(sizes[0]), int(sizes[1])])

    def save_voice_settings(self, *_args):
        if getattr(self, "_voice_loading", False):
            return
        gamer = {}
        for edit, cb in getattr(self, "voice_rows", []):
            phrase = edit.text().strip()
            key = (cb.currentData() or cb.currentText()).strip()
            if phrase and key:
                gamer[phrase] = key
        data = self.data.setdefault("voice_data", {})
        data["Gamer"] = gamer
        data["last_pfofile"] = self.voice_profile.currentData()
        data["start_startup"] = bool(self.voice_start_cb.isChecked())
        data["split_sizes"] = [int(x) for x in self.voice_split.sizes()]
        self.save_settings()

    def add_voice_row(self):
        self._add_voice_row_widget()
        self.save_voice_settings()

    def del_voice_row(self):
        if not self.voice_rows:
            return
        edit, cb = self.voice_rows.pop()
        self.voice_phrases_layout.removeWidget(edit)
        self.voice_keys_layout.removeWidget(cb)
        edit.deleteLater()
        cb.deleteLater()
        self.save_voice_settings()

    def start_voice_if_startup(self):
        """Флажок «Старт при запуске» раньше сохранялся, но не действовал."""
        data = self.data.get("voice_data", {}) or {}
        if not bool(data.get("start_startup", False)):
            return
        commands = {}
        for phrase, key in (data.get("Gamer", {}) or {}).items():
            for part in [p.strip() for p in str(phrase).split(",") if p.strip()]:
                commands[part] = key
        if not commands:
            return
        if getattr(self, "voice_thread", None) and self.voice_thread.isRunning():
            return
        self.toggle_voice()

    def toggle_voice(self):
        if self.voice_thread and self.voice_thread.isRunning():
            self.stop_voice()
            self.voice_start_btn.setEnabled(True)
            self.voice_start_btn.setText("▶ Старт")
            self.voice_status.setText("Голосовой движок остановлен")
            return
        commands = {}
        for edit, cb in self.voice_rows:
            phrase = edit.text().strip()
            key = (cb.currentData() or cb.currentText()).strip()
            if phrase and key:
                commands[phrase] = key
        if not commands:
            QMessageBox.information(self, "Голос", "Добавьте хотя бы одну команду")
            return
        thread = VoiceControlThread(
            self.voice_profile.currentData(), commands, self)
        self.voice_thread = thread
        thread.status_sig.connect(self._voice_status)
        thread.error_sig.connect(lambda msg, src=thread: self._voice_error(src, msg))
        thread.ready_sig.connect(lambda src=thread: self._voice_ready(src))
        thread.finished.connect(lambda src=thread: self._voice_finished(src))
        # Кнопка неактивна, пока грузится GigaAM / Selenium.
        self.voice_start_btn.setEnabled(False)
        self.voice_start_btn.setText("Загрузка…")
        self.voice_status.setText("Голосовой движок запускается…")
        thread.start()

    def _voice_ready(self, source):
        """Движок загружен — можно нажимать «Стоп»."""
        if self.voice_thread is not source:
            return
        self.voice_start_btn.setEnabled(True)
        self.voice_start_btn.setText("■ Стоп")
        self.voice_status.setText("Голосовой движок готов")

    def _voice_error(self, source, msg):
        if self.voice_thread is not source:
            return
        self._voice_status("Ошибка: " + str(msg))
        try:
            if source.isRunning():
                source.stop()   # не оставлять живой распознаватель/браузер
        except Exception:
            pass
        self.voice_thread = None
        self.voice_start_btn.setEnabled(True)
        self.voice_start_btn.setText("▶ Старт")

    def _voice_finished(self, source):
        if self.voice_thread is not source:
            return
        self.voice_thread = None
        self.voice_start_btn.setEnabled(True)
        self.voice_start_btn.setText("▶ Старт")

    def _voice_status(self, msg):
        msg = str(msg)
        if msg.startswith("Распознано:"):
            # Показываем, как движок понял фразу, прямо на вкладке.
            self.voice_recognized_lbl.setText(msg)
        self.voice_status.setText(msg)
        self.status(msg)

    def stop_voice(self):
        thread = getattr(self, "voice_thread", None)
        if thread is not None:
            try:
                if thread.isRunning():
                    thread.stop()
            except Exception:
                pass
        self.voice_thread = None

    # Устаревший page_settings() удалён: вкладка «Настройки» не показывается,
    # а её дублирующие виджеты (sx/sy/chk_grab/chk_smooth/chk_mouse) могли
    # перезаписать элементы вкладки «Геймпад». Все параметры эмуляции теперь
    # живут на вкладке «Геймпад» и сохраняются в settings.json.

    def start_mouse_engine(self):
        """Поднять скрытый движок мыши/клавиатуры из исходного проекта.
        Окно настроек мыши не показывается — внешний вид программы не меняется."""
        try:
            self.mouse_engine = MouseSettingApp()
            # Скрытый движок не должен показывать свой значок в трее —
            # у программы остаётся только одна иконка.
            extra_tray = getattr(self.mouse_engine, "tray_icon", None)
            if extra_tray is not None:
                extra_tray.hide()
            self.mouse_engine.start_startup_now(dict_save)
        except Exception as exc:
            self.mouse_engine = None
            self.status("Мышиный движок не запущен: " + str(exc)[:120])

    def auto_start_gamepad(self):
        """Совместимый helper; при открытии программы НЕ вызывается.
        Эмуляцию запускает пользователь явно через `toggle_emulation`."""
        try:
            self.start_emulation()
        except Exception as exc:
            self.status("Геймпад не запущен: " + str(exc)[:120])

    def take_screenshot(self):
        """F11 — скриншот в папку 'Screenshot_from_games' рядом с программой."""
        folder = HERE / "Screenshot_from_games"
        try:
            folder.mkdir(exist_ok=True)
            profiles = self.profile_names()
            row = self.data.get("current_profile", 0)
            profile = profiles[row] if 0 <= row < len(profiles) else "profile"
            safe = "".join(c if (c.isalnum() or c in "-_") else "_"
                           for c in str(profile))
            stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
            path = folder / (safe + "_" + stamp + ".png")
            with mss.mss() as sct:
                raw = sct.grab(sct.monitors[1])
                Image.frombytes("RGB", raw.size, raw.rgb).save(path)
            info = getattr(self, "macro_info", None)
            if info is not None:
                info.setText("Скриншот: " + str(path))
            return path
        except Exception as exc:
            info = getattr(self, "macro_info", None)
            if info is not None:
                info.setText("Ошибка скриншота: " + str(exc)[:90])
            return None

    def install_hotkeys(self):
        """Глобальные F11/End/F3 через pynput + локальные QShortcut."""
        self._last_hotkey = {}
        actions = {
            "f11": self.take_screenshot,
            "f3": lambda: self.btn_edit_zones.setChecked(
                not self.btn_edit_zones.isChecked()),
            "end": self.stop_emulation,
        }
        self._hotkey_actions = actions
        # QTimer, созданный в потоке pynput, никогда не сработает: у этого
        # потока нет event loop. Сигнал с автосоединением сам доставит вызов
        # в GUI-поток через очередь событий Qt.
        self.hotkey_sig.connect(self._on_hotkey)

        def fire(name):
            now = time_module.monotonic()
            if now - self._last_hotkey.get(name, 0) < 0.5:
                return
            self._last_hotkey[name] = now
            self.hotkey_sig.emit(name)

        def on_press(key):
            try:
                name = getattr(key, "name", None) or ""
            except Exception:
                name = ""
            if name in actions:
                fire(name)

        try:
            listener = pynput_keyboard.Listener(on_press=on_press)
            listener.daemon = True
            listener.start()
            self._hotkey_listener = listener
        except Exception:
            # Глобальный слушатель недоступен (например, Wayland) — остаются
            # локальные QShortcut, работающие при фокусе на окне программы.
            pass

        # Дополнительно — локальные Qt-шорткаты, когда окно в фокусе
        try:
            from PyQt6.QtGui import QShortcut, QKeySequence
            for combo, name in (("F11", "f11"), ("F3", "f3"), ("End", "end")):
                sc = QShortcut(QKeySequence(combo), self)
                sc.activated.connect(lambda n=name: fire(n))
        except Exception:
            pass

    def _end_key_is_assigned(self):
        """End назначен на кнопку геймпада — hotkey не должен её глушить."""
        for value in (self.data.get("gamepad_map", {}) or {}).values():
            if str(value).upper() in ("KEY_END", "END"):
                return True
        for per in (self.data.get("trigger_modes", {}) or {}).values():
            if not isinstance(per, dict):
                continue
            for value in per.values():
                if isinstance(value, dict) and \
                        str(value.get("key", "")).upper() in ("KEY_END", "END"):
                    return True
        return False

    def _on_hotkey(self, name):
        """Выполнение хоткея строго в GUI-потоке."""
        if name == "end" and self._end_key_is_assigned():
            self.status("End назначен на кнопку геймпада — эмуляция не остановлена")
            return
        action = getattr(self, "_hotkey_actions", {}).get(name)
        if action is not None:
            action()

    def _stop_hotkey_listener(self):
        listener = getattr(self, "_hotkey_listener", None)
        if listener is not None:
            try:
                listener.stop()
            except Exception:
                pass
            self._hotkey_listener = None

    def stop_mouse_engine(self):
        try:
            if self.mouse_engine is not None:
                self.mouse_engine._stop_active_runtime(dict_save)
        except Exception:
            pass

    # ---------- редактор скриптов (функционал исходного проекта) ----------
    def _on_keyboard_key(self, key):
        """Клик по клавише виртуальной клавиатуры — открыть редактор скрипта."""
        self.open_script_editor(key, "keyboard_script")

    def _mouse_script_buttons(self, text_widget):
        """Ряд кнопок мыши для редактора скрипта.

        Клик вставляет в скрипт пару xte-команд mousedown/mouseup с паузой
        (как клавиши клавиатуры вставляют keydown/keyup).
        """
        row = QHBoxLayout()
        row.addWidget(QLabel("Мышь:"))
        # Задержка между нажатием и отпусканием: для QTE длина удержания
        # может быть решающей, поэтому её выбирают из списка.
        delay = QComboBox()
        delay.setFixedWidth(80)
        delay.setToolTip("Сколько держать клавишу/кнопку между нажатием и отпусканием")
        for value in (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 5.0):
            delay.addItem("%g с" % value, value)
        delay.setCurrentIndex(delay.findData(0.5))
        for label, key in (("ЛКМ", "Левая"), ("ПКМ", "Правая"),
                           ("СКМ", "mouse_middie"),
                           ("Боковая 1", "mouse_x1"), ("Боковая 2", "mouse_x2"),
                           ("Колесо ↑", "wheel_up"), ("Колесо ↓", "wheel_down")):
            button = QPushButton(label)
            button.setObjectName("secondary")
            button.setToolTip("Вставить в скрипт нажатие: " + label)
            button.clicked.connect(
                lambda _=False, k=key, t=text_widget, d=delay:
                    add_text_pytq5(k, t, d.currentData()))
            row.addWidget(button)
        row.addWidget(QLabel("Задержка:"))
        row.addWidget(delay)
        row.addStretch(1)
        return row

    def open_script_editor(self, key, section="keyboard_script"):
        """Окно: поле ввода скрипта сверху и клавиатура снизу.
        Нажатие клавиш на клавиатуре вставляет в поле команды xte."""
        if getattr(self, "script_editor", None) is not None:
            try:
                self.script_editor.close()
            except Exception:
                pass
        editor = QMainWindow(self)
        editor.setWindowTitle("Запись макроса для клавиши " + str(key))
        saved_size = self.data.get("script_editor_size")
        try:
            editor.resize(int(saved_size[0]), int(saved_size[1]))
        except (TypeError, ValueError, IndexError):
            editor.resize(1100, 600)
        central = QWidget()
        editor.setCentralWidget(central)
        lay = QVBoxLayout(central)
        lay.addWidget(QLabel("Редактор скрипта:"))
        text = QTextEdit()
        lay.addWidget(text)

        res = dict_save.return_jnson()
        app = res.get("current_app", "")
        if section == "keyboard_script":
            content = res.get("keyboard_script", {}).get(app, {}).get("keys", {}).get(key, "")
        else:
            content = res.get("script_mouse", {}).get(app, {}).get(key, "")
        text.setPlainText(content if content else "#!/bin/bash\n")
        cursor = text.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        text.setTextCursor(cursor)

        lay.addLayout(self._mouse_script_buttons(text))
        keyboard = KeyboardWidget(lambda k, w=text: add_text_pytq5(k, w))
        lay.addWidget(keyboard)

        editor._script_key = key
        editor._script_section = section
        editor._script_text = text
        def _close_editor(ev, editor=editor):
            # Размер окна записи макроса запоминается и восстанавливается
            # при следующем запуске программы.
            self.data["script_editor_size"] = [editor.width(), editor.height()]
            self.save_script_editor(editor, ev)
        editor.closeEvent = _close_editor
        self.script_editor = editor
        editor.show()
        # Редактор открывался ПОЗАДИ главного окна: клик по клавише выглядел
        # как «ничего не произошло». Поднимаем и активируем его.
        editor.raise_()
        editor.activateWindow()

    def save_script_editor(self, editor, event):
        """Сохранить скрипт в JSON исходного проекта и обновить подсветку."""
        try:
            res = dict_save.return_jnson()
            app = res.get("current_app", "")
            content = editor._script_text.toPlainText().strip()
            key, section = editor._script_key, editor._script_section
            if content and content != "#!/bin/bash":
                if section == "keyboard_script":
                    keys = res.setdefault("keyboard_script", {}).setdefault(app, {}).setdefault("keys", {})
                    keys[key] = content
                else:
                    res.setdefault("script_mouse", {}).setdefault(app, {})[key] = content
            else:
                if section == "keyboard_script":
                    keys = res.get("keyboard_script", {}).get(app, {}).get("keys", {})
                    if key in keys:
                        del keys[key]
                else:
                    scripts = res.get("script_mouse", {}).get(app, {})
                    if key in scripts:
                        del scripts[key]
            res = cleanup_empty_script_entries(res)
            scripts_to_text(res)
            dict_save.save_jnson(self._engine_jnson(res))
            # Сначала записываем правку в settings.json, и только потом
            # синхронизируем движок — иначе он перечитал бы старый файл.
            self.data["mouse_data"] = res
            self.save_settings()
            self.sync_engine_settings(source=res)
            self.refresh_script_highlights()
            self.refresh_macro_table()
        except Exception:
            pass
        if self.script_editor is editor:
            self.script_editor = None
        if event is not None:
            event.accept()

    def refresh_script_highlights(self):
        """Клавиши со скриптом — жёлтые; ячейки «Скрипты» — тоже."""
        try:
            res = dict_save.return_jnson()
            app = res.get("current_app", "")
            kb_keys = set(res.get("keyboard_script", {}).get(app, {}).get("keys", {}).keys())
            widgets = [getattr(self, "kw", None), getattr(self, "_virtual_kb_widget", None)]
            for widget in widgets:
                if widget is None:
                    continue
                for btn in widget.findChildren(QPushButton):
                    eff = getattr(btn, "effective_key", None)
                    marked = (eff in kb_keys or
                              btn.text().replace("\n", " ").strip() in kb_keys)
                    btn.setStyleSheet(
                        "background-color:#F8C000; color:#141414;" if marked else "")
            mouse_scripts = res.get("script_mouse", {}).get(app, {})
            table = getattr(self, "mouse_table", None)
            if table is not None:
                for i, name in enumerate(defaut_list_mouse_buttons):
                    if i >= table.rowCount():
                        break
                    item = table.item(i, 5)
                    if item is None:
                        continue
                    item.setBackground(QBrush(QColor("#F8C000")) if mouse_scripts.get(name)
                                       else QBrush(QColor("#222226")))
        except Exception:
            pass

    # ---------- макросы ----------
    def _read_all_settings(self):
        try:
            data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"), strict=False)
            # continuation-строки скриптов не должны тащить огромные отступы
            scripts_to_text(data.get("mouse_data", {}))
            return data
        except Exception:
            return {}

    def _write_all_settings(self, root):
        # Берём текущие данные интерфейса и подменяем только вложенные разделы
        # из переданного root — иначе щелчок по кнопке мыши откатывал бы
        # только что изменённое значение старым значением из файла.
        merged = dict(self.data)
        for key in ("mouse_data", "gamepad_data", "macro_data", "voice_data"):
            if key in root:
                merged[key] = root[key]
        if isinstance(merged.get("mouse_data"), dict):
            merged["mouse_data"].pop("paths", None)
        SETTINGS_FILE.write_text(json.dumps(merged, ensure_ascii=False, indent=2),
                                 encoding="utf-8")
        self.data = merged

    def macro_shots_for_game(self, game=None):
        """Список скриншотов игры (старая запись строкой тоже поддерживается)."""
        root = self._read_all_settings()
        md = root.get("macro_data", {}) or {}
        game = game or root.get("mouse_data", {}).get("current_app", "")
        container = md.get("_shots", {})
        val = container.get(game) if isinstance(container, dict) else None
        if val is None:
            legacy = md.get(game)
            if isinstance(legacy, str) and legacy:
                val = [legacy]
            elif isinstance(legacy, list):
                val = legacy
            else:
                val = []
        result = []
        for path in val or []:
            if path and str(path) not in result:
                result.append(str(path))
        return result

    def macro_active_shot(self, game=None):
        """Активный скриншот игры: выбранный в списке или первый."""
        root = self._read_all_settings()
        md = root.get("macro_data", {}) or {}
        game = game or root.get("mouse_data", {}).get("current_app", "")
        shots = self.macro_shots_for_game(game)
        active = (md.get("_active", {}) or {}).get(game)
        return active if active in shots else (shots[0] if shots else "")

    def _saved_macro_screenshot(self):
        return self.macro_active_shot()

    def populate_macro_shots(self):
        combo = getattr(self, "macro_shot_combo", None)
        if combo is None:
            return
        game = self.data.get("mouse_data", {}).get("current_app", "")
        combo.blockSignals(True)
        combo.clear()
        for path in self.macro_shots_for_game(game):
            combo.addItem(Path(path).name, path)
        active = self.macro_active_shot(game)
        idx = combo.findData(active)
        if idx >= 0:
            combo.setCurrentIndex(idx)
        combo.blockSignals(False)

    def on_macro_shot_selected(self, *_args):
        """Выбор другого скриншота той же игры."""
        path = self.macro_shot_combo.currentData()
        if not path:
            return
        root = self._read_all_settings()
        game = root.get("mouse_data", {}).get("current_app", "")
        root.setdefault("macro_data", {}).setdefault("_active", {})[game] = path
        self._write_all_settings(root)
        self.refresh_macro_view()

    def zoom_macro(self, factor):
        """Кнопки +/−: приблизить или отдалить скриншот профиля."""
        zoom = self.macro_shot.zoom_by(factor)
        self.macro_zoom_lbl.setText(f"{int(zoom * 100)}%")

    def refresh_macro_view(self):
        """Скриншот принадлежит только текущему профилю: иначе пустое место."""
        self.populate_macro_shots()
        shot = self._saved_macro_screenshot()
        if shot and Path(shot).exists():
            self.macro_shot.set_pixmap(shot)
            self.macro_info.setText("Скриншот: " + str(shot))
            # Показываем ВСЕ сохранённые квадраты эмблем этого скриншота.
            root = self._read_all_settings()
            entry = (root.get("macro_data", {}) or {}).get(shot, {}) or {}
            self.macro_shot._rect = None
            self.macro_shot._rects = [
                QRect(int(r.get("left", 0)), int(r.get("top", 0)),
                      int(r.get("width", int(r.get("right", 0)) - int(r.get("left", 0)))),
                      int(r.get("height", int(r.get("bottom", 0)) - int(r.get("top", 0)))))
                for r in macro_entry_regions(entry)]
            self.macro_shot.update()
        else:
            self.macro_shot.clear_pixmap()
            self.macro_info.setText("")
        self.macro_zoom_lbl.setText("100%")
        self.refresh_macro_table()
        self.sync_macro_watch()

    def current_macro_game(self):
        """Игра, окно которой реально активно, или ''.

        Раньше сюда подставлялся профиль, выбранный в интерфейсе вручную,
        и наблюдатель макроса работал даже при закрытой игре. Теперь
        единственный источник — активное окно: макрос снимает экран только
        когда игра запущена и в фокусе.
        """
        try:
            md = self.data.get("mouse_data", {}) or {}
            enabled = [p for p, on in (md.get("games_checkmark", {}) or {}).items()
                       if on]
            return check_current_active_window(dict_save, enabled) or ""
        except Exception:
            return ""

    def _check_macro_game(self):
        """Следим за сменой активной игры и перезапускаем наблюдателя."""
        game = self.current_macro_game()
        if game != getattr(self, "_last_macro_game", ""):
            self._last_macro_game = game
            macro_log("ACTIVE GAME: %s" % game)
            self.sync_macro_watch()

    def sync_macro_watch(self):
        """Для реально активной игры со скриншотом поднять цепочку поиска."""
        self.stop_macro_watch()
        game = self.current_macro_game()
        if not game:
            # Игра не запущена/не в фокусе: ничего не снимаем и не ищем,
            # даже если профиль выбран в списке вручную.
            macro_log("WATCH: игра не активна")
            return
        shot = self.macro_active_shot(game)
        if not shot or not Path(shot).exists():
            macro_log("WATCH: у профиля нет скриншота")
            return
        root = self._read_all_settings()
        entry = root.get("macro_data", {}).get(shot, {})
        has_action = any(any(macro_region_action(region))
                         for region in macro_entry_regions(entry))
        if not has_action:
            macro_log("WATCH: у скриншота нет действия")
            return
        try:
            threshold = float(self.data.get("macro_threshold", 0.65))
        except (TypeError, ValueError):
            threshold = 0.65
        search_in_region = bool(self.data.get("macro_search_in_region", True))
        watcher = MacroWatcher(game, shot, entry, threshold, search_in_region,
                               parent=self)
        self.macro_watcher = watcher
        watcher.start()
        macro_log("WATCH started")

    def stop_macro_watch(self):
        watcher = getattr(self, "macro_watcher", None)
        if watcher is not None:
            try:
                if watcher.isRunning():
                    watcher.stop()
            except Exception:
                pass
        self.macro_watcher = None

    def on_macro_selection(self, coords):
        """Добавить ещё один квадрат: у каждой эмблемы своя клавиша.

        Первая нарисованная рамка старого формата автоматически становится
        regions[0], так что старые настройки не теряются.
        """
        try:
            root = self._read_all_settings()
            macro = root.setdefault("macro_data", {})
            game = root.get("mouse_data", {}).get("current_app", "")
            shot = self.macro_active_shot(game) or macro.get(game) or str(SCREENSHOT)
            entry = macro.setdefault(shot, {})
            regions = macro_entry_regions(entry)
            region = dict(coords)
            region.setdefault("key", "")
            region.setdefault("script", "")
            regions.append(region)
            entry["regions"] = regions
            self._write_all_settings(root)
            macro_log("RECT %s #%d: %s,%s-%s,%s" %
                      (Path(shot).name, len(regions), coords["left"],
                       coords["top"], coords["right"], coords["bottom"]))
            text = "Эмблема %d: %s,%s – %s,%s (%s×%s)" % (
                len(regions), coords["left"], coords["top"],
                coords["right"], coords["bottom"],
                coords["width"], coords["height"])
            self.macro_info.setText(text)
            self.refresh_macro_table()
            self.sync_macro_watch()   # наблюдатель должен увидеть новую рамку
        except Exception as exc:
            self.macro_info.setText("Ошибка сохранения: " + str(exc)[:80])

    def add_macro_screenshot(self):
        """Кнопка «Добавить» на вкладке «Макросы» — выбор файла изображения."""
        # Стартуем в папке скриншотов: она лежит в каталоге запуска программы,
        # оттуда же видны и остальные файлы приложения.
        shots_dir = HERE / "Screenshot_from_games"
        start_dir = str(shots_dir) if shots_dir.is_dir() else str(HERE)
        path, _ = QFileDialog.getOpenFileName(
            self, "Выбрать скриншот", start_dir,
            "Изображения (*.png *.jpg *.jpeg *.bmp *.webp *.gif *.tif *.tiff);;Все файлы (*)")
        if not path:
            return
        try:
            root = self._read_all_settings()
            game = root.get("mouse_data", {}).get("current_app", "")
            md = root.setdefault("macro_data", {})
            shots = md.setdefault("_shots", {})
            values = list(shots.get(game, []))
            legacy = md.get(game)
            if isinstance(legacy, str) and legacy and legacy not in values:
                values.append(legacy)   # перенос старой одиночной записи
            if path not in values:
                values.append(path)
            shots[game] = values
            md.setdefault("_active", {})[game] = path
            md[game] = path             # обратная совместимость
            self._write_all_settings(root)
            self.refresh_macro_view()
        except Exception as exc:
            self.macro_info.setText("Ошибка: " + str(exc)[:80])

    def delete_macro_selection(self):
        """Удалить выбранный квадрат (или весь скриншот, если строки нет)."""
        item = self.macro_table.currentItem() if hasattr(self, "macro_table") else None
        shot, region = self._macro_shot_from_item(item)
        try:
            root = self._read_all_settings()
            macro = root.get("macro_data", {})
            if shot and region is not None:
                entry = macro.get(shot) or {}
                regions = macro_entry_regions(entry)
                if 0 <= region < len(regions):
                    regions.pop(region)
                if regions:
                    entry["regions"] = regions
                    macro[shot] = entry
                    shot = ""   # удалили один квадрат: запись остаётся
            if shot:
                macro.pop(shot, None)
                game = root.get("mouse_data", {}).get("current_app", "")
                shots = macro.get("_shots", {})
                if isinstance(shots, dict) and game in shots:
                    shots[game] = [p for p in shots[game] if p != shot]
                active = macro.get("_active", {})
                if isinstance(active, dict) and active.get(game) == shot:
                    active.pop(game, None)
                for key, value in list(macro.items()):
                    if isinstance(value, str) and value == shot:
                        del macro[key]
            elif region is None:
                game = root.get("mouse_data", {}).get("current_app", "")
                current_shot = macro.get(game, "")
                if current_shot in macro:
                    del macro[current_shot]
                macro.pop(game, None)
            self._write_all_settings(root)
        except Exception:
            pass
        self.refresh_macro_view()
        self.status("Координата удалена")

    def on_delete_clicked(self):
        """В Макросах «Удалить» чистит координату, в остальных — профиль."""
        if self.stack.currentWidget() is getattr(self, "_macro_page", None):
            self.delete_macro_selection()
        else:
            self.del_profile()

    def on_add_clicked(self):
        """Верхняя кнопка «Добавить»: в Макросах выбирает скриншот, иначе профиль."""
        # Сравниваем виджет, а не индекс: после добавления вкладки «Настройка
        # мыши» Макросы стали индексом 4, и старая проверка создавала профиль.
        if self.stack.currentWidget() is getattr(self, "_macro_page", None):
            self.add_macro_screenshot()
        else:
            self.add_profile()

    def refresh_macro_table(self):
        """Колонки: координаты эмблемы, клавиша, скрипт."""
        table = getattr(self, "macro_table", None)
        if table is None:
            return
        root = self._read_all_settings()
        macro = root.get("macro_data", {})
        # В таблице координаты/клавиша только выбранного скриншота:
        # при смене картинки виджет обновляется вместе с ней.
        active = self._saved_macro_screenshot()
        entry = macro.get(active, {}) if active else {}
        regions = macro_entry_regions(entry)
        table.setRowCount(len(regions))
        for i, region in enumerate(regions):
            coords = "%s,%s – %s,%s (%sx%s)" % (
                region.get("left", 0), region.get("top", 0),
                region.get("right", 0), region.get("bottom", 0),
                region.get("width", 0), region.get("height", 0))
            item = QTableWidgetItem(coords)
            # В строке храним и скриншот, и номер квадрата.
            item.setData(Qt.ItemDataRole.UserRole, (active, i))
            table.setItem(i, 0, item)
            key, script = macro_region_action(region)
            table.setItem(i, 1, QTableWidgetItem(key))
            table.setItem(i, 2, QTableWidgetItem(script.replace("\n", " ")[:120]))
        self.on_macro_row_selected()   # подсветка соответствует новой таблице
    def edit_macro_entry(self, shot):
        """Редактирование клавиши и скрипта для выбранного скриншота."""
        root = self._read_all_settings()
        entry = root.setdefault("macro_data", {}).setdefault(shot, {})
        dlg = QDialog(self)
        dlg.setWindowTitle("Макрос: " + Path(shot).name)
        form = QFormLayout(dlg)
        key = QLineEdit(entry.get("key", ""))
        script = QTextEdit(entry.get("script", ""))
        script.setMinimumHeight(180)
        form.addRow("Клавиша:", key)
        form.addRow("Скрипт:", script)
        row = QHBoxLayout()
        ok = QPushButton("Сохранить")
        cancel = QPushButton("Отмена")
        row.addWidget(ok)
        row.addWidget(cancel)
        form.addRow(row)
        ok.clicked.connect(dlg.accept)
        cancel.clicked.connect(dlg.reject)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            entry["key"] = key.text().strip()
            entry["script"] = script.toPlainText().strip()
            self._write_all_settings(root)
            self.refresh_macro_table()
    def macro_column_minimums(self):
        """Минимальная ширина колонки — по количеству/ширине символов заголовка."""
        table = getattr(self, "macro_table", None)
        if table is None:
            return [110, 100, 140]
        fm = QFontMetrics(table.font())
        result = []
        for i in range(3):
            item = table.horizontalHeaderItem(i)
            text = item.text() if item is not None else ""
            result.append(max(fm.horizontalAdvance(text) + 36, 90))
        return result

    def normalize_macro_columns(self):
        """Колонки занимают ВСЮ ширину таблицы; ширины сохраняются в JSON."""
        if getattr(self, "_normalizing_macro", False):
            return
        table = getattr(self, "macro_table", None)
        if table is None:
            return
        self._normalizing_macro = True
        try:
            avail = table.viewport().width()
            if avail <= 0:
                return
            mins = self.macro_column_minimums()
            widths = self.data.get("macro_column_widths") or [260, 160, 300]
            widths = [max(int(widths[i]), mins[i]) for i in range(3)]
            if sum(widths) < avail:
                widths[2] += avail - sum(widths)
            elif sum(widths) > avail:
                excess = sum(widths) - avail
                for i in (2, 1, 0):
                    take = min(excess, max(0, widths[i] - mins[i]))
                    widths[i] -= take
                    excess -= take
                    if excess <= 0:
                        break
            self._restoring_macro_cols = True
            for i, w in enumerate(widths):
                table.setColumnWidth(i, int(w))
            self._restoring_macro_cols = False
            # Только подстраи вид под окно; в data ничего не пишем.
        except Exception:
            pass
        finally:
            self._normalizing_macro = False
    def on_macro_column_resized(self, index, old_size, new_size):
        """Все колонки тянутся свободно, но заголовки остаются видимыми."""
        if getattr(self, "_restoring_macro_cols", False):
            return
        try:
            table = self.macro_table
            avail = table.viewport().width()
            if avail <= 0:
                return
            mins = self.macro_column_minimums()
            widths = [max(table.columnWidth(i), mins[i]) for i in range(3)]
            total = sum(widths)
            if total > avail:
                excess = total - avail
                for i in (2, 1, 0):
                    if i == index:
                        continue
                    take = min(excess, max(0, widths[i] - mins[i]))
                    widths[i] -= take
                    excess -= take
                    if excess <= 0:
                        break
                if excess > 0:
                    widths[index] = max(mins[index], widths[index] - excess)
            elif total < avail:
                widths[2] += avail - total
            self._restoring_macro_cols = True
            for i, w in enumerate(widths):
                table.setColumnWidth(i, int(w))
            self._restoring_macro_cols = False
            self.data["macro_column_widths"] = [table.columnWidth(i) for i in range(3)]
            self.save_settings()
        except Exception:
            pass
    def _macro_shot_from_item(self, item):
        """(скриншот, номер квадрата) из строки таблицы; номер может быть None."""
        if item is None:
            return "", None
        data = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(data, tuple) and len(data) == 2:
            return str(data[0]), int(data[1])
        shot = data or ""
        if not shot:
            it = self.macro_table.item(item.row(), 0)
            more = it.data(Qt.ItemDataRole.UserRole) if it else None
            if isinstance(more, tuple) and len(more) == 2:
                return str(more[0]), int(more[1])
            shot = more or ""
        return str(shot or ""), None

    def on_macro_item_clicked(self, item):
        """Один клик — как на вкладке «Мышь»: клавиша/скрипт открывают окна."""
        shot, region = self._macro_shot_from_item(item)
        if not shot:
            return
        col = item.column()
        if col == 1:
            self.pick_macro_key(shot, region)
        elif col == 2:
            self.open_macro_script_editor(shot, region)

    def on_macro_threshold_changed(self, value):
        """Порог совпадения сохраняется и сразу применяется к наблюдателю."""
        self.data["macro_threshold"] = float(value)
        self.save_settings(live=False)
        self.sync_macro_watch()

    def on_macro_region_only_changed(self, checked):
        """Режим поиска «только в квадрате» сохраняется и применяется сразу."""
        self.data["macro_search_in_region"] = bool(checked)
        self.save_settings(live=False)
        self.sync_macro_watch()

    def on_macro_row_selected(self):
        """Выбранная строка таблицы подсвечивает свой квадрат на скриншоте."""
        table = getattr(self, "macro_table", None)
        shot_widget = getattr(self, "macro_shot", None)
        if table is None or shot_widget is None:
            return
        # selectedItems, а не currentItem: после снятия выделения Qt ещё
        # помнит текущий элемент, и подсветка оставалась бы висеть.
        items = table.selectedItems()
        shot_widget.set_active_rect(items[0].row() if items else -1)

    def pick_macro_key(self, shot, region=None):
        """Та же большая клавиатура, что и у скрипта, но без текстового редактора."""
        dlg = QDialog(self)
        dlg.setWindowTitle("Выбор клавиши")
        dlg.resize(1200, 420)
        lay = QVBoxLayout(dlg)

        def choose(key):
            self.set_macro_key(shot, key, region)
            dlg.accept()

        mouse_row = QHBoxLayout()
        mouse_row.addWidget(QLabel("Мышь:"))
        for code, label in MACRO_MOUSE_ACTIONS:
            button = QPushButton(label)
            button.setObjectName("secondary")
            button.clicked.connect(lambda _=False, c=code: choose(c))
            mouse_row.addWidget(button)
        mouse_row.addStretch()
        lay.addLayout(mouse_row)
        lay.addWidget(KeyboardWidget(choose))
        dlg.exec()
    def set_macro_key(self, shot, key, region=None):
        try:
            root = self._read_all_settings()
            entry = root.setdefault("macro_data", {}).setdefault(shot, {})
            regions = macro_entry_regions(entry)
            index = 0 if region is None else int(region)
            if index < len(regions):
                regions[index]["key"] = str(key)
                entry["regions"] = regions     # старый формат -> regions
            else:
                entry["key"] = str(key)        # одиночная запись старого формата
            self._write_all_settings(root)
            self.refresh_macro_table()
            self.sync_macro_watch()
        except Exception:
            pass

    def open_macro_script_editor(self, shot, region=None):
        """Поле ввода скрипта + клавиатура; команды вставляются кликом по клавишам."""
        root = self._read_all_settings()
        entry = root.setdefault("macro_data", {}).setdefault(shot, {})
        regions = macro_entry_regions(entry)
        index = 0 if region is None else int(region)
        target = regions[index] if index < len(regions) else entry
        dlg = QDialog(self)
        dlg.setWindowTitle("Редактор скрипта: " + Path(shot).name)
        dlg.resize(1000, 520)
        lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel("Редактор скрипта:"))
        text = QTextEdit()
        content = target.get("script", "") or "#!/bin/bash\n"
        if not content.endswith("\n"):
            content += "\n"   # следующая команда всегда начинается новой строкой
        text.setPlainText(content)
        cursor = text.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        text.setTextCursor(cursor)
        text.setFocus()
        lay.addWidget(text)
        lay.addLayout(self._mouse_script_buttons(text))
        kb = KeyboardWidget(lambda k, w=text: add_text_pytq5(k, w))
        lay.addWidget(kb)

        def save(event=None):
            script = text.toPlainText().strip()
            target["script"] = "" if script == "#!/bin/bash" else script
            if regions:
                entry["regions"] = regions
            self._write_all_settings(root)
            self.refresh_macro_table()
            self.sync_macro_watch()
            if event is not None:
                event.accept()
        dlg.closeEvent = save
        dlg.exec()
    def on_macro_split_moved(self):
        try:
            self.data["macro_splitter_sizes"] = list(self.macro_split.sizes())
            self.save_settings()
        except Exception:
            pass

    # ---------- события ----------
    def on_nav(self, idx):
        # индекс вкладки совпадает с индексом страницы в self.stack
        self.stack.setCurrentIndex(idx)
        # На вкладке «Настройка мыши» сразу фокус на первом ползунке —
        # стрелки работают без дополнительного клика.
        if idx == 1 and hasattr(self, "tune_sens"):
            QTimer.singleShot(0, self.tune_sens.setFocus)
        # На вкладке макросов показываем скриншот только текущего профиля.
        if self.stack.currentWidget() is getattr(self, "_macro_page", None):
            self.refresh_macro_view()
        # Уходя с вкладки геймпада — выходим из режима редактирования зон
        if idx != 3 and hasattr(self, "btn_edit_zones") \
                and self.btn_edit_zones.isChecked():
            self.btn_edit_zones.setChecked(False)

    def _engine_jnson(self, source):
        """Восстановить внутренний paths движка из единого словаря profiles.

        Движок хранит путь -> имя в памяти, но в settings.json этого дубля нет.
        Любая передача mouse_data в движок должна проходить через helper,
        иначе окно мыши падает с KeyError: 'paths'.
        """
        if isinstance(source, dict) and "paths" not in source:
            source = copy.deepcopy(source)
            sync_paths_from_profiles(self.data, source)
        return source

    def sync_engine_settings(self, restart=True, source=None, force=None):
        """Передать движку актуальные данные и перезапустить его рантайм.

        source нужен, когда данные только что изменены в памяти: перечитывание
        файла затерло бы правку, ещё не записанную на диск.
        """
        try:
            if source is None:
                root = self._read_all_settings()
                source = root.get("mouse_data", {})
            dict_save.save_jnson(self._engine_jnson(source))  # память движка, а не только файл
            dict_save.set_cur_app(source.get("current_app", ""))
            if restart and self.mouse_engine is not None:
                md = source if isinstance(source, dict) else {}
                enabled = [p for p, on in (md.get("games_checkmark", {}) or {}).items()
                           if on]
                active = check_current_active_window(dict_save, enabled)
                ui_game = md.get("current_app", "")
                if force is None:
                    force = time_module.monotonic() < getattr(self, "_force_ui_until", 0)
                    if not force:
                        # Игра активна — применяем правки к её профилю, а не к UI.
                        force = not bool(active and active != ui_game)
                # Явно передаём игру: без start_game рантайм выбрал бы current_app
                # раньше активного окна и правки «не доходили» до игры.
                start_game = None if force or not active or active == ui_game else active
                self.mouse_engine.prepare(dict_save, start_game=start_game,
                                          force_ui_selection=force)
        except Exception:
            pass

    def profile_names(self):
        """Имена профилей в порядке списка (единый словарь name -> path)."""
        profiles = self.data.get("profiles", {})
        if isinstance(profiles, dict):
            return list(profiles.keys())
        return list(profiles or [])

    def _profile_path(self, row):
        """Путь игры, соответствующий профилю с этим номером."""
        profiles = self.data.get("profiles", {})
        if isinstance(profiles, dict):
            paths = list(profiles.values())
        else:
            paths = self.data.get("profile_paths", []) or []
        if 0 <= row < len(paths):
            return str(paths[row])
        mouse = self.data.get("mouse_data", {})
        keys = list(mouse.get("games_checkmark", {}).keys())
        if 0 <= row < len(keys):
            return keys[row]
        return ""

    def _profile_name_at(self, row):
        names = self.profile_names()
        return names[row] if 0 <= row < len(names) else ""

    def _set_profile_name(self, row, name):
        """Переименовать профиль, сохраняя порядок и путь."""
        profiles = self.data.get("profiles", {})
        if isinstance(profiles, dict):
            items = list(profiles.items())
            if 0 <= row < len(items):
                items[row] = (name, items[row][1])
                self.data["profiles"] = dict(items)
        elif isinstance(profiles, list) and 0 <= row < len(profiles):
            profiles[row] = name

    def _reorder_profiles(self, names):
        """Переставить профили по списку имён, пути переносятся вместе."""
        profiles = self.data.get("profiles", {})
        if isinstance(profiles, dict):
            pairs = {n: profiles.get(n, "") for n in names}
            self.data["profiles"] = pairs
        elif isinstance(profiles, list):
            paths = self.data.get("profile_paths", []) or []
            old = list(profiles)
            self.data["profiles"] = names
            if len(paths) == len(old):
                self.data["profile_paths"] = [
                    paths[old.index(n)] if n in old else "" for n in names]

    def _add_profile_entry(self, name):
        profiles = self.data.get("profiles", {})
        if isinstance(profiles, dict):
            profiles[name] = ""
        elif isinstance(profiles, list):
            profiles.append(name)
            self.data.setdefault("profile_paths", []).append("")

    def _del_profile_entry(self, row):
        profiles = self.data.get("profiles", {})
        if isinstance(profiles, dict):
            keys = list(profiles.keys())
            if 0 <= row < len(keys):
                keys.pop(row)
                self.data["profiles"] = {k: profiles[k] for k in keys}
        elif isinstance(profiles, list) and 0 <= row < len(profiles):
            profiles.pop(row)
            paths = self.data.get("profile_paths", [])
            if row < len(paths):
                paths.pop(row)

    @staticmethod
    def _mouse_mode_index(btn):
        """Индекс кнопки в массиве движка (не совпадает с порядком UI)."""
        return MOUSE_INDEX_TO_ENGINE[MOUSE_BUTTONS.index(btn)]

    def _mouse_mode_values(self, key, default):
        """Массив hold/repeat/секунд для текущей игры (не для всех профилей)."""
        md = self.data.setdefault("mouse_data", {})
        game = md.get("current_app", "")
        container = md.setdefault(key, {})
        values = list(container.get(game, [default] * len(MOUSE_BUTTONS)))
        values += [default] * (len(MOUSE_BUTTONS) - len(values))
        return values[:len(MOUSE_BUTTONS)]

    def _get_mouse_mode(self, key, btn, default):
        return self._mouse_mode_values(key, default)[self._mouse_mode_index(btn)]

    def _set_mouse_mode(self, key, btn, value):
        """Записать режим только в профиль текущей игры и применить сразу."""
        md = self.data.setdefault("mouse_data", {})
        game = md.get("current_app", "")
        if not game:
            return
        default = "" if key == "mouse_hold_repeat_seconds" else False
        values = self._mouse_mode_values(key, default)
        values[self._mouse_mode_index(btn)] = value
        md.setdefault(key, {})[game] = values
        self.save_settings()

    def on_mouse_key_changed(self, btn, index, value):
        """Привязка кнопки мыши пишется в данные ВЫБРАННОГО профиля."""
        self.data["mouse_map"][btn] = value
        try:
            root = self._read_all_settings()
            mouse = root.setdefault("mouse_data", {})
            path = mouse.get("current_app", "")
            vals = mouse.setdefault("key_value", {}).setdefault(path, [])
            need = max(MOUSE_INDEX_TO_ENGINE) + 1
            while len(vals) < need:
                vals.append(" ")
            vals[MOUSE_INDEX_TO_ENGINE[index]] = value
            self._write_all_settings(root)
            self.sync_engine_settings()
        except Exception:
            self.save_settings()

    def apply_mouse_profile(self, row):
        """Загрузить привязки/режимы/скрипты выбранного профиля из JSON мыши."""
        if not (0 <= row < len(self.profile_names())):
            return
        path = self._profile_path(row)
        root = self._read_all_settings()
        mouse = root.setdefault("mouse_data", {})
        if path:
            mouse["current_app"] = path
        self._write_all_settings(root)
        self.sync_engine_settings()
        # Подсветить кнопки, у которых в ЭТОМ профиле есть скрипт
        self.refresh_script_highlights()

        vals = mouse.get("key_value", {}).get(path, [])
        for i, btn in enumerate(MOUSE_BUTTONS):
            src = MOUSE_INDEX_TO_ENGINE[i]
            value = str(vals[src]) if src < len(vals) else ""
            self.data["mouse_map"][btn] = value
            cb = self.mouse_key_combos.get(btn)
            if cb is not None:
                cb.blockSignals(True)
                set_assign_combo(cb, value)
                cb.blockSignals(False)
        self.refresh_macro_table()

    def on_profile(self, row):
        if 0 <= row < len(self.profile_names()):
            self.data["current_profile"] = row
            self.sync_profile_combos(row)
            self.apply_mouse_profile(row)

    def on_profile_combo(self, row):
        if 0 <= row < len(self.profile_names()):
            self.data["current_profile"] = row
            self._force_ui_until = time_module.monotonic() + 5  # ручной выбор
            self.sync_profile_combos(row)
            self.apply_mouse_profile(row)
            self.status("Профиль мыши: " + self._profile_name_at(row))
            self.sync_mouse_modes_ui()
            self._sync_tune_profile()
            self.load_mouse_tuning()
            self.apply_mouse_tuning()  # у каждого профиля своё ускорение — сразу
            self.refresh_macro_view()
            self.save_settings(live=False)  # рантайм уже переключён — не дёргаем его снова

    def rename_profile(self, item):
        """Двойной клик / F2 по профилю — окно ввода нового имени."""
        if item is None:
            return
        row = self.profile_list.row(item)
        if not (0 <= row < len(self.profile_names())):
            return
        # Двойной клик на переименование имеет приоритет над переключением.
        timer = getattr(self, "_profile_row_timer", None)
        if timer is not None:
            timer.stop()
        # Даём Qt сначала обработать сам клик, потом показываем окно поверх.
        QTimer.singleShot(0, lambda: self._rename_profile_dialog(row))

    def _rename_profile_dialog(self, row):
        timer = getattr(self, "_profile_row_timer", None)
        if timer is not None:
            timer.stop()   # переименование имеет приоритет над переключением
        if not (0 <= row < len(self.profile_names())):
            return
        old = self._profile_name_at(row)
        dlg = QInputDialog(self)
        dlg.setWindowTitle("Переименовать профиль")
        dlg.setLabelText("Новое имя профиля:")
        dlg.setTextValue(old)
        dlg.setModal(True)
        dlg.setWindowModality(Qt.WindowModality.ApplicationModal)
        dlg.resize(360, 120)
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()
        ok = dlg.exec() == QDialog.DialogCode.Accepted
        name = dlg.textValue()
        if ok and name.strip() and name.strip() != old:
            name = name.strip()
            # Имена профилей уникальны: два ключа с одним именем слились бы.
            taken = [n for i, n in enumerate(self.profile_names()) if i != row]
            if name in taken:
                self.status("Профиль с таким именем уже есть: " + name)
                return
            self._set_profile_name(row, name)
            if 0 <= row < self.profile_list.count():
                self.profile_list.item(row).setText(name)
            self.refresh_profile_combos()
            self.save_settings(live=False)
            # Имя профиля изменилось, путь нет — обновляем paths в памяти
            # движка без перезапуска рантайма.
            self.sync_engine_settings(restart=False)
            self.status("Профиль переименован: " + name)

    def rename_current_profile(self):
        """Двойной клик по выпадающему списку профиля — переименование."""
        row = self.ms_profile.currentIndex()
        profiles = self.profile_names()
        if not (0 <= row < len(profiles)):
            return
        QTimer.singleShot(0, lambda: self._rename_profile_dialog(row))

    def show_normal(self):
        """Показать окно из трея."""
        self.showNormal()
        self.raise_()
        self.activateWindow()
        if getattr(self, "_baseline_data", None) is None:
            QTimer.singleShot(150, self._take_baseline)

    def toggle_tray(self, *_args):
        # клик по трею: показать окно или свернуть обратно
        """Клик по иконке в трее: свернуть окно или показать его снова."""
        if self.isVisible():
            self.hide()
            self.status("Окно свёрнуто в трей")
        else:
            self.show_normal()

    def on_profile_list_row(self, row):
        """Отложить переключение профиля, чтобы двойной клик мог вызвать
        переименование. Первый клик иначе блокировал event loop тяжёлым
        `apply_mouse_profile`, и Qt не успевал обработать второй клик."""
        if not (0 <= row < len(self.profile_names())):
            return
        timer = getattr(self, "_profile_row_timer", None)
        if timer is None:
            self._profile_row_timer = QTimer(self)
            self._profile_row_timer.setSingleShot(True)
            self._profile_row_timer.timeout.connect(
                lambda: self._apply_profile_list_row(getattr(self, "_profile_row_pending", -1)))
            timer = self._profile_row_timer
        self._profile_row_pending = row
        try:
            from PyQt6.QtWidgets import QApplication
            delay = max(250, int(QApplication.doubleClickInterval()))
        except Exception:
            delay = 300
        timer.stop(); timer.start(delay)

    def _apply_profile_list_row(self, row, auto=False):
        if getattr(self, "_closing", False):
            return
        if 0 <= row < len(self.profile_names()):
            if not auto:
                # Ручной выбор запоминаем как точку возврата после игры.
                self._manual_profile_row = row
                self._auto_profile_row = None
            self.data["current_profile"] = row
            if not auto:
                self._force_ui_until = time_module.monotonic() + 5  # ручной выбор
            self.sync_profile_combos(row)
            self.apply_mouse_profile(row)
            self.status("Профиль: " + self._profile_name_at(row))
            self.sync_mouse_modes_ui()
            self._sync_tune_profile()
            self.load_mouse_tuning()
            self.apply_mouse_tuning()  # у каждого профиля своё ускорение — сразу
            self.refresh_macro_view()
            self.save_settings(live=False)  # без повторного перезапуска движков

    def _sync_profile_with_game(self):
        """Показывать профиль активной игры в списке и возвращать ручной.

        Реагируем только на СМЕНУ активной игры, а не на каждый тик: пока
        игра в фокусе, пользователь может вручную выбрать другой профиль
        для настройки, и таймер не должен выдёргивать его обратно.
        """
        if getattr(self, "_closing", False):
            return
        try:
            md = self.data.get("mouse_data", {}) or {}
            enabled = [p for p, on in (md.get("games_checkmark", {}) or {}).items()
                       if on]
            active = check_current_active_window(dict_save, enabled) or ""
        except Exception:
            active = ""
        if active == getattr(self, "_last_active_game", ""):
            return
        self._last_active_game = active
        names = self.profile_names()
        if active:
            row = next((i for i in range(len(names))
                        if self._profile_path(i) == active), -1)
            if row < 0:
                return
            if self._auto_profile_row is None:
                self._manual_profile_row = int(self.data.get("current_profile", 0))
            if row != int(self.data.get("current_profile", -1)):
                self._apply_profile_list_row(row, auto=True)
            self._auto_profile_row = row
        else:
            if self._auto_profile_row is None:
                return
            row = int(self._manual_profile_row)
            self._auto_profile_row = None
            if 0 <= row < len(names) and \
                    row != int(self.data.get("current_profile", -1)):
                self._apply_profile_list_row(row, auto=True)

    def on_profile_split_moved(self):
        try:
            self.data["profile_split_sizes"] = list(self.profile_split.sizes())
            self.save_settings(live=False)
        except Exception:
            pass

    def on_gamepad_split_moved(self):
        """Ширина картинки геймпада и панели клавиш сохраняется в JSON."""
        try:
            self.data["gamepad_split_sizes"] = list(self.gamepad_split.sizes())
            self.save_settings(live=False)
        except Exception:
            pass

    def on_profile_vertical_moved(self):
        """Высота блока профиля сохраняется в settings.json."""
        try:
            self.data["profile_vertical_sizes"] = list(
                self.profile_vertical_split.sizes())
            self.save_settings(live=False)
        except Exception:
            pass

    def on_profiles_reordered(self):
        """Порядок профилей изменён перетаскиванием — запомнить и сохранить."""
        names = [self.profile_list.item(i).text()
                 for i in range(self.profile_list.count())]
        if names == self.profile_names():
            return
        self._reorder_profiles(names)
        row = self.profile_list.currentRow()
        self.data["current_profile"] = max(0, row)
        self.refresh_profile_combos()
        self.save_settings()

    def move_profile(self, delta):
        """Переместить выбранный профиль вверх/вниз и сохранить порядок."""
        lst = self.profile_list
        row = lst.currentRow()
        new = row + delta
        if row < 0 or not (0 <= new < lst.count()):
            return
        item = lst.takeItem(row)
        lst.insertItem(new, item)
        lst.setCurrentRow(new)
        self.on_profiles_reordered()

    def sync_profile_combos(self, row):
        combo = getattr(self, "ms_profile", None)
        if combo is not None and combo.currentIndex() != row:
            combo.blockSignals(True)
            combo.setCurrentIndex(row)
            combo.blockSignals(False)
        lst = getattr(self, "profile_list", None)
        if lst is not None and lst.currentRow() != row:
            lst.blockSignals(True)
            lst.setCurrentRow(row)
            lst.blockSignals(False)

    def mouse_column_minimums(self):
        """Минимальная ширина колонки — чтобы её заголовок целиком влезал."""
        t = self.mouse_table
        fm = QFontMetrics(t.font())
        result = []
        for i in range(t.columnCount()):
            item = t.horizontalHeaderItem(i)
            text = item.text() if item is not None else ""
            result.append(max(fm.horizontalAdvance(text) + 30, 60))
        return result

    def normalize_mouse_columns(self):
        """Подогнать ширины колонок под таблицу, чтобы не было горизонтальной прокрутки."""
        t = getattr(self, "mouse_table", None)
        if t is None:
            return
        if not self.isVisible():  # окно в трее — размер таблицы ещё не настоящий
            return
        avail = t.viewport().width()
        if avail <= 0:
            return
        widths = [t.columnWidth(i) for i in range(6)]
        minimums = self.mouse_column_minimums()
        for i in range(6):
            if widths[i] < minimums[i]:
                widths[i] = minimums[i]
        total = sum(widths)
        if total > avail:
            excess = total - avail
            for i in (5, 4, 3, 2, 1, 0):
                can = widths[i] - minimums[i]
                if can <= 0:
                    continue
                take = min(excess, can)
                widths[i] -= take
                excess -= take
                if excess <= 0:
                    break
        elif total < avail:
            widths[0] += avail - total  # заполняем место без прокрутки
        if total != avail:
            self._restoring_columns = True
            for i, w in enumerate(widths):
                t.setColumnWidth(i, int(w))
            self._restoring_columns = False
        # Авто-подгонка при показе вкладки НЕ сохраняется как изменение
        # пользователя — иначе окно спрашивает «сохранить?» просто при открытии.

    def on_mouse_column_resized(self, index, old_size, new_size):
        """Тянем колонку: остальные 5 не выходят за окно, а «Скрипты»
        (последняя) занимает всё оставшееся место справа."""
        if getattr(self, "_restoring_columns", False) or index == 5:
            return
        try:
            t = self.mouse_table
            avail = t.viewport().width()
            if avail <= 0:
                return
            mins = self.mouse_column_minimums()
            widths = [t.columnWidth(i) for i in range(6)]
            fixed = sum(widths[:5])
            max_fixed = max(0, avail - mins[5])
            if fixed > max_fixed:
                widths[index] = max(mins[index], widths[index] - (fixed - max_fixed))
            self._restoring_columns = True
            for i in range(5):
                t.setColumnWidth(i, int(widths[i]))
            self._restoring_columns = False
            self.data["mouse_column_widths"] = [t.columnWidth(i) for i in range(6)]
            self.save_settings()  # сразу в JSON, иначе после выхода ширины вернутся
        except Exception:
            pass

    def on_main_splitter_moved(self):
        """Ширина бокового меню сохраняется в settings.json."""
        try:
            self.data["main_splitter_sizes"] = list(self.main_splitter.sizes())
            self.save_settings()
        except Exception:
            pass

    def on_edit_zones(self, checked):
        """Включить/выключить ручную правку зон; при выключении сохранить."""
        self.gamepad.set_debug_mode(bool(checked))
        # жёлтая кнопка = режим редактирования включён
        self.btn_edit_zones.setObjectName("primary" if checked else "secondary")
        self.btn_edit_zones.style().polish(self.btn_edit_zones)
        if checked:
            self.status("Редактирование зон: тяни зоны, колесо — размер")
        else:
            try:
                self.data["gamepad_zone_geometry"] = self.gamepad.get_zones_data()
                # сохраняем текущий приближение/сдвиг — картинка останется такой же
                self.data["gamepad_zoom"] = self.gamepad._zoom
                self.data["gamepad_pan"] = [self.gamepad._pan.x(), self.gamepad._pan.y()]
                self.save_settings()
                self.status("Зоны сохранены")
            except Exception:
                self.status("Ошибка сохранения зон")

    def on_mouse_splitter_moved(self):
        """Запоминаем новые размеры панелей — сохранятся в settings.json."""
        try:
            self.data["mouse_splitter_sizes"] = list(self.mouse_splitter.sizes())
            self.save_settings()
        except Exception:
            pass

    def on_mouse_zone(self, label):
        for row in range(self.mouse_table.rowCount()):
            item = self.mouse_table.item(row, 0)
            if item and item.text() == label:
                self.mouse_table.clearSelection()
                item.setSelected(True)  # только название кнопки, не радиокнопки
                self.mouse_table.setCurrentCell(row, 0)
                self.status("Мышь: " + label)
                return

    def on_mouse_zone_hover(self, label):
        """Навели на кнопку мыши — подсвечиваем соответствующую строку таблицы."""
        t = getattr(self, "mouse_table", None)
        if t is None:
            return
        t.blockSignals(True)
        t.clearSelection()
        if not label:
            art = getattr(self, "mouse_art", None)
            if art is not None:
                art.set_external_zone("")
        if label:
            for row in range(t.rowCount()):
                item = t.item(row, 0)
                if item and item.text() == label:
                    item.setSelected(True)  # подсвечиваем только имя кнопки
                    break
        t.blockSignals(False)

    def eventFilter(self, obj, event):
        try:
            t = getattr(self, "mouse_table", None)
            if (t is not None and obj is t.viewport()
                    and event.type() == QEvent.Type.Leave):
                art = getattr(self, "mouse_art", None)
                if art is not None:
                    art.set_external_zone("")
            mt = getattr(self, "macro_table", None)
            if (mt is not None and obj is mt
                    and event.type() == QEvent.Type.Resize):
                QTimer.singleShot(0, self.normalize_macro_columns)
            if (obj is getattr(self, "mouse_table", None)
                    and event.type() == QEvent.Type.Resize):
                QTimer.singleShot(0, self.normalize_mouse_columns)
            if (obj is getattr(self, "ms_profile", None)
                    and event.type() == QEvent.Type.MouseButtonDblClick):
                QTimer.singleShot(0, self.rename_current_profile)
        except Exception:
            pass
        return super().eventFilter(obj, event)

    def on_mouse_table_item_clicked(self, item):
        """Клик по колонке «Скрипты» открывает редактор скрипта кнопки мыши."""
        if item is not None and item.column() == 5 \
                and item.row() < len(MOUSE_BUTTONS):
            # Скрипт должен быть привязан к той же кнопке, что и привязка в строке,
            # а не по порядку массива движка.
            key = ENGINE_BUTTON_NAMES[MOUSE_BUTTONS[item.row()]]
            self.open_script_editor(key, "script_mouse")

    def on_mouse_table_entered(self, item):
        """Навели на ячейку таблицы — подсвечиваем кнопку на картинке мыши."""
        art = getattr(self, "mouse_art", None)
        if art is None:
            return
        labels = {z[0] for z in InteractiveMouse.ZONES}
        text = item.text() if (item is not None and item.column() in (0, 5)) else ""
        art.set_external_zone(text if text in labels else "")

    def on_mouse_table_cell(self, row, column, previous_row, previous_column):
        """Выбрали строку в таблице — подсвечиваем кнопку на картинке мыши."""
        art = getattr(self, "mouse_art", None)
        if art is None or not (0 <= row < self.mouse_table.rowCount()):
            return
        item = self.mouse_table.item(row, 0)
        art.set_external_zone(item.text() if item else "")

    def on_gamepad_profile(self, name):
        """Профиль геймпада выбирается по имени из JSON редактора Xbox 360."""
        profiles = self.data.get("gamepad_profiles", {})
        if name in profiles:
            self.data["current_gamepad_profile"] = name
            self.data["gamepad_map"] = dict(profiles[name])
            for logical, key in self.data["gamepad_map"].items():
                cb = self.gamepad_combos.get(logical)
                if cb is not None:
                    cb.blockSignals(True)
                    set_assign_combo(cb, key)
                    cb.blockSignals(False)
                b = self.kb_buttons.get(logical)
                if b:
                    b.setText(key.replace("KEY_", ""))
            self.status("Профиль геймпада: " + name)
            self._sync_trigger_ui()       # панель триггеров для этого профиля
            self._update_trigger_status()
            self._sync_combo_ui()         # комбо-привязка этого профиля
            self._schedule_live_apply()

    def refresh_profile_combos(self):
        combo = getattr(self, "ms_profile", None)
        if combo is not None:
            combo.blockSignals(True)
            combo.clear()
            combo.addItems(self.profile_names())
            combo.setCurrentIndex(min(self.data.get("current_profile", 0), len(self.profile_names()) - 1))
            combo.blockSignals(False)

    def add_profile(self):
        """Добавить профиль для EXE.

        Открывает выбор EXE-файла; имя профиля берётся из имени EXE.
        Если EXE ещё не зарегистрирован, ВСЕ настройки профиля наследуются
        от последнего активного: привязки кнопок, hold/repeat/задержки,
        скрипты, чувствительность и ускорение, сценарии, скриншоты макроса.
        Уже существующие данные этого EXE никогда не перезаписываются.
        """
        profiles_mem = self.data.setdefault("profiles", {})
        current_row = int(self.data.get("current_profile", 0))
        current_names = list(profiles_mem.keys())
        last_active_name = (current_names[current_row]
                            if 0 <= current_row < len(current_names) else "")

        md_mem = self.data.get("mouse_data", {}) or {}
        source_path = profiles_mem.get(last_active_name, "") if last_active_name else ""
        if not source_path:
            source_path = md_mem.get("current_app", "")
        if not source_path and profiles_mem:
            source_path = next(iter(profiles_mem.values()))
        source_path = str(source_path or "")

        start_dir = str(Path.home())
        for candidate in (source_path, md_mem.get("current_app", "")):
            try:
                if candidate and Path(str(candidate)).parent.is_dir():
                    start_dir = str(Path(str(candidate)).parent)
                    break
            except Exception:
                pass

        exe, _ = QFileDialog.getOpenFileName(
            self, "Выбрать EXE файл игры", start_dir,
            "EXE файлы (*.exe *.EXE);;Все файлы (*)")
        if not exe:
            return
        exe = str(exe)

        root = self._read_all_settings()
        mouse = root.setdefault("mouse_data", {})
        profiles_disk = root.setdefault("profiles", {})

        def _select_existing(row):
            self.data["current_profile"] = row
            lst = self.profile_list
            lst.blockSignals(True); lst.setCurrentRow(row); lst.blockSignals(False)
            self.sync_profile_combos(row)
            self.apply_mouse_profile(row)
            self.sync_mouse_modes_ui()
            self._sync_tune_profile()
            self.load_mouse_tuning()
            self.apply_mouse_tuning()
            self.refresh_macro_view()
            self.save_settings(live=False)

        # На этот EXE уже есть профиль — просто перейти к нему.
        existing_names = list(profiles_mem.keys())
        for i, (_name, path_value) in enumerate(profiles_mem.items()):
            if str(path_value) == exe:
                _select_existing(i)
                self.status("Профиль уже есть: " + _name)
                return

        base = os.path.basename(exe.replace(chr(92), "/"))
        name_base = os.path.splitext(base)[0] or base or "Game"

        def _unique_name(taken, base_name):
            candidate = base_name
            n = 2
            while candidate in taken:
                candidate = "%s (%d)" % (base_name, n); n += 1
            return candidate

        # Профиль зарегистрирован в движке, но отсутствует в списке:
        # добавляем ТОЛЬКО имя/путь, не трогая сохранённые настройки.
        per_profile_sections = ("key_value", "mouse_press", "mouse_repeat",
                                "mouse_hold_repeat_seconds", "script_mouse",
                                "keyboard_script", "mouse_tuning", "additional_exe")
        registered_in_mouse = any(
            exe in (mouse.get(section, {}) or {})
            for section in per_profile_sections
        ) or exe in (mouse.get("games_checkmark", {}) or {})

        if registered_in_mouse:
            engine_names = {}
            try:
                engine_names = (dict_save.return_jnson().get("paths", {}) or {})
            except Exception:
                engine_names = {}
            taken = set(existing_names) | set(profiles_disk.keys())
            name = _unique_name(taken, str(engine_names.get(exe) or name_base))
            profiles_disk[name] = exe
            try:
                SETTINGS_FILE.write_text(json.dumps(root, ensure_ascii=False, indent=2),
                                         encoding="utf-8")
            except Exception:
                pass
            profiles_mem[name] = exe
            row = len(profiles_mem) - 1
            lst = self.profile_list
            lst.blockSignals(True); lst.addItem(name); lst.blockSignals(False)
            _select_existing(row)
            self.status("Профиль восстановлен: " + name + " (" + exe + ")")
            return

        name = _unique_name(set(existing_names) | set(profiles_disk.keys()), name_base)
        mouse_press_len = len(defaut_list_mouse_buttons)

        def _inherit_list(section, default):
            """Скопировать по-профильный список с последнего активного."""
            d = mouse.setdefault(section, {})
            value = copy.deepcopy(d.get(source_path))
            d[exe] = value if value is not None else copy.deepcopy(default)

        def _inherit_dict(section):
            d = mouse.setdefault(section, {})
            value = copy.deepcopy(d.get(source_path))
            if value:
                d[exe] = value

        _inherit_list("key_value", list(defaut_list_mouse_buttons))
        _inherit_list("mouse_press", [False] * mouse_press_len)
        _inherit_list("mouse_repeat", [False] * mouse_press_len)
        _inherit_list("mouse_hold_repeat_seconds", [""] * mouse_press_len)
        _inherit_dict("script_mouse")
        _inherit_dict("keyboard_script")
        _inherit_dict("mouse_tuning")
        try:
            from library import scan_profile_dir_exes
            extra = scan_profile_dir_exes(exe)
        except Exception:
            extra = [exe] if os.path.isfile(exe) else []
        mouse.setdefault("additional_exe", {})[exe] = list(extra or [exe])
        mouse.setdefault("games_checkmark", {})[exe] = True

        # Макросы на профиль: ссылки на те же скриншоты + эмблемы.
        macro = root.setdefault("macro_data", {})
        shots = macro.setdefault("_shots", {})
        if source_path in shots:
            shots[exe] = copy.deepcopy(shots[source_path])
        active = macro.setdefault("_active", {})
        if source_path in active:
            active[exe] = active[source_path]
        legacy_shot = macro.get(source_path)
        if isinstance(legacy_shot, str) and legacy_shot:
            macro[exe] = legacy_shot

        profiles_disk[name] = exe
        try:
            SETTINGS_FILE.write_text(json.dumps(root, ensure_ascii=False, indent=2),
                                     encoding="utf-8")
        except Exception:
            pass

        profiles_mem[name] = exe
        row = len(profiles_mem) - 1
        self.data["current_profile"] = row

        lst = self.profile_list
        lst.blockSignals(True); lst.addItem(name); lst.setCurrentRow(row); lst.blockSignals(False)
        self.sync_profile_combos(row)
        self.apply_mouse_profile(row)
        self.sync_mouse_modes_ui()
        self._sync_tune_profile()
        self.load_mouse_tuning()
        self.apply_mouse_tuning()
        self.refresh_macro_view()
        self.save_settings(live=False)
        self.status("Профиль добавлен: " + name + " (" + exe + ")")

    def del_profile(self):
        row = self.data.get("current_profile", 0)
        if len(self.profile_names()) > 1:
            self._del_profile_entry(row)
            self.profile_list.takeItem(row)
            self.data["current_profile"] = max(0, row - 1)
            self.profile_list.setCurrentRow(self.data["current_profile"])
            self.refresh_profile_combos()
            self.save_settings()

    def save_as(self):
        path, _ = QFileDialog.getSaveFileName(self, "Сохранить профиль", str(HERE / "profile.json"), "JSON (*.json)")
        if path:
            Path(path).write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")
            self.status("Профиль сохранён: " + path)

    def _set_gamepad_binding(self, logical, value):
        """Привязка пишется и в рабочую карту, и в оба хранилища профиля."""
        self.data["gamepad_map"][logical] = value
        profile = self.data.get("current_gamepad_profile")
        for container in (self.data.get("gamepad_profiles", {}),
                          (self.data.get("gamepad_data", {}).get("profiles", {}))):
            if isinstance(container, dict) and profile in container:
                container[profile][logical] = value


    # -------------------- профили геймпада + триггерные режимы --------------------
    def _gp_profiles(self):
        return self.data.setdefault("gamepad_profiles", {})

    def _gp_trigger_modes(self):
        return self.data.setdefault("trigger_modes", {})

    def _current_gp_profile(self):
        return self.data.get("current_gamepad_profile", "Default")

    def _sync_gamepad_data_nested(self):
        """Зеркалить профили/триггеры геймпада в `gamepad_data`.

        `gamepad_data` — источник при загрузке (`load_settings`), а рабочие
        копии интерфейса — `gamepad_profiles`, `trigger_modes`,
        `current_gamepad_profile`, `gamepad_map`. Держим оба набора в
        согласии, чтобы новые профили и триггерные режимы не терялись.
        """
        try:
            gp = self.data.setdefault("gamepad_data", {})
            gp["profiles"] = self.data.setdefault("gamepad_profiles", {})
            gp["trigger_modes"] = self.data.setdefault("trigger_modes", {})
            gp["combos"] = self.data.setdefault("gamepad_combos", {})
            gp["last_profile"] = self._current_gp_profile()
            gp["mouse_on"] = bool(self.data.get("mouse_on", False))
            sens_x = int(self.data.get("sens_x", 6))
            sens_y = int(self.data.get("sens_y", 6))
            gp["sens_x"] = sens_x
            gp["sens_y"] = sens_y
            gp["sens"] = sens_x          # совместимость со старыми версиями
            gp["smooth"] = bool(self.data.get("smooth", True))
            gp["grab"] = bool(self.data.get("grab", False))
            trigger_button = getattr(self, "trigger_button_combo", None)
            trigger_mode = getattr(self, "trigger_mode_combo", None)
            if trigger_button is not None:
                gp["last_trigger_button"] = trigger_button.currentData()
            if trigger_mode is not None:
                gp["last_trigger_mode"] = trigger_mode.currentIndex()
        except Exception:
            pass

    def _refresh_gp_profile_list(self, select_name=None):
        """Перестроить выпадающий список профилей геймпада и выбрать профиль."""
        profiles = self._gp_profiles()
        names = list(profiles.keys())
        self.data["gamepad_profile_names"] = names
        combo = getattr(self, "gp_profile", None)
        if combo is not None:
            combo.blockSignals(True)
            combo.clear()
            combo.addItems(names)
            target = select_name or self._current_gp_profile()
            if target in names:
                combo.setCurrentText(target)
            elif names:
                combo.setCurrentIndex(0)
            combo.blockSignals(False)
        chosen = select_name or self._current_gp_profile()
        if chosen in profiles:
            self.on_gamepad_profile(chosen)

    def _gp_restart_if_running(self):
        if self.worker and self.worker.isRunning():
            self.start_emulation()

    def new_gamepad_profile(self):
        """Создать профиль геймпада — копия текущего (как `ProfileManager.new_profile`)."""
        name, ok = QInputDialog.getText(self, "Создать профиль геймпада", "Имя профиля:")
        if not ok or not name.strip():
            return
        name = name.strip()
        profiles = self._gp_profiles()
        if name in profiles:
            QMessageBox.warning(self, "Ошибка", "Профиль уже существует")
            return
        current = self._current_gp_profile()
        template = current if current in profiles else (next(iter(profiles), None))
        source = profiles.get(template) if template else None
        profiles[name] = dict(source) if isinstance(source, dict) and source \
            else KEY_MAPPER.default_mapping()
        triggers = self._gp_trigger_modes()
        if template and template in triggers:
            triggers[name] = {k: v.copy() for k, v in triggers[template].items()
                              if isinstance(v, dict)}
        else:
            triggers.setdefault(name, {})
        # Комбо-привязка наследуется вместе с остальными настройками профиля.
        combo = self._gp_combos().get(template) if template else None
        if isinstance(combo, dict) and combo.get("key"):
            self._gp_combos()[name] = {
                "key": combo.get("key"),
                "buttons": [str(b) for b in (combo.get("buttons") or [])]}
        else:
            self._gp_combos().pop(name, None)
        self.data["current_gamepad_profile"] = name
        self.data["gamepad_map"] = dict(profiles[name])
        self._refresh_gp_profile_list(select_name=name)
        self._sync_trigger_ui()
        self._update_trigger_status()
        self._sync_combo_ui()
        self._sync_gamepad_data_nested()
        self.save_settings()
        self.status("Профиль геймпада добавлен: " + name)

    def delete_gamepad_profile(self):
        """Удалить текущий профиль геймпада (кроме 'Default', последний не удаляем)."""
        name = self._current_gp_profile()
        profiles = self._gp_profiles()
        if name == "Default":
            QMessageBox.warning(self, "Ошибка", "Нельзя удалить 'Default'")
            return
        if len(profiles) <= 1:
            QMessageBox.warning(self, "Ошибка", "Нельзя удалить последний профиль")
            return
        answer = QMessageBox.question(
            self, "Подтверждение", f"Удалить профиль геймпада '{name}'?")
        if answer != QMessageBox.StandardButton.Yes:
            return
        del profiles[name]
        triggers = self._gp_trigger_modes()
        triggers.pop(name, None)
        self._gp_combos().pop(name, None)
        fallback = "Default" if "Default" in profiles else next(iter(profiles), "Default")
        self.data["current_gamepad_profile"] = fallback
        fallback_map = profiles.get(fallback, KEY_MAPPER.default_mapping())
        self.data["gamepad_map"] = dict(fallback_map)
        self._refresh_gp_profile_list(select_name=fallback)
        self._sync_trigger_ui()
        self._update_trigger_status()
        self._sync_combo_ui()
        self._sync_gamepad_data_nested()
        self.save_settings()
        self.status("Профиль геймпада удалён: " + name)

    def reset_gamepad_profile(self):
        """Сбросить привязки и триггерные режимы текущего профиля."""
        answer = QMessageBox.question(
            self, "Подтверждение", "Сбросить привязки геймпада?")
        if answer != QMessageBox.StandardButton.Yes:
            return
        name = self._current_gp_profile()
        profiles = self._gp_profiles()
        profiles[name] = KEY_MAPPER.default_mapping()
        self._gp_trigger_modes()[name] = {}
        self._gp_combos().pop(name, None)
        self.data["gamepad_map"] = dict(profiles[name])
        for logical, key in self.data["gamepad_map"].items():
            cb = self.gamepad_combos.get(logical)
            if cb is not None:
                cb.blockSignals(True); set_assign_combo(cb, key); cb.blockSignals(False)
            b = self.kb_buttons.get(logical)
            if b:
                b.setText(str(key).replace("KEY_", ""))
        if hasattr(self, "gamepad"):
            self.gamepad.update_all_bindings(self.data["gamepad_map"])
        self._sync_trigger_ui()
        self._update_trigger_status()
        self._sync_combo_ui()
        self._sync_gamepad_data_nested()
        self.save_settings()
        self.status("Профиль геймпада сброшен: " + name)

    def set_trigger_mode(self, logical, mode, key):
        """Триггерный режим (hold/repeat) для кнопки — ОТДЕЛЬНО от обычного маппинга,
        per-profile. `key` — код evdev (KEY_X); `mode` — 'hold'|'repeat'."""
        key = str(key or "").strip()
        if not logical or not key:
            return
        if mode not in ("hold", "repeat"):
            mode = "hold"
        profile = self._current_gp_profile()
        per_profile = self._gp_trigger_modes().setdefault(profile, {})
        per_profile[logical] = {"key": key, "mode": mode}

    def clear_trigger_mode(self, logical):
        """Удалить триггерный режим; обычный маппинг НЕ трогается."""
        profile = self._current_gp_profile()
        per_profile = self._gp_trigger_modes().get(profile, {})
        if logical in per_profile:
            del per_profile[logical]

    def on_trigger_button_changed(self, *_args):
        self._update_trigger_status()

    def on_trigger_mode_changed(self, *_args):
        self._update_trigger_status()

    def on_trigger_key_clicked(self):
        """Назначить клавишу для триггерного режима выбранной кнопки."""
        logical = self.trigger_button_combo.currentData()
        mode_combo = self.trigger_mode_combo
        mode = mode_combo.currentData() if mode_combo.currentData() in ("hold", "repeat") \
            else ("hold" if mode_combo.currentIndex() == 0 else "repeat")

        def callback(key):
            self.set_trigger_mode(logical, mode, key)
            self._sync_gamepad_data_nested()
            self.save_settings()   # живой перезапуск движков внутри save_settings
            self._update_trigger_status()   # НЕ _sync_trigger_ui: вернёт старый выбор

        VirtualKeyboard(self, callback).exec()

    def on_trigger_clear(self):
        """Очистить триггерный режим выбранной кнопки."""
        logical = self.trigger_button_combo.currentData()
        self.clear_trigger_mode(logical)
        self._sync_gamepad_data_nested()
        self.save_settings()
        self._update_trigger_status()

    def _update_trigger_status(self):
        """Показать назначение выбранного триггера на кнопке «Клавиатура».

        Отдельная надпись-статус удалена по просьбе пользователя; клавиша
        и режим видны на самой кнопке и меняются вместе с профилем.
        """
        trigger_button = getattr(self, "trigger_button_combo", None)
        key_btn = getattr(self, "trigger_key_btn", None)
        if trigger_button is None or key_btn is None:
            return
        logical = trigger_button.currentData()
        per_profile = self._gp_trigger_modes().get(self._current_gp_profile(), {})
        val = per_profile.get(logical)
        if isinstance(val, dict) and val.get("key"):
            display = KEY_MAPPER.to_display(val.get("key", "")) or val.get("key", "")
            mode = "Удерж." if val.get("mode", "hold") == "hold" else "Повтор"
            key_btn.setText("Клавиатура: %s (%s)" % (display, mode))
            key_btn.setToolTip("%s: %s, режим %s" % (
                logical, display, "удержание" if mode == "Удерж." else "повтор"))
        else:
            key_btn.setText("Клавиатура")
            key_btn.setToolTip("Назначить клавишу для выбранного триггера")

    def _gp_combos(self):
        """Комбо по профилям геймпада: {profile: {"key","buttons"}}."""
        combos = self.data.setdefault("gamepad_combos", {})
        if not isinstance(combos, dict):
            combos = {}
            self.data["gamepad_combos"] = combos
        return combos

    def _current_gp_combo(self):
        value = self._gp_combos().get(self._current_gp_profile())
        return value if isinstance(value, dict) else {}

    def _update_combo_key_button(self, key):
        """Кнопка «Клавиатура» показывает выбранную клавишу комбо."""
        btn = getattr(self, "combo_key_btn", None)
        if btn is None:
            return
        key = str(key or "")
        if key:
            btn.setText(KEY_MAPPER.to_display(key) or key)
        else:
            btn.setText("Клавиша")
        combo = self._current_gp_combo()
        buttons = [str(b) for b in (combo.get("buttons") or [])]
        if key and len(buttons) >= 2:
            btn.setToolTip("Комбо: %s → %s + %s" % (
                KEY_MAPPER.to_display(key) or key,
                KEY_MAPPER.to_display(buttons[0]) or buttons[0],
                KEY_MAPPER.to_display(buttons[1]) or buttons[1]))
        else:
            btn.setToolTip(
                "Выбрать клавишу, которая нажмёт две кнопки геймпада одновременно")

    @staticmethod
    def _first_real_combo_index(combo, skip=0):
        """Индекс N-го настоящего пункта (пропуская заголовки групп)."""
        found = 0
        for i in range(combo.count()):
            if combo.itemData(i) is None:
                continue
            if found == skip:
                return i
            found += 1
        return 0

    def _sync_combo_ui(self):
        """Показать комбо-привязку ТЕКУЩЕГО профиля (или сбросить её).

        Раньше при профиле без комбо списки сохраняли значения прошлого
        профиля — выглядело так, будто комбо общие для всех профилей.
        """
        btn1 = getattr(self, "combo_button1", None)
        btn2 = getattr(self, "combo_button2", None)
        if btn1 is None or btn2 is None:
            return
        combo = self._current_gp_combo()
        buttons = [str(b) for b in (combo.get("buttons") or [])]
        for cb, skip, value in ((btn1, 0, buttons[0] if len(buttons) > 0 else ""),
                                (btn2, 1, buttons[1] if len(buttons) > 1 else "")):
            idx = cb.findData(value) if value else -1
            if idx < 0:
                # У профиля нет комбо: показываем нейтральный выбор,
                # а не привязку предыдущего профиля.
                idx = self._first_real_combo_index(cb, skip)
            cb.blockSignals(True)
            cb.setCurrentIndex(idx)
            cb.blockSignals(False)
        self._update_combo_key_button(str(combo.get("key") or ""))

    def _save_gamepad_combo(self, key=None):
        """Сохранить комбо текущего профиля (клавиша + две кнопки)."""
        btn1 = getattr(self, "combo_button1", None)
        btn2 = getattr(self, "combo_button2", None)
        if btn1 is None or btn2 is None:
            return False
        combo = self._current_gp_combo()
        current_key = str(combo.get("key") or "") if key is None else str(key or "")
        first = str(btn1.currentData() or "")
        second = str(btn2.currentData() or "")
        if not current_key or not first or not second:
            return False
        self._gp_combos()[self._current_gp_profile()] = {
            "key": current_key, "buttons": [first, second]}
        self._sync_gamepad_data_nested()
        self.save_settings()          # живой перезапуск движка внутри save_settings
        self._sync_combo_ui()
        return True

    def on_combo_key_clicked(self):
        """Выбор клавиши для комбо: нажатие нажимает две кнопки геймпада."""
        def callback(key):
            if self._save_gamepad_combo(key):
                self.status("Комбо сохранено: %s" % (KEY_MAPPER.to_display(key) or key))
        VirtualKeyboard(self, callback).exec()

    def on_combo_choice_changed(self, *_args):
        """Смена кнопок в списках — обновить уже сохранённое комбо."""
        self._save_gamepad_combo()
        self._update_combo_key_button(
            str(self._current_gp_combo().get("key") or ""))

    def on_combo_clear(self):
        """Удалить комбо-привязку текущего профиля."""
        profile = self._current_gp_profile()
        combos = self._gp_combos()
        if profile in combos:
            del combos[profile]
        self._sync_gamepad_data_nested()
        self.save_settings()
        self._sync_combo_ui()
        self.status("Комбо очищено")

    def _sync_trigger_ui(self):
        """Восстановить выбранную кнопку/режим триггера (и из профиля,
        и из последнего выбора пользователя в прошлый раз)."""
        trigger_button = getattr(self, "trigger_button_combo", None)
        trigger_mode = getattr(self, "trigger_mode_combo", None)
        if trigger_button is None or trigger_mode is None:
            return
        trigger_modes = self._gp_trigger_modes().get(self._current_gp_profile(), {})
        gp = self.data.get("gamepad_data", {}) or {}
        saved_trigger_button = gp.get("last_trigger_button")
        saved_trigger_mode = gp.get("last_trigger_mode")
        target_logical = None
        target_mode = None

        configured = {k: v for k, v in trigger_modes.items() if isinstance(v, dict)}
        # Последний выбор пользователя глобальный, а триггеры — свои у каждого
        # профиля. Если в этом профиле есть настроенные триггеры, показываем
        # один из них, а не случайную кнопку из прошлого профиля.
        if saved_trigger_button and (saved_trigger_button in configured or not configured):
            idx = trigger_button.findData(saved_trigger_button)
            if idx >= 0:
                target_logical = saved_trigger_button
                saved = trigger_modes.get(target_logical)
                if isinstance(saved, dict):
                    target_mode = saved.get("mode", "hold")
                elif saved_trigger_mode is not None:
                    target_mode = "hold" if saved_trigger_mode == 0 else "repeat"

        if not target_logical:
            for logical, val in trigger_modes.items():
                if isinstance(val, dict):
                    target_logical = logical
                    target_mode = val.get("mode", "hold")
                    break

        if target_logical:
            idx = trigger_button.findData(target_logical)
            if idx >= 0:
                trigger_button.blockSignals(True)
                trigger_button.setCurrentIndex(idx)
                trigger_button.blockSignals(False)
            if target_mode:
                mode_idx = 0 if target_mode == "hold" else 1
                trigger_mode.blockSignals(True)
                trigger_mode.setCurrentIndex(mode_idx)
                trigger_mode.blockSignals(False)
        self._update_trigger_status()

    def on_key_changed(self, logical, value):
        self._set_gamepad_binding(logical, value)
        b = self.kb_buttons.get(logical)
        if b:
            b.setText(value.replace("KEY_", ""))
        self._schedule_live_apply()

    def pick_key(self, logical):
        dlg = KeySelectDialog(self, self.data["gamepad_map"].get(logical, ""))
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self._set_gamepad_binding(logical, dlg.chosen)
            self.kb_buttons[logical].setText(dlg.chosen.replace("KEY_", ""))
            cb = self.gamepad_combos.get(logical)
            if cb:
                set_assign_combo(cb, dlg.chosen)
            self._schedule_live_apply()

    def open_virtual_keyboard(self):
        """Большая виртуальная клавиатура: клик по клавише открывает редактор скрипта."""
        win = QMainWindow(self)
        win.setWindowTitle("Выбор клавиш")
        win.resize(1340, 430)
        central = QWidget()
        win.setCentralWidget(central)
        lay = QVBoxLayout(central)
        kb = KeyboardWidget(lambda key: self.open_script_editor(key, "keyboard_script"))
        self._virtual_kb_widget = kb
        lay.addWidget(kb)
        self.refresh_script_highlights()
        win.show()
        self._virtual_keyboard_window = win

    def open_mouse_app(self):
        try:
            if self.mouse_window is None:
                from library import MouseSettingApp  # noqa: E402
                self.mouse_window = MouseSettingApp()
            self.mouse_window.show()
            self.mouse_window.raise_()
        except Exception:
            QMessageBox.warning(self, "Мышь", "Не удалось открыть модуль мыши:\n" + traceback.format_exc()[-600:])

    def on_gamepad_option_changed(self, *_args):
        """Отложить применение параметра, чтобы не дёргать движок на каждом тике."""
        timer = getattr(self, "_gp_apply_timer", None)
        if timer is not None:
            timer.start()
        else:
            self._apply_gamepad_options()

    def _apply_gamepad_options(self):
        """Сохранить параметры эмуляции и применить их, если она уже идёт."""
        self.data["sens_x"] = int(self.sx.value())
        self.data["sens_y"] = int(self.sy.value())
        self.data["mouse_on"] = bool(self.chk_mouse_mode.isChecked())
        self.data["smooth"] = bool(self.chk_smooth.isChecked())
        self.data["grab"] = bool(self.chk_grab.isChecked())
        self.save_settings()   # живой перезапуск делает apply_settings_live

    def _set_gp_running_ui(self, running):
        """Кнопка запуска переключается: обычная «Запустить» →
        жёлтая «Остановить» (и обратно); одна видимая кнопка."""
        btn_start = getattr(self, "btn_start", None)
        btn_stop = getattr(self, "btn_stop", None)
        running = bool(running)
        if btn_start is not None:
            if running:
                btn_start.setText("■  Остановить")
                btn_start.setObjectName("primary")   # жёлтая акцентная кнопка
                btn_start.setStyleSheet(
                    "QPushButton#primary { background:#F8C000; color:#141414; "
                    "border:1px solid #F8C000; min-height:34px; }"
                    "QPushButton#primary:hover { background:#FFD21A; border-color:#FFD21A; }"
                    "QPushButton#primary:pressed { background:#E0B000; }")
                btn_start.setToolTip("Остановить эмуляцию геймпада")
            else:
                btn_start.setText("▶  Запустить эмуляцию")
                btn_start.setObjectName("secondary")   # обычная кнопка
                btn_start.setStyleSheet("")
                btn_start.setToolTip("Запустить эмуляцию геймпада")
            btn_start.setEnabled(True)
            try:
                style = btn_start.style()
                style.unpolish(btn_start); style.polish(btn_start); btn_start.update()
            except Exception:
                pass
        if btn_stop is not None:
            btn_stop.setEnabled(running)

    def self_test_report(self):
        """Самопроверка: pass/fail/skip с причиной, без записи в железо.

        Идея из OpenMouse: essential/important/informational check-keys и
        честный вердикт; Limited окружение = skip, а не fail.
        """
        checks = []

        def add(name, status, detail):
            checks.append({"name": name, "status": status, "detail": str(detail)[:400]})

        # --- essential: мышь/xinput ---
        try:
            out = subprocess.check_output(["xinput", "list"], stderr=subprocess.DEVNULL,
                                          text=True, timeout=4)
            found = "USB OPTICAL MOUSE" in out
            add("xinput мышь", "pass" if found else "fail",
                "USB OPTICAL MOUSE id=%s" % self._xinput_mouse_id() if found
                else "устройство не найдено в `xinput list`")
        except Exception as exc:
            add("xinput мышь", "skip", "xinput недоступен: %s" % str(exc)[:80])

        # --- informational: uinput / evdev / XTEST / X11 ---
        uinput = Path("/dev/uinput")
        add("/dev/uinput", "pass" if uinput.exists() else "skip",
            "узел есть" if uinput.exists() else "нет узла — эмуляция геймпада невозможна")
        kb = None
        try:
            import glob
            import evdev
            from evdev import ecodes
            for path in glob.glob("/dev/input/event*"):
                dev = evdev.InputDevice(path)
                caps = dev.capabilities()
                if ecodes.EV_KEY in caps and ecodes.KEY_A in caps[ecodes.EV_KEY]:
                    kb = path
                    break
            add("evdev клавиатура", "pass" if kb else "fail", kb or "нет устройства с KEY_A")
        except Exception as exc:
            add("evdev клавиатура", "skip", str(exc)[:80])
        try:
            subprocess.run(["xdotool", "getmouselocation"], check=True,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)
            add("XTEST/xdotool", "pass", "getmouselocation выполнен")
        except Exception:
            add("XTEST/xdotool", "skip", "команда недоступна — synthetic click fallback")
        try:
            subprocess.run(["xprop", "-root", "_NET_ACTIVE_WINDOW"], check=True,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)
            add("X11 active window", "pass", "EWMH _NET_ACTIVE_WINDOW доступен")
        except Exception:
            add("X11 active window", "skip", "нет WM/EWMH — фокус-профили не работают")

        # --- валидация данных ---
        try:
            root = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"), strict=False)
            ok = isinstance(root.get("profiles"), dict) and isinstance(root.get("mouse_data"), dict)
            add("settings.json", "pass" if ok else "fail",
                "%d профилей мыши" % len(root.get("profiles", {})) if ok else "нет profiles/mouse_data")
        except Exception as exc:
            add("settings.json", "fail", str(exc)[:120])

        macros_bad = []
        md = (self.data.get("mouse_data", {}) or {})
        for section in ("keyboard_script", "script_mouse"):
            for game, value in (md.get(section, {}) or {}).items():
                if section == "keyboard_script":
                    entries = (value or {}).get("keys", {}) if isinstance(value, dict) else {}
                    for key, text in (entries or {}).items():
                        issues = macro_script_issues(text)
                        if issues:
                            macros_bad.append("%s/%s: %s" % (game, key, issues[0]))
                elif isinstance(value, dict):
                    for key, text in value.items():
                        issues = macro_script_issues(text)
                        if issues:
                            macros_bad.append("%s/%s: %s" % (game, key, issues[0]))
        add("баланс макросов", "pass" if not macros_bad else "fail",
            "все keydown имеют keyup" if not macros_bad
            else "%d скриптов: %s" % (len(macros_bad), macros_bad[0]))

        snaps = self.data.get("game_profile_snapshots", {}) or {}
        bad_snaps = [k for k, v in snaps.items() if sanitize_game_snapshot(v) != v]
        add("снимки профилей", "pass" if not bad_snaps else "fail",
            "%d снимков" % len(snaps) if not bad_snaps
            else "битые: " + ", ".join(bad_snaps[:3]))

        pending = getattr(self, "_pending", None)
        add("отложенные правки", "pass" if pending is not None else "fail",
            "%d в очереди" % (pending.count() if pending else 0))

        gamepad_dev = False
        try:
            gamepad_dev = "Microsoft X-Box 360 pad" in Path("/proc/bus/input/devices").read_text(
                encoding="utf-8", errors="ignore")
        except Exception:
            pass
        add("виртуальный геймпад", "skip" if not gamepad_dev else "pass",
            "не создан (эмуляция не запускалась)" if not gamepad_dev
            else "устройство присутствует")
        return checks

    def open_self_test(self):
        checks = self.self_test_report()
        counts = {s: sum(1 for c in checks if c["status"] == s)
                  for s in ("pass", "fail", "skip")}
        lines = ["PASS: %d | FAIL: %d | SKIP: %d" %
                 (counts["pass"], counts["fail"], counts["skip"]), ""]
        for c in checks:
            lines.append("[%s] %s — %s" % (c["status"].upper(), c["name"], c["detail"]))
        box = QMessageBox(self)
        box.setWindowTitle("Самопроверка ReWASD")
        box.setText("Диагностика без записи в железо.\nFAIL требует внимания; SKIP — ограничение окружения.")
        box.setDetailedText("\n".join(lines))
        box.exec()

    def toggle_emulation(self):
        """Одна кнопка без искусственной задержки; защита от двойного нажатия.

        Первый клик сразу запускает / останавливает. Повторный `clicked`
        той же физической двойной активации в течение интервала
        `QApplication.doubleClickInterval()` игнорируется, чтобы быстрый
        двойной клик не сразу вернул кнопку обратно."""
        if getattr(self, "_closing", False):
            return
        now = time_module.monotonic()
        last = float(getattr(self, "_gp_last_toggle_ts", 0.0) or 0.0)
        try:
            from PyQt6.QtWidgets import QApplication
            debounce_ms = int(QApplication.doubleClickInterval())
        except Exception:
            debounce_ms = 400
        debounce_ms = max(100, min(1000, debounce_ms))   # защита, не задержка старта
        if last > 0.0 and (now - last) * 1000.0 < debounce_ms:
            return   # случайное второе нажатие внутри двойного клика
        self._gp_last_toggle_ts = now

        if self.worker and self.worker.isRunning():
            self.stop_emulation()
        else:
            self._gp_unexpected_restarts = 0
            self.start_emulation()

    def start_emulation(self):
        if not getattr(self, "_gp_auto_restarting", False):
            self._gp_unexpected_restarts = 0
        # перед стартом всегда останавливаем прежний Worker
        # Как в рабочем редакторе Xbox 360: перед запуском всегда останавливаем
        # прежний поток. Иначе смена профиля, привязки или параметра не
        # применялась бы — start_emulation просто возвращался без перезапуска.
        if self.worker and self.worker.isRunning():
            self.stop_emulation()
        keymap = dict(self.data["gamepad_map"])
        self.apply_data_to_ui(write=False)
        trigger_modes = self.data.get("trigger_modes", {}).get(self.data.get("current_gamepad_profile"), {})
        combos = self.data.get("gamepad_combos", {}).get(
            self.data.get("current_gamepad_profile"), {})
        # Параметры берём из настроек/виджетов — как в рабочем редакторе Xbox 360,
        # а не жёстко True: режим мыши и сглаживание можно выключить.
        self.worker = Worker(keymap, trigger_modes,
                             bool(self.data.get("mouse_on", True)),
                             self.sx.value(), self.sy.value(),
                             bool(self.data.get("smooth", True)),
                             self.chk_grab.isChecked(), combos)
        self.worker.status_sig.connect(self.on_worker_status)
        self.worker.error_sig.connect(self.on_worker_error)
        # Сигнал от старого потока может прийти уже после старта нового.
        # Привязываем его к конкретному экземпляру, как в эталонном редакторе.
        self.worker.finished.connect(
            lambda source=self.worker: self._on_worker_finished(source))
        self._gp_expected_stop = False
        self.worker.start()
        self._set_gp_running_ui(True)   # «Запустить» -> жёлтая «Остановить»
        self.progress.setValue(10)
        self.status("Эмуляция запускается…")

    def stop_emulation(self):
        self._gp_expected_stop = True
        timer = getattr(self, "_gp_restart_timer", None)
        if timer is not None:
            timer.stop()
        # wait уже делает Worker.stop(), второй wait не нужен
        if self.worker:
            # Worker.stop() уже делает wait(2000); второе ожидание до 3 с
            # только замораживало GUI при перезапуске.
            try:
                self.worker.stop()
            except Exception:
                pass
        self.on_worker_finished()

    def _on_worker_finished(self, source):
        """Обработать завершение только текущего потока эмуляции.

        Если остановка не была явной (End/кнопка/выход) — это баг или
        отказ устройства. Логируем причину из Worker и перезапускаем
        эмуляцию с ограничением попыток, чтобы не уйти в бесконечный цикл.
        """
        if self.worker is not source:
            return
        self.worker = None
        reason = str(getattr(source, "stop_reason", "") or "неизвестная причина")
        if self._gp_expected_stop or getattr(self, "_closing", False):
            self._set_gp_running_ui(False)
            self.progress.setValue(0)
            self.status("Эмуляция остановлена")
            return
        gp_log("UNEXPECTED FINISH reason=%s" % reason[:200])
        self._set_gp_running_ui(False)
        self.progress.setValue(0)
        if self._gp_unexpected_restarts >= 3:
            self.status("Эмуляция прервалась (%s); автоперезапуск исчерпан" % reason[:60])
            return
        self._gp_unexpected_restarts += 1
        self.status("Эмуляция прервалась (%s); перезапуск %d/3…" %
                    (reason[:60], self._gp_unexpected_restarts))
        timer = getattr(self, "_gp_restart_timer", None)
        if timer is None:
            self._gp_restart_timer = QTimer(self)
            self._gp_restart_timer.setSingleShot(True)
            self._gp_restart_timer.timeout.connect(self._restart_unexpected_worker)
            timer = self._gp_restart_timer
        timer.stop()
        timer.start(1000)

    def _restart_unexpected_worker(self):
        """Ограниченный автоперезапуск после неявной остановки Worker."""
        if getattr(self, "_closing", False) or (self.worker and self.worker.isRunning()):
            return
        self._gp_auto_restarting = True
        try:
            gp_log("AUTO RESTART %d/3" % self._gp_unexpected_restarts)
            self.start_emulation()
        finally:
            self._gp_auto_restarting = False

    def on_worker_status(self, msg):
        self.log_label.setText("Лог: " + str(msg)[-300:])
        self.status(str(msg))
        self.progress.setValue(min(90, self.progress.value() + 8))

    def on_worker_error(self, msg):
        self.log_label.setText("ОШИБКА: " + str(msg)[-300:])
        self.status("Ошибка: " + str(msg)[:120])

    def on_worker_finished(self):
        self._set_gp_running_ui(False)   # жёлтая «Остановить» -> обычная «Запустить»
        self.progress.setValue(0)
        self.status("Эмуляция остановлена")

    def status(self, text):
        # status_label создаётся позже некоторых страниц: сигналы чекбоксов
        # при построении UI могут вызвать save_settings -> status раньше него.
        label = getattr(self, "status_label", None)
        if label is not None:
            label.setText(text)

    def sync_mouse_modes_ui(self):
        """Перечитать hold/repeat и секунды для текущего профиля в таблицу."""
        for btn in MOUSE_BUTTONS:
            hold = getattr(self, "mouse_hold_boxes", {}).get(btn)
            repeat = getattr(self, "mouse_repeat_boxes", {}).get(btn)
            sec = getattr(self, "mouse_sec_combos", {}).get(btn)
            hold_on = bool(self._get_mouse_mode("mouse_press", btn, False))
            repeat_on = bool(self._get_mouse_mode("mouse_repeat", btn, False)) and not hold_on
            group = getattr(self, "mouse_mode_groups", {}).get(btn)
            if group is not None:
                group.setExclusive(False)   # разрешить «ни то, ни другое»
            if hold is not None:
                hold.blockSignals(True)
                hold.setChecked(hold_on)
                hold.blockSignals(False)
            if repeat is not None:
                repeat.blockSignals(True)
                repeat.setChecked(repeat_on)
                repeat.blockSignals(False)
            if group is not None:
                group.setExclusive(True)
            if sec is not None:
                sec.blockSignals(True)
                sec.setCurrentText(str(self._get_mouse_mode(
                    "mouse_hold_repeat_seconds", btn, "")))
                sec.blockSignals(False)

    def apply_data_to_ui(self, write=True):
        self.refresh_profile_combos()
        self.apply_mouse_profile(int(self.data.get("current_profile", 0)))
        # Автозапуск тоже вызывает этот метод: блокируем сигналы, чтобы
        # восстановление виджетов не сохраняло настройки и не перезапускало Worker.
        gp_widgets = (self.sx, self.sy, self.chk_mouse_mode,
                      self.chk_smooth, self.chk_grab)
        for w in gp_widgets:
            w.blockSignals(True)
        self.sx.setValue(int(self.data.get("sens_x", 6)))
        self.sy.setValue(int(self.data.get("sens_y", 6)))
        self.chk_mouse_mode.setChecked(bool(self.data.get("mouse_on", True)))
        self.chk_smooth.setChecked(bool(self.data.get("smooth", True)))
        self.chk_grab.setChecked(bool(self.data.get("grab", False)))
        for w in gp_widgets:
            w.blockSignals(False)
        # при запуске всегда обычный режим, никогда не редактирование
        if hasattr(self, "btn_edit_zones"):
            self.btn_edit_zones.setChecked(False)
            self.gamepad.set_debug_mode(False)
        # подписи зон на картинке геймпада — текущие привязки
        if hasattr(self, "gamepad"):
            saved_zones = self.data.get("gamepad_zone_geometry")
            if saved_zones:
                self.gamepad.set_zones_data(saved_zones)
            # восстанавливаем масштаб и сдвиг картинки
            try:
                self.gamepad._zoom = float(self.data.get("gamepad_zoom", 1.0))
                pan = self.data.get("gamepad_pan", [0, 0])
                self.gamepad._pan = QPointF(float(pan[0]), float(pan[1]))
                self.gamepad._refresh_image()
            except Exception:
                pass
            self.gamepad.update_all_bindings(self.data.get("gamepad_map", {}))
        self.sync_mouse_modes_ui()
        for logical, key in self.data["gamepad_map"].items():
            cb = self.gamepad_combos.get(logical)
            set_assign_combo(cb, key)
            b = self.kb_buttons.get(logical)
            if b:
                b.setText(key.replace("KEY_", ""))
        self.refresh_script_highlights()
        self.refresh_macro_table()
        if hasattr(self, "trigger_button_combo"):
            self._sync_trigger_ui()       # восстановить панель триггеров
            self._update_trigger_status()
        if hasattr(self, "combo_key_btn"):
            self._sync_combo_ui()         # восстановить комбо-привязку
        if write:
            pass

    def moveEvent(self, event):
        """Запоминаем положение окна (в файл пишем при выходе)."""
        try:
            self.data["window_geometry"] = [self.x(), self.y(),
                                            self.width(), self.height()]
        except Exception:
            pass
        super().moveEvent(event)

    def resizeEvent(self, event):
        """Запоминаем размер окна (в файл пишем при выходе)."""
        try:
            old = self.data.get("window_geometry", [self.x(), self.y(),
                                                    self.width(), self.height()])
            self.data["window_geometry"] = [old[0], old[1],
                                            self.width(), self.height()]
            self.data["window_size"] = [self.width(), self.height()]
        except Exception:
            pass
        super().resizeEvent(event)

    def quit_app(self):
        """Выход из трея: сначала спросить про изменения, потом завершиться."""
        self._update_geometry_data()
        if not self.confirm_unsaved():
            return
        self._closing = True
        self._stop_hotkey_listener()
        self.stop_voice()
        self.stop_macro_watch()
        self.stop_emulation()
        self.stop_mouse_engine()
        self.save_settings()
        release_single_instance()
        app = QApplication.instance()
        if app is not None:
            app.quit()

    def _update_geometry_data(self):
        """Перед проверкой изменений учесть положение/размер окна и зум."""
        try:
            self.data["window_geometry"] = [self.x(), self.y(),
                                            self.width(), self.height()]
            self.data["window_size"] = [self.width(), self.height()]
            self.data["gamepad_zoom"] = self.gamepad._zoom
            self.data["gamepad_pan"] = [self.gamepad._pan.x(), self.gamepad._pan.y()]
        except Exception:
            pass

    def closeEvent(self, event):
        # выход только после диалога сохранения и остановки движков
        if getattr(self, "_closing", False):
            event.accept()
            return
        self._update_geometry_data()
        if not self.confirm_unsaved():
            event.ignore()
            return
        self._closing = True
        self._stop_hotkey_listener()
        self.stop_voice()
        self.stop_macro_watch()
        self.stop_emulation()
        self.stop_mouse_engine()
        self.save_settings()
        # os._exit минует finally в main(), поэтому lock снимаем сами.
        release_single_instance()
        super().closeEvent(event)
        # Как в исходном скрипте мыши: гарантированный выход без повторного
        # срабатывания closeEvent (иначе окно подтверждения появляется дважды).
        os._exit(0)


def main():
    app = QApplication(sys.argv)
    app.setFont(QFont("Barlow", 10))

    # Второй экземпляр не запускаем — показываем окно с кнопкой OK.
    if not acquire_single_instance():
        QMessageBox.information(
            None, "ReWASD Linux",
            "Программа уже запущена.\n"
            "Работает только один экземпляр — найдите её иконку в трее.",
            QMessageBox.StandardButton.Ok)
        return 0

    # Главное окно стартует скрытым в трее. При True закрытие любого
    # дополнительного окна (редактор скриптов, клавиатура) завершало бы
    # приложение без stop_emulation/save_settings. Выход только через
    # closeEvent главного окна или пункт трея «Выход».
    app.setQuitOnLastWindowClosed(False)
    w = RewasdApp()
    # Иконка окна — видна на панели задач и в заголовке окна
    w.setWindowIcon(QIcon(str(ASSETS / "window_icon.png")))

    # Иконка в системном трее; при запуске окно не показываем.
    tray = QSystemTrayIcon(QIcon(str(ASSETS / "tray_icon.png")), app)
    tray.setToolTip("ReWASD Linux")
    menu = QMenu()
    menu.addAction("Показать окно").triggered.connect(w.show_normal)
    menu.addAction("Самопроверка").triggered.connect(w.open_self_test)
    menu.addSeparator()
    menu.addAction("Выход").triggered.connect(w.quit_app)
    tray.setContextMenu(menu)
    tray.activated.connect(
        lambda reason: w.toggle_tray()
        if reason in (QSystemTrayIcon.ActivationReason.Trigger,
                      QSystemTrayIcon.ActivationReason.DoubleClick)
        else None)
    tray.show()
    w.tray = tray

    try:
        code = app.exec()
    finally:
        release_single_instance()
    sys.exit(code)


if __name__ == "__main__":
    main()
