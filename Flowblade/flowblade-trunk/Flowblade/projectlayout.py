"""
Project-local persistent layout state for Flowblade.

Flowblade already saves panel placement, main paned positions, several panel
widths and window size. This module adds a recursive snapshot of layout state
for Gtk.Paned, Gtk.Notebook, Gtk.Box packing, widget alignment / expansion /
margins, window size / position, and per-track heights. State is stored in
`editorpersistance.prefs`, which project-local `flowblade.sh` places under
`Flowblade/.flowblade-profile`.
"""
from gi.repository import Gdk, Gtk

import json
import os

import appconsts
import editorpersistance
import editorstate
import gui
import tlinewidgets
import updater

PREF_KEY = "flowblade_layout"


def _children(widget):
    widget_type = type(widget).__name__

    # Never query GTK children on widgets that cannot contain children.
    # On real X11, asking some Flowblade widgets for children can crash inside
    # GTK rather than raising a Python exception.
    if widget_type in ("Label", "Image", "CairoDrawableArea2"):
        return []
    if not isinstance(widget, Gtk.Container):
        return []

    try:
        return list(widget.get_children())
    except Exception:
        return []


def _widget_name(widget):
    # Safe key component; avoid GTK name query while diagnosing invalid trees.
    return type(widget).__name__


def _widget_path(widget):
    """Return stable generated key without querying GTK parents/names."""
    existing_key = getattr(widget, "_flowblade_layout_key", None)
    if existing_key:
        return existing_key
    return type(widget).__name__ + "[unvisited]"


def _iter_widgets(root, key=None, visited=None):
    """Traverse Flowblade GTK tree safely without renaming existing widgets.

    Generated single-child Gtk.Fixed wrappers are transparent for key
    numbering so wrapping one widget does not renumber its siblings.
    """
    if root == None:
        return

    # A generated FlowCell is an implementation detail: never expose it as a
    # layout element and never let it renumber its child. The wrapped widget
    # keeps the key it already had before it was wrapped.
    if (getattr(root, "_flowblade_generated_cell", False)
            and len(_children(root)) == 1):
        yield from _iter_widgets(_children(root)[0], key, visited)
        return

    if visited == None:
        visited = set()

    widget_id = id(root)
    if widget_id in visited:
        return
    visited.add(widget_id)

    if key == None:
        key = type(root).__name__ + "[0]"

    existing_key = getattr(root, "_flowblade_layout_key", None)
    if existing_key:
        key = existing_key
    else:
        try:
            root._flowblade_layout_key = key
        except Exception:
            pass

    yield root

    logical_index = 0
    for child in _children(root):
        if (getattr(child, "_flowblade_generated_fixed", False)
                and len(_children(child)) == 1):
            wrapper_key = key + "/Fixed[wrap]"
            wrapper_existing = getattr(child, "_flowblade_layout_key", None)
            if wrapper_existing:
                wrapper_key = wrapper_existing
            else:
                try:
                    child._flowblade_layout_key = wrapper_key
                except Exception:
                    pass
            yield child

            for grandchild in _children(child):
                child_key = (key + "/" + type(grandchild).__name__
                             + "[" + str(logical_index) + "]")
                yield from _iter_widgets(grandchild, child_key, visited)
                logical_index += 1
            continue

        child_key = key + "/" + type(child).__name__ + "[" + str(logical_index) + "]"
        yield from _iter_widgets(child, child_key, visited)
        logical_index += 1


def _normalize_generated_fixed_key(key):
    """Map legacy keys containing generated Gtk.Fixed back to original keys."""
    if not isinstance(key, str):
        return key

    import re
    previous = None
    normalized = key
    pattern = r"/Fixed\[(\d+)\]/([A-Za-z0-9_]+)\[0\]"
    while previous != normalized:
        previous = normalized
        normalized = re.sub(pattern, r"/\2[\1]", normalized)
    return normalized


def _layout_owner(widget):
    """Return the widget that owns the layout x/y for this widget.

    A widget that was resized is wrapped in a generated FlowCell, and the
    FlowCell (not the widget) holds the position inside Gtk.Fixed.
    """
    try:
        parent = widget.get_parent()
    except Exception:
        parent = None
    if (isinstance(parent, FlowCell)
            and getattr(parent, "_flowblade_generated_cell", False)):
        return parent
    return widget


def _child_position_in_parent(child, parent):
    """Position of ``child`` inside ``parent`` in GTK3 coordinate space."""
    try:
        position = child.translate_coordinates(parent, 0, 0)
        if position is not None:
            return int(position[0]), int(position[1])
    except Exception:
        pass
    return (int(getattr(child, "_flowblade_layout_x", 0) or 0),
            int(getattr(child, "_flowblade_layout_y", 0) or 0))


