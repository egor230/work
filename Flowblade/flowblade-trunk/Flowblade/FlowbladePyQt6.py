"""FlowbladePyQt6 — complete standalone PyQt6 two-track video editor.

Run::

    python FlowbladePyQt6.py [project_dir]

One QMainWindow. Two editable tracks: V1 (video) + A1 (audio). Every Qt widget
can move and independently change width / height in F12 layout edit mode;
layout + project state are saved as JSON in ``<project_dir>``.

Keys::

    F12                  layout edit on/off
    Space                play/pause
    Delete               splice out
    Ctrl+Delete          lift
    Ctrl+O               open video
    Ctrl+S               save JSON
    Numpad Insert / kp0  Spacer
    Numpad 1..9          active tool
    Escape               leave layout edit

This is a complete small standalone PyQt6 editor, not a drop-in replacement for
Flowblade's full GTK3 plugin/filter/renderer ecosystem.
"""
from __future__ import annotations

import copy
import json
import os
import shutil
import subprocess
import sys
import time
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from PyQt6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, QUrl, QTimer
from PyQt6.QtGui import QColor, QCursor, QFont, QIcon, QKeyEvent, QLinearGradient, QMouseEvent, QPainter, QPen, QPixmap
from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer
from PyQt6.QtMultimediaWidgets import QVideoWidget
from PyQt6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QAbstractSpinBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QInputDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMenuBar,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QScrollBar,
    QSpinBox,
    QSplitter,
    QStyle,
    QTabWidget,
    QTextEdit,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

# Works both as a repo module and when executed directly.
try:
    from projectlayout_pyqt6 import (  # type: ignore
        UniversalPyQt6Layout,
        _read_json_layout,
        _write_json_layout,
    )
except ImportError:  # pragma: no cover
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from projectlayout_pyqt6 import (  # type: ignore
        UniversalPyQt6Layout,
        _read_json_layout,
        _write_json_layout,
    )

APP_FORMAT = "flowblade-pyqt6-two-track-v1"
JSON_NAME = "flowblade-layout-pyqt6.json"
TRACKS = ("V1", "A1")
USER_TRACKS = TRACKS
ACTIVE_TOOLS = (
    "move",
    "spacer",
    "delete",
    "lift",
    "open",
    "render",
    "trim",
    "slip",
    "multi",
    "select",
    "hand",
)
SPACER_SECONDS = 1.0
FPS = 30.0
RENDER_PROFILES = {
    "HD 1080p 30 fps": (1920, 1080, 30),
    "HD 1080p 25 fps": (1920, 1080, 25),
    "HD 720p 30 fps": (1280, 720, 30),
    "SD PAL 576i 25 fps": (720, 576, 25),
}
RULER_H = 16  # компактная линейка (~70% меньше)
TOOL_RU = {
    "move": "перемещение", "spacer": "вставка места", "delete": "удаление",
    "lift": "извлечь", "open": "открыть", "render": "рендер",
    "trim": "обрезка", "slip": "сдвиг", "multi": "мульти", "cut": "разрез", "select": "выделение", "hand": "рука",
}
VIDEO_EXTENSIONS = {
    ".mp4", ".mkv", ".mov", ".avi", ".webm", ".m4v", ".mpg", ".mpeg", ".flv", ".wmv",
    ".mp3", ".wav", ".ogg", ".flac", ".aac", ".m4a",
}


FILTER_GROUP_RU = {
    "Alpha": "Альфа", "Fade": "Затухание", "Blend": "Смешивание", "Blur": "Размытие",
    "Color": "Цвет", "Color Effect": "Цветовые эффекты", "Artistic": "Художественные",
    "Distort": "Искажение", "Movement": "Движение", "Transform": "Трансформация",
    "Fix": "Исправление", "Audio": "Аудио", "Audio Filter": "Аудио-фильтры",
    "FILTER_MASK": "Маски",
}
FILTER_NAME_RU = {
    "Unpremultiply": "Unpremul", "RotoMask": "Блуждающая маска",
    "Color Select": "Выделение по цвету", "Crop": "кадрирование",
    "Luma Key": "ключ яркости", "Opacity": "Непрозрачность",
    "File Luma to Alpha": "Файл маска Альфа", "Chroma Key": "Хромакей",
    "Alpha Gradient": "Градиент альфа", "Alpha Shape": "Форма альфа",
    "Alpha Modify": "Изменение альфы", "Spill Suppress": "Подавление засветки",
    "Grayscale": "Обесцвечивание", "Contrast": "Контраст",
    "Saturation": "Насыщенность", "Invert": "Инверсия", "Hue": "Оттенок",
    "Pixelize": "Пикселизация", "Blur": "Размытие", "Box Blur": "Прямоугольное размытие",
    "RGB Noise": "RGB-шум", "Charcoal": "Уголь", "Glow": "Свечение",
    "Grain": "Зерно", "Dust": "Пыль", "Lines": "Линии", "Old Film": "Старая плёнка",
    "Scanlines": "Строки развёртки", "RGB Shift": "Сдвиг RGB", "Waves": "Волны",
    "Flip": "Отражение", "Mirror": "Зеркало", "Denoise": "Шумоподавление",
    "Sharpness": "Резкость", "Letterbox": "Леттербокс", "Freeze": "Стоп-кадр",
    "Stabilize": "Стабилизация", "Rotate": "Поворот", "Shear": "Скос",
    "Volume": "Громкость", "Pan": "Панорама", "Normalize": "Нормализация",
    "Noise Gate": "Шумовой гейт", "Mono to Stereo": "Моно в стерео",
    "Swap Channels": "Поменять каналы", "Blend Mode": "Режим смешивания",
    "Wipe": "Затирание", "Fade In": "Затухание вход", "Fade Out": "Затухание выход",
    "Fade In / Fade Out": "Затухание вход/выход",
}
ALPHA_UI_ORDER = ["Unpremultiply", "RotoMask", "Color Select", "Crop", "Luma Key",
                  "Opacity", "File Luma to Alpha", "Chroma Key"]


def load_filter_groups() -> dict:
    """Группы фильтров из оригинального res/filters/filters.xml (порядок файла)."""
    import xml.etree.ElementTree as ET
    catalog: dict = {}
    xml_path = Path(__file__).resolve().parent / "res" / "filters" / "filters.xml"
    try:
        root = ET.parse(xml_path).getroot()
        for f in root.findall("filter"):
            name = (f.findtext("name") or "").strip()
            group = (f.findtext("group") or "").strip()
            if name and group and name not in catalog.setdefault(group, []):
                catalog[group].append(name)
    except Exception:
        catalog = {"Alpha": list(ALPHA_UI_ORDER)}
    if "Alpha" in catalog:
        ordered = [n for n in ALPHA_UI_ORDER if n in catalog["Alpha"]]
        ordered += [n for n in catalog["Alpha"] if n not in ordered]
        catalog["Alpha"] = ordered
    return catalog


FILTER_GROUPS = load_filter_groups()


@dataclass
class Clip:
    """One real clip or linked audio/video clip."""

    id: str
    track: str
    name: str
    path: str
    position: float
    duration: float
    in_point: float = 0.0
    out_point: float | None = None
    kind: str = "clip"
    linked_id: str | None = None
    audio: bool = True
    video: bool = True
    audio_sync_offset: float = 0.0

    @property
    def start(self) -> float:
        return self.position

    @property
    def end(self) -> float:
        return self.position + max(0.01, self.duration)


def _line_cursor() -> QCursor:
    """Курсор «вертикальная линия» для инструмента выделения (как playhead)."""
    pix = QPixmap(16, 24)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    painter.setPen(QPen(QColor("#e5484d"), 1))
    painter.drawLine(7, 6, 7, 23)
    painter.setBrush(QColor("#e5484d"))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawPolygon(QPointF(3, 0), QPointF(12, 0), QPointF(7.5, 6))
    painter.end()
    return QCursor(pix, 7, 0)


def _new_id() -> str:
    return uuid.uuid4().hex


def _float(value: Any, default=0.0) -> float:
    try:
        return float(value)
    except Exception:
        return default


