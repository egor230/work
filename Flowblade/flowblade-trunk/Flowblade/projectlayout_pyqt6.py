"""Universal per-widget layout persistence for PyQt6 applications.

PyQt6/Qt can provide arbitrary independent QWidget geometry much more directly
than GTK3 when widgets are released from layouts. This module provides:

* F12 layout edit mode / Escape;
* per-widget move, width, height, independent width-only / height-only resize;
* stable recursive widget keys;
* JSON persistence in ``<project_dir>/flowblade-layout-pyqt6.json``;
* restore-on-start + save-on-change / ``save()``.

Controls in layout edit mode::

    left drag                       move
    right drag / Shift+left drag    width + height
    Ctrl + resize drag              width only
    Alt + resize drag               height only

``release_layout`` removes widgets from their current ``QLayout``. Qt-internal
widgets, custom-painted internals, hidden widgets, external windows and widgets
owned by composite Qt controls may still impose their own constraints; this
module cannot override a custom ``paintEvent`` or a container that recreates its
children. It is intended for an application written against PyQt6, **not** as a
drop-in replacement for Flowblade's GTK3 module.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from PyQt6.QtCore import QEvent, QObject, Qt
from PyQt6.QtGui import QKeyEvent, QMouseEvent
from PyQt6.QtWidgets import (
    QApplication,
    QLayout,
    QMainWindow,
    QScrollArea,
    QTabWidget,
    QWidget,
)

LAYOUT_EDIT_TOGGLE_KEY = Qt.Key.Key_F12
ESCAPE_KEY = Qt.Key.Key_Escape
FORMAT = "flowblade-universal-layout-pyqt6-v1"
DEFAULT_JSON_NAME = "flowblade-layout-pyqt6.json"


def _children(widget: QWidget) -> list[QWidget]:
    return [child for child in widget.children() if isinstance(child, QWidget)]


def _widget_name(widget: QWidget) -> str:
    return type(widget).__name__


def _iter_widgets(root: QWidget, key: str | None = None, visited=None):
    """Yield every QWidget in a stable pre-order traversal.

    Keys are cached on each widget in ``_flowblade_layout_key`` and are not
    renamed after they are assigned.
    """
    if root is None:
        return

    if visited is None:
        visited = set()

    identity = id(root)
    if identity in visited:
        return
    visited.add(identity)

    if key is None:
        key = _widget_name(root) + "[0]"

    existing_key = getattr(root, "_flowblade_layout_key", None)
    if existing_key:
        key = existing_key
    else:
        try:
            root._flowblade_layout_key = key
        except Exception:
            pass

    yield root

    # Count same-type siblings separately for each parent, just like a stable
    # generated Qt hierarchy key. Existing cached keys always win.
    type_counts: dict[str, int] = {}
    for child in _children(root):
        child_type = _widget_name(child)
        index = type_counts.get(child_type, 0)
        type_counts[child_type] = index + 1
        child_key = key + "/" + child_type + "[" + str(index) + "]"
        yield from _iter_widgets(child, child_key, visited)


def _widget_path(widget: QWidget) -> str:
    existing_key = getattr(widget, "_flowblade_layout_key", None)
    if existing_key:
        return existing_key
    return _widget_name(widget) + "[unvisited]"


def _json_safe(value: Any):
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    return str(value)


def _write_json_layout(path: Path, layout: dict[str, Any]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(path.name + ".tmp")
    with tmp_path.open("w", encoding="utf-8") as file:
        json.dump(_json_safe(layout), file, ensure_ascii=False, indent=2, sort_keys=True)
        file.write("\n")
    os.replace(tmp_path, path)
    return path


def _read_json_layout(path: Path) -> dict[str, Any]:
    try:
        raw = path.read_text(encoding="utf-8")
        loaded = json.loads(raw)
        return loaded if isinstance(loaded, dict) else {}
    except Exception:
        return {}


def _release_layout(widget: QWidget) -> bool:
    """Take ``widget`` out of parent layout, preserving it and its position."""
    parent = widget.parentWidget()
    if parent is None:
        return False

    original_pos = widget.pos()
    original_size = widget.size()
    parent_layout = parent.layout()

    if parent_layout is not None:
        try:
            parent_layout.removeWidget(widget)
        except Exception:
            pass

    if isinstance(parent, QTabWidget):
        try:
            index = parent.indexOf(widget)
            if index >= 0:
                parent.removeTab(index)
                widget.setParent(parent)
        except Exception:
            pass
    elif isinstance(parent, QScrollArea):
        try:
            if parent.widget() is widget:
                parent.takeWidget()
                widget.setParent(parent)
        except Exception:
            pass
    elif isinstance(parent, QMainWindow):
        try:
            if parent.centralWidget() is widget:
                parent.takeCentralWidget()
                widget.setParent(parent)
        except Exception:
            pass

    # Removing from a layout doesn't itself undo layout-set geometry.
    try:
        widget.move(original_pos)
        widget.resize(original_size)
    except Exception:
        pass

    try:
        widget.setMinimumSize(1, 1)
        widget.setMaximumSize(16_777_215, 16_777_215)
    except Exception:
        pass
    try:
        widget.show()
    except Exception:
        pass
    return True


def _set_independent_geometry(widget: QWidget, x: int, y: int, width: int, height: int):
    width = max(1, int(round(width)))
    height = max(1, int(round(height)))
    x = max(0, int(round(x)))
    y = max(0, int(round(y)))
    try:
        widget.setMinimumSize(1, 1)
        widget.setMaximumSize(16_777_215, 16_777_215)
    except Exception:
        pass
    widget.move(x, y)
    widget.resize(width, height)


def _widget_state(widget: QWidget) -> dict[str, Any]:
    geometry = widget.geometry()
    return {
        "key": _widget_path(widget),
        "type": _widget_name(widget),
        "geometry_edited": bool(getattr(widget, "_flowblade_geometry_edited", False)),
        "x": int(geometry.x()),
        "y": int(geometry.y()),
        "width": int(geometry.width()),
        "height": int(geometry.height()),
    }


def _event_root_xy(event: QMouseEvent) -> tuple[int, int]:
    pos = event.globalPosition()
    return int(round(pos.x())), int(round(pos.y()))


def _event_modifiers(event: QMouseEvent) -> Qt.KeyboardModifier:
    return event.modifiers()


class UniversalPyQt6Layout(QObject):
    """Recursive universal layout editor + JSON persistence for a Qt root."""

    def __init__(self, root: QWidget, project_dir: str | os.PathLike[str], json_name=DEFAULT_JSON_NAME):
        super().__init__(root)
        self.root = root
        self.project_dir = Path(project_dir).expanduser().resolve()
        self.json_path = self.project_dir / json_name
        self.edit_mode = False
        self.active_drag: dict[str, Any] | None = None
        self._install_recursive(root)
        try:
            root.setMinimumSize(1, 1)
        except Exception:
            pass
        self.restore()

    # ---------- event interception ----------
    def _install_recursive(self, widget: QWidget):
        widget.installEventFilter(self)
        for child in _children(widget):
            self._install_recursive(child)

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:  # noqa: N802 - Qt API
        if isinstance(event, QKeyEvent) and event.type() == QEvent.Type.KeyPress:
            key = event.key()
            if key == LAYOUT_EDIT_TOGGLE_KEY:
                self.toggle_layout_edit_mode()
                return True
            if key == ESCAPE_KEY and self.edit_mode:
                self.edit_mode = False
                self.active_drag = None
                self.save()
                return True

        if not self.edit_mode or not isinstance(obj, QWidget):
            return False

        if event.type() == QEvent.Type.MouseButtonPress:
            return self._on_button_press(obj, event)
        if event.type() == QEvent.Type.MouseMove:
            return self._on_motion(obj, event)
        if event.type() == QEvent.Type.MouseButtonRelease:
            return self._on_button_release(obj, event)

        return False

    def _on_button_press(self, widget: QWidget, event: QMouseEvent) -> bool:
        button = event.button()
        if button not in (Qt.MouseButton.LeftButton, Qt.MouseButton.RightButton):
            return True

        _release_layout(widget)
        self._install_recursive(widget)

        mode = "move"
        modifiers = _event_modifiers(event)
        if button == Qt.MouseButton.RightButton or (
            modifiers & Qt.KeyboardModifier.ShiftModifier
        ):
            mode = "resize"
            if modifiers & Qt.KeyboardModifier.ControlModifier:
                mode = "resize_width"
            elif modifiers & Qt.KeyboardModifier.AltModifier:
                mode = "resize_height"

        root_x, root_y = _event_root_xy(event)
        geometry = widget.geometry()
        self.active_drag = {
            "widget": widget,
            "mode": mode,
            "root_x": root_x,
            "root_y": root_y,
            "x": geometry.x(),
            "y": geometry.y(),
            "width": geometry.width(),
            "height": geometry.height(),
        }
        return True

    def _on_motion(self, widget: QWidget, event: QMouseEvent) -> bool:
        if self.active_drag is None or self.active_drag.get("widget") is not widget:
            return True

        root_x, root_y = _event_root_xy(event)
        delta_x = root_x - self.active_drag["root_x"]
        delta_y = root_y - self.active_drag["root_y"]
        if delta_x == 0 and delta_y == 0:
            return True

        widget._flowblade_geometry_edited = True
        mode = self.active_drag["mode"]
        start_x = self.active_drag["x"]
        start_y = self.active_drag["y"]
        start_width = self.active_drag["width"]
        start_height = self.active_drag["height"]

        if mode == "move":
            _set_independent_geometry(
                widget,
                start_x + delta_x,
                start_y + delta_y,
                start_width,
                start_height,
            )
        elif mode == "resize_width":
            _set_independent_geometry(
                widget, start_x, start_y, start_width + delta_x, start_height
            )
        elif mode == "resize_height":
            _set_independent_geometry(
                widget, start_x, start_y, start_width, start_height + delta_y
            )
        else:
            _set_independent_geometry(
                widget,
                start_x,
                start_y,
                start_width + delta_x,
                start_height + delta_y,
            )

        widget.update()
        return True

    def _on_button_release(self, widget: QWidget, event: QMouseEvent) -> bool:
        if self.active_drag is not None and self.active_drag.get("widget") is widget:
            self.active_drag = None
            self.save()
        return True

    def toggle_layout_edit_mode(self, root: QWidget | None = None):
        self.edit_mode = not self.edit_mode
        self.active_drag = None
        if self.edit_mode:
            self._install_recursive(root or self.root)
            # Do not tear every widget out of every layout just by enabling
            # edit mode. `_on_button_press` releases the specific widget the
            # user actually moves/resizes, preserving normal rendering until
            # then. Qt-internals can reject re-parenting; `_release_layout`
            # fails safe rather than destroying the whole app layout.
        else:
            self.save()

    # ---------- persistence ----------
    def save(self, path: str | os.PathLike[str] | None = None) -> Path:
        target = Path(path).expanduser().resolve() if path else self.json_path
        widgets: dict[str, Any] = {}
        for widget in _iter_widgets(self.root):
            state = _widget_state(widget)
            widgets[state["key"]] = state
        layout = {
            "format": FORMAT,
            "widgets": widgets,
            "window": _widget_state(self.root) if isinstance(self.root, QWidget) else {},
            "project_dir": str(self.project_dir),
            "json_path": str(target),
            "single_window": True,
        }
        return _write_json_layout(target, layout)

    def restore(self, path: str | os.PathLike[str] | None = None) -> bool:
        target = Path(path).expanduser().resolve() if path else self.json_path
        loaded = _read_json_layout(target)
        saved_widgets = loaded.get("widgets") or {}
        if not isinstance(saved_widgets, dict):
            return False

        # Build references first; mutate only the cached list afterwards.
        path_to_widget = {_widget_path(widget): widget for widget in _iter_widgets(self.root)}

        restored_any = False
        for key, state in saved_widgets.items():
            if not isinstance(state, dict) or not state.get("geometry_edited", False):
                continue
            widget = path_to_widget.get(key)
            if widget is None:
                continue

            if widget is not self.root:
                _release_layout(widget)
            try:
                widget._flowblade_geometry_edited = True
            except Exception:
                pass

            width = int(state.get("width") or widget.width() or 1)
            height = int(state.get("height") or widget.height() or 1)
            x = int(state.get("x") or 0)
            y = int(state.get("y") or 0)
            _set_independent_geometry(widget, x, y, width, height)
            restored_any = True

        if isinstance(self.root, QWidget):
            root_state = saved_widgets.get(_widget_path(self.root), {})
            if isinstance(root_state, dict) and root_state.get("geometry_edited", False):
                width = int(root_state.get("width") or self.root.width() or 1)
                height = int(root_state.get("height") or self.root.height() or 1)
                self.root.resize(max(1, width), max(1, height))
                self.root.move(int(root_state.get("x") or 0), int(root_state.get("y") or 0))
                restored_any = True

        return restored_any


def install_universal_layout(root: QWidget, project_dir: str | os.PathLike[str], json_name=DEFAULT_JSON_NAME):
    """Attach ``UniversalPyQt6Layout`` to ``root`` and return the controller."""
    return UniversalPyQt6Layout(root=root, project_dir=project_dir, json_name=json_name)


def run_demo() -> int:
    """Small Qt app only when this file is executed explicitly; not Flowblade."""
    app = QApplication([])
    window = QMainWindow()
    window.setWindowTitle("UniversalPyQt6Layout")
    root = QWidget()
    window.setCentralWidget(root)
    layout = UniversalPyQt6Layout(root=root, project_dir=Path.cwd() / ".flowblade-pyqt6-layout")
    _ = layout
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(run_demo())
