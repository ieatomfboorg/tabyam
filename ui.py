import json
import os
import signal
import subprocess
import sys
import time

if len(sys.argv) > 1 and sys.argv[1] == "--core":
    sys.argv = [sys.argv[0]] + sys.argv[2:]
    import core
    core.main()
    sys.exit(0)

from PyQt6.QtCore import QPointF, QProcess, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QFont, QIcon, QLinearGradient, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import (
    QApplication, QButtonGroup, QDialog, QDoubleSpinBox, QFrame, QGridLayout, QHBoxLayout, QInputDialog,
    QLabel, QMenu, QPushButton, QStackedWidget, QVBoxLayout, QWidget,
)

PY = sys.executable
CORE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "core.py")
CORE_CMD = [PY, "--core"] if getattr(sys, "frozen", False) else [PY, CORE]
CONF = os.path.expanduser("~/.config/tabyam/config.json")
VERSION = "0.4.0"
LOGDIR = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), "tabyam")
LOGFILE = os.path.join(LOGDIR, "tabyam.log")
import logging
import logging.handlers

log = logging.getLogger("tabyam")
log.setLevel(logging.INFO)
try:
    os.makedirs(LOGDIR, exist_ok=True)
    _h = logging.handlers.RotatingFileHandler(LOGFILE, maxBytes=262144, backupCount=3, encoding="utf-8")
    _h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(_h)
except OSError:
    pass


def _hook(t, v, tb):
    log.error("Uncaught exception", exc_info=(t, v, tb))
    sys.__excepthook__(t, v, tb)


sys.excepthook = _hook
log.info("Tabyam %s started", VERSION)
ACCENTS = ["#2563eb", "#7c3aed", "#db2777", "#16a34a", "#ea580c"]
PRESETS = [("Full", None), ("16:9", (16, 9)), ("16:10", (16, 10)), ("4:3", (4, 3)), ("3:4", (3, 4)), ("1:1", (1, 1)), ("Quarter", "q")]
PAL = {
    "dark": {"bg": "#1b1c20", "panel": "#25262b", "text": "#e6e6e8", "title": "#ffffff", "hint": "#7f7f88", "seg": "#2c2d33", "seghover": "#36373d", "navhover": "#2f3036", "off": "#3a3b42", "pad": "#1b1c20", "padline": "#3a3b42", "ok": "#4ade80", "mute": "#8e8e96", "err": "#f87171", "line": "#303137"},
    "light": {"bg": "#eceef2", "panel": "#ffffff", "text": "#1c1d21", "title": "#111216", "hint": "#6a6b75", "seg": "#e3e5ea", "seghover": "#d6d9e0", "navhover": "#eef0f4", "off": "#c8cbd3", "pad": "#eceef2", "padline": "#c9ccd4", "ok": "#16a34a", "mute": "#6a6b75", "err": "#dc2626", "line": "#dcdfe5"},
}
HANDLES = [(-1, -1), (0, -1), (1, -1), (-1, 0), (1, 0), (-1, 1), (0, 1), (1, 1)]
CURS = {
    (-1, -1): Qt.CursorShape.SizeFDiagCursor, (1, 1): Qt.CursorShape.SizeFDiagCursor,
    (1, -1): Qt.CursorShape.SizeBDiagCursor, (-1, 1): Qt.CursorShape.SizeBDiagCursor,
    (-1, 0): Qt.CursorShape.SizeHorCursor, (1, 0): Qt.CursorShape.SizeHorCursor,
    (0, -1): Qt.CursorShape.SizeVerCursor, (0, 1): Qt.CursorShape.SizeVerCursor,
}
NICE = {"LEFTCTRL": "Ctrl", "RIGHTCTRL": "Ctrl", "LEFTSHIFT": "Shift", "RIGHTSHIFT": "Shift", "LEFTALT": "Alt", "RIGHTALT": "Alt", "LEFTMETA": "Meta", "RIGHTMETA": "Meta", "ESC": "Esc"}


def clamp(v, lo, hi):
    return min(max(v, lo), hi)


def load_conf():
    d = {"tap": True, "accent": 4, "theme": "dark", "x": 0.0, "y": 0.0, "w": 1.0, "h": 1.0, "stop": [], "profiles": {}, "device": "", "seen": False, "sayori": True}
    try:
        with open(CONF) as f:
            d.update(json.load(f))
    except Exception:
        pass
    try:
        d["accent"] = int(d["accent"]) % len(ACCENTS)
    except Exception:
        d["accent"] = 4
    if d["theme"] not in PAL:
        d["theme"] = "dark"
    if not isinstance(d["stop"], list):
        d["stop"] = []
    d["stop"] = [k for k in d["stop"] if isinstance(k, str)][:3]
    if not isinstance(d["profiles"], dict):
        d["profiles"] = {}
    if not isinstance(d["device"], str):
        d["device"] = ""
    d["seen"] = bool(d["seen"])
    try:
        d["w"] = clamp(float(d["w"]), 0.1, 1.0)
        d["h"] = clamp(float(d["h"]), 0.1, 1.0)
        d["x"] = clamp(float(d["x"]), 0.0, 1 - d["w"])
        d["y"] = clamp(float(d["y"]), 0.0, 1 - d["h"])
    except Exception:
        d.update(x=0.0, y=0.0, w=1.0, h=1.0)
    return d


def save_conf(d):
    try:
        os.makedirs(os.path.dirname(CONF), exist_ok=True)
        with open(CONF, "w") as f:
            json.dump(d, f)
    except Exception:
        pass


def make_icon(ac):
    return QIcon(os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "icon.svg"))


def pretty(names):
    if not names:
        return "None"
    out = []
    for n in names:
        k = n[4:] if n.startswith("KEY_") else n
        out.append(NICE.get(k, k.title() if len(k) > 1 else k))
    return " + ".join(out)


def sheet(ac, p):
    hov = QColor(ac).lighter(112).name()
    prs = QColor(ac).darker(115).name()
    return f"""
#root {{ background: {p['bg']}; }}
QDialog {{ background: {p['bg']}; }}
QLabel {{ color: {p['text']}; font-size: 13px; background: transparent; }}
QLabel#title {{ color: {p['title']}; font-size: 20px; font-weight: 700; padding: 4px 8px 16px 8px; }}
QLabel#h {{ color: {p['hint']}; font-size: 11px; font-weight: 700; padding-top: 8px; }}
QLabel#hint {{ color: {p['hint']}; font-size: 12px; }}
QLabel#num {{ color: {ac}; font-size: 13px; font-weight: 700; }}
QLabel#step {{ color: {p['title']}; font-size: 14px; font-weight: 600; }}
QLabel#strip {{ background: {p['seg']}; color: {p['hint']}; font-size: 12px; border-radius: 8px; padding: 8px 12px; }}
QLabel#page {{ color: {p['title']}; font-size: 22px; font-weight: 700; }}
QFrame#card {{ background: {p['panel']}; border: 1px solid {p['line']}; border-radius: 12px; }}
QFrame#statusbox {{ background: {p['seg']}; border-radius: 8px; }}
QFrame#side {{ background: {p['panel']}; border: 1px solid {p['line']}; border-radius: 12px; }}
QPushButton {{ font-size: 13px; border: none; color: {p['text']}; }}
QPushButton#nav {{ background: transparent; color: {p['hint']}; text-align: left; padding: 10px 14px; border-radius: 8px; font-weight: 600; }}
QPushButton#nav:hover {{ background: {p['navhover']}; color: {p['text']}; }}
QPushButton#nav:checked {{ background: {p['seg']}; color: {p['title']}; }}
QPushButton#seg, QPushButton#pre {{ background: {p['seg']}; padding: 8px 14px; border-radius: 8px; }}
QPushButton#pre {{ padding: 8px 6px; }}
QPushButton#dev {{ background: {p['seg']}; text-align: left; padding: 10px 14px; border-radius: 8px; }}
QPushButton#seg:hover, QPushButton#pre:hover, QPushButton#dev:hover {{ background: {p['seghover']}; }}
QPushButton#seg:pressed, QPushButton#pre:pressed, QPushButton#dev:pressed {{ background: {p['off']}; }}
QPushButton#seg:checked, QPushButton#pre:checked, QPushButton#dev:checked {{ background: {ac}; color: white; }}
QPushButton#go {{ background: {ac}; color: white; padding: 12px; border-radius: 8px; font-weight: 700; }}
QPushButton#go:hover {{ background: {hov}; }}
QPushButton#go:pressed {{ background: {prs}; }}
QPushButton#go:checked {{ background: {p['off']}; color: {p['text']}; }}
QPushButton#go:checked:hover {{ background: {p['seghover']}; }}
QDialogButtonBox QPushButton {{ background: {p['seg']}; padding: 8px 16px; border-radius: 8px; }}
QDoubleSpinBox {{ background: {p['seg']}; border: none; border-radius: 8px; padding: 7px 10px; color: {p['text']}; font-size: 13px; min-width: 110px; selection-background-color: {ac}; }}
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{ width: 0px; border: none; }}
QLineEdit {{ background: {p['seg']}; color: {p['text']}; border: none; border-radius: 8px; padding: 7px 10px; selection-background-color: {ac}; }}
QMenu {{ background: {p['panel']}; color: {p['text']}; border: 1px solid {p['line']}; padding: 4px; }}
QMenu::item {{ padding: 6px 18px; border-radius: 4px; }}
QMenu::item:selected {{ background: {ac}; color: white; }}
QToolTip {{ background: {p['panel']}; color: {p['text']}; border: 1px solid {p['line']}; padding: 4px 8px; }}
"""