def _widget_position(widget):
    """Return current parent-relative x/y where GTK can provide it."""
    owner = _layout_owner(widget)
    parent = owner.get_parent()
    x = int(getattr(owner, "_flowblade_layout_x", 0) or 0)
    y = int(getattr(owner, "_flowblade_layout_y", 0) or 0)

    if isinstance(parent, Gtk.Fixed):
        x, y = _child_position_in_parent(owner, parent)
    elif parent != None:
        try:
            translated = owner.translate_coordinates(parent, 0, 0)
            if translated != None:
                x = int(translated[0])
                y = int(translated[1])
        except Exception:
            pass

    return x, y


def _json_safe(value):
    if value == None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    return str(value)


def _project_dir():
    project_dir = os.environ.get("FLOWBLADE_PROJECT_DIR") or os.environ.get("FLOWBLADE_ROOT") or os.getcwd()
    return os.path.abspath(os.path.expanduser(project_dir))


def _json_layout_path():
    explicit = os.environ.get("FLOWBLADE_LAYOUT_JSON") or os.environ.get("FLOWBLADE_LAYOUT_FILE")
    if explicit:
        return os.path.abspath(os.path.expanduser(explicit))
    return os.path.join(_project_dir(), "flowblade-layout.json")


def _read_json_layout():
    path = _json_layout_path()
    try:
        with open(path, "r", encoding="utf-8") as file:
            raw = file.read()
        loaded = json.loads(raw)
        return loaded if isinstance(loaded, dict) else {}
    except Exception:
        return {}


def _write_json_layout(layout):
    path = _json_layout_path()
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)

    safe_layout = _json_safe(layout)
    tmp_path = path + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as file:
        json.dump(safe_layout, file, ensure_ascii=False, indent=2, sort_keys=True)
        file.write("\n")
    os.replace(tmp_path, path)
    return path


def _widget_state(widget):
    key = _widget_path(widget)
    x, y = _widget_position(widget)
    allocated_width = 0
    allocated_height = 0
    request_width = -1
    request_height = -1

    try:
        allocated_width = int(widget.get_allocated_width())
        allocated_height = int(widget.get_allocated_height())
    except Exception:
        pass

    try:
        request_width, request_height = widget.get_size_request()
    except Exception:
        pass

    geometry_edited = bool(getattr(widget, "_flowblade_geometry_edited", False))

    width = int(getattr(widget, "_flowblade_layout_width", 0) or allocated_width or request_width or 0)
    height = int(getattr(widget, "_flowblade_layout_height", 0) or allocated_height or request_height or 0)

    state = {
        "key": key,
        "type": type(widget).__name__,
        "name": _widget_name(widget),
        "css_name": widget.get_css_name() if hasattr(widget, "get_css_name") else type(widget).__name__,
        "geometry_edited": geometry_edited,
        "x": x,
        "y": y,
        "width": width,
        "height": height,
        "allocated_width": allocated_width,
        "allocated_height": allocated_height,
        "size_request_width": int(request_width),
        "size_request_height": int(request_height),
        "size_request": {"width": int(request_width), "height": int(request_height)},
    }

    for prop, getter in (
        ("margin_top", widget.get_margin_top),
        ("margin_bottom", widget.get_margin_bottom),
        ("margin_start", widget.get_margin_start),
        ("margin_end", widget.get_margin_end),
        ("opacity", widget.get_opacity),
    ):
        try:
            state[prop] = getter()
        except Exception:
            pass

    for prop, getter in (
        ("halign", widget.get_halign),
        ("valign", widget.get_valign),
        ("hexpand", widget.get_hexpand),
        ("vexpand", widget.get_vexpand),
    ):
        try:
            value = getter()
            state[prop] = int(value) if prop in ("halign", "valign") else bool(value)
        except Exception:
            pass

    for prop, getter in (
        ("visible", widget.get_visible),
        ("sensitive", widget.get_sensitive),
        ("can_focus", widget.get_can_focus),
    ):
        try:
            state[prop] = bool(getter())
        except Exception:
            pass

    if isinstance(widget, Gtk.Label):
        try:
            state["label"] = widget.get_label()
        except Exception:
            pass
    if isinstance(widget, Gtk.Button):
        try:
            state["button_label"] = widget.get_label()
        except Exception:
            pass
    if isinstance(widget, Gtk.Window):
        try:
            state["title"] = widget.get_title()
        except Exception:
            pass

    return state