def _format_tc(seconds: float, fps: float = 30.0) -> str:
    """HH:MM:SS:FF как в оригинальном Flowblade."""
    seconds = max(0.0, float(seconds or 0.0))
    total_frames = int(round(seconds * fps))
    frames = total_frames % int(fps)
    total_seconds = total_frames // int(fps)
    secs = total_seconds % 60
    mins = (total_seconds // 60) % 60
    hours = total_seconds // 3600
    return f"{hours:02d}:{mins:02d}:{secs:02d}:{frames:02d}"


_THUMB_CACHE: dict = {}


def _clip_thumbnail(path: str, seconds: float, height: int):
    """Кадр из видео (ffmpeg) как QPixmap, с кэшем; None при ошибке."""
    key = (path, round(max(0.0, seconds) * 2) / 2, int(height))  # сетка 0.5 c
    if key in _THUMB_CACHE:
        return _THUMB_CACHE[key]
    pix = None
    try:
        if Path(path).suffix.lower() in (".png", ".jpg", ".jpeg", ".tga", ".tiff"):
            raw = Path(path).read_bytes()
        else:
            result = subprocess.run(
                ["ffmpeg", "-v", "error", "-ss", f"{max(0.0, seconds):.3f}", "-i", path,
                 "-frames:v", "1", "-vf", f"scale=-2:{max(8, int(height))}",
                 "-f", "image2pipe", "-vcodec", "png", "-"],
                check=False, capture_output=True, timeout=15,
            )
            raw = result.stdout
        if raw:
            candidate = QPixmap()
            if candidate.loadFromData(raw):
                pix = candidate
    except Exception:
        pix = None
    _THUMB_CACHE[key] = pix
    return pix


def _mmss(seconds: float) -> str:
    seconds = max(0, int(round(seconds)))
    return f"{seconds // 60:02d}:{seconds % 60:02d}"


def _probe_duration(path: str) -> float:
    """Return media duration in seconds; fall back to 1 second, never invent data."""
    try:
        result = subprocess.run(
            [
                "ffprobe", "-v", "error", "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1", path,
            ],
            check=False,
            capture_output=True,
            text=True,
            timeout=15,
        )
        duration = _float((result.stdout or "").strip(), 0.0)
        if duration > 0.0:
            return duration
    except Exception:
        pass
    return 1.0


def _probe_streams(path: str) -> tuple[bool, bool]:
    """Return ``(has_video, has_audio)`` when ffprobe can inspect media."""
    has_video = False
    has_audio = False
    try:
        result = subprocess.run(
            [
                "ffprobe", "-v", "error", "-show_entries",
                "stream=codec_type", "-of", "csv=p=0", path,
            ],
            check=False,
            capture_output=True,
            text=True,
            timeout=15,
        )
        streams = {line.strip() for line in (result.stdout or "").splitlines() if line.strip()}
        has_video = "video" in streams
        has_audio = "audio" in streams
    except Exception:
        pass
    if not has_video and not has_audio:
        # Qt can still attempt playback; do not fabricate stream knowledge.
        return True, True
    return has_video, has_audio


class TimelineWidget(QWidget):
    """V1 + A1 timeline; arbitrary independent per-track width + height + playhead."""

    def __init__(self, app: "FlowbladePyQt6", parent=None):
        super().__init__(parent)
        self.app = app
        self.track_widths = [800, 800]  # V1 + A1 independent track widths
        self.track_heights = [40, 56]  # читаемая высота V1/A1
        self.dragging_track: int | None = None
        self.dragging_track_width: int | None = None
        self.track_resize_hit_area = 12
        self._pan_start = None
        self._clip_drag = None
        self._scrub = False
        self.setMinimumSize(1, 1)
        self.setMouseTracking(True)
        self.setStyleSheet("background:#232323;color:#c1c1c1;")

    @property
    def total_height(self) -> int:
        return max(1, int(sum(self.track_heights)) + RULER_H)

    @property
    def left_gutter(self) -> int:
        # Заголовки треков теперь отдельная колонка слева (TrackColumn), как в оригинале.
        return 0

    def content_width(self) -> int:
        duration = max(10.0, self.app.timeline_duration() + 5.0)
        needed = int(duration * self.app.pixels_per_second) + 200
        return max(needed, max(1, int(max(self.track_widths))))

    def sizeHint(self):  # noqa: N802 - Qt API
        return QSize(self.content_width(), self.total_height)

    def _track_top(self, index: int) -> int:
        return int(sum(self.track_heights[:index])) + RULER_H

    def _track_at_y(self, y: float) -> int:
        top = RULER_H
        for index, height in enumerate(self.track_heights):
            if top <= y < top + height:
                return index
            top += height
        return max(0, min(len(self.track_heights) - 1, int(y > top)))

    def _clip_at_xy(self, x: float, y: float):
        sec = self._seconds_for_x(x)
        index = self._track_at_y(y)
        if index >= len(TRACKS):
            return None
        track = TRACKS[index]
        for clip in self.app.clips:
            if clip.track == track and clip.kind == "clip" and clip.position - 1e-6 <= sec < clip.end - 1e-6:
                return clip
        return None

    def _x_for_seconds(self, seconds: float) -> float:
        return self.left_gutter + max(0.0, seconds) * self.app.pixels_per_second

    def _seconds_for_x(self, x: float) -> float:
        return max(0.0, (x - self.left_gutter) / max(1.0, self.app.pixels_per_second))

    def paintEvent(self, event):  # noqa: N802 - Qt API
        _ = event
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#232323"))
        widget_width = max(1, self.width())
        width = max([widget_width] + [max(1, int(w)) for w in self.track_widths])
        duration = max(10.0, self.app.timeline_duration() + 5.0)

        # Ruler. Nothing is drawn above V1; V1 starts directly after ruler.
        painter.fillRect(0, 0, width, RULER_H, QColor("#232323"))
        painter.fillRect(0, RULER_H - 1, width, 1, QColor("#1a1a1a"))
        painter.setPen(QColor("#9aa3a8"))
        painter.setFont(QFont("Monospace", 7))
        tick = 0.0
        while tick <= duration:
            x = int(self._x_for_seconds(tick))
            painter.drawLine(x, RULER_H - 4, x, RULER_H - 1)
            painter.drawText(x + 3, RULER_H - 4, _format_tc(tick))
            tick += next((s for s in (1.0, 2.0, 5.0, 10.0, 15.0, 30.0, 60.0) if s * self.app.pixels_per_second >= 110), 60.0)

        for index, track in enumerate(TRACKS):
            top = self._track_top(index)
            height = max(1, int(self.track_heights[index]))
            track_width = max(1, int(self.track_widths[index]))
            track_rect = QRectF(0, top, track_width, height)
            painter.fillRect(track_rect, QColor("#232323"))
            painter.setPen(QColor("#1a1a1a"))
            painter.drawLine(int(track_rect.left()), int(track_rect.bottom()), int(track_rect.right()), int(track_rect.bottom()))
            painter.setPen(QPen(QColor("#687278"), 1))
            painter.drawLine(0, top + height - 1, track_width, top + height - 1)

            for clip in sorted(
                (c for c in self.app.clips if c.track == track and c.kind == "clip"),
                key=lambda c: c.position,
            ):
                x1 = self._x_for_seconds(clip.position)
                x2 = self._x_for_seconds(clip.position + clip.duration)
                clip_rect = QRectF(x1, top + 4, max(2.0, x2 - x1), max(1, height - 8))
                selected = self.app.selected_clip_id == clip.id
                painter.fillRect(clip_rect, QColor("#3d8bcd" if track == "V1" else "#a87d32"))
                if track == "V1" and clip_rect.width() > 30 and clip_rect.height() > 12:
                    painter.save()
                    painter.setClipRect(clip_rect.adjusted(1, 1, -1, -1))
                    thumb_h = max(8, int(clip_rect.height()) - 6)
                    max_thumbs = 12
                    # шаг зависит от масштаба: шире клип - реже кадры, но не более 12 на клип
                    thumb_w = max(int(thumb_h * 16 / 9), int((clip_rect.width() - 6) / max_thumbs))
                    tx = clip_rect.left() + 2
                    guard = 0
                    while tx < clip_rect.right() - 6 and guard < max_thumbs:
                        source_time = clip.in_point + (tx - clip_rect.left()) / max(1.0, self.app.pixels_per_second)
                        if clip.out_point is not None and source_time >= clip.out_point:
                            break
                        pix = _clip_thumbnail(clip.path, source_time, thumb_h)
                        if pix is not None and not pix.isNull():
                            painter.drawPixmap(int(tx), int(clip_rect.top() + 3), pix)
                        tx += thumb_w
                        guard += 1
                    painter.restore()
                painter.setPen(QColor("#ffffff") if selected else QColor("#d6e8f5"))
                painter.drawRect(clip_rect)
                painter.drawText(clip_rect.adjusted(4, 2, -4, -4), Qt.AlignmentFlag.AlignLeft, clip.name)
                if clip.track == "A1":
                    mid = clip_rect.top() + clip_rect.height() / 2.0
                    painter.setPen(QColor("#fff2c2"))
                    for wave_x in range(int(clip_rect.left()) + 4, int(clip_rect.right()) - 3, 7):
                        painter.drawLine(wave_x, int(mid - 5), wave_x + 3, int(mid + 5))
                        painter.drawLine(wave_x + 3, int(mid + 5), wave_x + 6, int(mid - 5))

        playhead_x = int(self._x_for_seconds(self.app.playhead))
        painter.setPen(QPen(QColor("#ff4f4f"), 2))
        painter.drawLine(playhead_x, 0, playhead_x, max(1, self.height()))
        painter.setBrush(QColor("#ff4f4f"))
        painter.drawPolygon(
            QPointF(playhead_x - 5, 0),
            QPointF(playhead_x + 5, 0),
            QPointF(playhead_x, 8),
        )

    def enterEvent(self, event):  # noqa: N802 - Qt API
        super().enterEvent(event)
        tool = self.app.active_tool
        self.setCursor(
            Qt.CursorShape.OpenHandCursor if tool == "hand"
            else _line_cursor() if tool == "select"
            else Qt.CursorShape.ArrowCursor)

    def mousePressEvent(self, event: QMouseEvent):  # noqa: N802 - Qt API
        x = event.position().x()
        y = event.position().y()
        if self.app.active_tool == "select" and event.button() == Qt.MouseButton.LeftButton:
            self._scrub = True
            self.app.seek(self._seconds_for_x(x))
            return
        if self.app.active_tool == "hand" and event.button() == Qt.MouseButton.LeftButton:
            clip = self._clip_at_xy(x, y)
            if clip is not None and not self.app.track_locked.get(clip.track, False):
                self._start_clip_drag(clip, x)
                return
            self._pan_start = (x, self.app.timeline_scroll.horizontalScrollBar().value())
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            return
        if event.button() == Qt.MouseButton.LeftButton:
            top = RULER_H
            for index, height in enumerate(self.track_heights):
                track_width = max(1, int(self.track_widths[index]))
                # Right-edge hit area, 4px: independently drag each track width.
                if abs(x - track_width) <= self.track_resize_hit_area and top <= y < top + height:
                    self.dragging_track_width = index
                    return
                # Bottom-edge hit area, 4px: independently drag each track height.
                if abs(y - (top + height)) <= self.track_resize_hit_area:
                    self.dragging_track = index
                    return
                top += height
            clip = self._clip_at_xy(x, y)
            if clip is not None and not self.app.track_locked.get(clip.track, False):
                x1 = self._x_for_seconds(clip.position)
                x2 = self._x_for_seconds(clip.end)
                if not (abs(x - x1) <= 8 or abs(x - x2) <= 8):
                    self._start_clip_drag(clip, x)
                    return
        self.app.seek(self._seconds_for_x(x))
        self.app.selected_clip_id = None
        clip = self.app.clip_at(self.app.playhead, track="V1") or self.app.clip_at(self.app.playhead, track="A1")
        if clip:
            self.app.selected_clip_id = clip.id
        self.update()

    def _start_clip_drag(self, clip, x: float):
        # Как в оригинале: клик по клипу тоже ставит playhead (вертикальную линию),
        # а перетаскивание двигает клип.
        self.app._push_undo()
        self._clip_drag_pushed = True
        if self.app.active_tool != "hand":
            self.app.seek(self._seconds_for_x(x))
        self.app.selected_clip_id = clip.id
        ids = {clip.id}
        if clip.linked_id and self.app.audio_attached:
            ids.add(clip.linked_id)
            ids.update(c.id for c in self.app.clips
                       if c.linked_id == clip.linked_id or c.id == clip.linked_id)
        self._clip_drag = {
            "start_x": x,
            "orig": {c.id: c.position for c in self.app.clips if c.id in ids},
            "all_orig": {c.id: c.position for c in self.app.clips},
            "durations": {c.id: c.duration for c in self.app.clips if c.id in ids},
        }
        self.setCursor(Qt.CursorShape.ClosedHandCursor)
        self.update()

    def mouseMoveEvent(self, event: QMouseEvent):  # noqa: N802 - Qt API
        if self._scrub:
            self.app.seek(self._seconds_for_x(event.position().x()))
            return
        if self._clip_drag is not None:
            delta = (event.position().x() - self._clip_drag["start_x"]) / max(1.0, self.app.pixels_per_second)
            orig = self._clip_drag["orig"]
            if not orig:
                return
            base_id = min(orig, key=lambda cid: orig[cid])
            target = max(0.0, orig[base_id] + delta)
            anchors = [0.0, float(self.app.playhead)]
            for c in self.app.clips:
                if c.id not in orig:
                    anchors += [c.position, c.end]
            for anchor in anchors:
                if abs(target - anchor) * self.app.pixels_per_second < 8:
                    target = anchor
                    break
            shift = target - orig[base_id]
            if self.app.allow_clip_overlap:
                for c in self.app.clips:
                    if c.id in orig:
                        c.position = max(0.0, orig[c.id] + shift)
                self.update()
                return
            all_orig = self._clip_drag.get("all_orig", {})
            durations = self._clip_drag.get("durations", {})
            # Слева не наезжаем на предыдущий клип; справа - раздвигаем следующие (ripple).
            min_shift = -orig[base_id]
            for c in self.app.clips:
                if c.id not in orig:
                    continue
                start = orig[c.id]
                for other in self.app.clips:
                    if other.id in orig or other.kind != "clip" or other.track != c.track:
                        continue
                    if other.end <= start + 1e-6:
                        min_shift = max(min_shift, other.end - start)
            shift = max(min_shift, shift)
            for c in self.app.clips:
                if c.id in orig:
                    c.position = max(0.0, orig[c.id] + shift)
            # Всё, что правее группы на дорожке, едет вместе с ней на ту же величину:
            # относительные зазоры/перехлёсты не меняются, новых пустых мест не появляется.
            for track in {c.track for c in self.app.clips if c.id in orig}:
                dragged = [d for d in self.app.clips if d.id in orig and d.track == track]
                if not dragged:
                    continue
                group_left = min(all_orig.get(d.id, d.position) for d in dragged)
                for o in self.app.clips:
                    if o.id in orig or o.kind != "clip" or o.track != track:
                        continue
                    base = all_orig.get(o.id)
                    if base is None or base < group_left - 1e-6:
                        continue
                    o.position = max(0.0, base + shift)
            self.update()
            return
        if self._pan_start is not None:
            origin_x, origin_value = self._pan_start
            hbar = self.app.timeline_scroll.horizontalScrollBar()
            hbar.setValue(max(hbar.minimum(), min(hbar.maximum(), int(origin_value - (event.position().x() - origin_x)))))
            return
        if self.dragging_track_width is not None:
            index = self.dragging_track_width
            new_width = max(1, int(round(event.position().x())))
            if new_width != self.track_widths[index]:
                self.track_widths[index] = new_width
                self.app.on_track_widths_changed()
                self.updateGeometry(); self.update()
            return

        if self.dragging_track is None:
            return
        index = self.dragging_track
        boundary_before = RULER_H + int(sum(self.track_heights[:index]))
        new_height = max(1, int(round(event.position().y() - boundary_before)))
        if new_height != self.track_heights[index]:
            self.track_heights[index] = new_height
            self.app.on_track_heights_changed()
            self.updateGeometry(); self.update()

    def mouseReleaseEvent(self, event: QMouseEvent):  # noqa: N802 - Qt API
        _ = event
        if self._scrub:
            self._scrub = False
            self.app.save_layout()
            return
        if self._clip_drag is not None:
            moved = any(abs(c.position - self._clip_drag["orig"].get(c.id, c.position)) > 1e-6
                        for c in self.app.clips if c.id in self._clip_drag["orig"])
            if not moved and getattr(self, "_clip_drag_pushed", False):
                self.app._undo_stack.pop()  # просто клик, не движение
            self._clip_drag_pushed = False
            self._clip_drag = None
            self.app._restore_v1_a1_order()
            self.app.save_layout()
            self.setCursor(Qt.CursorShape.ClosedHandCursor if self.app.active_tool == "hand" else Qt.CursorShape.ArrowCursor)
            self.update()
            return
        if self._pan_start is not None:
            self._pan_start = None
            tool = self.app.active_tool
            self.setCursor(
                Qt.CursorShape.OpenHandCursor if tool == "hand"
                else _line_cursor() if tool == "select"
                else Qt.CursorShape.ArrowCursor)
            return
        changed = self.dragging_track is not None or self.dragging_track_width is not None
        if self.dragging_track is not None:
            self.dragging_track = None
        if self.dragging_track_width is not None:
            self.dragging_track_width = None
        if changed:
            self.app.save_layout(); self.updateGeometry(); self.update()


class EmptyMediaWidget(QWidget):
    """Placeholder медиапанели как на скриншоте оригинала."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("background:#212121;")
        self.setMinimumSize(1, 1)

    def paintEvent(self, event):  # noqa: N802 - Qt API
        _ = event
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#212121"))
        cx, cy = self.width() / 2, self.height() / 2 - 30
        icon_path = FLOWBLADE_ICON_DIR / "media_panel_empty.png"
        drawn = False
        if icon_path.exists():
            pix = QPixmap(str(icon_path))
            if not pix.isNull():
                scaled = pix.scaled(150, 110, Qt.AspectRatioMode.KeepAspectRatio,
                                    Qt.TransformationMode.SmoothTransformation)
                painter.drawPixmap(int(cx - scaled.width() / 2), int(cy - scaled.height() / 2), scaled)
                drawn = True
        if not drawn:
            pen = QPen(QColor("#bdbdbd"), 3); painter.setPen(pen); painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(int(cx - 90), int(cy - 55), 44, 32)
            for r in range(3):
                for c in range(4):
                    painter.drawRect(int(cx - 90 + c * 13), int(cy - 5 + r * 13), 9, 9)
            painter.drawRect(int(cx + 5), int(cy - 5), 44, 32)
            painter.drawRect(int(cx + 13), int(cy + 3), 44, 32)
        painter.setPen(QColor("#8f8f8f")); painter.setFont(QFont("Sans", 10))
        painter.drawText(QRectF(cx - 220, cy + 70, 440, 40),
                         Qt.AlignmentFlag.AlignCenter, "Щёлкните правой кнопкой мыши,\nдля добавления Медиа.")
        painter.setPen(QColor("#7d7d7d")); painter.setFont(QFont("Sans", 9))
        painter.drawText(QRectF(cx - 260, cy + 115, 520, 40),
                         Qt.AlignmentFlag.AlignCenter,
                         "Правый клик по клипам, медиа или колонке треков\nоткрывает связанные функции.")
        painter.end()


class TrackHeader(QWidget):
    """Один заголовок трека как в TimeLineColumn оригинала.

    Содержит реальные виджеты: имя трека, sync, mute (циклически:
    all on → video mute → audio mute → all mute для видео; all on → mute для
    аудио), lock и синюю полосу активного трека справа (18 px). Нижняя грань
    тянется мышью для ресайза высоты.
    """

    def __init__(self, app, track_id: str, parent=None):
        super().__init__(parent)
        self.app = app
        self.track_id = track_id
        self.kind = "video" if track_id == "V1" else "audio"
        self._resize_start_y = None
        self._resize_start_h = 0
        self.setMouseTracking(True)
        self.setMinimumHeight(8)

        self.name_label = QLabel(track_id, self)
        self.name_label.setStyleSheet(
            "color:#c1c1c1;font-weight:bold;font-size:12px;background:transparent;")
        self.sync_label = QLabel(self)
        sync_icon = _icon("set_track_sync")
        if not sync_icon.isNull():
            self.sync_label.setPixmap(sync_icon.pixmap(12, 12))
            self.sync_label.setToolTip("Синхронизация трека")
        else:
            self.sync_label.setText("sync")
            self.sync_label.setStyleSheet("color:#9a9a9a;font-size:8px;background:transparent;")
        self.sync_label.setStyleSheet("background:transparent;")

        self.mute_button = QToolButton(self)
        self.mute_button.setAutoRaise(True)
        self.mute_button.setIconSize(QSize(22, 22))
        self.mute_button.setFixedSize(24, 24)
        self.mute_button.setToolTip("Mute: всё вкл → видео → аудио → всё выкл")
        self.mute_button.clicked.connect(self._cycle_mute)

        self.lock_button = QToolButton(self)
        self.lock_button.setAutoRaise(True)
        self.lock_button.setIconSize(QSize(18, 18))
        self.lock_button.setFixedSize(20, 20)
        self.lock_button.setToolTip("Заблокировать трек")
        self.lock_button.clicked.connect(self._toggle_lock)
        self._update_icons()

    # ---------- mute / lock
    def _mute_states(self):
        if self.kind == "video":
            return ("all_on", "video_mute", "audio_mute", "all_mute")
        return ("all_on", "audio_mute")

    def _mute_icon_names(self):
        if self.kind == "video":
            return {"all_on": "track_all_on_V_fb", "video_mute": "track_video_mute_fb",
                    "audio_mute": "track_audio_mute_fb", "all_mute": "track_all_mute_fb"}
        return {"all_on": "track_all_on_A_fb", "audio_mute": "track_audio_mute_A_fb"}

    def mute_state(self) -> str:
        return self.app.track_mute_states.get(self.track_id, "all_on")

    def _cycle_mute(self):
        states = self._mute_states()
        current = self.mute_state()
        nxt = states[(states.index(current) + 1) % len(states)] if current in states else states[0]
        self.app.track_mute_states[self.track_id] = nxt
        self._update_icons()
        self.setToolTip(f"{self.track_id}: {nxt}")
        self.app.save_layout()
        self.app.timeline.update()

    def _toggle_lock(self):
        self.app.track_locked[self.track_id] = not self.app.track_locked.get(self.track_id, False)
        self._update_icons()
        self.app.save_layout()

    def _update_icons(self):
        names = self._mute_icon_names()
        icon = _icon(names.get(self.mute_state(), names["all_on"]))
        if icon.isNull():
            self.mute_button.setText("M" if self.kind == "video" else "♪")
        else:
            self.mute_button.setText("")
            self.mute_button.setIcon(icon)
        locked = bool(self.app.track_locked.get(self.track_id, False))
        lock_icon = _icon("full_lock") if locked else _icon("eye")
        if lock_icon.isNull():
            self.lock_button.setText("L" if locked else "o")
        else:
            self.lock_button.setText("")
            self.lock_button.setIcon(lock_icon)
        self.lock_button.setToolTip("Разблокировать трек" if locked else "Заблокировать трек")
        self.update()

    # ---------- geometry
    def resizeEvent(self, event):  # noqa: N802 - Qt API
        super().resizeEvent(event)
        h = self.height()
        row_h = min(h, 56)
        self.name_label.adjustSize()
        self.name_label.move(8, max(2, (row_h - self.name_label.height()) // 2))
        self.sync_label.move(8 + self.name_label.width() + 4, max(2, (row_h - 12) // 2))
        right = self.width() - 4
        self.mute_button.move(max(40, right - 54), max(1, (row_h - 24) // 2))
        self.lock_button.move(max(40, right - 30), max(2, (row_h - 20) // 2))

    def paintEvent(self, event):  # noqa: N802 - Qt API
        _ = event
        painter = QPainter(self)
        rect = self.rect()
        grad = QLinearGradient(0, 0, 0, rect.height())
        if self.kind == "video":
            grad.setColorAt(0, QColor("#3c3c3c")); grad.setColorAt(1, QColor("#2d2d2d"))
        else:
            grad.setColorAt(0, QColor("#3a3a3a")); grad.setColorAt(1, QColor("#2b2b2b"))
        painter.fillRect(rect, grad)
        painter.setPen(QColor("#1a1a1a"))
        painter.drawLine(rect.left(), rect.bottom(), rect.right(), rect.bottom())
        painter.end()

    # ---------- mouse
    def mousePressEvent(self, event: QMouseEvent):  # noqa: N802 - Qt API
        if event.button() == Qt.MouseButton.LeftButton and abs(event.position().y() - self.height()) <= 4:
            self._resize_start_y = event.position().y()
            self._resize_start_h = self.height()
            return
        if event.button() == Qt.MouseButton.LeftButton:
            self.app.current_track_id = self.track_id
            self.app.track_column.sync()
            self.app.timeline.update()

    def mouseMoveEvent(self, event: QMouseEvent):  # noqa: N802 - Qt API
        near_bottom = abs(event.position().y() - self.height()) <= 4
        if self._resize_start_y is None:
            self.setCursor(Qt.CursorShape.SizeVerCursor if near_bottom else Qt.CursorShape.ArrowCursor)
            return
        delta = int(round(event.position().y() - self._resize_start_y))
        index = TRACKS.index(self.track_id) if self.track_id in TRACKS else 0
        new_height = max(8, self._resize_start_h + delta)
        if index < len(self.app.timeline.track_heights) and self.app.timeline.track_heights[index] != new_height:
            self.app.timeline.track_heights[index] = new_height
            self.app.on_track_heights_changed(save=False)

    def mouseReleaseEvent(self, event: QMouseEvent):  # noqa: N802 - Qt API
        _ = event
        if self._resize_start_y is not None:
            self._resize_start_y = None
            self.app.save_layout()


class TrackColumn(QWidget):
    """Левая колонка заголовков треков, как TimeLineColumn оригинала (150 px)."""

    COLUMN_WIDTH = 150
    RULER_HEIGHT = RULER_H

    def __init__(self, app, parent=None):
        super().__init__(parent)
        self.app = app
        self.setFixedWidth(self.COLUMN_WIDTH)
        self.setStyleSheet("background:#262626;")
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(0)
        self._spacer = QWidget(self)
        self._spacer.setFixedHeight(self.RULER_HEIGHT)
        self._spacer.setStyleSheet("background:#3c3c3c;border-bottom:1px solid #1a1a1a;")
        self._layout.addWidget(self._spacer)
        self.headers: dict[str, TrackHeader] = {}
        for track_id in TRACKS:
            header = TrackHeader(app, track_id, self)
            self.headers[track_id] = header
            self._layout.addWidget(header)
        self._layout.addStretch(1)
        self.sync()

    def sync(self):
        timeline = getattr(self.app, "timeline", None)
        heights = timeline.track_heights if timeline is not None else [56, 40]
        for index, track_id in enumerate(TRACKS):
            header = self.headers.get(track_id)
            if header is None:
                continue
            target = max(8, int(heights[index])) if index < len(heights) else 56
            if header.height() != target:
                header.setFixedHeight(target)
            header._update_icons()


FLOWBLADE_ICON_DIR = Path(__file__).resolve().parent / "res" / "darktheme"

FLOWBLADE_QSS = """
QWidget { background:#292929; color:#c1c1c1; font-size:13px; }
QMainWindow { background:#292929; }
QLabel { color:#c1c1c1; }
QLabel[flowbladeBold="true"] { color:#dfdfdf; font-weight:bold; }
QMenuBar { background:#1a1a1a; color:#dfdfdf; border:0; padding:2px; margin-bottom:4px; }
QMenuBar::item { background:transparent; padding:6px 10px; }
QMenuBar::item:selected { background:#1057a8; color:#dfdfdf; }
QMenu { background:#292929; color:#c1c1c1; border:1px solid #1a1a1a; }
QMenu::item { padding:6px 22px; }
QMenu::item:selected { background:#1057a8; color:#dfdfdf; }
QMenu::separator { height:1px; background:#1a1a1a; margin:3px 5px; }
QFrame { border:1px solid #1a1a1a; }
QFrame[flat="true"] { border:0; }
QPushButton, QToolButton {
    background:#303030; color:#dfdfdf; border:1px solid #1a1a1a; border-radius:2px; padding:5px;
}
QPushButton:hover, QToolButton:hover { background:#434343; }
QPushButton:pressed, QToolButton:pressed { background:#1057a8; }
QPushButton:disabled, QToolButton:disabled { color:rgba(193,193,193,0.45); }
QToolButton { border:0; background:transparent; }
QTabWidget::pane { border:1px solid #1a1a1a; top:-1px; background:#212121; }
QTabWidget { background:#212121; }
QTabBar { background:#212121; }
QTabBar::tab { background:#303030; color:#c1c1c1; border:1px solid #1a1a1a; padding:6px 12px; }
QTabBar::tab:selected { background:#212121; color:#dfdfdf; border-bottom-color:#212121; }
QTabBar::tab:hover { background:#434343; }
QListWidget { background:#212121; color:#c1c1c1; border:1px solid #1a1a1a; outline:0; }
QListWidget::item { padding:5px; }
QListWidget::item:selected { background:#1057a8; color:#dfdfdf; }
QComboBox { background:#303030; color:#dfdfdf; border:1px solid #1a1a1a; padding:3px; }
QComboBox QAbstractItemView { background:#292929; color:#c1c1c1; selection-background-color:#1057a8; }
QSpinBox { background:#1a1a1a; color:#dfdfdf; border:1px solid #1a1a1a; padding:2px; }
QScrollBar { background:#1a1a1a; }
QScrollBar::handle { background:#434343; border-radius:2px; }
QSplitter::handle { background:#1a1a1a; }
QToolBar { background:#292929; border:0; spacing:2px; }
"""


def _icon(name: str) -> QIcon:
    path = FLOWBLADE_ICON_DIR / (name + ".png")
    return QIcon(str(path)) if path.exists() else QIcon()


def _icon_button(name: str, tooltip: str = "", fallback_text: str = "") -> QToolButton:
    button = QToolButton()
    icon = _icon(name)
    if icon.isNull():
        button.setText(fallback_text or tooltip or name)
    else:
        button.setIcon(icon)
        button.setIconSize(QSize(24, 24))
    button.setToolTip(tooltip)
    button.setMinimumSize(26, 24)
    return button


def _bold(text: str) -> QLabel:
    label = QLabel(text.replace("<b>", "").replace("</b>", ""))
    label.setProperty("flowbladeBold", True)
    return label


def _panel(content: QWidget, title: str | None = None, etched=True) -> QFrame:
    frame = QFrame()
    frame.setFrameShape(QFrame.Shape.Box if etched else QFrame.Shape.NoFrame)
    frame.setFrameShadow(QFrame.Shadow.Sunken if etched else QFrame.Shadow.Plain)
    frame.setMinimumSize(1, 1)
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(4, 4, 4, 4)
    layout.setSpacing(4)
    if title:
        layout.addWidget(_bold(title))
    layout.addWidget(content, 1)
    return frame


def _hbox(spacing=0, margins=(0, 0, 0, 0)) -> QWidget:
    widget = QWidget(); widget.setMinimumSize(1, 1)
    layout = QHBoxLayout(widget); layout.setSpacing(spacing)
    layout.setContentsMargins(*margins); return widget



class RenderProgressDialog(QDialog):
    """Окно сохранения видео со статусом: проценты, прошедшее и оставшееся время."""

    def __init__(self, output: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Сохранение видео")
        self.setModal(True)
        self.resize(560, 150)
        self._start = time.monotonic()
        self.cancelled = False
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f"Сохранение: {output}"))
        self.progress = QProgressBar(); self.progress.setRange(0, 100); self.progress.setValue(0)
        layout.addWidget(self.progress)
        self.status = QLabel("0% · прошло 00:00 · осталось --:--")
        layout.addWidget(self.status)
        row = QHBoxLayout(); row.addStretch(1)
        self.cancel_button = QPushButton("Отмена"); self.cancel_button.clicked.connect(self._cancel)
        row.addWidget(self.cancel_button); layout.addLayout(row)

    def _cancel(self):
        self.cancelled = True
        self.cancel_button.setEnabled(False)
        self.status.setText("Отмена…")
        QApplication.processEvents()

    def update_progress(self, fraction: float, elapsed: float | None = None) -> bool:
        if elapsed is None:
            elapsed = time.monotonic() - self._start
        pct = int(max(0.0, min(1.0, fraction)) * 100)
        self.progress.setValue(pct)
        eta = "--:--"
        if fraction > 0.01:
            eta = _mmss(elapsed * (1.0 - fraction) / fraction)
        self.status.setText(f"{pct}% · прошло {_mmss(elapsed)} · осталось {eta}")
        QApplication.processEvents()
        return self.cancelled


class ToolbarConfigDialog(QDialog):
    """Настройка панели инструментов (в духе Kdenlive): доступные/текущие действия.

    Настройки сохраняются в JSON проекта и восстанавливаются при запуске.
    """

    def __init__(self, app: "FlowbladePyQt6", parent=None):
        super().__init__(parent or app)
        self.app = app
        self.setWindowTitle("Настройка панелей инструментов")
        self.resize(860, 480)
        self._registry = app._mid_action_registry()
        self._actions = list(app.toolbar_actions)
        self._labels = dict(app.toolbar_labels)
        self._icons = dict(app.toolbar_icons)
        self._build_ui()
        self._fill_available()
        self._fill_current()

    # ---------- построение
    def _build_ui(self):
        root = QVBoxLayout(self)
        root.addWidget(QLabel("Панель инструментов:"))
        self.toolbar_combo = QComboBox()
        self.toolbar_combo.addItem("Основная панель инструментов")
        root.addWidget(self.toolbar_combo)

        lists = QHBoxLayout()

        left = QVBoxLayout()
        left.addWidget(QLabel("Доступные действия:"))
        self.available_filter = QLineEdit(); self.available_filter.setPlaceholderText("Фильтр")
        self.available_filter.textChanged.connect(lambda _t: self._filter(self.available_list, _t))
        left.addWidget(self.available_filter)
        self.available_list = QListWidget(); self.available_list.itemDoubleClicked.connect(lambda _i: self._add_action())
        left.addWidget(self.available_list, 1)
        lists.addLayout(left, 1)

        mid = QVBoxLayout(); mid.addStretch()
        self.up_button = QToolButton(); self.up_button.setText("↑"); self.up_button.setToolTip("Вверх")
        self.down_button = QToolButton(); self.down_button.setText("↓"); self.down_button.setToolTip("Вниз")
        self.add_button = QToolButton(); self.add_button.setText("→"); self.add_button.setToolTip("Добавить действие")
        self.remove_button = QToolButton(); self.remove_button.setText("←"); self.remove_button.setToolTip("Убрать действие")
        self.up_button.clicked.connect(lambda: self._move(-1))
        self.down_button.clicked.connect(lambda: self._move(1))
        self.add_button.clicked.connect(self._add_action)
        self.remove_button.clicked.connect(self._remove_action)
        for b in (self.up_button, self.down_button, self.add_button, self.remove_button):
            b.setFixedSize(34, 28); mid.addWidget(b)
        mid.addStretch()
        lists.addLayout(mid)

        right = QVBoxLayout()
        right.addWidget(QLabel("Текущие действия:"))
        self.current_filter = QLineEdit(); self.current_filter.setPlaceholderText("Фильтр")
        self.current_filter.textChanged.connect(lambda _t: self._filter(self.current_list, _t))
        right.addWidget(self.current_filter)
        self.current_list = QListWidget(); self.current_list.itemDoubleClicked.connect(lambda _i: self._remove_action())
        right.addWidget(self.current_list, 1)
        edit_row = QHBoxLayout()
        self.edit_icon_button = QPushButton("Изменить значок…"); self.edit_icon_button.clicked.connect(self._edit_icon)
        self.edit_text_button = QPushButton("Изменить текст…"); self.edit_text_button.clicked.connect(self._edit_text)
        edit_row.addWidget(self.edit_icon_button); edit_row.addWidget(self.edit_text_button)
        right.addLayout(edit_row)
        lists.addLayout(right, 1)
        root.addLayout(lists, 1)

        buttons = QDialogButtonBox()
        self.default_button = buttons.addButton("По умолчанию", QDialogButtonBox.ButtonRole.ResetRole)
        self.apply_button = buttons.addButton("Применить", QDialogButtonBox.ButtonRole.ApplyRole)
        self.cancel_button = buttons.addButton("Отмена", QDialogButtonBox.ButtonRole.RejectRole)
        self.ok_button = buttons.addButton("OK", QDialogButtonBox.ButtonRole.AcceptRole)
        self.default_button.clicked.connect(self._restore_defaults)
        self.apply_button.clicked.connect(self._apply)
        self.cancel_button.clicked.connect(self.reject)
        self.ok_button.clicked.connect(self._ok)
        root.addWidget(buttons)

    # ---------- списки
    def _display_name(self, action_id: str) -> str:
        if action_id == self.app.SEPARATOR:
            return "-- разделитель --"
        entry = self._registry.get(action_id)
        return self._labels.get(action_id, entry[1] if entry else action_id)

    def _fill_available(self):
        self.available_list.clear()
        ids = list(self._registry.keys()) + [self.app.SEPARATOR]
        for action_id in ids:
            item = QListWidgetItem(self._display_name(action_id))
            item.setData(Qt.ItemDataRole.UserRole, action_id)
            self.available_list.addItem(item)

    def _fill_current(self, select_row: int | None = None):
        self.current_list.clear()
        for action_id in self._actions:
            item = QListWidgetItem(self._display_name(action_id))
            item.setData(Qt.ItemDataRole.UserRole, action_id)
            self.current_list.addItem(item)
        if select_row is not None and self.current_list.count():
            self.current_list.setCurrentRow(min(select_row, self.current_list.count() - 1))

    @staticmethod
    def _filter(list_widget: QListWidget, text: str):
        needle = text.strip().lower()
        for row in range(list_widget.count()):
            item = list_widget.item(row)
            item.setHidden(bool(needle) and needle not in item.text().lower())

    def _add_action(self):
        item = self.available_list.currentItem()
        if item is None:
            return
        action_id = item.data(Qt.ItemDataRole.UserRole)
        row = self.current_list.currentRow()
        insert_at = row + 1 if row >= 0 else len(self._actions)
        self._actions.insert(insert_at, action_id)
        self._fill_current(select_row=insert_at)

    def _remove_action(self):
        row = self.current_list.currentRow()
        if 0 <= row < len(self._actions):
            self._actions.pop(row)
            self._fill_current(select_row=row)

    def _move(self, delta: int):
        row = self.current_list.currentRow()
        target = row + delta
        if 0 <= row < len(self._actions) and 0 <= target < len(self._actions):
            self._actions[row], self._actions[target] = self._actions[target], self._actions[row]
            self._fill_current(select_row=target)

    # ---------- значок/текст
    def _selected_action_id(self):
        item = self.current_list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item is not None else None

    def _edit_text(self):
        action_id = self._selected_action_id()
        if action_id is None or action_id == self.app.SEPARATOR:
            return
        text, ok = QInputDialog.getText(self, "Изменить текст", "Текст кнопки:",
                                       text=self._display_name(action_id))
        if ok and text.strip():
            self._labels[action_id] = text.strip()
            self._fill_current(select_row=self.current_list.currentRow())
            self._fill_available()

    def _edit_icon(self):
        action_id = self._selected_action_id()
        if action_id is None or action_id == self.app.SEPARATOR:
            return
        path, _selected = QFileDialog.getOpenFileName(
            self, "Изменить значок", str(FLOWBLADE_ICON_DIR), "Изображения (*.png *.svg *.jpg *.xpm);;Все файлы (*)")
        if path:
            self._icons[action_id] = path
            self._fill_current(select_row=self.current_list.currentRow())

    # ---------- применение
    def _restore_defaults(self):
        self._actions = self.app._default_toolbar_actions()
        self._labels.clear(); self._icons.clear()
        self._fill_current()

    def _apply(self):
        self.app.toolbar_actions = list(self._actions)
        self.app.toolbar_labels = dict(self._labels)
        self.app.toolbar_icons = dict(self._icons)
        self.app._rebuild_middlebar()
        self.app.save_layout()

    def _ok(self):
        self._apply()
        self.accept()

    def result_config(self):
        return list(self._actions), dict(self._labels), dict(self._icons)


class FlowbladeLayout(UniversalPyQt6Layout):
    """UniversalPyQt6Layout + FlowbladePyQt6 app state merged into JSON."""

    app: "FlowbladePyQt6 | None" = None

    def save(self, path=None):
        target = super().save(path)
        if self.app is not None:
            loaded = _read_json_layout(Path(target))
            loaded.update(self.app.layout_extras(Path(target)))
            loaded["format"] = APP_FORMAT
            _write_json_layout(Path(target), loaded)
        return target


class FlowbladePyQt6(QMainWindow):
    """Complete standalone PyQt6 two-track editor."""

    def __init__(self, project_dir: str | os.PathLike[str] | None = None):
        super().__init__()
        self.project_dir = Path(project_dir or os.environ.get("FLOWBLADE_PROJECT_DIR") or Path.cwd()).expanduser().resolve()
        self.project_dir.mkdir(parents=True, exist_ok=True)
        self.json_path = self.project_dir / JSON_NAME
        self.clips: list[Clip] = []
        self.playhead = 0.0
        self.pixels_per_second = 60.0
        self.selected_clip_id: str | None = None
        self.active_tool = "move"
        self.playing = False
        self.audio_sync_offset = 0.0
        # Состояние заголовков треков (сохраняется в JSON проекта).
        self.current_track_id = "V1"
        self.track_mute_states: dict[str, str] = {"V1": "all_on", "A1": "all_on"}
        self.track_locked: dict[str, bool] = {"V1": False, "A1": False}
        self._source_clip: Clip | None = None
        self._undo_stack: list = []
        self._redo_stack: list = []
        self._undo_guard = 0
        self.allow_clip_overlap = False   # разрешить наложение видеофрагментов
        self.audio_attached = True        # аудио прикреплено к видео
        self.last_media_dir = str(self.project_dir)
        self.toolbar_labels: dict = {}
        self.toolbar_icons: dict = {}
        self._default_actions_cache: list | None = None
        self._last_tick = time.monotonic()
        self.setWindowTitle("безымянный.flb - Flowblade")
        self.setMinimumSize(1, 1)
        self.resize(1632, 816)
        self._build_ui()
        self.toolbar_actions = self._default_toolbar_actions()
        self._rebuild_middlebar()
        self._build_menus_and_shortcuts()
        self._build_player()
        self._restore_app_state()
        self.layout_engine.restore()  # app state + widget layout from same JSON
        self._rebuild_middlebar()
        self.set_zoom(self.pixels_per_second)
        self.on_track_heights_changed(save=False)
        self.on_track_widths_changed(save=False)
        self._sync_controls()

    # ---------- UI ----------
    def _build_ui(self):
        root = QWidget(); root.setMinimumSize(1, 1); self.setCentralWidget(root)
        outer = QVBoxLayout(root); outer.setContentsMargins(0, 0, 0, 0); outer.setSpacing(1)

        # ---------------- Flowblade original top menu row + project + layout ----------------
        menu_vbox = QWidget(); menu_vbox.setMinimumSize(1, 1)
        menu_layout = QHBoxLayout(menu_vbox); menu_layout.setContentsMargins(0, 0, 0, 0); menu_layout.setSpacing(8)

        menubar_box = _hbox(); self.menubar_holder = menubar_box
        menubar_layout = menubar_box.layout(); assert menubar_layout is not None
        menubar_layout.addStretch(1); menu_layout.addWidget(menubar_box, 1)

        project_info_box = _hbox(); project_info_layout = project_info_box.layout(); assert project_info_layout is not None
        project_info_layout.addStretch(1)
        self.monitor_desc_label = QLabel("HD 1080p, 30 кадр/с"); self.monitor_desc_label.setMinimumSize(1, 1)
        project_info_layout.addWidget(self.monitor_desc_label); project_info_layout.addStretch(1)
        menu_layout.addWidget(project_info_box, 1)

        layout_controls_box = _hbox(4, (0, 0, 6, 0)); layout_layout = layout_controls_box.layout(); assert layout_layout is not None
        for name, tip in (("open_mixer", "Аудиомикшер"), ("open_titler", "Титры"), ("open_gmic", "Эффекты G'MIC"), ("open_fluxity", "Редактор генераторов"), ("open_renderqueue", "Очередь пакетного рендера")):
            layout_layout.addWidget(_icon_button(name, tip))
        layout_layout.addSpacing(12)
        fullscreen = _icon_button("fullscreen", "Полный экран - F11"); fullscreen.clicked.connect(lambda: self.showFullScreen()); layout_layout.addWidget(fullscreen)
        layout_press = _icon_button("layout", "Раскладка / F12"); layout_press.clicked.connect(lambda _checked=False: self.layout_engine.toggle_layout_edit_mode()); layout_layout.addWidget(layout_press)
        menu_layout.addWidget(layout_controls_box, 1); outer.addWidget(menu_vbox)

        # ---------------- Original Flowblade middlebar ----------------
        edit_buttons = QWidget(); edit_buttons.setMinimumSize(1, 1); edit_buttons.setObjectName("middlebar")
        edit_layout = QHBoxLayout(edit_buttons); edit_layout.setContentsMargins(2, 2, 2, 0); edit_layout.setSpacing(4)
        self.big_TC = QLabel("00:00:00:00"); self.big_TC.setMinimumSize(160, 40); self.big_TC.setStyleSheet("background:#1a1a1a;color:#dfdfdf;padding:4px;font-family:Monospace;font-size:24px;font-weight:bold;"); edit_layout.addWidget(self.big_TC)

        groups = (
            (("zoom_in", "Увеличить масштаб"), ("zoom_out", "Уменьшить масштаб"), ("zoom_length", "Масштаб по длине")),
            (("dissolve", "Добавить переход (нужны 2 клипа)"), ("cut", "Разрезать по линии - X\nВсе треки - Shift + X")),
            (("splice_out", "Удалить со смыканием - Delete"), ("lift", "Извлечь без смыкания - Ctrl + Delete"), ("ripple_delete", "Удалить со сдвигом (ripple)"), ("delete_range", "Удалить диапазон I/O")),
            (("split_audio", "Разделить синхронное аудио"), ("set_track_sync", "Синхронизация трека"), ("resync_track", "Ресинхронизировать трек выбранных клипов"), ("resync", "Ресинхронизировать выбранные клипы")),
            (("overwrite_range", "Наложить диапазон"), ("overwrite_clip", "Наложить выбранный клип - T"), ("insert_clip", "Вставить клип - Y"), ("append_clip", "Добавить клип в конец - U")),
            (("undo", "Отменить - Ctrl + Z"), ("redo", "Повторить - Ctrl + Y")),
        )
        self._mid_groups_default = groups
        self._mid_dynamic = QWidget(); self._mid_dynamic.setMinimumSize(1, 1)
        self._mid_dynamic_layout = QHBoxLayout(self._mid_dynamic)
        self._mid_dynamic_layout.setContentsMargins(0, 0, 0, 0)
        self._mid_dynamic_layout.setSpacing(4)
        edit_layout.addWidget(self._mid_dynamic)

        # Селектор инструментов: «стрелка» (правка) и «рука» (прокрутка таймлайна).
        self.tool_move_button = QToolButton(); self.tool_move_button.setCheckable(True); self.tool_move_button.setChecked(True)
        _move_icon = _icon("insertmove_cursor")
        if _move_icon.isNull():
            self.tool_move_button.setText("➤")
        else:
            self.tool_move_button.setIcon(_move_icon); self.tool_move_button.setIconSize(QSize(20, 20))
        self.tool_move_button.setToolTip("Инструмент «стрелка»: выбор и правка")
        self.tool_select_button = QToolButton(); self.tool_select_button.setCheckable(True)
        _sel_icon = _icon("selection_indicator")
        if _sel_icon.isNull():
            self.tool_select_button.setText("❙")
        else:
            self.tool_select_button.setIcon(_sel_icon); self.tool_select_button.setIconSize(QSize(20, 20))
        self.tool_select_button.setToolTip("Инструмент «выделение»: клик ставит вертикальную линию (playhead)")
        self.tool_select_button.clicked.connect(lambda: self.set_tool_mode("select"))
        edit_layout.addWidget(self.tool_move_button); edit_layout.addWidget(self.tool_select_button)
        self.tool_hand_button = QToolButton(); self.tool_hand_button.setCheckable(True)
        _hand_icon = _icon("pan_track")
        if _hand_icon.isNull():
            self.tool_hand_button.setText("✋")
        else:
            self.tool_hand_button.setIcon(_hand_icon); self.tool_hand_button.setIconSize(QSize(20, 20))
        self.tool_hand_button.setToolTip("Инструмент «рука»: прокрутка таймлайна перетаскиванием")
        self.tool_move_button.clicked.connect(lambda: self.set_tool_mode("move"))
        self.tool_select_button.clicked.connect(lambda: self.set_tool_mode("select"))
        self.tool_hand_button.clicked.connect(lambda: self.set_tool_mode("hand"))
        self.tool_group = QButtonGroup(self)
        self.tool_group.setExclusive(True)
        for _btn in (self.tool_move_button, self.tool_select_button, self.tool_hand_button):
            self.tool_group.addButton(_btn)
        edit_layout.addWidget(self.tool_hand_button)
        self.assemble_button = _icon_button("audio_levels_render", "Сборка: сохранить проект в видео (1080p MP4)")
        self.assemble_button.clicked.connect(self.assemble_project)
        edit_layout.addWidget(self.assemble_button)
        self.overlap_button = _icon_button("overwrite_tool", "")
        self.overlap_button.clicked.connect(self.toggle_clip_overlap)
        edit_layout.addWidget(self.overlap_button)
        self.audio_link_button = _icon_button("track_sync_icon", "")
        self.audio_link_button.clicked.connect(self.toggle_audio_link)
        edit_layout.addWidget(self.audio_link_button)
        self._update_link_buttons()
        self.tool_label = QLabel("Инструмент: перемещение"); self.tool_label.setMinimumSize(1, 1); edit_layout.addWidget(self.tool_label); edit_layout.addStretch(1)
        self.configure_toolbar_button = QToolButton()
        _cfg_icon = _icon("kb_configuration")
        if _cfg_icon.isNull():
            self.configure_toolbar_button.setText("⚙")
        else:
            self.configure_toolbar_button.setIcon(_cfg_icon); self.configure_toolbar_button.setIconSize(QSize(20, 20))
        self.configure_toolbar_button.setToolTip("Настройка панели инструментов")
        self.configure_toolbar_button.clicked.connect(lambda _c=False: self.configure_middlebar())
        edit_layout.addWidget(self.configure_toolbar_button)


        # Hidden app-control aliases + independent V1/A1 numeric size controls.
        self.open_button = QPushButton("Open"); self.open_button.clicked.connect(self.open_video_dialog)
        self.stop_button = QPushButton("Stop"); self.stop_button.clicked.connect(self.stop)
        self.spacer_button = QPushButton("Spacer"); self.spacer_button.clicked.connect(self.insert_spacer)
        self.delete_button = QPushButton("Delete"); self.delete_button.clicked.connect(self.delete_spliced_out)
        self.save_button = QPushButton("Save JSON"); self.save_button.clicked.connect(self.save_layout)
        self.render_button = QPushButton("Render"); self.render_button.clicked.connect(self.render_output_dialog)
        for button in (self.open_button, self.stop_button, self.spacer_button, self.delete_button, self.save_button, self.render_button):
            button.setMinimumSize(1, 1); button.hide()

        numeric = (("v1_width_spin", "V1 W"), ("v1_height_spin", "V1 H"), ("a1_width_spin", "A1 W"), ("a1_height_spin", "A1 H"))
        for attr, prefix in numeric:
            spin = QSpinBox(); spin.setRange(1, 16_777_215); spin.setPrefix(prefix + " "); spin.setMinimumSize(1, 1); spin.hide(); setattr(self, attr, spin)
        self.v1_width_spin.valueChanged.connect(lambda value: self.set_track_width("V1", value))
        self.v1_height_spin.valueChanged.connect(lambda value: self.set_track_height("V1", value))
        self.a1_width_spin.valueChanged.connect(lambda value: self.set_track_width("A1", value))
        self.a1_height_spin.valueChanged.connect(lambda value: self.set_track_height("A1", value))

        # ---------------- Original top row: Project + Media/Notebook + Monitor ----------------
        app_v_paned = QSplitter(Qt.Orientation.Vertical); app_v_paned.setMinimumSize(1,1); app_v_paned.setChildrenCollapsible(True); self.app_v_paned = app_v_paned
        top_row = QWidget(); top_row.setMinimumSize(1,1); top_row_layout = QHBoxLayout(top_row); top_row_layout.setContentsMargins(0,0,0,0); top_row_layout.setSpacing(1)

        # Top-level Project panel.
        left_project = QWidget(); left_project.setMinimumSize(1,1); self.left_project = left_project; left_project_layout = QVBoxLayout(left_project); left_project_layout.setContentsMargins(0,0,0,0); left_project_layout.setSpacing(1)
        bins = QListWidget(); bins.addItem("корзина_1"); bins.setMinimumSize(1,1); bins.setCurrentRow(0); self.bin_list_view = bins
        left_project_layout.addWidget(_panel(bins, "Корзины"),1)
        sequences = QListWidget(); sequences.addItem("видеоряд_1"); sequences.setMinimumSize(1,1); sequences.setCurrentRow(0); self.sequence_list_view = sequences
        left_project_layout.addWidget(_panel(sequences, "Видеоряд"),1); left_project.setFixedWidth(225); top_row_layout.addWidget(left_project)

        # Original top Paned: `notebook_frame` + `monitor_frame`.
        top_paned = QSplitter(Qt.Orientation.Horizontal); top_paned.setMinimumSize(1,1); top_paned.setChildrenCollapsible(True); self.top_paned = top_paned

        notebook = QTabWidget(); notebook.setMinimumSize(1,1); self.notebook = notebook
        # Media tab.
        media_tab = QWidget(); media_tab_layout = QVBoxLayout(media_tab); media_tab_layout.setContentsMargins(4,4,4,4); media_tab_layout.setSpacing(4)
        media_empty = EmptyMediaWidget(); media_tab_layout.addWidget(media_empty, 1)

        media_buttons = _hbox(4); media_buttons_layout = media_buttons.layout(); assert media_buttons_layout is not None
        for name, tip in (("append_media_log", "Добавить"), ("insert_media_log", "Вставить"), ("show_all_files", "Показывать типы медиафайлов"), ("columns", "Число колонок медиафайлов")):
            if not _icon(name).isNull(): media_buttons_layout.addWidget(_icon_button(name, tip))
        media_buttons_layout.addStretch(1); self.media_info_label = QLabel("корзина_1    Элементов: 0"); media_buttons_layout.addWidget(self.media_info_label); media_tab_layout.addWidget(media_buttons)

        notebook.setTabPosition(QTabWidget.TabPosition.South)
        notebook.addTab(media_tab, "Медиа")
        range_tab = QWidget(); range_layout = QVBoxLayout(range_tab); range_layout.addStretch(1); notebook.addTab(range_tab, "Журнал участков")
        edit_tab = QWidget(); edit_layout = QVBoxLayout(edit_tab); no_target = QLabel("Нет целей для правки."); no_target.setEnabled(False); no_target.setAlignment(Qt.AlignmentFlag.AlignCenter); edit_layout.addStretch(1); edit_layout.addWidget(no_target); edit_layout.addStretch(1); notebook.addTab(edit_tab, "Правка")
        jobs_tab = QWidget(); jobs_layout = QVBoxLayout(jobs_tab); jobs_layout.addStretch(1); notebook.addTab(jobs_tab, "Задания")
        render_tab = QWidget(); render_tab_layout = QVBoxLayout(render_tab); render_tab_layout.addStretch(1); notebook.addTab(render_tab, "Сборка")

        notebook_frame = _panel(notebook); notebook_frame.setMinimumSize(1,1); top_paned.addWidget(notebook_frame)

        # Monitor + transport + position bar.
        monitor_root = QWidget(); monitor_root.setMinimumSize(1,1); monitor_layout = QVBoxLayout(monitor_root); monitor_layout.setContentsMargins(0,0,0,0); monitor_layout.setSpacing(0)
        monitor_info_box = _hbox(4, (4,0,4,2)); monitor_info_layout = monitor_info_box.layout(); assert monitor_info_layout is not None
        self.monitor_source = QLabel("видеоряд_1"); self.monitor_source.setMinimumSize(1,1); monitor_info_layout.addWidget(self.monitor_source)
        self.monitor_tc = QLabel("00:00:00:00"); self.monitor_tc.setMinimumSize(1,1); monitor_info_layout.addWidget(self.monitor_tc); monitor_info_layout.addStretch(1); monitor_layout.addWidget(monitor_info_box)

        self.video_widget = QVideoWidget(); self.video_widget.setMinimumSize(1,1); self.video_widget.setAspectRatioMode(Qt.AspectRatioMode.KeepAspectRatio); self.video_widget.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True); self.video_widget.setStyleSheet("background:#000;"); monitor_layout.addWidget(self.video_widget,1)

        tc_player_row = _hbox(4, (12,7,12,6)); tc_layout = tc_player_row.layout(); assert tc_layout is not None
        self.time_label = QLabel("00:00:00:00"); self.time_label.setMinimumSize(1,1); self.time_label.setStyleSheet("font-family:Monospace;font-size:28px;color:#dfdfdf;font-weight:bold;"); tc_layout.addWidget(self.time_label)
        player_row = _hbox(4); player_layout = player_row.layout(); assert player_layout is not None; player_layout.addStretch(1)
        prev = _icon_button("prev_frame_s", "Предыдущий кадр - стрелка влево"); prev.clicked.connect(lambda: self.seek(max(0.0, self.playhead - 1.0 / FPS))); player_layout.addWidget(prev)
        visible_play = _icon_button("play_2_s", "Играть/пауза - пробел"); visible_play.clicked.connect(self.toggle_play); player_layout.addWidget(visible_play); self.play_button = visible_play  # visible original `play_button`
        nxt = _icon_button("next_frame_s", "Следующий кадр - стрелка вправо"); nxt.clicked.connect(lambda: self.seek(self.playhead + 1.0 / FPS)); player_layout.addWidget(nxt); player_layout.addStretch(1)
        for icon, tip in (("mark_in_s", "Метка входа - I"), ("mark_out_s", "Метка выхода - O"), ("mark_in_to_xs", "К метке входа - Alt + I"), ("mark_out_to_xs", "К метке выхода - Alt + K"), ("close_match", "Сбросить метки - Alt + K")):
            player_layout.addWidget(_icon_button(icon, tip))
        player_layout.addWidget(_icon_button("kf_edit_prev_frame", "Режим обрезки и совмещения кадров")); player_layout.addWidget(_icon_button("blend_filter", "Выбрать режим просмотра")); tc_layout.addWidget(player_row,1); monitor_layout.addWidget(tc_player_row)

        pos_bar_frame = QWidget(); pos_bar_frame.setMinimumSize(1,1); pos_layout = QHBoxLayout(pos_bar_frame); pos_layout.setContentsMargins(4,2,4,4); pos_layout.setSpacing(1); self.position_bar = QScrollBar(Qt.Orientation.Horizontal); self.position_bar.setRange(0,1000); self.position_bar.setMinimumSize(1,1); pos_layout.addWidget(self.position_bar,1); monitor_layout.addWidget(pos_bar_frame)
        monitor_frame = _panel(monitor_root); monitor_frame.setMinimumSize(1,1); self.monitor_frame = monitor_frame; top_paned.addWidget(monitor_frame); top_paned.setSizes([601, 806])
        top_row_layout.addWidget(top_paned,1); app_v_paned.addWidget(top_row)

        # ---------------- Original timeline + Filter Select ----------------
        tline_pane = QWidget(); tline_pane.setMinimumSize(1,1); tline_outer_layout = QVBoxLayout(tline_pane); tline_outer_layout.setContentsMargins(0,0,0,0); tline_outer_layout.setSpacing(0); self.tline_pane = tline_pane
        tline_row = QWidget(); tline_row.setMinimumSize(1,1); tline_layout = QHBoxLayout(tline_row); tline_layout.setContentsMargins(0,0,0,0); tline_layout.setSpacing(0)
        tline_vpane = QWidget(); tline_vpane.setMinimumSize(1,1); tline_v_layout = QVBoxLayout(tline_vpane); tline_v_layout.setContentsMargins(0,0,0,0); tline_v_layout.setSpacing(1); self.tline_vpane = tline_vpane
        self.edit_buttons_frame = QFrame(); self.edit_buttons_frame.setMinimumSize(1,1)
        edit_buttons_frame_layout = QVBoxLayout(self.edit_buttons_frame); edit_buttons_frame_layout.setContentsMargins(1,0,0,0); edit_buttons_frame_layout.setSpacing(0); edit_buttons_frame_layout.addWidget(edit_buttons); tline_v_layout.addWidget(self.edit_buttons_frame)

        # Timeline top row: syncing, properties, tracks, markers, scale.
        # Полоса масштаба над таймлайном скрыта; масштаб - нижний ползунок.
        self.tline_scale = QScrollBar(Qt.Orientation.Horizontal); self.tline_scale.setRange(5,400); self.tline_scale.setValue(60); self.tline_scale.setMinimumSize(1,1); self.tline_scale.valueChanged.connect(self.set_zoom); self.tline_scale.hide()

        # V1/A1 canvas.
        tline_hbox_2 = _hbox(); h2 = tline_hbox_2.layout(); assert h2 is not None
        self.track_column = TrackColumn(self); h2.addWidget(self.track_column)
        self.timeline = TimelineWidget(self); self.timeline.setMinimumSize(1,1)
        self.timeline_scroll = QScrollArea(); self.timeline_scroll.setMinimumSize(1,1)
        self.timeline_scroll.setWidgetResizable(False); self.timeline_scroll.setWidget(self.timeline)
        self.timeline_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.timeline_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        h2.addWidget(self.timeline_scroll,1); tline_v_layout.addWidget(tline_hbox_2,1)

        # Bottom scroller.
        tline_hbox_3 = _hbox(); h3 = tline_hbox_3.layout(); assert h3 is not None
        self.zoom_out_button = _icon_button("zoom_out", "Уменьшить масштаб (−)")
        if self.zoom_out_button.text():
            self.zoom_out_button.setText("−")
        self.zoom_out_button.clicked.connect(self.zoom_out)
        h3.addWidget(self.zoom_out_button)
        self.tline_scroller = QScrollBar(Qt.Orientation.Horizontal); self.tline_scroller.setToolTip("Масштаб дорожек таймлайна"); self.tline_scroller.setRange(5, 400); self.tline_scroller.setValue(60); self.tline_scroller.setMinimumSize(1,1)
        self.tline_scroller.setStyleSheet(
            "QScrollBar:horizontal { background:#1a1a1a; height:16px; margin:0; }"
            "QScrollBar::sub-page:horizontal { background:#1057a8; }"
            "QScrollBar::add-page:horizontal { background:#1a1a1a; }"
            "QScrollBar::handle:horizontal { background:#1057a8; min-width:12px; max-width:12px; border-radius:2px; }"
            "QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width:0; }")
        self.tline_scroller.valueChanged.connect(self.set_zoom)
        h3.addWidget(self.tline_scroller,1)
        self.zoom_in_button = _icon_button("zoom_in", "Увеличить масштаб (+)")
        if self.zoom_in_button.text():
            self.zoom_in_button.setText("+")
        self.zoom_in_button.clicked.connect(self.zoom_in)
        h3.addWidget(self.zoom_in_button)
        tline_vbox_frame = _panel(tline_vpane); tline_vbox_frame.setMinimumSize(1,1); tline_layout.addWidget(tline_vbox_frame,1)

        # Filter Select panel on Bottom Right.
        filter_root = QWidget(); filter_root.setMinimumSize(1,1)
        filter_layout = QVBoxLayout(filter_root); filter_layout.setContentsMargins(4,4,4,4); filter_layout.setSpacing(4)
        self.filter_group_combo = QComboBox()
        for group_en in FILTER_GROUPS:
            self.filter_group_combo.addItem(FILTER_GROUP_RU.get(group_en, group_en), group_en)
        self.filter_group_combo.currentIndexChanged.connect(lambda _i: self._refresh_filter_list())
        filter_layout.addWidget(self.filter_group_combo)
        self.filter_list = QListWidget(); self.filter_list.setMinimumSize(1,1)
        filter_layout.addWidget(self.filter_list,1)
        self._refresh_filter_list()
        filter_panel = _panel(filter_root, "Выбор эффектов"); filter_panel.setMinimumSize(1,1); filter_panel.setFixedWidth(220)
        self.filter_panel = filter_panel; tline_layout.addWidget(filter_panel)
        tline_outer_layout.addWidget(tline_row, 1); tline_outer_layout.addWidget(tline_hbox_3)
        app_v_paned.addWidget(tline_pane); app_v_paned.setSizes([445,320]); outer.addWidget(app_v_paned,1)

        # Attach universal per-widget layout to entire original Flowblade-style tree.
        self.layout_engine = FlowbladeLayout(root=self, project_dir=self.project_dir, json_name=JSON_NAME); self.layout_engine.app = self
        # Глобальные стрелки: двигают playhead в любом месте окна, кроме текстовых полей.
        QApplication.instance().installEventFilter(self)


    # ---------- отмена/повтор ----------
    UNDO_LIMIT = 200

    _OPTIONAL_STATE = ("mark_in", "mark_out", "media_items", "bins", "sequence_name", "sequences")

    def _snapshot(self) -> dict:
        snap = {
            "clips": copy.deepcopy(self.clips),
            "playhead": float(self.playhead),
            "selected_clip_id": self.selected_clip_id,
            "track_mute_states": dict(self.track_mute_states),
            "track_locked": dict(self.track_locked),
            "track_heights": list(self.timeline.track_heights) if hasattr(self, "timeline") else [],
            "track_widths": list(self.timeline.track_widths) if hasattr(self, "timeline") else [],
        }
        for name in self._OPTIONAL_STATE:
            if hasattr(self, name):
                snap[name] = copy.deepcopy(getattr(self, name))
        return snap

    def _restore_snapshot(self, snap: dict):
        self.clips = copy.deepcopy(snap["clips"])
        self.playhead = float(snap["playhead"])
        self.selected_clip_id = snap["selected_clip_id"]
        self.track_mute_states = dict(snap["track_mute_states"])
        self.track_locked = dict(snap["track_locked"])
        for name in self._OPTIONAL_STATE:
            if name in snap:
                setattr(self, name, copy.deepcopy(snap[name]))
        if hasattr(self, "timeline"):
            if snap["track_heights"]:
                self.timeline.track_heights = list(snap["track_heights"])
            if snap["track_widths"]:
                self.timeline.track_widths = list(snap["track_widths"])
            self._restore_v1_a1_order()
            self.on_track_heights_changed(save=False)
            self.on_track_widths_changed(save=False)
            self.timeline.update()
        if hasattr(self, "track_column"):
            self.track_column.sync()
        self._sync_controls()

    def _push_undo(self):
        """Снимок состояния перед изменением (вложенные вызовы не дублируются)."""
        if self._undo_guard:
            return
        self._undo_stack.append(self._snapshot())
        if len(self._undo_stack) > self.UNDO_LIMIT:
            self._undo_stack.pop(0)
        self._redo_stack.clear()

    def undo(self, _checked=False):
        if not self._undo_stack:
            return False
        self._redo_stack.append(self._snapshot())
        self._restore_snapshot(self._undo_stack.pop())
        return True

    def redo(self, _checked=False):
        if not self._redo_stack:
            return False
        self._undo_stack.append(self._snapshot())
        self._restore_snapshot(self._redo_stack.pop())
        return True

    def can_undo(self) -> bool:
        return bool(self._undo_stack)

    def can_redo(self) -> bool:
        return bool(self._redo_stack)

    # ---------- настраиваемая панель инструментов ----------
    SEPARATOR = "|"

    def _mid_action_registry(self) -> dict:
        return {
            "zoom_in": ("zoom_in", "Увеличить масштаб", self.zoom_in),
            "zoom_out": ("zoom_out", "Уменьшить масштаб", self.zoom_out),
            "zoom_length": ("zoom_length", "Масштаб по длине", self.zoom_length),
            "dissolve": ("dissolve", "Добавить переход", None),
            "cut": ("cut", "Разрезать по линии", self.razor_at_playhead),
            "splice_out": ("splice_out", "Удалить со смыканием", lambda: self.delete_at_playhead(True)),
            "lift": ("lift", "Извлечь без смыкания", self.lift_at_playhead),
            "ripple_delete": ("ripple_delete", "Удалить со сдвигом", None),
            "delete_range": ("delete_range", "Удалить диапазон", None),
            "split_audio": ("split_audio", "Разделить аудио", None),
            "set_track_sync": ("set_track_sync", "Синхронизация трека", None),
            "resync_track": ("resync_track", "Ресинхронизировать трек", None),
            "resync": ("resync", "Ресинхронизировать клипы", None),
            "overwrite_range": ("overwrite_range", "Наложить диапазон", None),
            "overwrite_clip": ("overwrite_clip", "Наложить клип", None),
            "insert_clip": ("insert_clip", "Вставить клип", None),
            "append_clip": ("append_clip", "Добавить в конец", None),
            "undo": ("undo", "Отменить - Ctrl + Z", self.undo),
            "redo": ("redo", "Повторить - Ctrl + Y", self.redo),
        }

    def _default_toolbar_actions(self) -> list:
        actions: list = []
        for group in getattr(self, "_mid_groups_default", ()):
            for icon, _tip in group:
                actions.append(icon)
            actions.append(self.SEPARATOR)
        return actions[:-1] if actions and actions[-1] == self.SEPARATOR else actions

    def _rebuild_middlebar(self):
        """Перестроить кнопки средней панели по toolbar_actions."""
        if not hasattr(self, "_mid_dynamic_layout"):
            return
        layout = self._mid_dynamic_layout
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget() if item is not None else None
            if widget is not None:
                widget.deleteLater()
        registry = self._mid_action_registry()
        labels = getattr(self, "toolbar_labels", {})
        icons = getattr(self, "toolbar_icons", {})
        for action_id in self.toolbar_actions:
            if action_id == self.SEPARATOR:
                layout.addSpacing(8)
                continue
            entry = registry.get(action_id)
            if entry is None:
                continue
            icon_name, label, slot = entry
            label = labels.get(action_id, label)
            if action_id in icons and Path(icons[action_id]).exists():
                button = QToolButton(); button.setIcon(QIcon(icons[action_id]))
                button.setIconSize(QSize(24, 24)); button.setToolTip(label)
            else:
                button = _icon_button(icon_name, label)
            if slot is not None:
                button.clicked.connect(lambda _c=False, s=slot: s())
            layout.addWidget(button)

    def configure_middlebar(self):
        dialog = ToolbarConfigDialog(self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.toolbar_actions, self.toolbar_labels, self.toolbar_icons = dialog.result_config()
            self._rebuild_middlebar()
            self.save_layout()

    def _refresh_filter_list(self):
        if not hasattr(self, "filter_list"):
            return
        group_en = self.filter_group_combo.currentData() or "Alpha"
        self.filter_list.clear()
        for name in FILTER_GROUPS.get(group_en, []):
            item = QListWidgetItem(FILTER_NAME_RU.get(name, name))
            item.setData(Qt.ItemDataRole.UserRole, name)
            self.filter_list.addItem(item)
        if self.filter_list.count():
            self.filter_list.setCurrentRow(0)

    def _build_menus_and_shortcuts(self):
        # Original Flowblade menu bar, placed in Flowblade's top menu row.
        menubar = QMenuBar(); menubar.setMinimumSize(1,1); self.menubar = menubar
        menubar_holder = getattr(self, "menubar_holder", None)
        if menubar_holder is not None and menubar_holder.layout() is not None:
            # Remove my empty spacer before inserting real menubar at left.
            layout = menubar_holder.layout(); assert layout is not None
            while layout.count():
                item = layout.takeAt(0)
                widget = item.widget() if item is not None else None
                if widget is not None: widget.hide(); widget.deleteLater()
            layout.addWidget(menubar); layout.addStretch(1)
        else:
            self.setMenuBar(menubar)

        file_menu = menubar.addMenu("&Файл")
        file_menu.addAction("&Создать...", lambda: None)
        file_menu.addAction("&Открыть...", self.open_video_dialog)
        file_menu.addAction("Открыть видео, аудио или картинку…", self.open_video_dialog)
        recent = file_menu.addMenu("Недавние")
        recent.addAction("(пусто)").setEnabled(False)
        file_menu.addSeparator()
        file_menu.addAction("&Сохранить", self.save_layout)
        file_menu.addAction("Сохранить как…", self.save_layout); file_menu.addSeparator()
        export_menu = file_menu.addMenu("Экспорт")
        export_menu.addAction("MLT XML", lambda: None); export_menu.addAction("EDL", lambda: None); export_menu.addAction("Текущий кадр", lambda: None); export_menu.addAction("Аудио видеоряда как Ardour-сессия", lambda: None)
        file_menu.addSeparator(); file_menu.addAction("Рендер…", self.render_output_dialog); file_menu.addSeparator(); file_menu.addAction("Закрыть", self.close); file_menu.addAction("&Выход", self.close)

        edit_menu = menubar.addMenu("&Правка")
        # Use explicit actions to avoid relying on Qt child ordering.
        edit_menu.addAction("&Отменить", self.undo); edit_menu.addAction("&Повторить", self.redo); edit_menu.addSeparator(); edit_menu.addAction("Вырезать"); edit_menu.addAction("Копировать"); edit_menu.addAction("Вставить"); edit_menu.addAction("Вставить фильтры/свойства"); edit_menu.addSeparator()
        add_from_monitor = edit_menu.addMenu("Добавить клип из монитора"); add_from_monitor.addAction("В конец"); add_from_monitor.addAction("Вставить"); add_from_monitor.addAction("Наложение по 3 точкам"); add_from_monitor.addAction("Наложение диапазона"); edit_menu.addSeparator(); edit_menu.addAction("Разрезать по линии", self.razor_at_playhead); edit_menu.addAction("Удалить со смыканием", lambda: self.delete_at_playhead(True)); edit_menu.addAction("Извлечь без смыкания", self.lift_at_playhead); edit_menu.addSeparator(); edit_menu.addAction("Синхронизировать композиторы"); edit_menu.addAction("Ресинхронизировать трек"); edit_menu.addSeparator(); edit_menu.addAction("Все фильтры выкл"); edit_menu.addAction("Все фильтры вкл"); edit_menu.addAction("Очистить фильтры"); edit_menu.addSeparator(); edit_menu.addAction("Добавить переход"); edit_menu.addSeparator(); edit_menu.addAction("DataStoreManager".replace("DataStoreManager", "Хранилище данных")); edit_menu.addSeparator(); edit_menu.addAction("Менеджер профилей"); edit_menu.addAction("Горячие клавиши"); edit_menu.addAction("Настройки"); edit_menu.addSeparator(); edit_menu.addAction("Вставка места", self.insert_spacer); edit_menu.addAction("Редактирование раскладки (F12)", lambda _checked=False: self.layout_engine.toggle_layout_edit_mode())

        view_menu = menubar.addMenu("Вид"); view_menu.addAction("Полный экран", lambda: self.showFullScreen()); view_menu.addAction("Редактирование раскладки (F12)", lambda _checked=False: self.layout_engine.toggle_layout_edit_mode()); view_menu.addSeparator(); view_menu.addAction("Сохранить раскладку JSON", self.save_layout); view_menu.addAction("Восстановить раскладку JSON", self.layout_engine.restore)

        project_menu = menubar.addMenu("Проект")
        for title in ("Добавить видео, аудио или картинку…", "Добавить медиа из папки…", "Добавить секвенцию кадров…", "Добавить титр…", "Добавить цветной клип…", "Создать контейнер-клип", "Записать диапазон в журнал", "Пересоздать иконки медиа…", "Удалить неиспользуемые медиа…", "Менеджер прокси"):
            project_menu.addAction(title)
        project_menu.actions()[0].triggered.connect(self.open_video_dialog); project_menu.addSeparator(); bin_menu = project_menu.addMenu("Корзины"); bin_menu.addAction("Добавить корзину"); bin_menu.addAction("Удалить корзину"); project_menu.addSeparator(); project_menu.addAction("Сменить профиль проекта…"); project_menu.addAction("Информация о проекте")

        timeline_menu = menubar.addMenu("Видеоряд")
        timeline_menu.addAction("Добавить видеоряд"); timeline_menu.addAction("Изменить видеоряд"); timeline_menu.addAction("Удалить видеоряд"); timeline_menu.addSeparator(); timeline_menu.addAction("Добавить видеотрек"); timeline_menu.addAction("Добавить аудиотрек"); timeline_menu.addAction("Удалить видеотрек"); timeline_menu.addAction("Удалить аудиотрек"); timeline_menu.addSeparator(); timeline_menu.addAction("Изменить число треков…"); timeline_menu.addAction("Режим композитинга"); timeline_menu.addSeparator(); timeline_menu.addAction("Высота V1…"); timeline_menu.addAction("Высота A1…")

        render_menu = menubar.addMenu("Сборка"); render_menu.addAction("В очередь пакетного рендера…"); render_menu.addAction("Очередь пакетного рендера"); render_menu.addSeparator(); render_menu.addAction("Перерендерить переходы"); render_menu.addSeparator(); render_menu.addAction("Рендер таймлайна", self.render_output_dialog); render_menu.addAction("Рендер…", self.render_output_dialog); render_menu.addSeparator(); render_menu.addAction("Сохранить раскладку JSON", self.save_layout)

        tools_menu = menubar.addMenu("Инструменты"); tools_menu.addAction("Аудиомикшер"); tools_menu.addSeparator(); tools_menu.addAction("Титры"); tools_menu.addAction("Эффекты G'MIC"); tools_menu.addAction("Редактор генераторов"); tools_menu.addSeparator(); tools_menu.addAction("Перепривязка медиа")

        help_menu = menubar.addMenu("&Справка"); help_menu.addAction("Содержание"); help_menu.addAction("Содержание в сети"); help_menu.addAction("Окружение"); help_menu.addSeparator(); help_menu.addAction("О программе", lambda: QMessageBox.information(self, "О программе", "FlowbladePyQt6 — перепись Flowblade 2.24.2 на PyQt6.\nGUI: PyQt6, рендер: ffmpeg, пробы: ffprobe."))

        # Original Numpad + Delete mappings are in keyPressEvent.
        layout = getattr(self, "layout_engine", None); _ = layout


    def _build_player(self):
        self.player = QMediaPlayer(self)
        self.audio_output = QAudioOutput(self)
        self.player.setAudioOutput(self.audio_output)
        self.player.setVideoOutput(self.video_widget)
        self.player.positionChanged.connect(self._on_player_position_changed)
        self.player.mediaStatusChanged.connect(self._on_media_status_changed)
        self.player.playbackStateChanged.connect(lambda _state: self._sync_controls())
        self._last_tick = time.monotonic()

    # ---------- persistence ----------
    def layout_extras(self, target: Path) -> dict[str, Any]:
        return {
            "project_dir": str(self.project_dir),
            "json_path": str(target),
            "single_window": True,
            "app_format": APP_FORMAT,
            "tracks": list(TRACKS),
            "editable_tracks": list(USER_TRACKS),
            "track_heights": {
                "V1": int(self.timeline.track_heights[0]),
                "A1": int(self.timeline.track_heights[1]),
            },
            "track_heights_list": list(self.timeline.track_heights),
            "track_heights_original_v2": True,
            "track_widths": {
                "V1": int(self.timeline.track_widths[0]),
                "A1": int(self.timeline.track_widths[1]),
            },
            "track_widths_list": list(self.timeline.track_widths),
            "last_media_dir": str(self.last_media_dir),
            "allow_clip_overlap": bool(self.allow_clip_overlap),
            "audio_attached": bool(self.audio_attached),
            "toolbar_actions": list(self.toolbar_actions),
            "toolbar_labels": dict(self.toolbar_labels),
            "toolbar_icons": dict(self.toolbar_icons),
            "track_mute_states": dict(self.track_mute_states),
            "track_locked": dict(self.track_locked),
            "clips": [asdict(clip) for clip in self.clips],
            "playhead": float(self.playhead),
            "active_tool": self.active_tool,
            "pixels_per_second": float(self.pixels_per_second),
            "audio_sync_offset": float(self.audio_sync_offset),
            "audio_sync": "linked V1/A1 inserts share timeline position; per-clip audio_sync_offset preserved",
            "app_v_paned_position": int(getattr(self, "app_v_paned_position", self.app_v_paned.sizes()[0] if self.app_v_paned.sizes() else 445)),
            "top_paned_position": int(getattr(self, "top_paned_position", self.top_paned.sizes()[0] if self.top_paned.sizes() else 601)),
            "mm_paned_position": int(getattr(self, "mm_paned_position", 200)),
            "project_panel_width": int(getattr(self, "project_panel_width", 225)),
            "filter_select_width": int(getattr(self, "filter_select_width", 240)),
            "media_panel_width": int(getattr(self, "media_panel_width", 450)),
            "editor_panel_width": int(getattr(self, "editor_panel_width", 450)),
            "panel_positions": getattr(self, "panel_positions", {}),
            "positions_tabs": getattr(self, "positions_tabs", {}),
            "tracks_scale": float(getattr(self, "tracks_scale", self.pixels_per_second)),
        }

    def _restore_app_state(self):
        data = _read_json_layout(self.json_path)
        if not data:
            return
        heights = data.get("track_heights") or data.get("track_heights_list")
        if not data.get("track_heights_original_v2"):
            heights = None  # один раз переходим на оригинальные высоты V1=25, A1=50
        if isinstance(heights, dict):
            v1 = max(1, int(heights.get("V1", self.timeline.track_heights[0])))
            a1 = max(1, int(heights.get("A1", self.timeline.track_heights[1])))
            self.timeline.track_heights = [v1, a1]
        elif isinstance(heights, list) and len(heights) >= 2:
            self.timeline.track_heights = [max(1, int(heights[0])), max(1, int(heights[1]))]

        widths = data.get("track_widths") or data.get("track_widths_list")
        if isinstance(widths, dict):
            v1_width = max(1, int(widths.get("V1", self.timeline.track_widths[0])))
            a1_width = max(1, int(widths.get("A1", self.timeline.track_widths[1])))
            self.timeline.track_widths = [v1_width, a1_width]
        elif isinstance(widths, list) and len(widths) >= 2:
            self.timeline.track_widths = [max(1, int(widths[0])), max(1, int(widths[1]))]

        if data.get("last_media_dir"):
            self.last_media_dir = str(data["last_media_dir"])
        if "allow_clip_overlap" in data:
            self.allow_clip_overlap = bool(data.get("allow_clip_overlap"))
        if "audio_attached" in data:
            self.audio_attached = bool(data.get("audio_attached"))
        saved_actions = data.get("toolbar_actions")
        if isinstance(saved_actions, list) and saved_actions:
            self.toolbar_actions = [str(a) for a in saved_actions]
        if isinstance(data.get("toolbar_labels"), dict):
            self.toolbar_labels = {str(k): str(v) for k, v in data["toolbar_labels"].items()}
        if isinstance(data.get("toolbar_icons"), dict):
            self.toolbar_icons = {str(k): str(v) for k, v in data["toolbar_icons"].items()}
        mutes = data.get("track_mute_states")
        if isinstance(mutes, dict):
            for track_id in TRACKS:
                if isinstance(mutes.get(track_id), str):
                    self.track_mute_states[track_id] = mutes[track_id]
        locks = data.get("track_locked")
        if isinstance(locks, dict):
            for track_id in TRACKS:
                if track_id in locks:
                    self.track_locked[track_id] = bool(locks[track_id])

        self.clips = []
        for saved in data.get("clips") or []:
            if not isinstance(saved, dict):
                continue
            try:
                known = {field.name for field in Clip.__dataclass_fields__.values()}  # type: ignore[attr-defined]
                filtered = {k: v for k, v in saved.items() if k in known}
                clip = Clip(**filtered)
                if clip.track in TRACKS and clip.duration > 0:
                    self.clips.append(clip)
            except Exception:
                continue
        self.playhead = max(0.0, _float(data.get("playhead"), 0.0))
        self.active_tool = str(data.get("active_tool") or "move")
        if self.active_tool not in ACTIVE_TOOLS:
            self.active_tool = "move"
        self.pixels_per_second = max(1.0, _float(data.get("pixels_per_second"), _float(data.get("tracks_scale"), 60.0)))
        self.audio_sync_offset = _float(data.get("audio_sync_offset"), 0.0)

        self.app_v_paned_position = max(1, int(_float(data.get("app_v_paned_position"), 445)))
        self.top_paned_position = max(1, int(_float(data.get("top_paned_position"), 601)))
        self.mm_paned_position = max(1, int(_float(data.get("mm_paned_position"), 200)))
        self.project_panel_width = max(1, int(_float(data.get("project_panel_width"), 225)))
        self.filter_select_width = max(1, int(_float(data.get("filter_select_width"), 240)))
        self.media_panel_width = max(1, int(_float(data.get("media_panel_width"), 450)))
        self.editor_panel_width = max(1, int(_float(data.get("editor_panel_width"), 450)))
        self.panel_positions = data.get("panel_positions") or {}
        self.positions_tabs = data.get("positions_tabs") or {}
        self.tracks_scale = _float(data.get("tracks_scale"), self.pixels_per_second)
        QTimer.singleShot(0, self._apply_saved_splitter_positions)

    def _apply_saved_splitter_positions(self):
        app_v_position = max(1, int(getattr(self, "app_v_paned_position", 445)))
        top_paned_position = max(1, int(getattr(self, "top_paned_position", 601)))
        filter_select_width = max(1, int(getattr(self, "filter_select_width", 220)))

        if hasattr(self, "app_v_paned"):
            total = max(2, int(self.app_v_paned.height() or (445 + 320)))
            self.app_v_paned.setSizes([app_v_position, max(1, total - app_v_position)])
        if hasattr(self, "top_paned"):
            total = max(3, int(self.top_paned.width() or 1407))
            notebook_width = max(1, min(top_paned_position, total - 1))
            self.top_paned.setSizes([notebook_width, max(1, total - notebook_width)])
        if hasattr(self, "filter_panel"):
            self.filter_panel.setMinimumWidth(1); self.filter_panel.setMaximumWidth(16_777_215); self.filter_panel.resize(filter_select_width, max(1, self.filter_panel.height()))
        if hasattr(self, "left_project"):
            project_panel_width = max(1, int(getattr(self, "project_panel_width", 225)))
            self.left_project.setMinimumWidth(1); self.left_project.resize(project_panel_width, max(1, self.left_project.height()))

    def _capture_splitter_positions(self):
        if hasattr(self, "app_v_paned") and self.app_v_paned.sizes():
            self.app_v_paned_position = int(self.app_v_paned.sizes()[0])
        if hasattr(self, "top_paned") and self.top_paned.sizes():
            self.top_paned_position = int(self.top_paned.sizes()[0])

    def save_layout(self, _checked=False):
        self._capture_splitter_positions()
        self.layout_engine.save()
        self._update_timeline_geometry()
        self._sync_tline_scroll()
        return self.json_path

    def closeEvent(self, event):  # noqa: N802 - Qt API
        try:
            self.save_layout()
        except Exception as error:
            print("FlowbladePyQt6 layout save failed:", error)
        super().closeEvent(event)


    def on_track_heights_changed(self, save=True, **_kwargs):
        self.timeline.setMinimumHeight(1)
        self.timeline.updateGeometry()
        self.timeline.update()
        if hasattr(self, "track_column"):
            self.track_column.sync()
        self._update_timeline_geometry()
        self._sync_controls()
        if save:
            self.save_layout()

    def on_track_widths_changed(self, save=True, **_kwargs):
        self.timeline.setMinimumWidth(1)
        self.timeline.updateGeometry()
        self.timeline.update()
        self._sync_controls()
        if save:
            self.save_layout()

    @staticmethod
    def _track_index(track) -> int:
        if isinstance(track, str):
            normalized = track.strip().upper()
            if normalized in TRACKS:
                return TRACKS.index(normalized)
            if normalized in ("VIDEO", "VIDEO_TRACK", "VIDEO TRACK", "ВИДЕО", "ВИДЕО 1",
                              "ВИДЕО ДОРОЖКА 1", "ВИДЕО ДОРОЖКА", "ДОРОЖКА 1"):
                return 0
            if normalized in ("AUDIO", "AUDIO_TRACK", "AUDIO TRACK", "АУДИО", "АУДИО 1",
                              "АУДИО ДОРОЖКА 1", "АУДИО ДОРОЖКА", "ДОРОЖКА 2"):
                return 1
        try:
            index = int(track)
        except Exception:
            raise ValueError(f"Unknown track: {track!r}")
        if index not in (0, 1):
            raise ValueError(f"Track index must be V1/A1 or 0/1: {track!r}")
        return index

    def set_track_width(self, track, width, save=True):
        """Independently set V1 or A1 width, clamped to >=1, saved to JSON."""
        index = self._track_index(track)
        value = max(1, int(round(float(width))))
        if self.timeline.track_widths[index] == value:
            self._sync_controls(); return True
        self.timeline.track_widths[index] = value
        self.on_track_widths_changed(save=save)
        self._sync_controls(); return True

    def set_track_height(self, track, height, save=True):
        """Independently set V1 or A1 height, clamped to >=1, saved to JSON."""
        index = self._track_index(track)
        value = max(1, int(round(float(height))))
        if self.timeline.track_heights[index] == value:
            self._sync_controls(); return True
        self.timeline.track_heights[index] = value
        self.on_track_heights_changed(save=save)
        self._sync_controls(); return True

    def set_track_size(self, track, width=None, height=None, save=True):
        """Independently set width and/or height for one track, saving JSON."""
        if width is not None:
            self.set_track_width(track, width, save=False)
        if height is not None:
            self.set_track_height(track, height, save=False)
        if save:
            self.save_layout()
        self._sync_controls(); return True

    def set_v1_height(self, height, save=True): return self.set_track_height("V1", height, save)
    def set_a1_height(self, height, save=True): return self.set_track_height("A1", height, save)
    def set_v1_width(self, width, save=True): return self.set_track_width("V1", width, save)
    def set_a1_width(self, width, save=True): return self.set_track_width("A1", width, save)

    # ---------- model ----------
    def timeline_duration(self) -> float:
        if not self.clips:
            return 0.0
        return max((clip.end for clip in self.clips if clip.kind == "clip"), default=0.0)

    def _real_clips(self) -> list[Clip]:
        return [clip for clip in self.clips if clip.kind == "clip"]

    def timeline_is_empty(self) -> bool:
        return not self._real_clips()

    def _timeline_is_empty(self) -> bool:
        return self.timeline_is_empty()

    def _show_timeline_empty(self, action: str = "delete"):
        message = {
            "spacer": "На таймлайне нет материала, чтобы открыть место.",
            "delete": "На таймлайне нет клипов для удаления.",
            "lift": "На таймлайне нет клипов для извлечения.",
            "render": "На таймлайне нет клипов для рендера.",
        }.get(action, "Timeline has no clips.")
        QMessageBox.information(self, "Таймлайн пуст", message)
        self._last_error = f"Timeline Is Empty: {message}"

    def _insert_clip_at_current_position(
        self,
        path: str,
        track: str,
        duration: float,
        *,
        linked_id: str | None = None,
        audio: bool = True,
        video: bool = True,
        position: float | None = None,
    ) -> Clip:
        clip = Clip(
            id=_new_id(),
            track=track,
            name=Path(path).name,
            path=str(Path(path).expanduser().resolve()),
            position=self.playhead if position is None else max(0.0, float(position)),
            duration=max(0.01, duration),
            kind="clip",
            linked_id=linked_id,
            audio=audio,
            video=video,
        )
        self.clips.append(clip)
        return clip

    def _make_space(self, at: float, amount: float, tracks=TRACKS):
        for clip in self.clips:
            if clip.track in tracks and clip.position + 1e-6 >= at:
                clip.position += amount

    def insert_clip_on_v1_a1(self, path: str, *, insert_before=True) -> tuple[Clip, Clip | None]:
        """Insert a real video/audio clip on V1 + linked A1, synchronized position."""
        source = Path(path).expanduser().resolve()
        if any(self.track_locked.get(t, False) for t in TRACKS):
            QMessageBox.information(self, "Track Locked", "Один из треков заблокирован (lock в колонке треков).")
            return None, None
        self._push_undo()
        duration = _probe_duration(str(source))
        has_video, has_audio = _probe_streams(str(source))
        # Если слева от playhead пусто - прижимаем клип к левому краю (0), как ожидает пользователь.
        insert_at = float(self.playhead)
        has_material_left = any(
            c.kind == "clip" and c.track in TRACKS and c.position + 1e-6 < insert_at
            for c in self.clips
        )
        if not has_material_left:
            insert_at = 0.0
        if insert_before:
            self._make_space(insert_at, duration, tracks=TRACKS)

        linked_id = _new_id()
        v1 = self._insert_clip_at_current_position(
            str(source), "V1", duration, linked_id=linked_id, audio=has_audio,
            video=has_video or not has_audio, position=insert_at,
        )
        v1.id = linked_id  # shared link id; V1 itself owns source audio in Qt preview
        v1.position = insert_at if insert_before else v1.position
        # `_make_space` shifted later clips; current insertion point is unchanged.
        a1 = None
        if has_audio:
            a1 = self._insert_clip_at_current_position(
                str(source), "A1", duration, linked_id=linked_id, audio=True, video=False,
                position=v1.position,
            )
            a1.position = v1.position
            a1.in_point = v1.in_point
            a1.out_point = v1.out_point
            a1.audio_sync_offset = v1.audio_sync_offset
        self._restore_v1_a1_order()
        self.save_layout()
        self.timeline.update()
        return v1, a1

    def _restore_v1_a1_order(self):
        self.clips.sort(key=lambda c: (TRACKS.index(c.track), c.position, c.name))

    def razor_at_playhead(self):
        """Numpad 0: разрез V1 и A1 (и любых клипов) по playhead."""
        self._push_undo()
        pos = float(self.playhead)
        new_clips: list[Clip] = []
        link_map: dict[str, str] = {}
        made = False
        for clip in self.clips:
            if clip.kind != "clip" or not (clip.position + 1e-6 < pos < clip.end - 1e-6):
                continue
            left_len = pos - clip.position
            right_link = link_map.setdefault(clip.linked_id, _new_id()) if clip.linked_id else None
            right = Clip(
                id=_new_id(), track=clip.track, name=clip.name, path=clip.path,
                position=pos, duration=max(0.01, clip.duration - left_len),
                in_point=clip.in_point + left_len, out_point=clip.out_point,
                kind="clip", linked_id=right_link, audio=clip.audio, video=clip.video,
                audio_sync_offset=clip.audio_sync_offset,
            )
            clip.duration = max(0.01, left_len)
            clip.out_point = clip.in_point + clip.duration
            new_clips.append(right)
            made = True
        if made:
            self.clips.extend(new_clips)
            self._restore_v1_a1_order()
            self.save_layout()
            self.timeline.update()
        else:
            self._undo_stack.pop()  # ничего не изменилось
        return made

    def _fragments_at_playhead(self):
        pos = float(self.playhead)
        found: list[Clip] = []
        for track in TRACKS:
            cand = [c for c in self.clips
                    if c.kind == "clip" and c.track == track and c.position - 1e-6 <= pos < c.end - 1e-6]
            if cand:
                found.append(min(cand, key=lambda c: c.position))
        return found

    def delete_at_playhead(self, shift=True):
        """Delete у playhead: удалить ВЕСЬ отрезок между надрезами под линией.

        Если линия стоит внутри сегмента (между двумя разрезами), удаляется
        именно этот сегмент целиком; при shift следующие участки смыкаются.
        """
        self._push_undo()
        pos = float(self.playhead)
        fragments = self._fragments_at_playhead()
        if not fragments:
            # ничего не начинается ровно в playhead - берём клип под playhead
            fragments = [c for c in self.clips
                         if c.kind == "clip" and c.position - 1e-6 <= pos < c.end - 1e-6]
        if not fragments:
            # Под линией пусто: удаляем пустое место (закрываем зазор на дорожках).
            closed = False
            for track in TRACKS:
                track_clips = sorted((c for c in self.clips if c.track == track and c.kind == "clip"),
                                     key=lambda c: c.position)
                prev_end = 0.0
                for c in track_clips:
                    if prev_end - 1e-6 <= pos <= c.position + 1e-6 and c.position - prev_end > 1e-6:
                        gap = c.position - prev_end
                        for other in track_clips:
                            if other.position + 1e-6 >= c.position - 1e-6:
                                other.position = max(0.0, other.position - gap)
                        closed = True
                        break
                    prev_end = max(prev_end, c.end)
            if not closed:
                self._undo_stack.pop()  # нечего удалять - тихо ничего не делаем
                return False
            self.save_layout()
            self.timeline.update()
            self._sync_controls()
            return True
        removed = [(clip.track, float(clip.position), float(clip.duration)) for clip in fragments]
        remove_ids = {clip.id for clip in fragments}
        self.clips = [c for c in self.clips if c.id not in remove_ids]
        if shift:
            for track, start, amount in removed:
                for c in self.clips:
                    if c.track == track and c.position + 1e-6 >= start + amount - 1e-6:
                        c.position = max(0.0, c.position - amount)
        self.selected_clip_id = None
        self._restore_v1_a1_order()
        self.save_layout()
        self.timeline.update()
        self._sync_controls()
        return True

    def lift_at_playhead(self):
        return self.delete_at_playhead(shift=False)

    def zoom_in(self, _checked=False):
        self.set_zoom(min(400.0, self.pixels_per_second * 1.25))

    def zoom_out(self, _checked=False):
        self.set_zoom(max(5.0, self.pixels_per_second / 1.25))

    def zoom_length(self, _checked=False):
        duration = max(1.0, self.timeline_duration())
        viewport = max(100, self.timeline_scroll.viewport().width()) if hasattr(self, "timeline_scroll") else 800
        self.set_zoom(max(5.0, min(400.0, viewport / duration)))

    def _update_link_buttons(self):
        if hasattr(self, "overlap_button"):
            if self.allow_clip_overlap:
                self.overlap_button.setToolTip("Наложение видеофрагментов РАЗРЕШЕНО (нажмите, чтобы запретить)")
                self.overlap_button.setStyleSheet("background:#1057a8;")
            else:
                self.overlap_button.setToolTip("Наложение видеофрагментов ЗАПРЕЩЕНО (нажмите, чтобы разрешить)")
                self.overlap_button.setStyleSheet("")
        if hasattr(self, "audio_link_button"):
            if self.audio_attached:
                self.audio_link_button.setToolTip("Аудио ПРИКРЕПЛЕНО к видео (нажмите, чтобы открепить)")
                self.audio_link_button.setStyleSheet("background:#1057a8;")
            else:
                self.audio_link_button.setToolTip("Аудио ОТКРЕПЛЕНО от видео (нажмите, чтобы прикрепить)")
                self.audio_link_button.setStyleSheet("")

    def toggle_clip_overlap(self, _checked=False):
        self.allow_clip_overlap = not self.allow_clip_overlap
        self._update_link_buttons()
        self.save_layout()

    def toggle_audio_link(self, _checked=False):
        self.audio_attached = not self.audio_attached
        self._update_link_buttons()
        self.save_layout()

    def set_tool_mode(self, mode):
        """Переключение инструмента «стрелка» / «рука» (рука прокручивает таймлайн)."""
        self.active_tool = mode
        if hasattr(self, "tool_move_button"):
            self.tool_move_button.setChecked(mode == "move")
            self.tool_select_button.setChecked(mode == "select")
            self.tool_hand_button.setChecked(mode == "hand")
        if hasattr(self, "timeline"):
            self.timeline.setCursor(
                Qt.CursorShape.OpenHandCursor if mode == "hand"
                else _line_cursor() if mode == "select"
                else Qt.CursorShape.ArrowCursor)
        self._sync_controls()

    def set_zoom(self, value):
        """Масштаб таймлайна (пикселей в секунду); нижняя прокрутка = масштаб."""
        pps = max(5.0, min(400.0, float(value)))
        self.pixels_per_second = pps
        for attr in ("tline_scale", "tline_scroller"):
            bar = getattr(self, attr, None)
            if bar is not None and bar.value() != int(pps):
                bar.blockSignals(True)
                bar.setValue(int(pps))
                bar.blockSignals(False)
        if hasattr(self, "timeline"):
            self.timeline.updateGeometry()
            self.timeline.update()
        self._update_timeline_geometry()
        self._sync_tline_scroll()

    def _update_timeline_geometry(self):
        """Размер холста таймлайна под весь материал, чтобы прокрутка работала."""
        if not hasattr(self, "timeline"):
            return
        viewport_width = self.timeline_scroll.viewport().width() if hasattr(self, "timeline_scroll") else 0
        viewport_height = self.timeline_scroll.viewport().height() if hasattr(self, "timeline_scroll") else 0
        width = max(viewport_width, self.timeline.content_width())
        height = max(self.timeline.total_height, viewport_height)
        if self.timeline.width() != width or self.timeline.height() != height:
            self.timeline.resize(width, height)
        # Вертикальная прокрутка нужна только если дорожки не помещаются (2 дорожки - не нужна).
        policy = (Qt.ScrollBarPolicy.ScrollBarAsNeeded
                  if self.timeline.total_height > viewport_height
                  else Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        if self.timeline_scroll.verticalScrollBarPolicy() != policy:
            self.timeline_scroll.setVerticalScrollBarPolicy(policy)

    def _sync_tline_scroll(self):
        """Держит ползунок масштаба в соответствии с текущим масштабом."""
        if not hasattr(self, "tline_scroller"):
            return
        bar = self.tline_scroller
        if bar.value() != int(self.pixels_per_second):
            bar.blockSignals(True)
            bar.setValue(int(self.pixels_per_second))
            bar.blockSignals(False)

    def insert_spacer(self, _checked=False, amount=SPACER_SECONDS, at=None):
        """Flowblade Spacer: open blank space; on empty timeline show error."""
        if self.timeline_is_empty():
            self._show_timeline_empty("spacer")
            return False
        self._push_undo()
        amount = max(0.01, _float(amount, SPACER_SECONDS))
        at = self.playhead if at is None else max(0.0, _float(at))
        self._make_space(at, amount, tracks=TRACKS)
        self.save_layout()
        self.timeline.update()
        return True

    def _select_or_active_clip(self) -> Clip | None:
        if self.selected_clip_id:
            for clip in self.clips:
                if clip.id == self.selected_clip_id and clip.kind == "clip":
                    return clip
        return self.clip_at(self.playhead, track="V1") or self.clip_at(self.playhead, track="A1") or (self._real_clips()[0] if self._real_clips() else None)

    def _remove_clip_and_linked(self, clip: Clip):
        ids = {clip.id}
        if clip.linked_id:
            ids.add(clip.linked_id)
            ids.update(c.id for c in self.clips if c.linked_id == clip.linked_id or c.id == clip.linked_id)
        # V1 uses id == linked_id in insert_clip_on_v1_a1; A1 uses separate id
        # with linked_id shared. Remove both sides when either side is selected.
        shared = clip.linked_id or clip.id
        self.clips = [
            c for c in self.clips
            if c.id != clip.id
            and c.id != shared
            and c.linked_id != shared
            and c.linked_id != clip.id
        ] if shared else [c for c in self.clips if c.id != clip.id]

    def track_is_muted(self, track_id: str, kind: str) -> bool:
        """Mute-состояние заголовка трека для видео/аудио."""
        state = self.track_mute_states.get(track_id, "all_on")
        if kind == "video":
            return state in ("video_mute", "all_mute")
        return state in ("audio_mute", "all_mute")

    def _remove_and_shift(self, clip: Clip, shift: bool):
        if clip.kind != "clip":
            return False
        if self.track_locked.get(clip.track, False):
            QMessageBox.information(self, "Track Locked", f"Трек {clip.track} заблокирован (lock в колонке треков).")
            return False
        self._push_undo()
        removed_duration = clip.duration
        removed_position = clip.position
        remove_only_linked_pair = bool(clip.linked_id or clip.kind == "clip")
        _ = remove_only_linked_pair
        shared = clip.linked_id or clip.id
        tracks_to_shift = TRACKS if shared else (clip.track,)

        # Remove linked A1 + V1 counterparts. FlowbladePyQt6 inserts linked
        # audio/video with shared linked_id; remove both on Delete/Lift.
        matching = [
            c for c in self.clips
            if c.id == clip.id
            or (shared and (c.id == shared or c.linked_id == shared))
            or (clip.linked_id and c.id == clip.linked_id)
        ]
        remove_ids = {id(c) for c in matching}
        self.clips = [c for c in self.clips if id(c) not in remove_ids]

        if shift:
            for c in self.clips:
                if c.track in tracks_to_shift and c.position + 1e-6 >= removed_position + removed_duration:
                    c.position = max(0.0, c.position - removed_duration)
                elif c.track in tracks_to_shift and c.position + 1e-6 >= removed_position:
                    c.position = removed_position

        self.save_layout(); self.timeline.update()
        return True

    def delete_spliced_out(self, _checked=False):
        """Delete key: splice out; empty timeline gets `Timeline Is Empty`."""
        if self.timeline_is_empty():
            self._show_timeline_empty("delete")
            return False
        clip = self._select_or_active_clip()
        if clip is None:
            self._show_timeline_empty("delete")
            return False
        return self._remove_and_shift(clip, shift=True)

    def delete_lifted(self, _checked=False):
        """Ctrl+Delete: lift; remove clip without shifting following material."""
        if self.timeline_is_empty():
            self._show_timeline_empty("lift")
            return False
        clip = self._select_or_active_clip()
        if clip is None:
            self._show_timeline_empty("lift")
            return False
        return self._remove_and_shift(clip, shift=False)

    def delete(self, _checked=False):
        return self.delete_spliced_out()

    # ---------- playhead / preview ----------
    def seek(self, seconds: float):
        self.playhead = max(0.0, _float(seconds))
        self._sync_controls()
        if self.playing:
            self._restart_playback_at_playhead()
        self.timeline.update()

    def set_playhead(self, seconds: float):
        self.seek(seconds)

    def clip_at(self, position: float, track="V1") -> Clip | None:
        for clip in sorted(self.clips, key=lambda c: c.position):
            if clip.track != track or clip.kind != "clip":
                continue
            if clip.position - 1e-6 <= position < clip.end - 1e-6:
                return clip
        return None

    def _current_video_clip(self) -> Clip | None:
        return self.clip_at(self.playhead, track="V1")

    def _next_video_clip(self, position: float) -> Clip | None:
        candidates = [
            c for c in self.clips
            if c.track == "V1" and c.kind == "clip" and c.end > position + 1e-6
        ]
        return min(candidates, key=lambda c: max(c.position, position), default=None)

    def _start_clip(self, clip: Clip):
        offset = max(0.0, self.playhead - clip.position) + clip.in_point + clip.audio_sync_offset
        if self.playhead <= clip.position:
            self.playhead = clip.position
            offset = clip.in_point + clip.audio_sync_offset
        source = QUrl.fromLocalFile(clip.path)
        if self.player.source() != source:
            self.player.setSource(source)
        self.player.setPosition(max(0, int(round(offset * 1000.0))))
        self.player.play()
        self._source_clip = clip

    def _start_current_or_next(self):
        clip = self._current_video_clip()
        if clip is None:
            next_clip = self._next_video_clip(self.playhead)
            if next_clip is None:
                self.stop()
                return
            self.playhead = max(self.playhead, next_clip.position)
            clip = next_clip
        self._start_clip(clip)

    def _restart_playback_at_playhead(self):
        self.player.stop(); self.player.setSource(QUrl())
        self._source_clip = None
        self._start_current_or_next()

    def toggle_play(self, _checked=False):
        if self.playing:
            self.playing = False
            self.player.pause()
            self._sync_controls(); return False
        self.playing = True
        self._start_current_or_next()
        self._sync_controls(); return True

    def play(self):
        if not self.playing: self.toggle_play()
        return True

    def pause(self):
        if self.playing: self.toggle_play()
        return True

    def stop(self, _checked=False):
        self.playing = False
        self.player.stop(); self.player.setSource(QUrl())
        self._source_clip = None
        self._sync_controls(); self.timeline.update(); return True

    def _on_player_position_changed(self, ms: int):
        if not self.playing or self._source_clip is None:
            return
        clip = self._source_clip
        # Source position maps to timeline playhead; preserve linked A1 sync.
        timeline_pos = clip.position + (ms / 1000.0) - clip.in_point - clip.audio_sync_offset
        if timeline_pos >= clip.end:
            return
        self.playhead = max(0.0, timeline_pos)
        self._sync_controls(); self.timeline.update()

    def _on_media_status_changed(self, status):
        if not self.playing: return
        if status == QMediaPlayer.MediaStatus.EndOfMedia:
            clip = self._source_clip
            end_pos = clip.end if clip else self.playhead
            self.playhead = max(self.playhead, end_pos)
            self._source_clip = None
            self.player.stop(); self.player.setSource(QUrl())
            self._start_current_or_next()

    def _sync_controls(self):
        if hasattr(self, "play_button"):
            if isinstance(self.play_button, QToolButton):
                self.play_button.setIcon(_icon("play_pause_s" if self.playing else "play_2_s"))
                self.play_button.setText("")
            else:
                self.play_button.setText("Pause" if self.playing else "Play")
        if hasattr(self, "time_label"):
            timecode = _format_tc(self.playhead)
            self.time_label.setText(timecode)
            if hasattr(self, "big_TC"):
                self.big_TC.setText(timecode)
            if hasattr(self, "monitor_tc"):
                self.monitor_tc.setText(timecode)
        if hasattr(self, "tool_label"):
            self.tool_label.setText("Инструмент: " + TOOL_RU.get(self.active_tool, self.active_tool))

        # Keep numeric V1/A1 controls in sync; block signals to avoid recursive saves.
        if hasattr(self, "timeline") and hasattr(self, "v1_width_spin"):
            controls = (
                (self.v1_width_spin, self.timeline.track_widths[0]),
                (self.v1_height_spin, self.timeline.track_heights[0]),
                (self.a1_width_spin, self.timeline.track_widths[1]),
                (self.a1_height_spin, self.timeline.track_heights[1]),
            )
            for spin, value in controls:
                value = max(1, int(value))
                if spin.value() == value:
                    continue
                was_blocked = spin.blockSignals(True)
                spin.setValue(value)
                spin.blockSignals(was_blocked)
        self._update_timeline_geometry()
        self._sync_tline_scroll()

    # ---------- source opening ----------
    def open_video_dialog(self, _checked=False):
        path, _selected = QFileDialog.getOpenFileName(
            self,
            "Открыть видео/аудио/картинку",
            self.last_media_dir,
            "Медиа (*.mp4 *.mkv *.mov *.avi *.webm *.m4v *.mpg *.mpeg *.flv *.wmv *.mp3 *.wav *.ogg *.flac *.aac *.m4a);;Все файлы (*)",
        )
        if not path:
            return None
        return self.open_video(path)

    def open_video(self, path: str, insert=True):
        self._remember_dir(path)
        source = Path(path).expanduser().resolve()
        if not source.exists():
            QMessageBox.information(self, "Файл не найден", f"Не удалось открыть {source}")
            return None
        if source.suffix.lower() not in VIDEO_EXTENSIONS:
            QMessageBox.information(self, "Неподдерживаемый формат", f"Неподдерживаемый тип файла: {source.suffix}")
            return None
        if insert:
            return self.insert_clip_on_v1_a1(str(source))
        return source

    # ---------- rendering ----------
    def render_timeline(self, output_path: str | os.PathLike[str], profile: str = "HD 1080p 30 fps",
                        progress_cb=None) -> Path:
        """Render V1 + A1 + gaps + Spacer to H.264/AAC MP4 with ffmpeg (1080p по умолчанию).

        progress_cb(fraction, elapsed) -> True отменяет рендер.
        """
        width, height, fps = RENDER_PROFILES.get(profile, (1920, 1080, 30))
        if shutil.which("ffmpeg") is None:
            raise RuntimeError("ffmpeg executable not found")
        if self.timeline_is_empty():
            self._show_timeline_empty("render")
            return Path(output_path)

        output = Path(output_path).expanduser().resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        real = [c for c in self.clips if c.kind == "clip"]
        v1 = sorted([c for c in real if c.track == "V1"], key=lambda c: c.position)
        a1 = sorted([c for c in real if c.track == "A1"], key=lambda c: c.position)
        if self.track_is_muted("V1", "video"):
            v1 = []
        if self.track_is_muted("A1", "audio"):
            a1 = []
        audio_clips = a1 or ([c for c in v1 if c.audio] if not self.track_is_muted("V1", "audio") else [])
        total = max([c.end for c in real] or [0.01])
        total = max(0.01, total)

        def trim_duration(c: Clip) -> float:
            duration = max(0.01, float(c.duration))
            if c.out_point is not None:
                duration = min(duration, max(0.01, float(c.out_point) - float(c.in_point)))
            return max(0.01, duration)

        inputs: list[str] = []
        filters: list[str] = []
        labels: list[str] = []
        index = 0
        segments: list[tuple[str, float, Clip | None]] = []
        cursor = 0.0
        for clip in v1:
            start = max(0.0, float(clip.position))
            if start > cursor + 0.01:
                segments.append(("blank", start - cursor, None))
            segments.append(("clip", trim_duration(clip), clip))
            cursor = max(cursor, start + float(clip.duration))
        if not segments:
            segments.append(("blank", total, None))
        current_len = sum(length for _kind, length, _clip in segments)
        if current_len + 0.01 < total:
            segments.append(("blank", total - current_len, None))

        for n, (kind, length, clip) in enumerate(segments):
            src = index; index += 1
            if kind == "blank":
                inputs += ["-f", "lavfi", "-t", f"{length:.6f}", "-i", f"color=black:s={width}x{height}:r={fps}"]
                chain = f"[{src}:v]trim=duration={length:.6f},setpts=PTS-STARTPTS,scale={width}:{height},setsar=1,fps={fps},format=yuv420p[v{n}]"
            else:
                assert clip is not None
                inputs += ["-i", str(Path(clip.path).expanduser().resolve())]
                chain = (
                    f"[{src}:v]trim=start={max(0.0, float(clip.in_point)):.6f}:duration={min(length, trim_duration(clip)):.6f},"
                    f"setpts=PTS-STARTPTS,scale={width}:{height},setsar=1,fps={fps},format=yuv420p"
                    f"[v{n}]"
                )
            filters.append(chain); labels.append(f"[v{n}]")
        filters.append("".join(labels) + f"concat=n={len(labels)}:v=1:a=0[vout]")

        audio_labels: list[str] = []
        for n, clip in enumerate(audio_clips):
            src = index; index += 1
            inputs += ["-i", str(Path(clip.path).expanduser().resolve())]
            delay = int(round(max(0.0, float(clip.position) + float(clip.audio_sync_offset)) * 1000.0))
            filters.append(
                f"[{src}:a]atrim=start={max(0.0, float(clip.in_point)):.6f}:duration={trim_duration(clip):.6f},"
                "asetpts=PTS-STARTPTS,aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
                f"adelay={delay}|{delay}[a{n}]"
            )
            audio_labels.append(f"[a{n}]")

        silence = index; index += 1
        inputs += ["-f", "lavfi", "-t", f"{total:.6f}", "-i", "anullsrc=r=48000:cl=stereo"]
        filters.append(f"[{silence}:a]atrim=duration={total:.6f},asetpts=PTS-STARTPTS[silence]")
        mix_labels = audio_labels + ["[silence]"]
        filters.append("".join(mix_labels) + f"amix=inputs={len(mix_labels)}:normalize=0:dropout_transition=0[aout]")

        command = [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *inputs,
            "-filter_complex", ";".join(filters), "-map", "[vout]", "-map", "[aout]",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
            "-movflags", "+faststart", "-t", f"{total:.6f}", str(output),
        ]
        if progress_cb is None:
            result = subprocess.run(command, check=False, capture_output=True, text=True, timeout=300)
            returncode = result.returncode
            error_text = (result.stderr or result.stdout or "unknown error")
        else:
            # ffmpeg -progress: строки "out_time=HH:MM:SS.micro" в stderr
            cmd = list(command)
            idx = cmd.index("-loglevel") + 2
            cmd[idx:idx] = ["-progress", "pipe:2"]
            started = time.monotonic()
            proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
            tail: list[str] = []
            cancelled = False
            assert proc.stderr is not None
            for line in proc.stderr:
                tail.append(line)
                if len(tail) > 60:
                    tail.pop(0)
                if line.startswith("out_time="):
                    try:
                        hh, mm, ss = line.strip().split("=", 1)[1].split(":")
                        seconds = int(hh) * 3600 + int(mm) * 60 + float(ss)
                        if progress_cb(min(1.0, seconds / max(0.01, total)), time.monotonic() - started):
                            cancelled = True
                            proc.terminate()
                            break
                    except ValueError:
                        pass
            returncode = proc.wait()
            if cancelled:
                raise RuntimeError("Сохранение отменено.")
            progress_cb(1.0, time.monotonic() - started)
            error_text = "".join(tail) or "unknown error"
        if returncode != 0:
            raise RuntimeError("ffmpeg render failed:\n" + error_text)
        if not output.exists():
            raise RuntimeError("ffmpeg reported success but output file was not created")
        return output

    def assemble_project(self, _checked=False):
        """«Сборка»: сохранить весь проект в видео, по умолчанию 1080p MP4."""
        output, _selected = QFileDialog.getSaveFileName(
            self, "Сборка проекта в видео",
            str(Path(self.last_media_dir) / "Flowblade-project-1080p.mp4"),
            "Видео MP4 (*.mp4);;Все файлы (*)",
        )
        if not output:
            return None
        self._remember_dir(output)
        profile = "HD 1080p 30 fps"
        if hasattr(self, "asm_profile"):
            profile = self.asm_profile.currentText() or profile
        progress_dialog = RenderProgressDialog(output, self)
        progress_dialog.show()
        try:
            rendered = self.render_timeline(output, profile=profile,
                                            progress_cb=progress_dialog.update_progress)
            progress_dialog.close()
            QMessageBox.information(self, "Сборка завершена", f"Сохранено ({profile}): {rendered}")
            return rendered
        except Exception as error:
            progress_dialog.close()
            QMessageBox.information(self, "Ошибка сборки", str(error))
            self._last_error = str(error)
            return None

    def _remember_dir(self, path: str | os.PathLike[str]):
        try:
            candidate = Path(path).expanduser()
            directory = candidate if candidate.is_dir() else candidate.parent
            if str(directory):
                self.last_media_dir = str(directory)
        except Exception:
            pass

    def render_output_dialog(self, _checked=False):
        output, _selected = QFileDialog.getSaveFileName(
            self, "Рендер видео", str(Path(self.last_media_dir) / "FlowbladePyQt6-render.mp4"),
            "MP4 video (*.mp4);;All files (*)",
        )
        if not output:
            return None
        self._remember_dir(output)
        progress_dialog = RenderProgressDialog(output, self)
        progress_dialog.show()
        try:
            rendered = self.render_timeline(output, progress_cb=progress_dialog.update_progress)
            progress_dialog.close()
            QMessageBox.information(self, "Рендер завершён", f"Готово: {rendered}")
            return rendered
        except Exception as error:
            progress_dialog.close()
            QMessageBox.information(self, "Ошибка рендера", str(error))
            self._last_error = str(error)
            return None

    def eventFilter(self, obj, event):  # noqa: N802 - Qt API
        if event.type() == QEvent.Type.KeyPress and QApplication.activeWindow() is self:
            focus = QApplication.focusWidget()
            is_text_input = isinstance(focus, (QLineEdit, QPlainTextEdit, QTextEdit, QAbstractSpinBox))
            if not is_text_input:
                key = event.key()
                mods = event.modifiers()
                if key == Qt.Key.Key_Z and mods & Qt.KeyboardModifier.ControlModifier:
                    if mods & Qt.KeyboardModifier.ShiftModifier:
                        self.redo()
                    else:
                        self.undo()
                    event.accept(); return True
                if key == Qt.Key.Key_Y and mods & Qt.KeyboardModifier.ControlModifier:
                    self.redo(); event.accept(); return True
                if key in (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Home, Qt.Key.Key_End):
                    step = 1.0 if mods & Qt.KeyboardModifier.ShiftModifier else 1.0 / FPS
                    if key == Qt.Key.Key_Left:
                        self.seek(max(0.0, self.playhead - step))
                    elif key == Qt.Key.Key_Right:
                        self.seek(self.playhead + step)
                    elif key == Qt.Key.Key_Home:
                        self.seek(0.0)
                    else:
                        self.seek(self.timeline_duration())
                    event.accept()
                    return True
        return super().eventFilter(obj, event)

    def resizeEvent(self, event):  # noqa: N802 - Qt API
        super().resizeEvent(event)
        self._update_timeline_geometry()
        self._sync_tline_scroll()

    # ---------- keyboard ----------
    def keyPressEvent(self, event: QKeyEvent):  # noqa: N802 - Qt API
        key = event.key()
        modifiers = event.modifiers()
        keypad = bool(modifiers & Qt.KeyboardModifier.KeypadModifier)
        shift = bool(modifiers & Qt.KeyboardModifier.ShiftModifier)
        ctrl = bool(modifiers & Qt.KeyboardModifier.ControlModifier)
        alt = bool(modifiers & Qt.KeyboardModifier.AltModifier)
        _ = shift, alt

        if key == Qt.Key.Key_Space:
            self.toggle_play(); event.accept(); return
        if key in (Qt.Key.Key_Left, Qt.Key.Key_Right):
            step = 1.0 if shift else 1.0 / FPS
            self.seek(max(0.0, self.playhead - step) if key == Qt.Key.Key_Left else self.playhead + step)
            event.accept(); return
        if key == Qt.Key.Key_Delete:
            # Delete у вертикальной линии: удалить фрагмент и соединить участки.
            if ctrl:
                self.lift_at_playhead()
            else:
                self.delete_at_playhead(shift=True)
            event.accept(); return
        if key == Qt.Key.Key_F12:
            self.layout_engine.toggle_layout_edit_mode(); event.accept(); return
        if key == Qt.Key.Key_Escape:
            if self.layout_engine.edit_mode:
                self.layout_engine.edit_mode = False
                self.save_layout(); event.accept(); return

        if key == Qt.Key.Key_O and ctrl:
            self.open_video_dialog(); event.accept(); return
        if key == Qt.Key.Key_R and ctrl:
            self.render_output_dialog(); event.accept(); return
        if key in (Qt.Key.Key_Plus, Qt.Key.Key_Equal) and ctrl:
            self.zoom_in(); event.accept(); return
        if key in (Qt.Key.Key_Minus, Qt.Key.Key_Underscore) and ctrl:
            self.zoom_out(); event.accept(); return
        if key == Qt.Key.Key_S and ctrl:
            self.save_layout(); event.accept(); return

        numpad_insert = key == Qt.Key.Key_Insert and (keypad or not modifiers)
        numpad_zero = key == Qt.Key.Key_0 and keypad
        if numpad_zero:
            # Numpad 0 у вертикальной линии: разрез видео и аудиодорожек.
            self.active_tool = "cut"
            self.razor_at_playhead()
            event.accept(); return
        if numpad_insert:
            self.active_tool = "spacer"
            self.insert_spacer()
            event.accept(); return

        number_keys = {
            Qt.Key.Key_1: 1, Qt.Key.Key_2: 2, Qt.Key.Key_3: 3,
            Qt.Key.Key_4: 4, Qt.Key.Key_5: 5, Qt.Key.Key_6: 6,
            Qt.Key.Key_7: 7, Qt.Key.Key_8: 8, Qt.Key.Key_9: 9,
        }
        if keypad and key in number_keys:
            number = number_keys[key]
            self.active_tool = ACTIVE_TOOLS[number - 1] if number <= len(ACTIVE_TOOLS) else f"kp{number}"
            self._sync_controls(); self.save_layout(); event.accept(); return

        super().keyPressEvent(event)


def main(argv=None) -> int:
    args = list(sys.argv if argv is None else argv)
    project_dir = args[1] if len(args) > 1 else os.environ.get("FLOWBLADE_PROJECT_DIR") or str(Path.cwd() / ".flowblade-pyqt6-project")
    app = QApplication([args[0] if args else "FlowbladePyQt6"] + args[2:])
    app.setApplicationName("FlowbladePyQt6"); app.setStyleSheet(FLOWBLADE_QSS)
    icon_path = FLOWBLADE_ICON_DIR / "flowbladeappicon.png"
    if icon_path.exists(): app.setWindowIcon(QIcon(str(icon_path)))
    window = FlowbladePyQt6(project_dir=project_dir); window.setWindowIcon(app.windowIcon()); window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