def resize_area(a0, hx, hy, u, v):
    x, y, w, h = a0
    cx, cy = x + w / 2, y + h / 2
    c = []
    if hx:
        c.append(((u - x) if hx > 0 else (x + w - u)) / w)
    if hy:
        c.append(((v - y) if hy > 0 else (y + h - v)) / h)
    s = max(c)
    lo = max(0.1 / w, 0.1 / h)
    mw = (1 - x) if hx > 0 else ((x + w) if hx < 0 else 2 * min(cx, 1 - cx))
    mh = (1 - y) if hy > 0 else ((y + h) if hy < 0 else 2 * min(cy, 1 - cy))
    hi = max(min(mw / w, mh / h), lo)
    s = clamp(s, lo, hi)
    nw, nh = w * s, h * s
    nx = x if hx > 0 else ((x + w - nw) if hx < 0 else cx - nw / 2)
    ny = y if hy > 0 else ((y + h - nh) if hy < 0 else cy - nh / 2)
    return [clamp(nx, 0, 1 - nw), clamp(ny, 0, 1 - nh), nw, nh]


class Canvas(QWidget):
    changed = pyqtSignal()
    sized = pyqtSignal()
    done = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.setMinimumSize(420, 280)
        self.setMouseTracking(True)
        self.area = [0.0, 0.0, 1.0, 1.0]
        self.aspect = 1816 / 1101
        self.accent = QColor(ACCENTS[4])
        self.pal = PAL["dark"]
        self.last = None
        self.hdl = None
        self.a0 = None

    def pad_rect(self):
        m = 16
        aw, ah = self.width() - 2 * m, self.height() - 2 * m
        if aw / ah > self.aspect:
            h = ah
            w = h * self.aspect
        else:
            w = aw
            h = w / self.aspect
        return QRectF((self.width() - w) / 2, (self.height() - h) / 2, w, h)

    def area_rect(self):
        p = self.pad_rect()
        x, y, w, h = self.area
        return QRectF(p.x() + x * p.width(), p.y() + y * p.height(), w * p.width(), h * p.height())

    def handle_pos(self, hx, hy):
        r = self.area_rect()
        xs = (r.left(), r.center().x(), r.right())
        ys = (r.top(), r.center().y(), r.bottom())
        return xs[hx + 1], ys[hy + 1]

    def hit(self, pt):
        best, bd = None, 14.0
        for hx, hy in HANDLES:
            x, y = self.handle_pos(hx, hy)
            d = ((pt.x() - x) ** 2 + (pt.y() - y) ** 2) ** 0.5
            if d < bd:
                best, bd = (hx, hy), d
        return best

    def paintEvent(self, ev):
        q = QPainter(self)
        q.setRenderHint(QPainter.RenderHint.Antialiasing)
        q.setPen(QPen(QColor(self.pal["padline"]), 2))
        q.setBrush(QColor(self.pal["pad"]))
        q.drawRoundedRect(self.pad_rect(), 10, 10)
        fill = QColor(self.accent)
        fill.setAlpha(70)
        q.setPen(QPen(self.accent, 2))
        q.setBrush(fill)
        q.drawRoundedRect(self.area_rect(), 4, 4)
        ar = self.area_rect()
        dot = QColor(self.accent).lighter(160)
        dot.setAlpha(150)
        q.setPen(Qt.PenStyle.NoPen)
        q.setBrush(dot)
        step = 14.0
        cols = max(int(ar.width() // step), 1)
        rows = max(int(ar.height() // step), 1)
        ox = ar.left() + (ar.width() - (cols - 1) * step) / 2
        oy = ar.top() + (ar.height() - (rows - 1) * step) / 2
        for i in range(cols):
            for j in range(rows):
                q.drawEllipse(QPointF(ox + i * step, oy + j * step), 1.2, 1.2)
        q.setPen(QPen(QColor(self.pal["pad"]), 2))
        q.setBrush(QColor(self.accent).lighter(160))
        for hx, hy in HANDLES:
            x, y = self.handle_pos(hx, hy)
            q.drawEllipse(QPointF(x, y), 5.5, 5.5)

    def mousePressEvent(self, ev):
        pt = ev.position()
        h = self.hit(pt)
        if h:
            self.hdl = h
            self.a0 = list(self.area)
        elif self.area_rect().contains(pt):
            self.last = pt

    def mouseMoveEvent(self, ev):
        pt = ev.position()
        p = self.pad_rect()
        if self.hdl:
            u, v = (pt.x() - p.x()) / p.width(), (pt.y() - p.y()) / p.height()
            self.area[:] = resize_area(self.a0, self.hdl[0], self.hdl[1], u, v)
            self.update()
            self.sized.emit()
        elif self.last is not None:
            a = self.area
            a[0] = clamp(a[0] + (pt.x() - self.last.x()) / p.width(), 0, 1 - a[2])
            a[1] = clamp(a[1] + (pt.y() - self.last.y()) / p.height(), 0, 1 - a[3])
            self.last = pt
            self.update()
            self.changed.emit()
        else:
            h = self.hit(pt)
            if h:
                self.setCursor(CURS[h])
            elif self.area_rect().contains(pt):
                self.setCursor(Qt.CursorShape.SizeAllCursor)
            else:
                self.setCursor(Qt.CursorShape.ArrowCursor)

    def mouseReleaseEvent(self, ev):
        if self.hdl or self.last is not None:
            self.hdl = None
            self.last = None
            self.done.emit()

    def wheelEvent(self, ev):
        if not self.area_rect().contains(ev.position()):
            ev.ignore()
            return
        x, y, w, h = self.area
        s = clamp(1.06 ** (ev.angleDelta().y() / 120), max(0.1 / w, 0.1 / h), min(1 / w, 1 / h))
        nw, nh = w * s, h * s
        self.area[:] = [clamp(x + w / 2 - nw / 2, 0, 1 - nw), clamp(y + h / 2 - nh / 2, 0, 1 - nh), nw, nh]
        self.update()
        self.sized.emit()
        self.done.emit()


class Seg(QWidget):
    changed = pyqtSignal(int)

    def __init__(self, labels, index=0):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        self.group = QButtonGroup(self)
        for i, t in enumerate(labels):
            b = QPushButton(t)
            b.setObjectName("seg")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            self.group.addButton(b, i)
            lay.addWidget(b)
        lay.addStretch()
        self.group.button(index).setChecked(True)
        self.group.idClicked.connect(self.changed.emit)

    def set(self, i):
        self.group.button(i).setChecked(True)


class Presets(QWidget):
    picked = pyqtSignal(int)

    def __init__(self):
        super().__init__()
        g = QGridLayout(self)
        g.setContentsMargins(0, 0, 0, 0)
        g.setSpacing(8)
        self.group = QButtonGroup(self)
        for i, (t, _) in enumerate(PRESETS):
            b = QPushButton(t)
            b.setObjectName("pre")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            self.group.addButton(b, i)
            g.addWidget(b, i // 3, i % 3)
        self.group.idClicked.connect(self.picked.emit)

    def clear(self):
        b = self.group.checkedButton()
        if b:
            self.group.setExclusive(False)
            b.setChecked(False)
            self.group.setExclusive(True)


class Bench(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumSize(360, 240)
        self.aspect = 1816 / 1101
        self.area = [0.0, 0.0, 1.0, 1.0]
        self.accent = QColor(ACCENTS[4])
        self.pal = PAL["dark"]
        self.pt = None
        self.trail = []
        self.note = ""
        self.last = time.monotonic()
        self.idle = QTimer(self)
        self.idle.setInterval(5000)
        self.idle.timeout.connect(self.update)
        self.idle.start()
        self.timer = QTimer(self)
        self.timer.setInterval(30)
        self.timer.timeout.connect(self.step)

    def pad_rect(self):
        m = 8
        aw, ah = self.width() - 2 * m, self.height() - 2 * m - 32
        if aw / ah > self.aspect:
            h = ah
            w = h * self.aspect
        else:
            w = aw
            h = w / self.aspect
        return QRectF((self.width() - w) / 2, m + (ah - h) / 2, w, h)

    def showEvent(self, ev):
        super().showEvent(ev)
        self.last = time.monotonic()

    def feed(self, x, y, d):
        self.last = time.monotonic()
        if d:
            self.pt = (x, y)
            self.trail.append([x, y, 1.0])
            del self.trail[:-40]
        else:
            self.pt = None
        if not self.timer.isActive():
            self.timer.start()
        self.update()

    def step(self):
        for t in self.trail:
            t[2] -= 0.05
        self.trail = [t for t in self.trail if t[2] > 0]
        if not self.trail:
            self.timer.stop()
        self.update()

    def inside(self):
        if not self.pt:
            return None
        x, y, w, h = self.area
        return x <= self.pt[0] <= x + w and y <= self.pt[1] <= y + h

    def paintEvent(self, ev):
        q = QPainter(self)
        q.setRenderHint(QPainter.RenderHint.Antialiasing)
        p = self.pad_rect()
        q.setPen(QPen(QColor(self.pal["padline"]), 2))
        q.setBrush(QColor(self.pal["pad"]))
        q.drawRoundedRect(p, 10, 10)
        x, y, w, h = self.area
        ar = QRectF(p.x() + x * p.width(), p.y() + y * p.height(), w * p.width(), h * p.height())
        fill = QColor(self.accent)
        fill.setAlpha(60)
        q.setPen(QPen(self.accent, 2))
        q.setBrush(fill)
        q.drawRoundedRect(ar, 4, 4)
        q.setPen(Qt.PenStyle.NoPen)
        for tx, ty, a in self.trail:
            c = QColor(self.accent).lighter(150)
            c.setAlphaF(max(a, 0.0) * 0.6)
            q.setBrush(c)
            q.drawEllipse(QPointF(p.x() + tx * p.width(), p.y() + ty * p.height()), 4, 4)
        if self.pt:
            q.setPen(QPen(QColor(self.pal["pad"]), 2))
            q.setBrush(QColor(self.accent).lighter(160))
            q.drawEllipse(QPointF(p.x() + self.pt[0] * p.width(), p.y() + self.pt[1] * p.height()), 8, 8)
        ins = self.inside()
        if self.note:
            msg, col = self.note, self.pal["mute"]
        elif ins is None:
            if time.monotonic() - self.last > 120:
                msg = "Pressing? I can't really detect anything~ Check if your trackpad is not toggled off."
            else:
                msg = "Touch your trackpad!"
            col = self.pal["mute"]
        elif ins:
            msg, col = "Inside the usable area.", self.pal["ok"]
        else:
            msg, col = "Outside the usable area. Any input here will be ignored.", self.pal["err"]
        q.setPen(QColor(col))
        q.drawText(QRectF(0, self.height() - 28, self.width(), 24), Qt.AlignmentFlag.AlignCenter, msg)


from PyQt6.QtCore import QSize
from PyQt6.QtGui import QImage
from PyQt6.QtWidgets import QButtonGroup

BOARD_COLORS = ["#111111", "#ffffff", "#e53935", "#fb8c00", "#fdd835", "#43a047", "#00897b", "#1e88e5", "#3949ab", "#8e24aa", "#d81b60", "#6d4c41"]


def flood(img, x, y, color, tol=150):
    w, h = img.width(), img.height()
    if not (0 <= x < w and 0 <= y < h):
        return
    ptr = img.bits()
    ptr.setsize(img.sizeInBytes())
    buf = memoryview(ptr).cast("I")
    st = img.bytesPerLine() // 4
    new = QColor(color).rgb() & 0xFFFFFFFF
    seed = buf[y * st + x]
    if seed == new:
        return
    tr, tg, tb = (seed >> 16) & 255, (seed >> 8) & 255, seed & 255

    def ok(c):
        return c != new and abs(((c >> 16) & 255) - tr) + abs(((c >> 8) & 255) - tg) + abs((c & 255) - tb) <= tol

    stack = [(x, y)]
    while stack:
        cx, cy = stack.pop()
        row = cy * st
        if not ok(buf[row + cx]):
            continue
        l = cx
        while l > 0 and ok(buf[row + l - 1]):
            l -= 1
        r = cx
        while r < w - 1 and ok(buf[row + r + 1]):
            r += 1
        for i in range(l, r + 1):
            buf[row + i] = new
        for ny in (cy - 1, cy + 1):
            if 0 <= ny < h:
                nrow = ny * st
                inspan = False
                for i in range(l, r + 1):
                    if ok(buf[nrow + i]):
                        if not inspan:
                            stack.append((i, ny))
                            inspan = True
                    else:
                        inspan = False


class Swatches(QWidget):
    picked = pyqtSignal(QColor)

    def __init__(self):
        super().__init__()
        self.cell = 30
        self.edge = 10
        self.sel = 0
        self.accent = QColor(ACCENTS[4])
        self.pal = PAL["dark"]
        self.setFixedSize(3 * self.cell + 2 * self.edge, 4 * self.cell + 2 * self.edge)

    def paintEvent(self, ev):
        q = QPainter(self)
        q.setRenderHint(QPainter.RenderHint.Antialiasing)
        q.setPen(QPen(QColor(self.pal["padline"]), 2))
        q.setBrush(QColor(self.pal["pad"]))
        q.drawRoundedRect(QRectF(1, 1, self.width() - 2, self.height() - 2), 18, 18)
        for i, c in enumerate(BOARD_COLORS):
            cx = self.edge + (i % 3) * self.cell + self.cell / 2
            cy = self.edge + (i // 3) * self.cell + self.cell / 2
            q.setPen(QPen(QColor(self.pal["padline"]), 1))
            q.setBrush(QColor(c))
            q.drawEllipse(QPointF(cx, cy), 10, 10)
            if i == self.sel:
                q.setPen(QPen(self.accent, 2))
                q.setBrush(Qt.BrushStyle.NoBrush)
                q.drawEllipse(QPointF(cx, cy), 13, 13)

    def mousePressEvent(self, ev):
        col = int((ev.position().x() - self.edge) // self.cell)
        row = int((ev.position().y() - self.edge) // self.cell)
        if 0 <= col < 3 and 0 <= row < 4:
            self.sel = row * 3 + col
            self.update()
            self.picked.emit(QColor(BOARD_COLORS[self.sel]))


class BoardCanvas(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumSize(360, 240)
        self.area = [0.0, 0.0, 1.0, 1.0]
        self.aspect = 1816 / 1101
        self.accent = QColor(ACCENTS[4])
        self.pal = PAL["dark"]
        self.note = ""
        self.tool = "pen"
        self.color = QColor(BOARD_COLORS[0])
        self.img = None
        self.pt = None
        self.last = None
        self.start = None
        self.cur = None
        self.dprev = False
        self.live = False

    def board_rect(self):
        a = self.area
        r = max(0.2, min(5.0, a[2] * self.aspect / max(a[3], 1e-6)))
        m = 8
        aw, ah = self.width() - 2 * m, self.height() - 2 * m - 24
        if aw / ah > r:
            h = ah
            w = h * r
        else:
            w = aw
            h = w / r
        return QRectF((self.width() - w) / 2, m + (ah - h) / 2, w, h)

    def ensure(self):
        rect = self.board_rect()
        size = QSize(max(int(rect.width()), 1), max(int(rect.height()), 1))
        if self.img is None:
            self.img = QImage(size, QImage.Format.Format_RGB32)
            self.img.fill(QColor("white"))
        elif self.img.size() != size:
            self.img = self.img.scaled(size)
        return rect

    def clear(self):
        if self.img is not None:
            self.img.fill(QColor("white"))
        self.update()

    def pen(self, width, color):
        return QPen(color, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)

    def shape(self, q, a, b):
        if self.tool == "line":
            q.drawLine(a, b)
        elif self.tool == "rect":
            q.drawRect(QRectF(a, b).normalized())
        else:
            q.drawEllipse(QRectF(a, b).normalized())

    def stroke(self, pos):
        q = QPainter(self.img)
        q.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.tool == "eraser":
            q.setPen(self.pen(16, QColor("white")))
        else:
            q.setPen(self.pen(3, self.color))
        if self.last is None:
            q.drawPoint(pos)
        else:
            q.drawLine(self.last, pos)
        q.end()
        self.last = pos

    def commit(self):
        q = QPainter(self.img)
        q.setRenderHint(QPainter.RenderHint.Antialiasing)
        q.setPen(self.pen(3, self.color))
        q.setBrush(Qt.BrushStyle.NoBrush)
        self.shape(q, self.start, self.cur)
        q.end()

    def feed(self, x, y, d):
        self.ensure()
        a = self.area
        press = d and not self.dprev
        self.dprev = d
        pos = None
        if d and a[0] <= x <= a[0] + a[2] and a[1] <= y <= a[1] + a[3]:
            pos = QPointF((x - a[0]) / a[2] * self.img.width(), (y - a[1]) / a[3] * self.img.height())
        if press:
            self.live = pos is not None
        if not d:
            if self.live and self.start is not None and self.cur is not None:
                self.commit()
            self.last = self.start = self.cur = None
            self.live = False
            self.pt = None
            self.update()
            return
        if not self.live or pos is None:
            self.last = None
            self.pt = None
            self.update()
            return
        self.pt = pos
        if self.tool in ("pen", "eraser"):
            self.stroke(pos)
        elif self.tool == "fill":
            if press:
                flood(self.img, int(pos.x()), int(pos.y()), self.color)
        else:
            if self.start is None:
                self.start = pos
            self.cur = pos
        self.update()

    def paintEvent(self, ev):
        rect = self.ensure()
        q = QPainter(self)
        q.setRenderHint(QPainter.RenderHint.Antialiasing)
        q.drawImage(rect.topLeft(), self.img)
        q.setPen(QPen(QColor(self.pal["padline"]), 2))
        q.setBrush(Qt.BrushStyle.NoBrush)
        q.drawRect(rect)
        q.save()
        q.translate(rect.topLeft())
        if self.start is not None and self.cur is not None and self.tool in ("line", "rect", "circle"):
            q.setPen(self.pen(3, self.color))
            self.shape(q, self.start, self.cur)
        if self.pt is not None:
            q.setPen(QPen(QColor(self.pal["pad"]), 2))
            q.setBrush(QColor(self.accent).lighter(160))
            q.drawEllipse(self.pt, 7, 7)
        q.restore()
        msg = self.note or "Touch the trackpad inside your area to draw."
        q.setPen(QColor(self.pal["mute"]))
        q.drawText(QRectF(0, self.height() - 24, self.width(), 22), Qt.AlignmentFlag.AlignCenter, msg)


class WhiteBoard(QWidget):
    def __init__(self):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        self.board = BoardCanvas()
        lay.addWidget(self.board, 1)
        side = QVBoxLayout()
        side.setSpacing(10)
        self.sw = Swatches()
        self.sw.picked.connect(self.on_color)
        side.addWidget(self.sw)
        grid = QGridLayout()
        grid.setSpacing(6)
        self.group = QButtonGroup(self)
        self.btns = {}
        tools = (("Pen", "pen"), ("Eraser", "eraser"), ("Fill", "fill"), ("Line", "line"), ("Rect-", "rect"), ("Circle", "circle"))
        for i, (name, key) in enumerate(tools):
            b = QPushButton(name)
            b.setObjectName("seg")
            b.setCheckable(True)
            b.setChecked(key == "pen")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _, k=key: self.set_tool(k))
            self.group.addButton(b)
            self.btns[key] = b
            grid.addWidget(b, i // 2, i % 2)
        side.addLayout(grid)
        clr = QPushButton("Clear")
        clr.setObjectName("seg")
        clr.setCursor(Qt.CursorShape.PointingHandCursor)
        clr.clicked.connect(self.board.clear)
        side.addWidget(clr)
        side.addStretch()
        lay.addLayout(side)
        self.restyle(QColor(ACCENTS[4]))

    def restyle(self, c):
        css = "QPushButton:checked{border:1px solid %s;}" % c.name()
        for b in self.btns.values():
            b.setStyleSheet(css)

    def set_tool(self, k):
        self.board.tool = k
        self.board.start = self.board.cur = None

    def on_color(self, c):
        self.board.color = c
        if self.board.tool == "eraser":
            self.btns["pen"].setChecked(True)
            self.set_tool("pen")

    def feed(self, x, y, d):
        self.board.feed(x, y, d)

    @property
    def area(self):
        return self.board.area

    @area.setter
    def area(self, v):
        self.board.area = v
        self.board.update()

    @property
    def aspect(self):
        return self.board.aspect

    @aspect.setter
    def aspect(self, v):
        self.board.aspect = v
        self.board.update()

    @property
    def accent(self):
        return self.board.accent

    @accent.setter
    def accent(self, v):
        self.board.accent = v
        self.sw.accent = v
        self.sw.update()
        self.restyle(QColor(v))
        self.board.update()

    @property
    def pal(self):
        return self.board.pal

    @pal.setter
    def pal(self, v):
        self.board.pal = v
        self.sw.pal = v
        self.sw.update()
        self.board.update()

    @property
    def note(self):
        return self.board.note

    @note.setter
    def note(self, v):
        self.board.note = v
        self.board.update()


class DevicePicker(QWidget):
    picked = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.names = None
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(8)
        self.group = QButtonGroup(self)
        self.empty = QLabel("No touchpad found. Check some permissions and drivers, then rescan.")
        self.empty.setObjectName("hint")
        self.empty.setWordWrap(True)
        self.lay.addWidget(self.empty)

    def set_devices(self, devices, current):
        names = [d["name"] for d in devices]
        if names != self.names:
            self.names = names
            for b in self.group.buttons():
                self.group.removeButton(b)
                b.setParent(None)
                b.deleteLater()
            for i, n in enumerate(names):
                b = QPushButton(n)
                b.setObjectName("dev")
                b.setCheckable(True)
                b.setCursor(Qt.CursorShape.PointingHandCursor)
                b.clicked.connect(lambda _, n=n: self.picked.emit(n))
                self.group.addButton(b, i)
                self.lay.addWidget(b)
        self.empty.setVisible(not names)
        for b in self.group.buttons():
            b.setChecked(b.text() == current)


class Guide(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.step = 0
        self.setWindowTitle("Welcome to Tabyam")
        self.setMinimumSize(640, 540)
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(16)
        self.stack = QStackedWidget()
        root.addWidget(self.stack, 1)

        a = QWidget()
        al = QVBoxLayout(a)
        al.setContentsMargins(0, 0, 0, 0)
        al.setSpacing(12)
        al.addWidget(win.lab("Welcome to Tabyam", "page"))
        al.addWidget(win.lab("Your trackpad, as a tablet. Wherever your finger lands is wherever the cursor lands.", "hint"))
        al.addSpacing(12)
        rows = (
            ("1", "Pick your touchpad", "Pick the trackpad that will be used as a drawing tablet. Most laptops have one~"),
            ("2", "Shape your area", "Map a suitable area for whatever you intend to use it for."),
            ("3", "Press Run", "Press Run and your trackpad will function like a drawing tablet. Setup a toggle keybind in the Settings tab to Run and Kill Tabyam conveniently."),
        )
        for n, t, d in rows:
            row = QHBoxLayout()
            row.setSpacing(12)
            num = win.lab(n, "num")
            num.setFixedWidth(16)
            num.setAlignment(Qt.AlignmentFlag.AlignTop)
            col = QVBoxLayout()
            col.setSpacing(2)
            col.addWidget(win.lab(t, "step"))
            col.addWidget(win.lab(d, "hint"))
            row.addWidget(num)
            row.addLayout(col, 1)
            al.addLayout(row)
            al.addSpacing(4)
        al.addStretch()
        self.stack.addWidget(a)

        b = QWidget()
        bl = QVBoxLayout(b)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(8)
        bl.addWidget(win.lab("Pick your touchpad", "page"))
        bl.addWidget(win.lab("Select \"one\" of the detected trackpads from this dropdown list to be used as a drawing tablet.", "hint"))
        bl.addSpacing(8)
        self.picker = DevicePicker()
        self.picker.picked.connect(win.on_device)
        win.pickers.append(self.picker)
        self.picker.set_devices(win.devices, win.pad["name"] if win.pad else "")
        bl.addWidget(self.picker)
        rs = QPushButton("Rescan")
        rs.setObjectName("seg")
        rs.setCursor(Qt.CursorShape.PointingHandCursor)
        rs.clicked.connect(win.on_rescan)
        rr = QHBoxLayout()
        rr.addWidget(rs)
        rr.addStretch()
        bl.addLayout(rr)
        bl.addStretch()
        self.stack.addWidget(b)

        m = QWidget()
        ml = QVBoxLayout(m)
        ml.setContentsMargins(0, 0, 0, 0)
        ml.setSpacing(8)
        ml.addWidget(win.lab("Map your area", "page"))
        ml.addWidget(win.lab("Drag the box to move it, drag a dot to resize it, or scroll over it to scale it.", "hint"))
        ml.addSpacing(8)
        self.areabox = Canvas()
        self.areabox.accent = win.canvas.accent
        self.areabox.pal = win.canvas.pal
        self.areabox.aspect = win.canvas.aspect
        self.areabox.area = win.canvas.area
        self.areabox.changed.connect(win.on_drag)
        self.areabox.sized.connect(win.on_sized)
        self.areabox.done.connect(win.commit)
        ml.addWidget(self.areabox, 1)
        self.stack.addWidget(m)

        c = QWidget()
        cl = QVBoxLayout(c)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(8)
        cl.addWidget(win.lab("Try it out", "page"))
        cl.addWidget(win.lab("Scribble with your trackpad. Only touches inside your area draw.", "hint"))
        cl.addSpacing(8)
        self.bench = win.make_board()
        cl.addWidget(self.bench, 1)
        self.stack.addWidget(c)

        k = QWidget()
        kl = QVBoxLayout(k)
        kl.setContentsMargins(0, 0, 0, 0)
        kl.setSpacing(8)
        kl.addWidget(win.lab("Set a toggle keybind", "page"))
        kl.addWidget(win.lab("Click the button, then hold up to 3 keys and let go to save. Press them anytime to turn Tabyam on or off.", "hint"))
        kl.addSpacing(16)
        kr = QHBoxLayout()
        kr.setSpacing(8)
        self.keybtn = QPushButton(pretty(win.conf["stop"]))
        self.keybtn.setObjectName("seg")
        self.keybtn.setMinimumWidth(180)
        self.keybtn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.keybtn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.keybtn.clicked.connect(win.on_record)
        kc = QPushButton("Clear")
        kc.setObjectName("seg")
        kc.setCursor(Qt.CursorShape.PointingHandCursor)
        kc.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        kc.clicked.connect(win.on_clear)
        kr.addWidget(self.keybtn)
        kr.addWidget(kc)
        kr.addStretch()
        kl.addLayout(kr)
        kl.addStretch()
        self.stack.addWidget(k)

        z = QWidget()
        zl = QVBoxLayout(z)
        zl.setContentsMargins(0, 0, 0, 0)
        zl.setSpacing(8)
        zl.addWidget(win.lab("That's it!", "page"))
        zl.addWidget(win.lab("You're all set. Press Run and enjoy Tabyam~", "hint"))
        zl.addStretch()
        self.stack.addWidget(z)

        self.poll = QTimer(self)
        self.poll.setInterval(100)
        self.poll.timeout.connect(self.sync_rec)
        self.poll.start()

        foot = QHBoxLayout()
        foot.setSpacing(8)
        self.count = win.lab("", "hint")
        self.skip = QPushButton("Skip")
        self.back = QPushButton("Back")
        self.fwd = QPushButton("Next")
        for btn, name in ((self.skip, "seg"), (self.back, "seg"), (self.fwd, "go")):
            btn.setObjectName(name)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.fwd.setMinimumWidth(110)
        foot.addWidget(self.count)
        foot.addStretch()
        foot.addWidget(self.skip)
        foot.addWidget(self.back)
        foot.addWidget(self.fwd)
        root.addLayout(foot)
        self.skip.clicked.connect(self.reject)
        self.back.clicked.connect(lambda: self.show_step(self.step - 1))
        self.fwd.clicked.connect(self.advance)
        self.show_step(0)

    def keyPressEvent(self, ev):
        if self.win.rec:
            ev.accept()
            return
        super().keyPressEvent(ev)

    def sync_rec(self):
        busy = self.win.rec is not None
        for b in (self.skip, self.back, self.fwd):
            if b.isEnabled() == busy:
                b.setEnabled(not busy)

    def show_step(self, i):
        if i != 4 and self.win.rec:
            self.win.cancel_record()
        self.step = i
        self.stack.setCurrentIndex(i)
        last = self.stack.count() - 1
        self.count.setText(f"{i + 1} of {last + 1}")
        self.back.setVisible(i > 0)
        self.skip.setVisible(i < last)
        self.fwd.setText("Exit" if i == last else "Next")
        if i == 2:
            self.areabox.area = self.win.canvas.area
            self.areabox.update()
        self.win.update_watch()

    def advance(self):
        if self.step == self.stack.count() - 1:
            self.accept()
        else:
            self.show_step(self.step + 1)

    def done(self, r):
        w = self.win
        self.poll.stop()
        if w.rec:
            w.cancel_record()
        w.conf["seen"] = True
        save_conf(w.conf)
        if self.bench in w.benches:
            w.benches.remove(self.bench)
        if self.picker in w.pickers:
            w.pickers.remove(self.picker)
        w.guide = None
        super().done(r)
        w.update_watch()


class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("root")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setWindowTitle("Tabyam")
        self.conf = load_conf()
        self.pad = None
        self.proc = None
        self.rec = None
        self.lis = None
        self.t0 = 0.0
        self.err = ""
        self.pw, self.ph = 1816.0, 1101.0
        self.devices = []
        self.pickers = []
        self.benches = []
        self.guide = None
        self.wat = None
        self.wdev = ""
        self.wbuf = ""
        ac = ACCENTS[self.conf["accent"]]
        pal = PAL[self.conf["theme"]]
        QApplication.instance().setStyleSheet(sheet(ac, pal))
        self.setWindowIcon(make_icon(ac))

        side = QFrame()
        side.setObjectName("side")
        side.setFixedWidth(220)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(16, 16, 16, 16)
        sl.setSpacing(4)
        sl.addWidget(self.lab("Tabyam", "title"))
        self.nav = QButtonGroup(self)
        for i, t in enumerate(("Area", "Test", "Settings")):
            b = QPushButton(t)
            b.setObjectName("nav")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            self.nav.addButton(b, i)
            sl.addWidget(b)
        self.nav.button(0).setChecked(True)
        sl.addStretch()
        self.status = self.lab("")
        self.devlabel = self.lab("", "hint")
        self.go = QPushButton("Run")
        self.go.setObjectName("go")
        self.go.setCheckable(True)
        self.go.setCursor(Qt.CursorShape.PointingHandCursor)
        self.go.clicked.connect(self.toggle)
        self.go.setToolTip("Start or stop Tabyam")
        box = QFrame()
        box.setObjectName("statusbox")
        bx = QVBoxLayout(box)
        bx.setContentsMargins(12, 10, 12, 10)
        bx.setSpacing(2)
        bx.addWidget(self.status)
        bx.addWidget(self.devlabel)
        sl.addWidget(box)
        sl.addSpacing(6)
        sl.addWidget(self.go)

        p1 = QWidget()
        o1 = QVBoxLayout(p1)
        o1.setContentsMargins(0, 0, 0, 0)
        o1.setSpacing(4)
        o1.addWidget(self.lab("Area", "page"))
        o1.addWidget(self.lab("Drag the box to move it, drag a dot to resize it, or scroll over it to scale it.", "hint"))
        o1.addSpacing(12)
        body = QWidget()
        h = QHBoxLayout(body)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(16)
        o1.addWidget(body, 1)
        self.canvas = Canvas()
        self.canvas.accent = QColor(ac)
        self.canvas.pal = pal
        c = self.conf
        self.canvas.area = [c["x"], c["y"], c["w"], c["h"]]
        self.canvas.changed.connect(self.on_drag)
        self.canvas.sized.connect(self.on_sized)
        self.canvas.done.connect(self.commit)
        self.canvas.setToolTip("Drag to move, drag a dot to resize, scroll to scale")
        left = QFrame()
        left.setObjectName("card")
        ll = QVBoxLayout(left)
        ll.setContentsMargins(16, 16, 16, 16)
        ll.setSpacing(12)
        ll.addWidget(self.canvas, 1)
        tr = QHBoxLayout()
        tr.setSpacing(12)
        tr.addWidget(self.lab("Tap to click"))
        self.tap2 = Seg(["On", "Off"], 0 if c["tap"] else 1)
        self.tap2.changed.connect(self.on_tap)
        tr.addWidget(self.tap2)
        tr.addStretch()
        ll.addLayout(tr)
        self.strip = QLabel()
        self.strip.setObjectName("strip")
        ll.addWidget(self.strip)
        h.addWidget(left, 1)

        col = QFrame()
        col.setObjectName("card")
        col.setFixedWidth(290)
        cl = QVBoxLayout(col)
        cl.setContentsMargins(16, 8, 16, 16)
        cl.setSpacing(6)
        cl.addWidget(self.lab("Ratio", "h"))
        self.presets = Presets()
        self.presets.picked.connect(self.on_preset)
        cl.addWidget(self.presets)
        cl.addSpacing(8)
        cl.addWidget(self.lab("Dimensions", "h"))
        self.sw = QDoubleSpinBox()
        self.sh = QDoubleSpinBox()
        for s, n in ((self.sw, "Width"), (self.sh, "Height")):
            s.setRange(10, 100)
            s.setDecimals(1)
            s.setSuffix(" %")
            s.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            s.valueChanged.connect(self.on_spin)
            r = QHBoxLayout()
            r.addWidget(self.lab(n))
            r.addStretch()
            r.addWidget(s)
            cl.addLayout(r)
        cl.addWidget(self.lab("Area can be moved around the pad by dragging.", "hint"))
        self.info = self.lab("", "hint")
        cl.addWidget(self.info)
        cl.addSpacing(8)
        cl.addWidget(self.lab("Profiles", "h"))
        self.pgrid = QGridLayout()
        self.pgrid.setSpacing(8)
        cl.addLayout(self.pgrid)
        cl.addWidget(self.lab("Right-click a profile to delete it.", "hint"))
        cl.addStretch()
        h.addWidget(col)

        p3 = QWidget()
        o3 = QVBoxLayout(p3)
        o3.setContentsMargins(0, 0, 0, 0)
        o3.setSpacing(4)
        o3.addWidget(self.lab("Test bench", "page"))
        o3.addWidget(self.lab("This test bench provides most necessary details to indicate how Tabyam works on your trackpad.", "hint"))
        o3.addSpacing(12)
        tc = QFrame()
        tc.setObjectName("card")
        tl = QVBoxLayout(tc)
        tl.setContentsMargins(16, 16, 16, 16)
        tl.addWidget(self.make_bench(), 1)
        o3.addWidget(tc, 1)

        p2 = QWidget()
        v = QVBoxLayout(p2)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(16)
        v.addWidget(self.lab("Settings", "page"))
        cols = QHBoxLayout()
        cols.setSpacing(16)
        c1 = QVBoxLayout()
        c1.setSpacing(16)
        c2 = QVBoxLayout()
        c2.setSpacing(16)
        cols.addLayout(c1, 1)
        cols.addLayout(c2, 1)
        v.addLayout(cols, 1)
        b1, bl = self.card("Behavior")
        bl.addWidget(self.lab("Tap to click"))
        self.tap = Seg(["On", "Off"], 0 if c["tap"] else 1)
        self.tap.changed.connect(self.on_tap)
        bl.addWidget(self.tap)
        bl.addWidget(self.lab("On by default, if turned off your trackpad won't click nor drag when used.", "hint"))
        bl.addSpacing(6)
        bl.addWidget(self.lab("Close to tray"))
        self.switch = Seg(["On", "Off"], 0 if c["sayori"] else 1)
        self.switch.changed.connect(self.dih_swih)
        bl.addWidget(self.switch)
        bl.addWidget(self.lab("Turning this option off requires Tabyam to be open at all times so it functions. Default is on.", "hint"))
        c1.addWidget(b1)
        bt, tl2 = self.card("Touchpad")
        picker = DevicePicker()
        picker.picked.connect(self.on_device)
        self.pickers.append(picker)
        tl2.addWidget(picker)
        rs = QPushButton("Rescan")
        rs.setObjectName("seg")
        rs.setCursor(Qt.CursorShape.PointingHandCursor)
        rs.clicked.connect(self.on_rescan)
        rr = QHBoxLayout()
        rr.addWidget(rs)
        rr.addStretch()
        tl2.addLayout(rr)
        tl2.addWidget(self.lab("The trackpad Tabyam turns into a tablet. Don't pretend like you have more than one~", "hint"))
        c1.addWidget(bt)
        bh, hl = self.card("User guide")
        gb = QPushButton("Open user guide")
        gb.setObjectName("seg")
        gb.setCursor(Qt.CursorShape.PointingHandCursor)
        gb.clicked.connect(self.open_guide)
        gr = QHBoxLayout()
        gr.addWidget(gb)
        gr.addStretch()
        hl.addLayout(gr)
        hl.addWidget(self.lab("A quick walkthrough: how it works, picking your pad and testing it.", "hint"))
        c1.addWidget(bh)
        c1.addStretch()
        b2, al = self.card("Appearance")
        al.addWidget(self.lab("Theme"))
        self.theme = Seg(["Dark", "Light"], 0 if c["theme"] == "dark" else 1)
        self.theme.changed.connect(self.on_theme)
        al.addWidget(self.theme)
        al.addSpacing(6)
        al.addWidget(self.lab("Color theme"))
        row = QHBoxLayout()
        row.setSpacing(10)
        self.dots = QButtonGroup(self)
        for i, col_ in enumerate(ACCENTS):
            d = QPushButton()
            d.setCheckable(True)
            d.setFixedSize(30, 30)
            d.setCursor(Qt.CursorShape.PointingHandCursor)
            d.setStyleSheet(f"QPushButton{{background:{col_};border-radius:15px;border:3px solid transparent;}}QPushButton:checked{{border:3px solid #9a9aa2;}}")
            self.dots.addButton(d, i)
            row.addWidget(d)
        row.addStretch()
        self.dots.button(c["accent"]).setChecked(True)
        self.dots.idClicked.connect(self.on_accent)
        al.addLayout(row)
        al.addWidget(self.lab("Alternative color for the app, pick to your taste.", "hint"))
        c2.addWidget(b2)
        b3, kl = self.card("Keybinds")
        kl.addWidget(self.lab("Toggle"))
        kr = QHBoxLayout()
        kr.setSpacing(8)
        self.keybtn = QPushButton(pretty(c["stop"]))
        self.keybtn.setObjectName("seg")
        self.keybtn.setMinimumWidth(180)
        self.keybtn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.keybtn.clicked.connect(self.on_record)
        clr = QPushButton("Clear")
        clr.setObjectName("seg")
        clr.setCursor(Qt.CursorShape.PointingHandCursor)
        clr.clicked.connect(self.on_clear)
        kr.addWidget(self.keybtn)
        kr.addWidget(clr)
        kr.addStretch()
        kl.addLayout(kr)
        kl.addWidget(self.lab("Click, then hold up to 3 keys and let go to save. Press them anytime to turn Tabyam on or off, even while a game has focus.", "hint"))
        c2.addWidget(b3)
        b4, lgl = self.card("Troubleshooting")
        lgb = QPushButton("Export logs")
        lgb.setObjectName("seg")
        lgb.setCursor(Qt.CursorShape.PointingHandCursor)
        lgb.clicked.connect(self.on_export)
        lgr = QHBoxLayout()
        lgr.addWidget(lgb)
        lgr.addStretch()
        lgl.addLayout(lgr)
        lgl.addWidget(self.lab("Saves a zip with Tabyam's logs and basic system info, nothing personal. Attach it when reporting a bug.", "hint"))
        c2.addWidget(b4)
        c2.addStretch()

        self.stack = QStackedWidget()
        self.stack.addWidget(p1)
        self.stack.addWidget(p3)
        self.stack.addWidget(p2)
        self.nav.idClicked.connect(self.on_nav)
        root = QHBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(16)
        root.addWidget(side)
        root.addWidget(self.stack, 1)

        self.sched = QTimer(self)
        self.sched.setSingleShot(True)
        self.sched.setInterval(300)
        self.sched.timeout.connect(self.restart)
        self.ticker = QTimer(self)
        self.ticker.setInterval(500)
        self.ticker.timeout.connect(self.poll)
        self.ticker.start()

        self.load_pad()
        self.sync()
        self.rebuild_profiles()
        self.update_status()
        self.start_listener()

    def lab(self, text, name=None):
        l = QLabel(text)
        l.setWordWrap(True)
        if name:
            l.setObjectName(name)
        return l

    def card(self, title):
        f = QFrame()
        f.setObjectName("card")
        l = QVBoxLayout(f)
        l.setContentsMargins(20, 12, 20, 20)
        l.setSpacing(8)
        l.addWidget(self.lab(title, "h"))
        return f, l

    def pal(self):
        return PAL[self.conf["theme"]]

    def load_pad(self):
        self.pad = None
        self.devices = []
        self.scan()
        self.refresh_pickers()
        for bn in self.benches:
            bn.update()

    def scan(self):
        try:
            r = subprocess.run(CORE_CMD + ["-list"], capture_output=True, text=True, timeout=10)
            if r.returncode != 0:
                lines = r.stderr.strip().splitlines()
                self.err = lines[-1] if lines else "Touchpad not detected."
                return
            self.devices = json.loads(r.stdout)
        except Exception as ex:
            self.err = str(ex)
            return
        if not self.devices:
            self.err = "Touchpad not detected."
            return
        want = self.conf["device"]
        self.pad = next((d for d in self.devices if d["name"] == want), self.devices[0])
        self.err = ""
        p = self.pad
        self.pw = p["w"] / p["rx"] if p["rx"] else float(p["w"])
        self.ph = p["h"] / p["ry"] if p["ry"] else float(p["h"])
        self.canvas.aspect = self.pw / self.ph
        for bn in self.benches:
            bn.aspect = self.canvas.aspect

    def sync(self):
        a = self.canvas.area
        for s, val in ((self.sw, a[2]), (self.sh, a[3])):
            s.blockSignals(True)
            s.setValue(round(val * 100, 1))
            s.blockSignals(False)
        self.canvas.update()
        self.refresh()

    def refresh(self):
        if self.pad:
            x, y, w, h = self.canvas.area
            W, H = self.pad["w"], self.pad["h"]
            self.info.setText(f"X {int(x * W)}   Y {int(y * H)}\nW {int(w * W)}   H {int(h * H)}")
        else:
            self.info.setText("")
        self.update_strip()

    def update_strip(self):
        x, y, w, h = self.canvas.area
        pd = self.pad
        if pd and pd["rx"] and pd["ry"]:
            size = f"{w * pd['w'] / pd['rx']:.0f} × {h * pd['h'] / pd['ry']:.0f} mm"
        else:
            size = f"{w * 100:.0f} × {h * 100:.0f} %"
        tap = "On" if self.conf["tap"] else "Off"
        if self.proc:
            s = int(time.monotonic() - self.t0)
            run = f"Operating {s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"
        else:
            run = "Stopped"
        self.strip.setText(f"Area {size}   ·   Tap {tap}   ·   {run}")

    def on_drag(self):
        self.refresh()
        if self.proc:
            self.sched.start()

    def on_sized(self):
        self.presets.clear()
        self.sync()
        if self.proc:
            self.sched.start()

    def commit(self):
        a = self.canvas.area
        self.conf.update(x=a[0], y=a[1], w=a[2], h=a[3])
        save_conf(self.conf)
        self.refresh()
        if self.proc:
            self.sched.start()

    def on_spin(self):
        a = self.canvas.area
        a[2] = self.sw.value() / 100
        a[3] = self.sh.value() / 100
        a[0] = min(a[0], 1 - a[2])
        a[1] = min(a[1], 1 - a[3])
        self.presets.clear()
        self.canvas.update()
        self.commit()

    def on_preset(self, i):
        r = PRESETS[i][1]
        a = self.canvas.area
        if r is None:
            fw = fh = 1.0
        elif r == "q":
            fw = fh = 0.5
        else:
            k = (r[0] / r[1]) * self.ph / self.pw
            fw, fh = (1.0, 1 / k) if k >= 1 else (k, 1.0)
        cx, cy = a[0] + a[2] / 2, a[1] + a[3] / 2
        a[2], a[3] = fw, fh
        a[0] = clamp(cx - fw / 2, 0, 1 - fw)
        a[1] = clamp(cy - fh / 2, 0, 1 - fh)
        self.sync()
        self.commit()

    def rebuild_profiles(self):
        while self.pgrid.count():
            it = self.pgrid.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        names = list(self.conf["profiles"])
        for i, n in enumerate(names):
            b = QPushButton(n)
            b.setObjectName("seg")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _, n=n: self.load_profile(n))
            b.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            b.customContextMenuRequested.connect(lambda pos, n=n, b=b: self.prof_menu(n, b, pos))
            self.pgrid.addWidget(b, i // 2, i % 2)
        add = QPushButton("+ Save")
        add.setObjectName("seg")
        add.setCursor(Qt.CursorShape.PointingHandCursor)
        add.clicked.connect(self.save_profile)
        self.pgrid.addWidget(add, len(names) // 2, len(names) % 2)

    def save_profile(self):
        name, ok = QInputDialog.getText(self, "Save profile", "Name")
        name = name.strip()[:14]
        if not ok or not name:
            return
        a = self.canvas.area
        self.conf["profiles"][name] = {"x": a[0], "y": a[1], "w": a[2], "h": a[3], "tap": self.conf["tap"]}
        save_conf(self.conf)
        self.rebuild_profiles()

    def load_profile(self, n):
        d = self.conf["profiles"].get(n)
        if not d:
            return
        try:
            w = clamp(float(d["w"]), 0.1, 1.0)
            h = clamp(float(d["h"]), 0.1, 1.0)
            x = clamp(float(d["x"]), 0.0, 1 - w)
            y = clamp(float(d["y"]), 0.0, 1 - h)
        except Exception:
            return
        self.canvas.area[:] = [x, y, w, h]
        self.presets.clear()
        self.sync()
        self.on_tap(0 if d.get("tap", True) else 1)
        self.commit()

    def prof_menu(self, n, b, pos):
        m = QMenu(self)
        act = m.addAction("Delete")
        if m.exec(b.mapToGlobal(pos)) == act:
            self.conf["profiles"].pop(n, None)
            save_conf(self.conf)
            self.rebuild_profiles()

    def on_tap(self, i):
        self.tap.set(i)
        self.tap2.set(i)
        self.conf["tap"] = i == 0
        save_conf(self.conf)
        if self.proc and self.proc.poll() is None:
            self.proc.send_signal(signal.SIGUSR1 if self.conf["tap"] else signal.SIGUSR2)
        self.update_strip()

    def dih_swih(self, i):
        self.switch.set(i)
        self.conf["sayori"] = i == 0
        save_conf(self.conf)

    def apply_style(self):
        ac = ACCENTS[self.conf["accent"]]
        pal = self.pal()
        QApplication.instance().setStyleSheet(sheet(ac, pal))
        self.setWindowIcon(make_icon(ac))
        self.canvas.accent = QColor(ac)
        self.canvas.pal = pal
        self.canvas.update()
        for bn in self.benches:
            bn.accent = QColor(ac)
            bn.pal = pal
            bn.update()
        self.update_status()

    def on_accent(self, i):
        self.conf["accent"] = i
        save_conf(self.conf)
        self.apply_style()

    def on_theme(self, i):
        self.conf["theme"] = "dark" if i == 0 else "light"
        save_conf(self.conf)
        self.apply_style()

    def start_listener(self):
        self.stop_listener()
        if not self.conf["stop"]:
            return
        self.lis = QProcess(self)
        self.lis.readyReadStandardOutput.connect(self.lis_out)
        self.lis.finished.connect(self.lis_done)
        self.lis.start(PY, [CORE, "-listen", "-keys", *self.conf["stop"]])

    def stop_listener(self):
        l, self.lis = self.lis, None
        if l:
            l.kill()
            l.waitForFinished(500)
            l.deleteLater()

    def lis_out(self):
        if not self.lis:
            return
        for line in bytes(self.lis.readAllStandardOutput()).decode().splitlines():
            if line.strip() == "toggle":
                self.hotkey()

    def lis_done(self):
        l = self.lis
        self.lis = None
        if l is None:
            return
        msg = bytes(l.readAllStandardError()).decode().strip()
        if msg:
            self.err = msg.splitlines()[-1]
            self.update_status()
        l.deleteLater()

    def hotkey(self):
        self.go.setChecked(not self.go.isChecked())
        self.toggle()

    def on_export(self):
        import platform
        import zipfile
        from PyQt6.QtCore import QT_VERSION_STR
        from PyQt6.QtWidgets import QFileDialog, QMessageBox

        dest, _ = QFileDialog.getSaveFileName(self, "Export logs", os.path.expanduser("~/tabyam-logs.zip"), "Zip (*.zip)")
        if not dest:
            return
        distro = ""
        try:
            with open("/etc/os-release") as f:
                for line in f:
                    if line.startswith("PRETTY_NAME="):
                        distro = line.split("=", 1)[1].strip().strip(chr(34))
        except OSError:
            pass
        info = [
            "Tabyam: " + VERSION,
            "Distro: " + distro,
            "Kernel: " + platform.release(),
            "Python: " + platform.python_version(),
            "Qt: " + QT_VERSION_STR,
            "Session: " + os.environ.get("XDG_SESSION_TYPE", "unknown"),
            "Desktop: " + os.environ.get("XDG_CURRENT_DESKTOP", "unknown"),
            "Touchpad: " + (self.pad["name"] if self.pad else "none"),
            "Running: " + str(self.proc is not None),
            "Last error: " + (self.err or "none"),
        ]
        try:
            with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
                z.writestr("info.txt", "\n".join(info) + "\n")
                if os.path.exists(CONF):
                    z.write(CONF, "config.json")
                if os.path.isdir(LOGDIR):
                    for n in sorted(os.listdir(LOGDIR)):
                        if n.startswith("tabyam.log"):
                            z.write(os.path.join(LOGDIR, n), n)
        except OSError as ex:
            log.error("export failed: %s", ex)
            QMessageBox.warning(self, "Tabyam", "Uh oh! I couldn't write the logs file.")
            return
        log.info("logs exported to %s", dest)
        QMessageBox.information(self, "Tabyam", "Logs saved to " + dest)

    def set_keytext(self, t):
        self.keybtn.setText(t)
        g = self.guide
        if g is not None and hasattr(g, "keybtn"):
            g.keybtn.setText(t)

    def on_record(self):
        if self.rec:
            self.cancel_record()
            return
        self.stop_listener()
        self.rec = QProcess(self)
        self.rec.readyReadStandardOutput.connect(self.rec_out)
        self.rec.finished.connect(self.rec_done)
        self.rec.start(PY, [CORE, "-record"])
        self.set_keytext("Press keys…")

    def rec_out(self):
        if not self.rec:
            return
        for line in bytes(self.rec.readAllStandardOutput()).decode().splitlines():
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if d["done"]:
                self.conf["stop"] = d["keys"]
                save_conf(self.conf)
            else:
                self.set_keytext(pretty(d["keys"]) + " …")

    def rec_done(self):
        r = self.rec
        self.rec = None
        if r is None:
            return
        msg = bytes(r.readAllStandardError()).decode().strip()
        if msg:
            self.err = msg.splitlines()[-1]
            self.update_status()
        self.set_keytext(pretty(self.conf["stop"]))
        r.deleteLater()
        self.start_listener()

    def cancel_record(self):
        r, self.rec = self.rec, None
        if r:
            r.kill()
            r.waitForFinished(500)
            r.deleteLater()
        self.set_keytext(pretty(self.conf["stop"]))
        self.start_listener()

    def on_clear(self):
        self.cancel_record()
        self.conf["stop"] = []
        save_conf(self.conf)
        self.set_keytext(pretty([]))
        self.start_listener()

    def refresh_pickers(self):
        cur = self.pad["name"] if self.pad else ""
        for pk in self.pickers:
            pk.set_devices(self.devices, cur)

    def make_bench(self):
        bn = Bench()
        bn.accent = QColor(ACCENTS[self.conf["accent"]])
        bn.pal = self.pal()
        bn.aspect = self.canvas.aspect
        bn.area = self.canvas.area
        self.benches.append(bn)
        return bn

    def make_board(self):
        bn = WhiteBoard()
        bn.accent = QColor(ACCENTS[self.conf["accent"]])
        bn.pal = self.pal()
        bn.aspect = self.canvas.aspect
        bn.area = self.canvas.area
        self.benches.append(bn)
        return bn

    def on_nav(self, i):
        self.stack.setCurrentIndex(i)
        self.update_watch()

    def on_device(self, name):
        self.conf["device"] = name
        save_conf(self.conf)
        was = self.proc is not None
        if was:
            self.stop_core()
        self.load_pad()
        self.sync()
        if was:
            self.start_core()
        self.update_status()

    def on_rescan(self):
        self.on_device(self.conf["device"])

    def open_guide(self):
        if self.guide:
            self.guide.raise_()
            return
        self.guide = Guide(self)
        self.guide.open()

    def update_watch(self):
        page = self.stack.currentIndex() == 1 and self.isVisible()
        guide = self.guide is not None and self.guide.step == 3
        want = (page or guide) and self.proc is None and self.pad is not None
        note = ""
        if self.proc is not None:
            note = "Uh oh! Tabyam is already running, kill it to start the test."
        elif self.pad is None:
            note = self.err if self.err.startswith("Uh oh") else "I can't quite detect a trackpad sweetie~"
        for bn in self.benches:
            bn.note = note
            bn.update()
        if not want:
            self.stop_watch()
            return
        name = self.pad["name"]
        if self.wat is not None and self.wdev == name:
            return
        self.stop_watch()
        w = QProcess(self)
        w.readyReadStandardOutput.connect(self.watch_out)
        w.finished.connect(self.watch_done)
        w.start(CORE_CMD[0], CORE_CMD[1:] + ["-watch", "-device", name])
        self.wat = w
        self.wdev = name
        self.wbuf = ""

    def stop_watch(self):
        w, self.wat = self.wat, None
        self.wdev = ""
        if w:
            w.blockSignals(True)
            w.kill()
            w.waitForFinished(500)
            w.deleteLater()

    def watch_out(self):
        if not self.wat:
            return
        self.wbuf += bytes(self.wat.readAllStandardOutput()).decode(errors="ignore")
        *lines, self.wbuf = self.wbuf.split("\n")
        for line in lines:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            for bn in self.benches:
                bn.feed(d["x"], d["y"], d["d"])

    def watch_done(self):
        w = self.wat
        self.wat = None
        self.wdev = ""
        if w is None:
            return
        msg = bytes(w.readAllStandardError()).decode().strip()
        if msg:
            for bn in self.benches:
                bn.note = msg.splitlines()[-1]
                bn.update()
        w.deleteLater()

    def showEvent(self, ev):
        super().showEvent(ev)
        self.update_watch()

    def hideEvent(self, ev):
        super().hideEvent(ev)
        self.update_watch()

    def toggle(self):
        if self.go.isChecked():
            self.start_core()
        else:
            self.stop_core()
        self.update_status()

    def start_core(self):
        self.err = ""
        if self.pad is None:
            self.load_pad()
            self.sync()
            if self.pad is None:
                return
        x, y, w, h = self.canvas.area
        W, H = self.pad["w"], self.pad["h"]
        cmd = CORE_CMD + ["-device", self.pad["name"], "-area", str(int(x * W)), str(int(y * H)), str(int(w * W)), str(int(h * H))]
        if not self.conf["tap"]:
            cmd.append("-notap")
        self.proc = subprocess.Popen(cmd, stderr=subprocess.PIPE, text=True)
        log.info("core started: %s", " ".join(cmd))
        self.t0 = time.monotonic()

    def stop_core(self):
        p, self.proc = self.proc, None
        if p is None:
            return
        log.info("core stopping")
        if p.poll() is None:
            p.send_signal(signal.SIGINT)
            try:
                p.wait(2)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
        if p.stderr:
            p.stderr.close()

    def restart(self):
        if self.proc:
            self.stop_core()
            self.start_core()
            self.update_status()

    def poll(self):
        p = self.proc
        if p and p.poll() is not None:
            msg = p.stderr.read().strip() if p.stderr else ""
            self.proc = None
            log.warning("core exited with code %s: %s", p.returncode, msg or "no output")
            if msg:
                self.err = msg.splitlines()[-1]
            elif p.returncode not in (0, -2, 130):
                self.err = "And it just stopped. Flee the divine~"
            self.update_status()
        self.update_strip()

    def update_status(self):
        pal = self.pal()
        on = self.proc is not None
        self.go.setChecked(on)
        self.go.setText("Kill" if on else "Run")
        if on:
            self.status.setText("● Operating")
            self.status.setStyleSheet(f"color: {pal['ok']}; font-weight: 700;")
        elif self.err:
            self.status.setText(self.err)
            self.status.setStyleSheet(f"color: {pal['err']};")
        else:
            self.status.setText("● Stopped")
            self.status.setStyleSheet(f"color: {pal['mute']}; font-weight: 700;")
        self.devlabel.setText(self.pad["name"] if self.pad else "")
        self.update_strip()
        self.update_watch()

    def closeEvent(self, ev):
        if self.conf["sayori"] and not getattr(self, "quitting", False) and QSystemTrayIcon.isSystemTrayAvailable():
            ev.ignore()
            self.hide()
            return
        self.cancel_record()
        self.stop_listener()
        self.stop_watch()
        self.stop_core()
        super().closeEvent(ev)
        QApplication.instance().quit()


app = QApplication(sys.argv)
app.setStyle("Fusion")
app.setApplicationName("Tabyam")
app.setApplicationDisplayName("Tabyam")
app.setDesktopFileName("tabyam")
from PyQt6.QtWidgets import QMenu, QSystemTrayIcon

app.setQuitOnLastWindowClosed(False)
from PyQt6.QtNetwork import QLocalServer, QLocalSocket

inst_name = "tabyam-instance-" + str(os.getuid())
probe = QLocalSocket()
probe.connectToServer(inst_name)
if probe.waitForConnected(300):
    probe.write(b"show")
    probe.flush()
    probe.waitForBytesWritten(300)
    from PyQt6.QtWidgets import QMessageBox

    box = QMessageBox()
    box.setWindowTitle("Tabyam")
    box.setText("Uh oh! There is already a Tabyam instance running.")
    box.setInformativeText("Check your system tray for the Tabyam icon, or kill the existing Tabyam instance to run a new one.")
    box.exec()
    sys.exit(0)
QLocalServer.removeServer(inst_name)
inst_server = QLocalServer()
inst_server.listen(inst_name)
win = Window()
win.resize(1100, 720)
win.setMinimumSize(1000, 640)
win.show()
if not win.conf["seen"]:
    QTimer.singleShot(250, win.open_guide)

tray = QSystemTrayIcon(QIcon(os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "icon.svg")), app)
menu = QMenu()


def show_win():
    win.showNormal()
    win.raise_()
    win.activateWindow()


def quit_app():
    win.quitting = True
    win.close()
    app.quit()


act = menu.addAction("Run")
act.triggered.connect(win.go.click)
menu.addAction("Quit").triggered.connect(quit_app)
tray.setContextMenu(menu)


def on_second_launch():
    conn = inst_server.nextPendingConnection()
    if conn is not None:
        conn.disconnectFromServer()
    show_win()


inst_server.newConnection.connect(on_second_launch)
tray.activated.connect(lambda r: show_win() if r == QSystemTrayIcon.ActivationReason.Trigger else None)


def refresh_tray():
    on = win.proc is not None
    act.setText("Kill" if on else "Run")
    tray.setToolTip("Tabyam: " + ("Active" if on else "Idle"))


from PyQt6.QtCore import QTimer

timer = QTimer()
timer.timeout.connect(refresh_tray)
timer.start(500)
refresh_tray()
tray.show()
sys.exit(app.exec())