class FlowCell(Gtk.Bin):
    """Single-child container that force-allocates its child to an exact size.

    A plain ``Gtk.Widget.set_size_request()`` can only *increase* a widget's
    minimum size: GTK still allocates at least the natural minimum of e.g. a
    Gtk.Button or Gtk.Label. This cell overrides both the preferred size and
    the allocation, so the child can be shrunk below its natural minimum and
    grown again, independently in width and height.
    """

    def __init__(self, child=None):
        Gtk.Bin.__init__(self)
        self._exact_width = 1
        self._exact_height = 1
        if child is not None:
            self.add(child)

    def set_exact_size(self, width, height):
        try:
            width = max(1, int(round(float(width))))
            height = max(1, int(round(float(height))))
        except Exception:
            return
        self._exact_width = width
        self._exact_height = height
        self.queue_resize()

    def do_get_preferred_width(self):
        return self._exact_width, self._exact_width

    def do_get_preferred_height(self):
        return self._exact_height, self._exact_height

    def do_get_preferred_width_for_height(self, height):
        return self._exact_width, self._exact_width

    def do_get_preferred_height_for_width(self, width):
        return self._exact_height, self._exact_height

    def do_size_allocate(self, allocation):
        if getattr(self, "_flowcell_in_allocate", False):
            return
        self._flowcell_in_allocate = True
        try:
            self.set_allocation(allocation)
            child = self.get_child()
            if child is None or not child.get_visible():
                return
            child_allocation = Gdk.Rectangle()
            child_allocation.x = 0
            child_allocation.y = 0
            # When the cell is placed in a container that gives it more space than
            # the requested size (a filling Gtk.Bin such as EventBox), keep the
            # child at the requested size instead of stretching it back to fill.
            child_allocation.width = max(1, min(int(allocation.width), self._exact_width))
            child_allocation.height = max(1, min(int(allocation.height), self._exact_height))
            child.size_allocate(child_allocation)
        finally:
            self._flowcell_in_allocate = False


def _replace_in_parent(parent, widget, cell):
    """Put ``cell`` where ``widget`` was in ``parent``, preserving placement."""
    try:
        if isinstance(parent, Gtk.Fixed):
            pos_x, pos_y = _child_position_in_parent(widget, parent)
            parent.remove(widget)
            parent.put(cell, int(pos_x), int(pos_y))
            return True

        if isinstance(parent, Gtk.Box):
            try:
                expand, fill, padding, pack_type = parent.query_child_packing(widget)
            except Exception:
                expand, fill, padding, pack_type = True, True, 0, Gtk.PackType.START
            try:
                order = _children(parent).index(widget)
            except Exception:
                order = -1
            parent.remove(widget)
            if pack_type == Gtk.PackType.END:
                parent.pack_end(cell, bool(expand), bool(fill), int(padding))
            else:
                parent.pack_start(cell, bool(expand), bool(fill), int(padding))
            if order >= 0:
                try:
                    parent.reorder_child(cell, order)
                except Exception:
                    pass
            return True

        if isinstance(parent, Gtk.Paned):
            if parent.get_child1() is widget:
                parent.remove(widget)
                parent.add1(cell)
                return True
            if parent.get_child2() is widget:
                parent.remove(widget)
                parent.add2(cell)
                return True
            return False

        if isinstance(parent, Gtk.Notebook):
            page = parent.page_num(widget)
            if page < 0:
                return False
            label = None
            try:
                label = parent.get_tab_label(widget)
            except Exception:
                label = None
            label_text = None
            try:
                label_text = parent.get_tab_label_text(widget)
            except Exception:
                label_text = None
            parent.remove_page(page)
            parent.insert_page(cell, label, page)
            if label is None and label_text:
                try:
                    parent.set_tab_label_text(cell, label_text)
                except Exception:
                    pass
            return True

        if isinstance(parent, Gtk.Stack):
            try:
                name = parent.get_child_name(widget)
            except Exception:
                name = None
            parent.remove(widget)
            if name:
                parent.add_named(cell, name)
            else:
                parent.add(cell)
            return True

        if isinstance(parent, Gtk.Overlay):
            if parent.get_child() is widget:
                parent.remove(widget)
                parent.add(cell)
            else:
                parent.remove(widget)
                parent.add_overlay(cell)
            return True

        if isinstance(parent, Gtk.Grid):
            values = {}
            for prop in ("left-attach", "top-attach", "width", "height"):
                try:
                    values[prop] = int(parent.child_get_property(widget, prop))
                except Exception:
                    values[prop] = 0
            parent.remove(widget)
            parent.attach(
                cell,
                values["left-attach"],
                values["top-attach"],
                max(1, values["width"]),
                max(1, values["height"]),
            )
            return True

        if isinstance(parent, Gtk.Frame):
            label = None
            try:
                label = parent.get_label()
            except Exception:
                label = None
            parent.remove(widget)
            parent.add(cell)
            if label is not None:
                try:
                    parent.set_label(label)
                except Exception:
                    pass
            return True

        if isinstance(parent, Gtk.ScrolledWindow):
            parent.remove(widget)
            parent.add(cell)
            return True

        if isinstance(parent, Gtk.Button):
            parent.remove(widget)
            parent.add(cell)
            return True

        # Last resort for other single-or-multi-child Gtk.Containers.
        if isinstance(parent, Gtk.Container):
            parent.remove(widget)
            parent.add(cell)
            return True
    except Exception as error:
        print("Flowblade layout wrap failed:", error)
    return False


