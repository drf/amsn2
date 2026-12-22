import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPalette, QPixmap

from papyon.profile import Presence

from amsn2 import paths

PRESENCES = [
    (Presence.ONLINE, "Online", "online"),
    (Presence.BUSY, "Busy", "busy"),
    (Presence.BE_RIGHT_BACK, "Be Right Back", "away"),
    (Presence.AWAY, "Away", "away"),
    (Presence.ON_THE_PHONE, "On The Phone", "phone"),
    (Presence.OUT_TO_LUNCH, "Out To Lunch", "away"),
    (Presence.INVISIBLE, "Appear Offline", "offline"),
]

_NAMES = dict((p, n) for p, n, _ in PRESENCES)
_NAMES[Presence.IDLE] = "Away"
_NAMES[Presence.OFFLINE] = "Offline"
_ICONS = dict((p, i) for p, _, i in PRESENCES)
_ICONS[Presence.IDLE] = "away"
_ICONS[Presence.OFFLINE] = "offline"

_cache = {}


def presence_name(p):
    return _NAMES.get(p, "Online")


def presence_icon(p, blocked=False):
    name = "blocked" if blocked else _ICONS.get(p, "online")
    if name not in _cache:
        _cache[name] = QIcon(paths.status_icon(name))
    return _cache[name]


def app_icon():
    if "app" not in _cache:
        _cache["app"] = QIcon(paths.theme("amsn2-escargot.png"))
    return _cache["app"]


def nopic_path():
    return paths.theme("displaypic", "default", "nopic.png")


def dp_pixmap(path, size, presence=None):
    pm = QPixmap(path) if path and os.path.exists(path) else QPixmap(nopic_path())
    if pm.isNull():
        pm = QPixmap(size, size)
        pm.fill(QColor("#dfe8f5"))
    pm = pm.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                   Qt.TransformationMode.SmoothTransformation)
    out = QPixmap(size + 6, size + 6)
    out.fill(Qt.GlobalColor.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    color = {"online": "#4fbf3a", "busy": "#d23c2a", "away": "#e8a317",
             "phone": "#d23c2a", "offline": "#9aa6b5"}.get(_ICONS.get(presence, "offline"), "#9aa6b5")
    frame = QPainterPath()
    frame.addRoundedRect(0, 0, size + 6, size + 6, 7, 7)
    p.fillPath(frame, QColor(color))
    clip = QPainterPath()
    clip.addRoundedRect(3, 3, size, size, 5, 5)
    p.setClipPath(clip)
    p.drawPixmap(3, 3, pm, (pm.width() - size) // 2, (pm.height() - size) // 2, size, size)
    p.end()
    return out


def palette():
    p = QPalette()
    R = QPalette.ColorRole
    G = QPalette.ColorGroup
    colors = {
        R.Window: "#eef4fc", R.WindowText: "#10233f", R.Base: "#ffffff",
        R.AlternateBase: "#f3f7fd", R.Text: "#10233f", R.Button: "#e6eef9",
        R.ButtonText: "#10233f", R.BrightText: "#ffffff", R.Highlight: "#3b7ed4",
        R.HighlightedText: "#ffffff", R.ToolTipBase: "#ffffe8", R.ToolTipText: "#10233f",
        R.Link: "#1a5fb4", R.LinkVisited: "#6a3fb4", R.PlaceholderText: "#8a99ad",
        R.Light: "#ffffff", R.Midlight: "#dfe8f5", R.Mid: "#b9cbe4", R.Dark: "#8ea6c6", R.Shadow: "#5b6f8c",
    }
    for role, c in colors.items():
        p.setColor(role, QColor(c))
    for role, c in ((R.WindowText, "#9aa6b5"), (R.Text, "#9aa6b5"), (R.ButtonText, "#9aa6b5"), (R.Base, "#f2f5f9")):
        p.setColor(G.Disabled, role, QColor(c))
    return p


STYLESHEET = """
QMainWindow, QDialog#amsnDialog { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #e4eefb, stop:0.35 #f5f9fe, stop:1 #ffffff); }
QWidget#header { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #cfe0f7, stop:1 #e9f1fc); border-bottom: 1px solid #a9c1e2; }
QLabel#nick { font-size: 13pt; font-weight: bold; color: #1b3d6e; }
QLabel#psm { color: #4d6585; }
QLabel#title { font-size: 15pt; font-weight: bold; color: #1b3d6e; }
QLabel#hint { color: #6a7d96; }
QLabel#error { color: #b3261e; }
QPushButton#primary { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #6fa7ec, stop:1 #2f6fc4); color: white; border: 1px solid #2a5ea6; border-radius: 4px; padding: 6px 18px; font-weight: bold; }
QPushButton#primary:hover { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #84b6f1, stop:1 #3b7ed4); }
QPushButton#primary:disabled { background: #a9bcd6; border-color: #93a8c4; color: #eef3fa; }
QLineEdit, QComboBox, QTextEdit { padding: 3px 5px; border: 1px solid #a9bfdc; border-radius: 3px; background: white; color: #10233f; selection-background-color: #3b7ed4; }
QLineEdit:focus, QComboBox:focus { border: 1px solid #3b7ed4; }
QLineEdit:disabled, QComboBox:disabled { background: #f2f5f9; color: #8a99ad; }
QComboBox::drop-down { border: none; width: 18px; }
QMenuBar { background: transparent; color: #10233f; }
QMenuBar::item:selected { background: #cfe2fb; border-radius: 3px; }
QMenu { background: white; color: #10233f; border: 1px solid #a9bfdc; }
QMenu::item:selected { background: #cfe2fb; color: #10233f; }
QCheckBox, QRadioButton, QLabel { color: #10233f; }
QProgressBar { border: 1px solid #a9bfdc; border-radius: 3px; background: white; }
QProgressBar::chunk { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #6fa7ec, stop:1 #2f6fc4); border-radius: 2px; }
QTreeWidget#contacts { border: none; background: transparent; }
QTreeWidget#contacts::item { padding: 2px; }
QTreeWidget#contacts::item:selected { background: #cfe2fb; color: black; border-radius: 3px; }
QTextBrowser#history { border: 1px solid #b9cbe4; border-radius: 4px; background: white; }
QTextEdit#input { border: 1px solid #b9cbe4; border-radius: 4px; background: white; }
QToolBar#chatbar { border: none; background: transparent; spacing: 2px; }
QLineEdit#inline { border: 1px solid transparent; background: transparent; padding: 1px 2px; }
QLineEdit#inline:hover { border: 1px solid #a9c1e2; background: rgba(255,255,255,0.6); }
QLineEdit#inline:focus { border: 1px solid #5d93d6; background: white; }
QToolButton::menu-indicator { image: none; width: 0px; }
QFrame#transfer { background: #f1f6fd; border: 1px solid #b9cbe4; border-radius: 4px; }
"""