def _ensure_size_cell(widget, width=None, height=None):
    """Wrap ``widget`` in a FlowCell so it can be allocated an exact size.

    Returns the cell, or None when the widget is a top-level window or cannot
    be reparented (the caller then falls back to ``set_size_request``).
    """
    if widget == None or isinstance(widget, Gtk.Window):
        return None
    try:
        parent = widget.get_parent()
    except Exception:
        parent = None
    if parent == None:
        return None

    if (isinstance(parent, FlowCell)
            and getattr(parent, "_flowblade_generated_cell", False)):
        if width is not None and height is not None:
            parent.set_exact_size(width, height)
        return parent

    try:
        current_width = max(1, int(widget.get_allocated_width()))
    except Exception:
        current_width = 1
    try:
        current_height = max(1, int(widget.get_allocated_height()))
    except Exception:
        current_height = 1

    cell = FlowCell()
    cell._flowblade_generated_cell = True
    if not _replace_in_parent(parent, widget, cell):
        return None
    try:
        cell.add(widget)
    except Exception as error:
        print("Flowblade layout cell add failed:", error)
        return None
    cell.set_exact_size(current_width if width is None else width,
                        current_height if height is None else height)
    try:
        cell.show()
    except Exception:
        pass
    try:
        widget.show()
    except Exception:
        pass
    return cell


def _refresh_generated_fixed_size(fixed):
    """Make a generated Gtk.Fixed track the extents of its children."""
    if fixed == None or not getattr(fixed, "_flowblade_generated_fixed", False):
        return
    needed_width = 1
    needed_height = 1
    for child in _children(fixed):
        pos_x, pos_y = _child_position_in_parent(child, fixed)
        try:
            child_width = max(1, int(child.get_preferred_width().natural))
            child_height = max(1, int(child.get_preferred_height().natural))
        except Exception:
            continue
        needed_width = max(needed_width, int(pos_x) + child_width)
        needed_height = max(needed_height, int(pos_y) + child_height)
    try:
        fixed.set_size_request(needed_width, needed_height)
    except Exception:
        pass


def _set_widget_size(widget, width, height):
    """Set an exact width/height, force-allocating through a FlowCell if possible."""
    try:
        width = max(1, int(round(float(width))))
        height = max(1, int(round(float(height))))
    except Exception:
        return

    widget._flowblade_layout_width = width
    widget._flowblade_layout_height = height
    if isinstance(widget, Gtk.Window):
        try:
            widget.resize(width, height)
        except Exception:
            pass
        return

    cell = _ensure_size_cell(widget, width, height)
    if cell is not None:
        cell.set_exact_size(width, height)
        _refresh_generated_fixed_size(cell.get_parent())
        try:
            cell.queue_resize()
            widget.queue_resize()
        except Exception:
            pass
        return

    # Fallback only when the widget cannot be reparented into FlowCell.
    # set_size_request can grow, and shrink when GTK already allows it, but it
    # cannot force natural-minimum shrinking on arbitrary containers.
    try:
        widget.set_size_request(width, height)
    except Exception:
        pass


def _set_widget_position(widget, x, y):
    """Move widget. Gtk.Fixed supports true absolute positioning; other containers get margins/reorder fallback."""
    try:
        x = int(round(float(x)))
        y = int(round(float(y)))
    except Exception:
        return

    owner = _layout_owner(widget)
    owner._flowblade_layout_x = x
    owner._flowblade_layout_y = y
    x = max(0, x)
    y = max(0, y)

    parent = owner.get_parent()
    if isinstance(owner, Gtk.Window):
        try:
            owner.move(x, y)
        except Exception:
            pass
    elif isinstance(parent, Gtk.Fixed):
        try:
            parent.move(owner, x, y)
            _refresh_generated_fixed_size(parent)
        except Exception:
            pass
    else:
        # Best-effort movement inside regular Gtk.Box / Gtk.Grid containers.
        try:
            owner.set_margin_start(x)
            owner.set_margin_top(y)
        except Exception:
            pass


def _apply_geometry(widget, state):
    if not isinstance(state, dict):
        return

    # Only apply saved geometry for widgets that were actually resized or
    # moved by the user; untouched widgets keep native Flowblade layout.
    if not state.get("geometry_edited", False):
        return

    width = state.get("width") or 0
    height = state.get("height") or 0
    if width > 0 or height > 0:
        try:
            current_width = max(1, int(widget.get_allocated_width()))
        except Exception:
            current_width = int(getattr(widget, "_flowblade_layout_width", 1) or 1)
        try:
            current_height = max(1, int(widget.get_allocated_height()))
        except Exception:
            current_height = int(getattr(widget, "_flowblade_layout_height", 1) or 1)

        target_width = int(width) if width > 0 else current_width
        target_height = int(height) if height > 0 else current_height
        _set_widget_size(widget, target_width, target_height)

    if "x" in state or "y" in state:
        _set_widget_position(widget, state.get("x", 0) or 0, state.get("y", 0) or 0)


def _restore_widget_state(widget, state):
    # Only widgets that the user actually moved or resized are touched.
    # Applying margins / alignment to every widget would override Flowblade's
    # own layout and can invalidate container internals during startup.
    if not state.get("geometry_edited", False):
        return

    # Keep the edited flag on the live widget so the next save() records it.
    try:
        widget._flowblade_geometry_edited = True
    except Exception:
        pass

    for prop, setter in (
        ("margin_top", widget.set_margin_top),
        ("margin_bottom", widget.set_margin_bottom),
        ("margin_start", widget.set_margin_start),
        ("margin_end", widget.set_margin_end),
    ):
        if prop in state:
            try:
                setter(int(state[prop]))
            except Exception:
                pass

    for prop, setter in (
        ("halign", widget.set_halign),
        ("valign", widget.set_valign),
    ):
        if prop in state:
            try:
                setter(Gtk.Align(int(state[prop])))
            except Exception:
                pass

    for prop, setter in (
        ("hexpand", widget.set_hexpand),
        ("vexpand", widget.set_vexpand),
    ):
        if prop in state:
            try:
                setter(bool(state[prop]))
            except Exception:
                pass

    if "opacity" in state:
        try:
            widget.set_opacity(float(state["opacity"]))
        except Exception:
            pass

    if isinstance(widget.get_parent(), Gtk.Box):
        _ensure_arbitrary_widget(widget)

    _apply_geometry(widget, state)


def _packing_owner(widget):
    """Return the widget actually packed in its parent (the FlowCell if wrapped)."""
    try:
        parent = widget.get_parent()
    except Exception:
        parent = None
    if (isinstance(parent, FlowCell)
            and getattr(parent, "_flowblade_generated_cell", False)):
        return parent
    return widget


def _box_child_states(box):
    children = []
    for child in _children(box):
        try:
            expand, fill, padding, pack_type = box.query_child_packing(child)
            path = _widget_path(child)
            if getattr(child, "_flowblade_generated_cell", False):
                inner = _children(child)
                if inner:
                    path = _widget_path(inner[0])
            children.append({
                "path": path,
                "expand": bool(expand),
                "fill": bool(fill),
                "padding": int(padding),
                "pack_type": int(pack_type),
            })
        except Exception:
            continue
    return children


def _restore_box_child_states(box, saved_children, path_to_child):
    for saved in saved_children:
        child = path_to_child.get(saved.get("path"))
        if child == None:
            continue
        try:
            owner = _packing_owner(child)
            pack_type = Gtk.PackType(int(saved.get("pack_type", 0)))
            box.set_child_packing(
                owner,
                bool(saved.get("expand", True)),
                bool(saved.get("fill", True)),
                int(saved.get("padding", 0)),
                pack_type,
            )
        except Exception:
            pass


def _window_state(window):
    try:
        width, height = window.get_size()
    except Exception:
        width, height = 0, 0

    try:
        x, y = window.get_position()
    except Exception:
        x, y = 0, 0

    try:
        maximized = bool(window.is_maximized())
    except Exception:
        maximized = False

    try:
        resizable = bool(window.get_resizable())
    except Exception:
        resizable = True

    return {
        "width": int(width),
        "height": int(height),
        "x": int(x),
        "y": int(y),
        "maximized": maximized,
        "resizable": resizable,
    }


def _restore_window_state(window, state):
    if not state:
        return

    try:
        window.set_resizable(True)
    except Exception:
        pass

    width = int(state.get("width", 0) or 0)
    height = int(state.get("height", 0) or 0)
    if width > 0 and height > 0:
        try:
            window.resize(width, height)
        except Exception:
            pass

    x = int(state.get("x", 0) or 0)
    y = int(state.get("y", 0) or 0)
    if x != 0 or y != 0:
        try:
            window.move(x, y)
        except Exception:
            pass

    if state.get("maximized") == True:
        try:
            window.maximize()
        except Exception:
            pass
    else:
        try:
            window.unmaximize()
        except Exception:
            pass


def _track_heights():
    heights = {}
    try:
        seq = editorstate.current_sequence()
        for track in seq.tracks[1:-1]:
            heights[str(track.id)] = int(track.height)
    except Exception:
        pass
    return heights


def _restore_track_heights(heights):
    if not heights:
        return

    try:
        seq = editorstate.current_sequence()
        for track in seq.tracks[1:-1]:
            key = str(track.id)
            if key in heights:
                minimum = int(getattr(appconsts, "TRACK_HEIGHT_SMALLEST", 1))
                track.height = max(minimum, int(heights[key]))
    except Exception:
        return

    try:
        allocation = gui.tline_canvas.widget.get_allocation()
        tlinewidgets.set_ref_line_y(allocation)
        gui.tline_column.init_listeners()
        updater.repaint_tline()
        updater.set_timeline_height()
        gui.tline_column.widget.queue_draw()
    except Exception:
        pass


def _convert_box_to_fixed(box):
    """Replace Gtk.Box internals with Gtk.Fixed without changing app's Box reference."""
    if getattr(box, "_flowblade_fixed_converted", False):
        return

    original_children = _children(box)
    if len(original_children) == 0:
        return

    try:
        box_width = max(1, int(box.get_allocated_width()))
    except Exception:
        box_width = 1
    try:
        box_height = max(1, int(box.get_allocated_height()))
    except Exception:
        box_height = 1

    saved_children = []
    for child in original_children:
        try:
            x, y = _widget_position(child)
        except Exception:
            x, y = 0, 0
        try:
            width = max(1, int(child.get_allocated_width()))
            height = max(1, int(child.get_allocated_height()))
        except Exception:
            width, height = 1, 1
        saved_children.append((child, max(0, x), max(0, y), width, height))

    for child, x, y, width, height in saved_children:
        box.remove(child)

    fixed = Gtk.Fixed()
    fixed.set_hexpand(True)
    fixed.set_vexpand(True)
    try:
        fixed.set_halign(Gtk.Align.FILL)
        fixed.set_valign(Gtk.Align.FILL)
    except Exception:
        pass
    fixed.set_size_request(box_width, box_height)
    fixed._flowblade_generated_fixed = True

    for child, x, y, width, height in saved_children:
        fixed.put(child, int(x), int(y))
        _set_widget_size(child, width, height)
        child._flowblade_layout_x = int(x)
        child._flowblade_layout_y = int(y)

    if isinstance(box, Gtk.Box):
        box.pack_start(fixed, True, True, 0)
    else:
        box.add(fixed)

    box._flowblade_fixed_converted = True
    fixed.show()


def convert_boxes_to_fixed(root_window):
    """Recursively convert Gtk.Box containers to absolute Gtk.Fixed inside, preserving app refs."""
    if root_window == None:
        return

    for child in _children(root_window):
        convert_boxes_to_fixed(child)

    if isinstance(root_window, Gtk.Box):
        _convert_box_to_fixed(root_window)


# ------------------------- universal F12 layout editor -------------------------
_layout_edit_mode = False
_active_drag = None

LAYOUT_EDIT_TOGGLE_KEY = Gdk.KEY_F12


def _event_root_xy(event):
    try:
        return float(event.x_root), float(event.y_root)
    except Exception:
        return float(getattr(event, "x", 0) or 0), float(getattr(event, "y", 0) or 0)


def _event_state(event):
    try:
        return event.get_state()
    except Exception:
        return 0


def _find_root(widget):
    try:
        root = widget.get_toplevel()
        return root if root != None else widget
    except Exception:
        return widget


def _save_after_layout_change(widget):
    try:
        root = _find_root(widget)
        save(root, save_preferences=True)
    except Exception as error:
        print("Flowblade layout JSON save failed:", error)


def _ensure_arbitrary_widget(widget):
    """Convert only this widget's immediate Gtk.Box parent, never whole Flowblade."""
    if widget == None:
        return False

    parent = widget.get_parent()
    if parent == None or isinstance(parent, Gtk.Fixed):
        return isinstance(parent, Gtk.Fixed)

    if isinstance(parent, Gtk.Box):
        try:
            original_order = _children(parent).index(widget)
        except Exception:
            original_order = len(_children(parent))

        try:
            expand, fill, padding, pack_type = parent.query_child_packing(widget)
        except Exception:
            expand, fill, padding, pack_type = True, True, 0, Gtk.PackType.START

        try:
            current_x, current_y = _widget_position(widget)
        except Exception:
            current_x, current_y = 0, 0
        try:
            width = max(1, int(widget.get_allocated_width()))
            height = max(1, int(widget.get_allocated_height()))
        except Exception:
            width, height = 1, 1

        try:
            parent.remove(widget)

            fixed = Gtk.Fixed()
            fixed._flowblade_generated_fixed = True
            fixed.set_hexpand(True)
            fixed.set_vexpand(True)
            try:
                fixed.set_halign(Gtk.Align.FILL)
                fixed.set_valign(Gtk.Align.FILL)
            except Exception:
                pass
            fixed.set_size_request(width, height)
            fixed.put(widget, max(0, current_x), max(0, current_y))
            _set_widget_size(widget, width, height)
            _refresh_generated_fixed_size(fixed)

            if pack_type == Gtk.PackType.END:
                parent.pack_end(fixed, bool(expand), bool(fill), int(padding))
            else:
                parent.pack_start(fixed, bool(expand), bool(fill), int(padding))

            try:
                parent.reorder_child(fixed, original_order)
            except Exception:
                pass

            fixed.show()
            inject_layout_edit_events(fixed)
            inject_layout_edit_events(widget)
            owner = _layout_owner(widget)
            return isinstance(owner.get_parent(), Gtk.Fixed)
        except Exception as error:
            print("Flowblade per-widget layout conversion failed; size request still attempted:", error)
            return False

    # Gtk.Paned, Gtk.Notebook, Gtk.Frame, Gtk.ScrolledWindow, Gtk.Grid,
    # Gtk.Overlay, Gtk.Button, Gtk.Window etc. already expose widget sizing;
    # arbitrary inside-layout conversion isn't attempted for these containers.
    return False


def _on_layout_button_press(widget, event):
    if not _layout_edit_mode:
        return False

    global _active_drag

    # Convert only the immediate box around the clicked element so this
    # widget can move / resize independently inside its existing slot.
    _ensure_arbitrary_widget(widget)

    try:
        button = int(event.button)
    except Exception:
        button = 1

    if button not in (1, 3):
        return True

    # Left-drag moves. Shift+left-drag or right-drag resizes width + height.
    # Ctrl in a resize means width only; Alt in a resize means height only.
    mode = "move"
    event_state = _event_state(event)
    if button == 3 or (event_state & Gdk.ModifierType.SHIFT_MASK):
        mode = "resize"
        if event_state & Gdk.ModifierType.CONTROL_MASK:
            mode = "resize_width"
        elif event_state & Gdk.ModifierType.ALT_MASK:
            mode = "resize_height"

    root_x, root_y = _event_root_xy(event)
    x, y = _widget_position(widget)

    try:
        start_width = max(1, int(widget.get_allocated_width()))
    except Exception:
        start_width = 1
    try:
        start_height = max(1, int(widget.get_allocated_height()))
    except Exception:
        start_height = 1

    _active_drag = {
        "widget": widget,
        "mode": mode,
        "root_x": root_x,
        "root_y": root_y,
        "x": x,
        "y": y,
        "width": start_width,
        "height": start_height,
    }

    try:
        widget.grab_add()
    except Exception:
        pass

    return True


def _on_layout_motion(widget, event):
    if not _layout_edit_mode:
        return False

    global _active_drag

    if _active_drag == None or _active_drag.get("widget") != widget:
        return True

    root_x, root_y = _event_root_xy(event)
    delta_x = root_x - _active_drag["root_x"]
    delta_y = root_y - _active_drag["root_y"]

    if delta_x == 0 and delta_y == 0:
        return True

    widget._flowblade_geometry_edited = True

    if _active_drag["mode"] == "move":
        _set_widget_position(
            widget,
            _active_drag["x"] + delta_x,
            _active_drag["y"] + delta_y,
        )
    elif _active_drag["mode"] == "resize_width":
        _set_widget_size(
            widget,
            _active_drag["width"] + delta_x,
            _active_drag["height"],
        )
    elif _active_drag["mode"] == "resize_height":
        _set_widget_size(
            widget,
            _active_drag["width"],
            _active_drag["height"] + delta_y,
        )
    else:
        _set_widget_size(
            widget,
            _active_drag["width"] + delta_x,
            _active_drag["height"] + delta_y,
        )

    try:
        widget.queue_draw()
    except Exception:
        pass

    return True


def _on_layout_button_release(widget, event):
    if not _layout_edit_mode:
        return False

    global _active_drag

    if _active_drag != None and _active_drag.get("widget") == widget:
        try:
            widget.grab_remove()
        except Exception:
            pass
        _active_drag = None
        _save_after_layout_change(widget)

    return True


def _on_layout_extra_event(widget, event):
    # Block Flowblade timeline/clip/clip-end/widget actions while editing layout.
    return _layout_edit_mode


def inject_layout_edit_events(widget):
    if widget == None or getattr(widget, "_flowblade_layout_events_injected", False):
        return

    widget._flowblade_layout_events_injected = True

    try:
        widget.add_events(
            Gdk.EventMask.BUTTON_PRESS_MASK
            | Gdk.EventMask.BUTTON_RELEASE_MASK
            | Gdk.EventMask.BUTTON_MOTION_MASK
            | Gdk.EventMask.POINTER_MOTION_MASK
            | Gdk.EventMask.SCROLL_MASK
        )
    except Exception:
        pass

    widget.connect("button-press-event", _on_layout_button_press)
    widget.connect("motion-notify-event", _on_layout_motion)
    widget.connect("button-release-event", _on_layout_button_release)
    widget.connect("scroll-event", _on_layout_extra_event)


def inject_layout_edit_tree(root_window):
    if root_window == None:
        return
    for widget in _iter_widgets(root_window):
        inject_layout_edit_events(widget)


def inject_all_windows():
    try:
        for window in Gtk.Window.list_toplevels():
            inject_layout_edit_tree(window)
    except Exception:
        pass


def toggle_layout_edit_mode(root_window=None):
    """F12 toggle. Returns current state."""
    global _layout_edit_mode, _active_drag

    _layout_edit_mode = not _layout_edit_mode

    if _layout_edit_mode:
        inject_all_windows()
        if root_window != None:
            inject_layout_edit_tree(root_window)
        print("Flowblade layout edit ON. Left-drag move; Shift+left-drag / right-drag resize. F12 saves + exits.")
    else:
        if _active_drag != None:
            try:
                _active_drag["widget"].grab_remove()
            except Exception:
                pass
            _active_drag = None
        if root_window != None:
            _save_after_layout_change(root_window)
        print("Flowblade layout edit OFF; saved JSON:", _json_layout_path())

    return _layout_edit_mode


def is_layout_edit_mode():
    return _layout_edit_mode


def _current_panel_state():
    prefs = editorpersistance.prefs
    return {
        "panel_positions": getattr(prefs, "panel_positions", None),
        "positions_tabs": getattr(prefs, "positions_tabs", None),
        "filter_select_width": getattr(prefs, "filter_select_width", None),
        "project_panel_width": getattr(prefs, "project_panel_width", None),
        "media_panel_width": getattr(prefs, "media_panel_width", None),
        "editor_panel_width": getattr(prefs, "editor_panel_width", None),
        "app_v_paned_position": getattr(prefs, "app_v_paned_position", None),
        "top_paned_position": getattr(prefs, "top_paned_position", None),
        "mm_paned_position": getattr(prefs, "mm_paned_position", None),
        "tracks_scale": getattr(prefs, "tracks_scale", None),
    }


def save(root_window, save_preferences=True):
    """Snapshot persistent layout state and optionally save preferences."""
    if root_window == None:
        return

    widgets = {}
    paned = {}
    notebooks = {}
    box_packing = {}
    path_to_widget = {}

    for widget in _iter_widgets(root_window):
        key = _widget_path(widget)
        path_to_widget[key] = widget
        widgets[key] = _widget_state(widget)

        if isinstance(widget, Gtk.Paned):
            try:
                paned[key] = int(widget.get_position())
            except Exception:
                pass

        if isinstance(widget, Gtk.Notebook):
            try:
                notebooks[key] = int(widget.get_current_page())
            except Exception:
                pass

        if isinstance(widget, Gtk.Box):
            box_packing[key] = _box_child_states(widget)

    try:
        root_window.set_resizable(True)
    except Exception:
        pass

    layout = _current_panel_state()
    layout.update({
        "widgets": widgets,
        "paned": paned,
        "notebooks": notebooks,
        "box_packing": box_packing,
        "window": _window_state(root_window),
        "track_heights": _track_heights(),
        "single_window": True,
        "format": "flowblade-universal-layout-v1",
        "project_dir": _project_dir(),
        "json_path": _json_layout_path(),
    })

    editorpersistance.prefs.__dict__[PREF_KEY] = layout
    json_path = _write_json_layout(layout)

    if save_preferences:
        editorpersistance.save()

    return json_path


def restore(root_window):
    """Restore saved layout state if available. JSON has priority over pickled prefs."""
    if root_window == None:
        return False

    inject_layout_edit_tree(root_window)

    pickled_layout = getattr(editorpersistance.prefs, PREF_KEY, None)
    json_layout = _read_json_layout()
    if not isinstance(pickled_layout, dict) and not json_layout:
        return False

    layout = {}
    if isinstance(pickled_layout, dict):
        layout.update(pickled_layout)
    layout.update(json_layout)

    # Build the path map and collect containers in ONE traversal. Any later
    # traversal after Flowblade rebuilds timeline widgets can hit GTK widgets
    # that are mid-rebuild, which segfaults inside Gtk.Container.get_children.
    path_to_widget = {}
    paned_widgets = []
    notebook_widgets = []
    for widget in _iter_widgets(root_window):
        key = _widget_path(widget)
        path_to_widget[key] = widget
        if isinstance(widget, Gtk.Paned):
            paned_widgets.append((key, widget))
        elif isinstance(widget, Gtk.Notebook):
            notebook_widgets.append((key, widget))

    for key, state in (layout.get("widgets") or {}).items():
        key = _normalize_generated_fixed_key(key)
        widget = path_to_widget.get(key)
        if widget != None and isinstance(state, dict):
            _restore_widget_state(widget, state)

    for key, state in (layout.get("box_packing") or {}).items():
        key = _normalize_generated_fixed_key(key)
        box = path_to_widget.get(key)
        if box != None and isinstance(box, Gtk.Box):
            try:
                current_children = {_widget_path(child): child for child in _children(box)}
            except Exception:
                current_children = {}
            normalized_children = {_normalize_generated_fixed_key(child_key): child
                                   for child_key, child in current_children.items()}
            normalized_children.update(current_children)
            normalized_state = []
            for saved_child in state:
                saved_child = dict(saved_child)
                if saved_child.get("path") != None:
                    saved_child["path"] = _normalize_generated_fixed_key(saved_child["path"])
                normalized_state.append(saved_child)
            _restore_box_child_states(box, normalized_state, normalized_children)

    for key, widget in paned_widgets:
        key = _normalize_generated_fixed_key(key)
        if key in (layout.get("paned") or {}):
            try:
                widget.set_position(int(layout["paned"][key]))
            except Exception:
                pass

    for key, widget in notebook_widgets:
        key = _normalize_generated_fixed_key(key)
        if key in (layout.get("notebooks") or {}):
            try:
                page = int(layout["notebooks"][key])
                if page >= 0 and page < widget.get_n_pages():
                    widget.set_current_page(page)
            except Exception:
                pass

    _restore_window_state(root_window, layout.get("window") or {})

    # Track-height restoration rebuilds timeline widgets, so it runs last and
    # nothing traverses the GTK tree afterwards.
    _restore_track_heights(layout.get("track_heights") or {})

    return True
