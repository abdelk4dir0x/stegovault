"""
StegoVault 2.0 — Universal Concealment Suite
============================================
A local-only security workstation for concealing any file inside any carrier.

Channels
  · Stealth LSB      — invisible embedding for raster-image carriers
  · Append Envelope  — universal embedding for every file format

Custom-painted PyQt5 interface with a complete brand system.
"""

from __future__ import annotations

import math
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PyQt5.QtCore import (
    QEvent, QPointF, QRectF, QSize, Qt, QThread, QTimer, pyqtSignal,
)
from PyQt5.QtGui import (
    QBrush, QColor, QCursor, QFont, QFontDatabase, QFontMetrics,
    QIcon, QImageReader, QKeySequence, QLinearGradient, QPainter,
    QPainterPath, QPalette, QPen, QPixmap,
)
from PyQt5.QtWidgets import (
    QApplication, QButtonGroup, QFileDialog, QFrame, QGraphicsDropShadowEffect,
    QHBoxLayout, QLabel, QLineEdit, QMainWindow, QPushButton, QScrollArea,
    QShortcut, QSizeGrip, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget,
)

import stego_engine as SE


# ═══════════════════════════════════════════════════════════════
#  BRAND / DESIGN TOKENS
# ═══════════════════════════════════════════════════════════════

BRAND       = "STEGOVAULT"
BRAND_SUB   = "UNIVERSAL CONCEALMENT SUITE"
VERSION     = "2.0.0"
TAGLINE     = "CONCEAL ANYTHING · INSIDE ANYTHING"

C = {
    "bg":       "#05070B",
    "bg2":      "#070A0F",
    "panel":    "#090D14",
    "card":     "#0D121B",
    "card2":    "#111826",
    "inset":    "#080C13",
    "border":   "#19212E",
    "border2":  "#263141",
    "border3":  "#34435C",
    "text":     "#E9EFFA",
    "text2":    "#96A4BC",
    "text3":    "#5C6A82",
    "accent":   "#3DF2B0",
    "accent2":  "#2AC8FF",
    "violet":   "#8B6CFF",
    "gold":     "#F5B841",
    "red":      "#FF4D6D",
    "orange":   "#FF8A3D",
}

FONT = "Segoe UI"
MONO = "Consolas"

MAX_PASS_MIN = 8

CATEGORIES = {
    "image":   {".png", ".jpg", ".jpeg", ".bmp", ".gif", ".tif", ".tiff",
                ".webp", ".heic", ".avif", ".ico"},
    "pdf":     {".pdf"},
    "archive": {".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz",
                ".docx", ".xlsx", ".pptx", ".odt", ".ods", ".epub"},
    "audio":   {".mp3", ".wav", ".flac", ".aac", ".ogg", ".m4a", ".opus"},
    "video":   {".mp4", ".mov", ".mkv", ".avi", ".webm", ".wmv", ".m4v"},
    "text":    {".txt", ".md", ".json", ".csv", ".log", ".xml", ".html",
                ".htm", ".css", ".js", ".ts", ".py", ".c", ".cpp", ".rs"},
    "binary":  {".exe", ".dll", ".bin", ".dat", ".iso", ".img", ".apk"},
}

CAT_LABEL = {
    "image": "IMAGE", "pdf": "PDF", "archive": "ARCHIVE", "audio": "AUDIO",
    "video": "VIDEO", "text": "TEXT", "binary": "BINARY", "folder": "FOLDER",
    "file": "FILE",
}

CAT_COLOR = {
    "image": "accent", "pdf": "red", "archive": "violet", "audio": "accent2",
    "video": "orange", "text": "text2", "binary": "gold", "folder": "gold",
    "file": "text2",
}


def init_theme():
    global FONT, MONO
    families = set(QFontDatabase().families())
    for name in ("Segoe UI Variable Text", "Segoe UI Variable Display",
                 "Segoe UI", "Inter", "SF Pro Display", "Helvetica Neue", "Arial"):
        if name in families:
            FONT = name
            break
    for name in ("Cascadia Mono", "JetBrains Mono", "Consolas", "Courier New"):
        if name in families:
            MONO = name
            break


def ui_font(size=11, weight=QFont.Normal, spacing=0.0, mono=False, italic=False):
    f = QFont(MONO if mono else FONT)
    f.setPixelSize(int(size))
    f.setWeight(int(weight))
    if spacing:
        f.setLetterSpacing(QFont.AbsoluteSpacing, float(spacing))
    f.setItalic(italic)
    return f


def label(text="", size=11, color=None, weight=QFont.Normal, spacing=0.0,
          mono=False, wrap=False, rich=False, align=None):
    w = QLabel(text)
    w.setFont(ui_font(size, weight, spacing, mono))
    w.setStyleSheet(f"color:{color or C['text']}; background:transparent; border:none;")
    if wrap:
        w.setWordWrap(True)
    if rich:
        w.setTextFormat(Qt.RichText)
    if align is not None:
        w.setAlignment(align)
    return w


def micro(text="", color=None, size=8, spacing=1.5, weight=75):
    return label(text, size, color or C["text3"], weight, spacing)


def qcolor(value):
    return value if isinstance(value, QColor) else QColor(value)


def alpha_color(hex_color, alpha):
    c = QColor(hex_color)
    c.setAlpha(int(alpha))
    return c


def rgba(hex_color, alpha):
    c = QColor(hex_color)
    return f"rgba({c.red()},{c.green()},{c.blue()},{int(alpha)})"


def blend(hex_a, hex_b, t):
    a, b = QColor(hex_a), QColor(hex_b)
    return QColor(
        int(a.red() * (1 - t) + b.red() * t),
        int(a.green() * (1 - t) + b.green() * t),
        int(a.blue() * (1 - t) + b.blue() * t),
    ).name()


def fmt_bytes(n):
    try:
        n = float(n or 0)
    except (TypeError, ValueError):
        return "—"
    if n < 1024:
        return f"{int(n)} B"
    if n < 1024 ** 2:
        return f"{n / 1024:.1f} KB"
    if n < 1024 ** 3:
        return f"{n / 1024 ** 2:.2f} MB"
    return f"{n / 1024 ** 3:.2f} GB"


def fmt_int(n):
    try:
        return f"{int(n):,}"
    except (TypeError, ValueError):
        return "—"


def unique_path(path):
    if not os.path.exists(path):
        return path
    stem, ext = os.path.splitext(path)
    idx = 2
    while True:
        candidate = f"{stem} ({idx}){ext}"
        if not os.path.exists(candidate):
            return candidate
        idx += 1


def cat_of(path):
    p = Path(path)
    if p.is_dir():
        return "folder"
    ext = p.suffix.lower()
    for key, exts in CATEGORIES.items():
        if ext in exts:
            return key
    return "file"


def cat_label(path):
    return CAT_LABEL.get(cat_of(path), "FILE")


def cat_color(path):
    return C[CAT_COLOR.get(cat_of(path), "text2")]


def ext_label(path):
    ext = Path(path).suffix.lower().lstrip(".")
    return ext.upper() if ext else "FILE"


def plural(n, one, many=None):
    return one if int(n) == 1 else (many or one + "S")


def open_path(path, folder=False):
    target = path if not folder else os.path.dirname(path)
    try:
        if sys.platform.startswith("win"):
            if folder:
                os.startfile(target)  # type: ignore[attr-defined]
            else:
                os.startfile(path)    # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", target if folder else path])
        else:
            subprocess.Popen(["xdg-open", target if folder else path])
        return True
    except Exception:
        return False


# ═══════════════════════════════════════════════════════════════
#  GLYPHS / BRAND MARK
# ═══════════════════════════════════════════════════════════════

def draw_glyph(p: QPainter, kind, r: QRectF, color, stroke=1.7):
    p.save()
    p.setRenderHint(QPainter.Antialiasing, True)
    col = QColor(color)
    p.setPen(QPen(col, stroke, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    x, y, w, h = r.x(), r.y(), r.width(), r.height()
    cx, cy = x + w / 2, y + h / 2

    def pt(fx, fy):
        return QPointF(x + w * fx, y + h * fy)

    if kind == "conceal":
        p.drawLine(pt(.16, .70), pt(.84, .70))
        p.drawLine(pt(.16, .70), pt(.16, .88))
        p.drawLine(pt(.84, .70), pt(.84, .88))
        p.drawLine(pt(.16, .88), pt(.84, .88))
        p.drawLine(pt(.50, .12), pt(.50, .58))
        p.drawLine(pt(.50, .58), pt(.37, .44))
        p.drawLine(pt(.50, .58), pt(.63, .44))
    elif kind == "reveal":
        path = QPainterPath(pt(.08, .50))
        path.cubicTo(pt(.28, .18), pt(.72, .18), pt(.92, .50))
        path.cubicTo(pt(.72, .82), pt(.28, .82), pt(.08, .50))
        p.drawPath(path)
        p.setBrush(col)
        p.drawEllipse(QPointF(cx, cy), w * .12, w * .12)
    elif kind == "briefing":
        p.drawRoundedRect(QRectF(x + w * .22, y + h * .10, w * .56, h * .80), w * .06, w * .06)
        for fy in (.34, .52, .70):
            p.drawLine(pt(.34, fy), pt(.66, fy))
    elif kind == "layers":
        p.drawRoundedRect(QRectF(x + w * .22, y + h * .12, w * .56, h * .50), w * .06, w * .06)
        p.drawLine(pt(.16, .46), pt(.16, .80))
        p.drawLine(pt(.16, .80), pt(.72, .80))
        p.drawLine(pt(.72, .80), pt(.84, .68))
        p.drawLine(pt(.84, .68), pt(.84, .36))
    elif kind == "file":
        p.drawRoundedRect(QRectF(x + w * .26, y + h * .08, w * .48, h * .84), w * .05, w * .05)
        p.drawLine(pt(.38, .36), pt(.62, .36))
        p.drawLine(pt(.38, .52), pt(.62, .52))
        p.drawLine(pt(.38, .68), pt(.54, .68))
    elif kind == "folder":
        path = QPainterPath(pt(.12, .28))
        path.lineTo(pt(.40, .28))
        path.lineTo(pt(.48, .38))
        path.lineTo(pt(.88, .38))
        path.lineTo(pt(.88, .82))
        path.lineTo(pt(.12, .82))
        path.closeSubpath()
        p.drawPath(path)
    elif kind == "lock":
        p.drawRoundedRect(QRectF(x + w * .24, y + h * .46, w * .52, h * .40), w * .07, w * .07)
        arc = QPainterPath(pt(.34, .46))
        arc.cubicTo(pt(.34, .18), pt(.66, .18), pt(.66, .46))
        p.drawPath(arc)
        p.setBrush(col)
        p.drawEllipse(QPointF(cx, y + h * .64), w * .045, w * .045)
    elif kind == "eye":
        path = QPainterPath(pt(.08, .50))
        path.cubicTo(pt(.28, .20), pt(.72, .20), pt(.92, .50))
        path.cubicTo(pt(.72, .80), pt(.28, .80), pt(.08, .50))
        p.drawPath(path)
        p.setBrush(col)
        p.drawEllipse(QPointF(cx, cy), w * .13, w * .13)
    elif kind == "eye_off":
        path = QPainterPath(pt(.08, .50))
        path.cubicTo(pt(.28, .20), pt(.72, .20), pt(.92, .50))
        path.cubicTo(pt(.72, .80), pt(.28, .80), pt(.08, .50))
        p.drawPath(path)
        p.setBrush(col)
        p.drawEllipse(QPointF(cx, cy), w * .10, w * .10)
        p.setBrush(Qt.NoBrush)
        p.drawLine(pt(.14, .14), pt(.86, .86))
    elif kind == "key":
        p.drawEllipse(QPointF(x + w * .34, y + h * .34), w * .16, w * .16)
        p.drawLine(pt(.45, .45), pt(.84, .84))
        p.drawLine(pt(.70, .70), pt(.80, .60))
        p.drawLine(pt(.78, .78), pt(.87, .69))
    elif kind == "dice":
        p.drawRoundedRect(QRectF(x + w * .14, y + h * .14, w * .72, h * .72), w * .12, w * .12)
        p.setBrush(col)
        for fx, fy in ((.32, .32), (.68, .32), (.50, .50), (.32, .68), (.68, .68)):
            p.drawEllipse(QPointF(x + w * fx, y + h * fy), w * .045, w * .045)
    elif kind == "copy":
        p.drawRoundedRect(QRectF(x + w * .30, y + h * .14, w * .52, h * .58), w * .05, w * .05)
        p.drawLine(pt(.14, .30), pt(.14, .86))
        p.drawLine(pt(.14, .86), pt(.62, .86))
    elif kind == "check":
        p.drawPolyline([pt(.18, .52), pt(.42, .74), pt(.82, .26)])
    elif kind == "alert":
        path = QPainterPath(pt(.50, .10))
        path.lineTo(pt(.92, .86))
        path.lineTo(pt(.08, .86))
        path.closeSubpath()
        p.drawPath(path)
        p.drawLine(pt(.50, .38), pt(.50, .62))
        p.setBrush(col)
        p.drawEllipse(QPointF(cx, y + h * .73), w * .035, w * .035)
    elif kind == "download":
        p.drawLine(pt(.50, .12), pt(.50, .62))
        p.drawLine(pt(.50, .62), pt(.34, .46))
        p.drawLine(pt(.50, .62), pt(.66, .46))
        p.drawLine(pt(.20, .74), pt(.80, .74))
    elif kind == "shield":
        path = QPainterPath(pt(.50, .08))
        path.cubicTo(pt(.72, .20), pt(.84, .22), pt(.86, .24))
        path.lineTo(pt(.84, .58))
        path.cubicTo(pt(.80, .76), pt(.64, .86), pt(.50, .92))
        path.cubicTo(pt(.36, .86), pt(.20, .76), pt(.16, .58))
        path.lineTo(pt(.14, .24))
        path.cubicTo(pt(.16, .22), pt(.28, .20), pt(.50, .08))
        p.drawPath(path)
    elif kind == "chevron":
        p.drawLine(pt(.38, .20), pt(.64, .50))
        p.drawLine(pt(.64, .50), pt(.38, .80))
    elif kind == "x":
        p.drawLine(pt(.28, .28), pt(.72, .72))
        p.drawLine(pt(.72, .28), pt(.28, .72))
    elif kind == "scan":
        for a, b, c2, d in ((.10, .30, .10, .10), (.10, .10, .32, .10),
                            (.90, .30, .90, .10), (.90, .10, .68, .10),
                            (.10, .70, .10, .90), (.10, .90, .32, .90),
                            (.90, .70, .90, .90), (.90, .90, .68, .90)):
            p.drawLine(pt(a, b), pt(c2, d))
        p.drawLine(pt(.24, .50), pt(.76, .50))
    p.restore()


def glyph_pixmap(kind, color, size=18, stroke=1.7):
    scale = 2
    pm = QPixmap(int(size * scale), int(size * scale))
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    draw_glyph(p, kind, QRectF(0, 0, size * scale, size * scale), QColor(color), stroke * scale)
    p.end()
    pm.setDevicePixelRatio(scale)
    return pm


def glyph_icon(kind, color, size=18, stroke=1.7):
    return QIcon(glyph_pixmap(kind, color, size, stroke))


def glyph_label(kind, color, size=18):
    w = QLabel()
    w.setPixmap(glyph_pixmap(kind, color, size))
    w.setFixedSize(size, size)
    w.setStyleSheet("background:transparent; border:none;")
    return w


class BrandMark(QWidget):
    """The StegoVault emblem: a vault hexagon with a keyhole."""

    def __init__(self, size=28, parent=None):
        super().__init__(parent)
        self._size = size
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w = self.width()
        h = self.height()
        r = min(w, h) * 0.5 - 1.0
        cx, cy = w / 2, h / 2
        path = QPainterPath()
        for i in range(6):
            ang = math.radians(30 + i * 60)
            point = QPointF(cx + r * math.cos(ang), cy + r * math.sin(ang))
            if i == 0:
                path.moveTo(point)
            else:
                path.lineTo(point)
        path.closeSubpath()

        fill = QColor(C["accent"])
        fill.setAlpha(18)
        p.fillPath(path, fill)

        grad = QLinearGradient(0, 0, w, h)
        grad.setColorAt(0.0, QColor(C["accent"]))
        grad.setColorAt(1.0, QColor(C["violet"]))
        p.setPen(QPen(QBrush(grad), max(1.2, w * 0.055)))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)

        p.setPen(Qt.NoPen)
        p.setBrush(QColor(C["accent"]))
        kr = w * 0.105
        p.drawEllipse(QPointF(cx, cy - h * 0.055), kr, kr)
        stem = QPainterPath(QPointF(cx - kr * 0.62, cy + h * 0.01))
        stem.lineTo(QPointF(cx + kr * 0.62, cy + h * 0.01))
        stem.lineTo(QPointF(cx + kr * 1.18, cy + h * 0.20))
        stem.lineTo(QPointF(cx - kr * 1.18, cy + h * 0.20))
        stem.closeSubpath()
        p.drawPath(stem)

        p.setBrush(QColor(C["violet"]))
        p.drawEllipse(QPointF(cx, cy + h * 0.30), w * 0.028, w * 0.028)
        p.end()


def brand_icon():
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        pm = QPixmap(size, size)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing, True)
        bg = QPainterPath()
        bg.addRoundedRect(QRectF(0.5, 0.5, size - 1, size - 1), size * 0.22, size * 0.22)
        p.fillPath(bg, QColor(C["bg2"]))
        p.setPen(QPen(QColor(C["border2"]), max(1.0, size * 0.03)))
        p.drawPath(bg)
        inset = size * 0.12
        r = QRectF(inset, inset, size - inset * 2, size - inset * 2)
        w = r.width()
        rad = w * 0.5 - 1
        cx, cy = r.center().x(), r.center().y()
        hexp = QPainterPath()
        for i in range(6):
            ang = math.radians(30 + i * 60)
            point = QPointF(cx + rad * math.cos(ang), cy + rad * math.sin(ang))
            if i == 0:
                hexp.moveTo(point)
            else:
                hexp.lineTo(point)
        hexp.closeSubpath()
        fill = QColor(C["accent"])
        fill.setAlpha(26)
        p.fillPath(hexp, fill)
        grad = QLinearGradient(r.topLeft(), r.bottomRight())
        grad.setColorAt(0, QColor(C["accent"]))
        grad.setColorAt(1, QColor(C["violet"]))
        p.setPen(QPen(QBrush(grad), max(1.0, size * 0.028)))
        p.setBrush(Qt.NoBrush)
        p.drawPath(hexp)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(C["accent"]))
        kr = w * 0.10
        p.drawEllipse(QPointF(cx, cy - w * 0.05), kr, kr)
        stem = QPainterPath(QPointF(cx - kr * 0.6, cy + w * 0.01))
        stem.lineTo(QPointF(cx + kr * 0.6, cy + w * 0.01))
        stem.lineTo(QPointF(cx + kr * 1.15, cy + w * 0.19))
        stem.lineTo(QPointF(cx - kr * 1.15, cy + w * 0.19))
        stem.closeSubpath()
        p.drawPath(stem)
        p.end()
        icon.addPixmap(pm)
    return icon


def wordmark_label(size=14):
    lbl = QLabel(
        f'<span style="color:{C["text"]}">STEGO</span>'
        f'<span style="color:{C["accent"]}">VAULT</span>'
    )
    lbl.setTextFormat(Qt.RichText)
    lbl.setFont(ui_font(size, QFont.Black, size * 0.16))
    lbl.setStyleSheet("background:transparent; border:none;")
    return lbl
# ═══════════════════════════════════════════════════════════════
#  BASE COMPONENTS
# ═══════════════════════════════════════════════════════════════

class Card(QFrame):
    """Rounded surface painted manually so styles never leak into children."""

    def __init__(self, parent=None, bg=None, border=None, radius=14,
                 accent=None, accent_side="top"):
        super().__init__(parent)
        self._bg = qcolor(bg or C["card"])
        self._border = qcolor(border or C["border"])
        self._radius = radius
        self._accent = qcolor(accent) if accent else None
        self._accent_side = accent_side
        self.setAttribute(Qt.WA_StyledBackground, False)

    def set_colors(self, bg=None, border=None, accent=None):
        if bg is not None:
            self._bg = qcolor(bg)
        if border is not None:
            self._border = qcolor(border)
        if accent is not None:
            self._accent = qcolor(accent)
        self.update()

    def set_accent_color(self, color):
        self._accent = qcolor(color)
        self.update()

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        r = QRectF(0.75, 0.75, self.width() - 1.5, self.height() - 1.5)
        path = QPainterPath()
        path.addRoundedRect(r, self._radius, self._radius)
        p.fillPath(path, self._bg)
        if self._accent:
            p.save()
            p.setClipPath(path)
            if self._accent_side == "left":
                p.fillRect(QRectF(0, 0, 3, self.height()), self._accent)
            else:
                grad = QLinearGradient(0, 0, self.width(), 0)
                grad.setColorAt(0.0, self._accent)
                faint = QColor(self._accent)
                faint.setAlpha(30)
                grad.setColorAt(1.0, faint)
                p.fillRect(QRectF(0, 0, self.width(), 2), QBrush(grad))
            p.restore()
        p.setPen(QPen(self._border, 1))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)


class Hairline(QFrame):
    def __init__(self, vertical=False, color=None, parent=None):
        super().__init__(parent)
        if vertical:
            self.setFixedWidth(1)
        else:
            self.setFixedHeight(1)
        self.setStyleSheet(f"background:{color or C['border']}; border:none;")


class Tag(QLabel):
    def __init__(self, text="", color=None, parent=None):
        super().__init__(text, parent)
        self.setFont(ui_font(8, QFont.Bold, 1.2))
        self.setAlignment(Qt.AlignCenter)
        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        self.set_colors(color or C["accent"])

    def set_colors(self, color, text=None):
        if text is not None:
            self.setText(text)
        self.setStyleSheet(
            f"background:{rgba(color, 22)}; color:{color};"
            f"border:1px solid {rgba(color, 72)}; border-radius:6px;"
            "padding:3px 8px;"
        )


class Stat(QWidget):
    def __init__(self, caption, value="—", color=None, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        self.cap = micro(caption.upper())
        self.val = label(value, 14, color or C["text"], QFont.DemiBold, 0.2)
        lay.addWidget(self.cap)
        lay.addWidget(self.val)

    def set(self, value, color=None):
        self.val.setText(str(value))
        self.val.setStyleSheet(
            f"color:{color or C['text']}; background:transparent; border:none;"
        )


class Meter(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(10)
        self._pct = 0.0
        self._state = "idle"

    def set_pct(self, pct, state="normal"):
        self._pct = max(0.0, min(100.0, float(pct or 0)))
        self._state = state
        self.update()

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        h = 8
        track = QRectF(0, (self.height() - h) / 2, self.width(), h)
        path = QPainterPath()
        path.addRoundedRect(track, h / 2, h / 2)
        p.fillPath(path, QColor(C["border"]))
        if self._pct > 0:
            fw = max(h, track.width() * self._pct / 100.0)
            fill = QRectF(track.x(), track.y(), min(fw, track.width()), h)
            p.save()
            p.setClipPath(path)
            if self._state == "over":
                grad = QLinearGradient(track.x(), 0, track.width(), 0)
                grad.setColorAt(0, QColor(C["red"]).darker(130))
                grad.setColorAt(1, QColor(C["red"]))
            elif self._state == "accent":
                grad = QLinearGradient(track.x(), 0, track.width(), 0)
                grad.setColorAt(0, QColor(C["accent"]))
                grad.setColorAt(1, QColor(C["accent2"]))
            elif self._pct < 50:
                grad = QLinearGradient(track.x(), 0, track.width(), 0)
                grad.setColorAt(0, QColor(C["accent"]))
                grad.setColorAt(1, QColor(C["accent2"]))
            elif self._pct < 82:
                grad = QLinearGradient(track.x(), 0, track.width(), 0)
                grad.setColorAt(0, QColor(C["accent"]))
                grad.setColorAt(1, QColor(C["gold"]))
            else:
                grad = QLinearGradient(track.x(), 0, track.width(), 0)
                grad.setColorAt(0, QColor(C["gold"]))
                grad.setColorAt(1, QColor(C["orange"]))
            p.fillRect(fill, QBrush(grad))
            p.setPen(QPen(QColor(0, 0, 0, 42), 1))
            for f in (0.25, 0.5, 0.75):
                xx = int(track.width() * f)
                p.drawLine(xx, 0, xx, self.height())
            p.restore()
        p.setPen(QPen(QColor(C["bg"]), 1))
        for f in (0.25, 0.5, 0.75):
            xx = int(track.width() * f)
            p.drawLine(xx, int(track.y() + 1), xx, int(track.bottom() - 1))
        p.end()


class Segmented(QWidget):
    changed = pyqtSignal(str)

    def __init__(self, options, parent=None):
        super().__init__(parent)
        self._buttons = {}
        self.setObjectName("SegWrap")
        self.setFixedHeight(32)
        self.setStyleSheet(
            f"#SegWrap {{ background:{C['inset']}; border:1px solid {C['border']};"
            " border-radius:9px; }"
            "QPushButton#SegBtn { background:transparent; border:none; border-radius:6px;"
            f" color:{C['text3']}; padding:0 12px; }}"
            f"QPushButton#SegBtn:hover {{ color:{C['text2']}; }}"
            f"QPushButton#SegBtn:checked {{ background:{rgba(C['accent'], 26)};"
            f" color:{C['accent']}; }}"
        )
        lay = QHBoxLayout(self)
        lay.setContentsMargins(3, 3, 3, 3)
        lay.setSpacing(2)
        group = QButtonGroup(self)
        group.setExclusive(True)
        for key, text, tip in options:
            btn = QPushButton(text)
            btn.setObjectName("SegBtn")
            btn.setCheckable(True)
            btn.setCursor(QCursor(Qt.PointingHandCursor))
            btn.setFont(ui_font(8, QFont.Bold, 1.0))
            btn.setToolTip(tip)
            btn.clicked.connect(lambda _=False, k=key: self.changed.emit(k))
            group.addButton(btn)
            lay.addWidget(btn)
            self._buttons[key] = btn
        if options:
            self._buttons[options[0][0]].setChecked(True)

    def key(self):
        for key, btn in self._buttons.items():
            if btn.isChecked():
                return key
        return None

    def set_key(self, key):
        btn = self._buttons.get(key)
        if btn and not btn.isChecked():
            btn.setChecked(True)


class PButton(QPushButton):
    """Custom-painted action button: primary / ghost / tint / danger."""

    def __init__(self, text="", variant="primary", accent=None, icon=None,
                 height=44, parent=None):
        super().__init__(text, parent)
        self._variant = variant
        self._accent = qcolor(accent or C["accent"])
        self._icon = icon
        self._hover = False
        self._pressed = False
        self.setFont(ui_font(9, QFont.Bold, 1.1))
        self.setFixedHeight(height)
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self.setAttribute(Qt.WA_Hover, True)

    def set_accent(self, color):
        self._accent = qcolor(color)
        self.update()

    def set_icon(self, kind):
        self._icon = kind
        self.update()

    def sizeHint(self):
        fm = QFontMetrics(self.font())
        tw = fm.horizontalAdvance(self.text())
        iw = 16 + 9 if self._icon else 0
        return QSize(int(tw + iw + 46), self.height())

    def minimumSizeHint(self):
        return self.sizeHint()

    def enterEvent(self, ev):
        self._hover = True
        self.update()

    def leaveEvent(self, ev):
        self._hover = False
        self._pressed = False
        self.update()

    def mousePressEvent(self, ev):
        self._pressed = True
        self.update()
        super().mousePressEvent(ev)

    def mouseReleaseEvent(self, ev):
        self._pressed = False
        self.update()
        super().mouseReleaseEvent(ev)

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w, h = self.width(), self.height()
        r = QRectF(0.75, 0.75, w - 1.5, h - 1.5)
        path = QPainterPath()
        path.addRoundedRect(r, 11, 11)

        enabled = self.isEnabled()
        accent = self._accent
        if not enabled:
            fill = QColor(C["card2"])
            border = QColor(C["border"])
            text_color = QColor(C["text3"])
        elif self._variant == "primary":
            g = QLinearGradient(0, 0, w, h)
            base = accent.lighter(115) if self._hover else accent
            if self._pressed:
                base = accent.darker(112)
            dark = accent.darker(150 if self._hover else 134)
            g.setColorAt(0.0, base)
            g.setColorAt(1.0, dark)
            fill = g
            border = accent.lighter(125)
            text_color = QColor("#04140F")
        elif self._variant == "danger":
            fill = QColor(accent)
            fill.setAlpha(30 if self._hover else 18)
            border = QColor(accent)
            border.setAlpha(150 if self._hover else 90)
            text_color = QColor(accent)
        elif self._variant == "tint":
            fill = QColor(accent)
            fill.setAlpha(34 if self._hover else 20)
            border = QColor(accent)
            border.setAlpha(120 if self._hover else 66)
            text_color = QColor(accent)
        else:  # ghost
            fill = QColor(accent)
            fill.setAlpha(18 if self._hover else 0)
            border = QColor(accent if self._hover else C["border2"])
            text_color = QColor(accent if self._hover else C["text2"])

        p.fillPath(path, QBrush(fill) if isinstance(fill, QLinearGradient) else fill)
        p.setPen(QPen(border, 1))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)

        p.setFont(self.font())
        fm = QFontMetrics(self.font())
        text = self.text()
        tw = fm.horizontalAdvance(text)
        iw = 16 if self._icon else 0
        gap = 9 if self._icon else 0
        total = iw + gap + tw
        x = (w - total) / 2
        if self._icon:
            rect = QRectF(x, (h - 16) / 2, 16, 16)
            draw_glyph(p, self._icon, rect, text_color, 1.6)
        p.setPen(text_color)
        p.drawText(QRectF(x + iw + gap, 0, tw + 2, h),
                   Qt.AlignVCenter | Qt.AlignLeft, text)
        p.end()


class TextButton(QPushButton):
    def __init__(self, text="", color=None, parent=None):
        super().__init__(text, parent)
        self._color = qcolor(color or C["text2"])
        self._hover = False
        self.setFont(ui_font(8, QFont.Bold, 1.2))
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setFixedHeight(24)
        self.setAttribute(Qt.WA_Hover, True)
        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)

    def set_color(self, color):
        self._color = qcolor(color)
        self.update()

    def sizeHint(self):
        fm = QFontMetrics(self.font())
        return QSize(int(fm.horizontalAdvance(self.text()) + 18), 24)

    def enterEvent(self, ev):
        self._hover = True
        self.update()

    def leaveEvent(self, ev):
        self._hover = False
        self.update()

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        r = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        if self._hover:
            tint = QColor(self._color)
            tint.setAlpha(18)
            p.setPen(Qt.NoPen)
            p.setBrush(tint)
            p.drawRoundedRect(r, 6, 6)
        p.setPen(self._color if self._hover else QColor(C["text2"]))
        p.setFont(self.font())
        p.drawText(self.rect(), Qt.AlignCenter, self.text())
        p.end()


class IconButton(QPushButton):
    def __init__(self, kind, color=None, size=28, parent=None):
        super().__init__(parent)
        self._kind = kind
        self._color = qcolor(color or C["text3"])
        self._hover = False
        self.setFixedSize(size, size)
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setAttribute(Qt.WA_Hover, True)

    def set_kind(self, kind):
        self._kind = kind
        self.update()

    def enterEvent(self, ev):
        self._hover = True
        self.update()

    def leaveEvent(self, ev):
        self._hover = False
        self.update()

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        if self._hover:
            tint = QColor(C["text2"])
            tint.setAlpha(22)
            p.setPen(Qt.NoPen)
            p.setBrush(tint)
            p.drawRoundedRect(QRectF(0, 0, self.width(), self.height()), 7, 7)
        col = QColor(C["accent"] if self._hover else self._color)
        s = self.width() * 0.56
        off = (self.width() - s) / 2
        draw_glyph(p, self._kind, QRectF(off, off, s, s), col, 1.6)
        p.end()


class Alert(Card):
    def __init__(self, parent=None):
        super().__init__(parent, bg=C["card"], border=C["border"], radius=11)
        self.setVisible(False)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 11, 14, 11)
        lay.setSpacing(11)
        self._icon = QLabel()
        self._icon.setFixedSize(18, 18)
        self._icon.setStyleSheet("background:transparent; border:none;")
        text_box = QVBoxLayout()
        text_box.setContentsMargins(0, 0, 0, 0)
        text_box.setSpacing(2)
        self._title = label("", 9, C["text"], QFont.Bold, 1.2)
        self._body = label("", 10, C["text2"], wrap=True, rich=True)
        text_box.addWidget(self._title)
        text_box.addWidget(self._body)
        lay.addWidget(self._icon, 0, Qt.AlignTop)
        lay.addLayout(text_box, 1)

    def show_msg(self, level, title, body):
        colors = {
            "info": C["accent2"], "success": C["accent"],
            "warn": C["gold"], "error": C["red"],
        }
        icon = {
            "info": "alert", "success": "check", "warn": "alert", "error": "alert",
        }
        col = colors.get(level, C["accent2"])
        self._icon.setPixmap(glyph_pixmap(icon.get(level, "alert"), col, 18))
        self._title.setText(title.upper())
        self._title.setStyleSheet(
            f"color:{col}; background:transparent; border:none;"
        )
        self._body.setText(body)
        self._body.setStyleSheet(
            f"color:{C['text2']}; background:transparent; border:none;"
        )
        self.set_colors(bg=blend(C["card"], col, 0.08), border=rgba(col, 90))
        self.setVisible(True)

    def hide_msg(self):
        self.setVisible(False)


class PageHeader(QWidget):
    def __init__(self, kicker, title, subtitle, right=None, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(18)
        left = QVBoxLayout()
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(4)
        k = label(kicker, 8, C["accent"], QFont.Bold, 2.0, mono=True)
        t = label(title, 23, C["text"], QFont.Black, 1.2)
        s = label(subtitle, 10, C["text2"], QFont.Normal, 0.1)
        left.addWidget(k)
        left.addWidget(t)
        left.addWidget(s)
        lay.addLayout(left, 1)
        if right is not None:
            lay.addWidget(right, 0, Qt.AlignTop)


class SectionHead(QWidget):
    def __init__(self, index, title, right_widgets=None, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        idx = label(index, 8, C["accent"], QFont.Bold, 1.0, mono=True)
        ttl = label(title, 9, C["text2"], QFont.Bold, 1.5)
        line = Hairline()
        lay.addWidget(idx)
        lay.addWidget(ttl)
        lay.addWidget(line, 1)
        for w in (right_widgets or []):
            lay.addWidget(w)
# ═══════════════════════════════════════════════════════════════
#  FILE DROP ZONE
# ═══════════════════════════════════════════════════════════════

class FileDropZone(QWidget):
    pathsChanged = pyqtSignal(list)

    def __init__(self, title, hint, accent=None, multiple=False,
                 icon="file", accept_dirs=False, parent=None):
        super().__init__(parent)
        self._title = title
        self._hint = hint
        self._accent = qcolor(accent or C["accent"])
        self._multiple = multiple
        self._icon = icon
        self._accept_dirs = accept_dirs
        self._paths = []
        self._thumb = None
        self._dims = None
        self._hover = False
        self._drag = False
        self._hover_remove = False
        self.setAcceptDrops(True)
        self.setMouseTracking(True)
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setMinimumHeight(210)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setToolTip(
            "Click to browse — or drag & drop here"
            + (" · folders are supported" if accept_dirs else "")
        )

    # ── state ────────────────────────────────────────────────
    def paths(self):
        return list(self._paths)

    def set_paths(self, paths, emit=True):
        clean = []
        for p in paths or []:
            p = os.path.abspath(str(p))
            if os.path.exists(p):
                clean.append(p)
        if not self._multiple:
            clean = [p for p in clean if os.path.isfile(p)][:1]
        if not self._accept_dirs and not self._multiple:
            clean = [p for p in clean if os.path.isfile(p)]
        self._paths = clean
        self._thumb = None
        self._dims = None
        if len(clean) == 1 and os.path.isfile(clean[0]) and cat_of(clean[0]) == "image":
            self._load_thumb(clean[0])
        self.update()
        if emit:
            self.pathsChanged.emit(self.paths())

    def clear(self):
        self._paths = []
        self._thumb = None
        self._dims = None
        self.update()
        self.pathsChanged.emit([])

    def _load_thumb(self, path):
        try:
            reader = QImageReader(path)
            reader.setAutoTransform(True)
            size = reader.size()
            if size.isValid() and (size.width() > 1600 or size.height() > 1600):
                reader.setScaledSize(size.scaled(1600, 1600, Qt.KeepAspectRatio))
            img = reader.read()
            if not img.isNull():
                self._thumb = QPixmap.fromImage(img)
                self._dims = (img.width(), img.height())
        except Exception:
            self._thumb = None

    def _total_size(self):
        total = 0
        for p in self._paths:
            try:
                if os.path.isfile(p):
                    total += os.path.getsize(p)
            except OSError:
                pass
        return total

    # ── painting ────────────────────────────────────────────
    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        r = QRectF(0.75, 0.75, self.width() - 1.5, self.height() - 1.5)
        path = QPainterPath()
        path.addRoundedRect(r, 14, 14)

        bg = QColor(C["card"])
        if self._drag:
            bg = QColor(blend(C["card"], self._accent.name(), 0.10))
        p.fillPath(path, bg)

        border = QColor(
            self._accent if (self._drag or self._hover) else C["border2"]
        )
        pen = QPen(border, 1.5)
        if not self._paths:
            pen.setStyle(Qt.CustomDashLine)
            pen.setDashPattern([5, 4])
        else:
            pen.setColor(QColor(C["border2"]))
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)

        if self._paths:
            self._paint_filled(p, path)
        else:
            self._paint_empty(p)
        p.end()

    def _paint_empty(self, p):
        w, h = self.width(), self.height()
        cx = w / 2
        accent = self._accent
        plate = QRectF(cx - 28, max(18, h * 0.20), 56, 56)
        fill = QColor(accent)
        fill.setAlpha(20)
        p.setPen(QPen(alpha_color(accent.name(), 80), 1))
        p.setBrush(fill)
        p.drawRoundedRect(plate, 16, 16)
        draw_glyph(p, self._icon, plate.adjusted(15, 15, -15, -15), accent, 1.8)

        p.setFont(ui_font(11, QFont.DemiBold, 0.6))
        p.setPen(QColor(C["text"]))
        p.drawText(QRectF(12, plate.bottom() + 15, w - 24, 20),
                   Qt.AlignHCenter | Qt.AlignTop, self._title)

        p.setFont(ui_font(9, QFont.Normal, 0.1))
        p.setPen(QColor(C["text3"]))
        p.drawText(QRectF(16, plate.bottom() + 37, w - 32, 18),
                   Qt.AlignHCenter | Qt.AlignTop, self._hint)

        p.setFont(ui_font(8, QFont.Bold, 1.1, mono=True))
        p.setPen(QColor(C["text3"]).darker(108))
        p.drawText(QRectF(12, h - 27, w - 24, 16),
                   Qt.AlignHCenter | Qt.AlignTop, self._bottom_hint())

    def _bottom_hint(self):
        if self._multiple:
            return "MULTI-SELECT · FOLDERS · DRAG & DROP"
        return "ANY FILE · LOSS-LESS ORIGINALS"

    def _paint_filled(self, p, clip_path):
        p.save()
        p.setClipPath(clip_path)
        is_image = len(self._paths) == 1 and self._thumb is not None
        if is_image:
            self._paint_image_bg(p)
        p.restore()

        # type chip
        chip_text = self._chip_text()
        p.setFont(ui_font(8, QFont.Bold, 1.0, mono=True))
        fm = QFontMetrics(p.font())
        cw = fm.horizontalAdvance(chip_text) + 16
        chip = QRectF(12, 12, cw, 22)
        chip_bg = QColor(self._accent)
        chip_bg.setAlpha(34)
        p.setPen(QPen(alpha_color(self._accent.name(), 100), 1))
        p.setBrush(chip_bg)
        p.drawRoundedRect(chip, 6, 6)
        p.setPen(QColor(self._accent))
        p.drawText(chip, Qt.AlignCenter, chip_text)

        # remove button
        rr = self._remove_rect()
        if self._hover_remove:
            tint = QColor(C["red"])
            tint.setAlpha(36)
            p.setPen(QPen(alpha_color(C["red"], 130), 1))
            p.setBrush(tint)
        else:
            bg = QColor(C["inset"])
            bg.setAlpha(210)
            p.setPen(QPen(QColor(C["border2"]), 1))
            p.setBrush(bg)
        p.drawRoundedRect(rr, 7, 7)
        draw_glyph(p, "x", rr.adjusted(8, 8, -8, -8),
                   C["red"] if self._hover_remove else C["text2"], 1.7)

        if not is_image:
            self._paint_file_layout(p)

    def _paint_image_bg(self, p):
        w, h = self.width(), self.height()
        pm = self._thumb
        if not pm or pm.isNull():
            return
        scaled = pm.scaled(int(w), int(h), Qt.KeepAspectRatioByExpanding,
                           Qt.SmoothTransformation)
        sw, sh = scaled.width(), scaled.height()
        p.drawPixmap(int((w - sw) / 2), int((h - sh) / 2), scaled)

        top = QLinearGradient(0, 0, 0, 90)
        top.setColorAt(0, QColor(4, 8, 12, 190))
        top.setColorAt(1, QColor(4, 8, 12, 0))
        p.fillRect(QRectF(0, 0, w, 90), QBrush(top))

        bot = QLinearGradient(0, h - 120, 0, h)
        bot.setColorAt(0, QColor(4, 7, 11, 0))
        bot.setColorAt(1, QColor(4, 7, 11, 242))
        p.fillRect(QRectF(0, h - 120, w, 120), QBrush(bot))

        name = os.path.basename(self._paths[0])
        p.setFont(ui_font(11, QFont.DemiBold, 0.3))
        fm = QFontMetrics(p.font())
        elided = fm.elidedText(name, Qt.ElideMiddle, int(w - 150))
        p.setPen(QColor(C["text"]))
        p.drawText(QRectF(14, h - 48, w - 28, 18),
                   Qt.AlignLeft | Qt.AlignVCenter, elided)

        p.setFont(ui_font(8, QFont.Bold, 1.0, mono=True))
        p.setPen(QColor(C["text2"]))
        p.drawText(QRectF(14, h - 29, w - 28, 16),
                   Qt.AlignLeft | Qt.AlignVCenter, self._meta_text())

        p.setFont(ui_font(7, QFont.Bold, 1.0, mono=True))
        p.setPen(QColor(C["text3"]))
        p.drawText(QRectF(w - 138, h - 29, 122, 16),
                   Qt.AlignRight | Qt.AlignVCenter, "CLICK TO REPLACE")

    def _paint_file_layout(self, p):
        w, h = self.width(), self.height()
        plate = QRectF(16, (h - 70) / 2, 56, 70)
        p.setPen(QPen(alpha_color(self._accent.name(), 70), 1))
        p.setBrush(QColor(C["inset"]))
        p.drawRoundedRect(plate, 9, 9)

        if self._multiple and len(self._paths) > 1:
            big = f"×{len(self._paths)}"
            small = "FILES"
        else:
            big = ext_label(self._paths[0]) if not os.path.isdir(self._paths[0]) else "DIR"
            small = "FOLDER" if os.path.isdir(self._paths[0]) else "TYPE"
        p.setFont(ui_font(15 if len(big) <= 4 else 11, QFont.Black, 0.5, mono=True))
        p.setPen(QColor(self._accent))
        p.drawText(QRectF(plate.x() + 4, plate.y() + 16, plate.width() - 8, 22),
                   Qt.AlignCenter, big)
        p.setFont(ui_font(6, QFont.Bold, 1.4, mono=True))
        p.setPen(QColor(C["text3"]))
        p.drawText(QRectF(plate.x() + 4, plate.y() + 40, plate.width() - 8, 12),
                   Qt.AlignCenter, small)

        x = plate.right() + 16
        maxw = max(60, w - x - 24)
        name = self._display_name()
        p.setFont(ui_font(11, QFont.DemiBold, 0.3))
        fm = QFontMetrics(p.font())
        p.setPen(QColor(C["text"]))
        p.drawText(QRectF(x, plate.y() + 8, maxw, 20),
                   Qt.AlignLeft | Qt.AlignVCenter,
                   fm.elidedText(name, Qt.ElideMiddle, int(maxw)))

        p.setFont(ui_font(8, QFont.Bold, 1.0, mono=True))
        p.setPen(QColor(C["text2"]))
        p.drawText(QRectF(x, plate.y() + 29, maxw, 16),
                   Qt.AlignLeft | Qt.AlignVCenter, self._meta_text())

        p.setFont(ui_font(8, QFont.Normal, 0.1))
        p.setPen(QColor(C["text3"]))
        sub = self._list_preview()
        fm2 = QFontMetrics(p.font())
        p.drawText(QRectF(x, plate.y() + 47, maxw, 16),
                   Qt.AlignLeft | Qt.AlignVCenter,
                   fm2.elidedText(sub, Qt.ElideRight, int(maxw)))

        p.setFont(ui_font(7, QFont.Bold, 1.0, mono=True))
        p.setPen(QColor(C["text3"]))
        p.drawText(QRectF(w - 138, h - 28, 122, 16),
                   Qt.AlignRight | Qt.AlignVCenter, "CLICK TO REPLACE")

    def _display_name(self):
        if not self._paths:
            return ""
        if len(self._paths) == 1:
            return os.path.basename(self._paths[0].rstrip("\\/")) or self._paths[0]
        return f"{len(self._paths)} ITEMS SELECTED"

    def _list_preview(self):
        if len(self._paths) == 1:
            p = self._paths[0]
            if os.path.isdir(p):
                return "Folder · contents are bundled recursively"
            return "File will be sealed exactly as-is"
        names = [os.path.basename(p.rstrip("\\/")) or p for p in self._paths[:2]]
        tail = f" +{len(self._paths) - 2} more" if len(self._paths) > 2 else ""
        return " · ".join(names) + tail

    def _chip_text(self):
        if len(self._paths) > 1:
            return f"{len(self._paths)} ITEMS"
        p = self._paths[0]
        if os.path.isdir(p):
            return "FOLDER"
        return ext_label(p)

    def _meta_text(self):
        if not self._paths:
            return ""
        parts = []
        if len(self._paths) == 1:
            p = self._paths[0]
            if os.path.isdir(p):
                parts = ["FOLDER", "bundled"]
            else:
                parts = [cat_label(p)]
                if self._dims:
                    parts.append(f"{self._dims[0]}×{self._dims[1]}")
                try:
                    parts.append(fmt_bytes(os.path.getsize(p)))
                except OSError:
                    pass
        else:
            parts = [f"{len(self._paths)} ITEMS"]
            total = self._total_size()
            if total:
                parts.append(fmt_bytes(total))
        return " · ".join(parts)

    # ── interaction ─────────────────────────────────────────
    def _remove_rect(self):
        return QRectF(self.width() - 40, 12, 28, 28)

    def mouseMoveEvent(self, ev):
        over = self._remove_rect().contains(QPointF(ev.pos()))
        if over != self._hover_remove:
            self._hover_remove = over
            self.setCursor(QCursor(Qt.ArrowCursor if over else Qt.PointingHandCursor))
            self.update()
        super().mouseMoveEvent(ev)

    def enterEvent(self, ev):
        self._hover = True
        self.update()

    def leaveEvent(self, ev):
        self._hover = False
        self._hover_remove = False
        self.update()

    def mousePressEvent(self, ev):
        if ev.button() != Qt.LeftButton:
            return
        if self._paths and self._remove_rect().contains(QPointF(ev.pos())):
            self.clear()
            return
        self._browse()

    def _browse(self):
        start = os.path.dirname(self._paths[0]) if self._paths else ""
        if self._multiple:
            paths, _ = QFileDialog.getOpenFileNames(
                self, f"Select {self._title.lower()}", start, "All files (*.*)"
            )
            if paths:
                self.set_paths(paths)
        else:
            path, _ = QFileDialog.getOpenFileName(
                self, f"Select {self._title.lower()}", start, "All files (*.*)"
            )
            if path:
                self.set_paths([path])

    def dragEnterEvent(self, ev):
        if ev.mimeData().hasUrls():
            self._drag = True
            self.update()
            ev.acceptProposedAction()

    def dragMoveEvent(self, ev):
        if ev.mimeData().hasUrls():
            ev.acceptProposedAction()

    def dragLeaveEvent(self, ev):
        self._drag = False
        self.update()

    def dropEvent(self, ev):
        self._drag = False
        paths = [u.toLocalFile() for u in ev.mimeData().urls() if u.toLocalFile()]
        if paths:
            if not self._multiple:
                files = [p for p in paths if os.path.isfile(p)]
                if not files:
                    self.update()
                    return
                self.set_paths([files[0]])
            else:
                self.set_paths(paths)
        ev.acceptProposedAction()


# ═══════════════════════════════════════════════════════════════
#  PASSFIELD
# ═══════════════════════════════════════════════════════════════

class StrengthBars(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(46, 10)
        self._score = 0
        self._color = C["text3"]

    def set_score(self, score, color):
        self._score = max(0, min(5, int(score)))
        self._color = color
        self.update()

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        gap = 3
        bw = (self.width() - gap * 4) / 5
        for i in range(5):
            r = QRectF(i * (bw + gap), 2, bw, 6)
            path = QPainterPath()
            path.addRoundedRect(r, 2.5, 2.5)
            if i < self._score:
                p.fillPath(path, QColor(self._color))
            else:
                p.fillPath(path, QColor(C["border"]))
        p.end()


PASS_WORDS = (
    "amber", "anchor", "atlas", "basalt", "beacon", "cinder", "cobalt", "comet",
    "copper", "cipher", "delta", "ember", "falcon", "flint", "forge", "ghost",
    "granite", "harbor", "hollow", "indigo", "iris", "ivory", "jasper", "kestrel",
    "lantern", "lunar", "marble", "matrix", "meteor", "nimbus", "north", "obsidian",
    "onyx", "orbit", "osprey", "pepper", "phantom", "quartz", "raven", "relay",
    "ridge", "saffron", "sable", "signal", "silver", "solar", "spire", "static",
    "stone", "storm", "summit", "tundra", "umber", "vapor", "vector", "velvet",
    "vertex", "violet", "vortex", "willow", "winter", "zenith", "zephyr", "zero",
)


class PassField(QFrame):
    changed = pyqtSignal(str)

    def __init__(self, placeholder="Enter a passphrase…", parent=None):
        super().__init__(parent)
        self.setObjectName("PassField")
        self._set_border(False)
        self.setFixedHeight(54)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 0, 8, 0)
        lay.setSpacing(8)

        icon = glyph_label("key", C["text3"], 15)
        self.edit = QLineEdit()
        self.edit.setPlaceholderText(placeholder)
        self.edit.setEchoMode(QLineEdit.Password)
        self.edit.setFont(ui_font(10, QFont.Normal, 0.2))
        self.edit.setStyleSheet(
            f"QLineEdit {{ background:transparent; border:none; color:{C['text']};"
            " padding:0; selection-background-color:" + C["accent"] + ";"
            " selection-color:#04140F; }"
        )
        pal = self.edit.palette()
        pal.setColor(QPalette.PlaceholderText, QColor(C["text3"]))
        self.edit.setPalette(pal)
        self.edit.textChanged.connect(self._on_text)
        self.edit.installEventFilter(self)

        self.bars = StrengthBars()
        self.bars.setVisible(False)
        self.bars.setToolTip("Passphrase strength")
        self.strength = label("", 7, C["text3"], QFont.Bold, 1.0, mono=True)
        self.strength.setFixedWidth(42)
        self.strength.setVisible(False)
        self.copy_btn = TextButton("COPY")
        self.gen_btn = TextButton("GENERATE", C["accent"])
        self.eye = IconButton("eye", C["text2"], 28)
        self.eye.setFixedSize(28, 28)
        self.eye.clicked.connect(self._toggle)
        self.copy_btn.clicked.connect(self._copy)
        self.gen_btn.clicked.connect(self._generate)

        strength_box = QVBoxLayout()
        strength_box.setContentsMargins(0, 0, 0, 0)
        strength_box.setSpacing(2)
        strength_box.addStretch()
        strength_box.addWidget(self.bars, 0, Qt.AlignHCenter)
        strength_box.addWidget(self.strength, 0, Qt.AlignHCenter)
        strength_box.addStretch()

        lay.addWidget(icon)
        lay.addWidget(self.edit, 1)
        lay.addLayout(strength_box)
        lay.addWidget(self.copy_btn)
        lay.addWidget(self.gen_btn)
        lay.addWidget(self.eye)

    def _set_border(self, focused):
        border = C["accent"] if focused else C["border2"]
        self.setStyleSheet(
            f"#PassField {{ background:{C['card']};"
            f" border:1.5px solid {border}; border-radius:10px; }}"
        )

    def eventFilter(self, obj, ev):
        if obj == self.edit:
            if ev.type() == QEvent.FocusIn:
                self._set_border(True)
            elif ev.type() == QEvent.FocusOut:
                self._set_border(False)
        return super().eventFilter(obj, ev)

    def _toggle(self):
        if self.edit.echoMode() == QLineEdit.Password:
            self.edit.setEchoMode(QLineEdit.Normal)
            self.eye.set_kind("eye_off")
        else:
            self.edit.setEchoMode(QLineEdit.Password)
            self.eye.set_kind("eye")

    def _copy(self):
        text = self.text()
        if not text:
            return
        QApplication.clipboard().setText(text)
        self.copy_btn.setText("COPIED")
        self.copy_btn.set_color(C["accent"])
        QTimer.singleShot(1300, self._reset_copy)

    def _reset_copy(self):
        try:
            self.copy_btn.setText("COPY")
            self.copy_btn.set_color(C["text2"])
        except RuntimeError:
            pass

    def _generate(self):
        pw = "-".join(secrets.choice(PASS_WORDS) for _ in range(4))
        pw += f"-{secrets.randbelow(90) + 10}"
        self.edit.setText(pw)
        self.edit.setEchoMode(QLineEdit.Normal)
        self.eye.set_kind("eye_off")
        self.edit.setFocus()

    def _on_text(self, text):
        score, lbl, col = password_score(text)
        self.bars.setVisible(bool(text))
        self.strength.setVisible(bool(text))
        self.bars.set_score(score, col)
        self.strength.setText(lbl)
        self.strength.setStyleSheet(
            f"color:{col}; background:transparent; border:none;"
        )
        self.changed.emit(text)

    def text(self):
        return self.edit.text()

    def clear(self):
        self.edit.clear()


def password_score(pw):
    if not pw:
        return 0, "", C["text3"]
    charset = 0
    if any(ch.islower() for ch in pw):
        charset += 26
    if any(ch.isupper() for ch in pw):
        charset += 26
    if any(ch.isdigit() for ch in pw):
        charset += 10
    if any(not ch.isalnum() for ch in pw):
        charset += 33
    bits = len(pw) * math.log2(max(2, charset))
    if bits < 30:
        return 1, "WEAK", C["red"]
    if bits < 46:
        return 2, "FAIR", C["orange"]
    if bits < 64:
        return 3, "GOOD", C["gold"]
    if bits < 84:
        return 4, "STRONG", C["accent"]
    return 5, "ELITE", C["accent"]


# ═══════════════════════════════════════════════════════════════
#  SMALL VIEWS
# ═══════════════════════════════════════════════════════════════

class ProgressStrip(QWidget):
    def __init__(self, accent=None, parent=None):
        super().__init__(parent)
        self._accent = qcolor(accent or C["accent"])
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(5)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        self.msg = micro("READY", C["text2"])
        self.pct = label("0%", 8, self._accent.name(), QFont.Bold, 1.0, mono=True)
        row.addWidget(self.msg)
        row.addStretch()
        row.addWidget(self.pct)
        self.meter = Meter()
        self.meter.set_pct(0, "normal")
        lay.addLayout(row)
        lay.addWidget(self.meter)
        self.setVisible(False)

    def start(self, msg="STARTING"):
        self.msg.setText(msg.upper())
        self.msg.setStyleSheet(f"color:{C['text2']}; background:transparent; border:none;")
        self.pct.setText("0%")
        self.meter.set_pct(0, "accent")
        self.setVisible(True)

    def set_progress(self, value, msg=None):
        value = max(0, min(100, int(value)))
        if msg:
            self.msg.setText(msg.upper())
        self.pct.setText(f"{value}%")
        self.meter.set_pct(value, "accent")

    def finish(self, msg="COMPLETE"):
        self.msg.setText(msg.upper())
        self.msg.setStyleSheet(f"color:{self._accent.name()}; background:transparent; border:none;")
        self.pct.setText("100%")
        self.meter.set_pct(100, "accent")

    def reset(self):
        self.setVisible(False)
        self.meter.set_pct(0)
        self.pct.setText("0%")


class PreviewBox(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._pix = None
        self._placeholder = "Recovered payload will appear here"
        self._file = None
        self.setMinimumHeight(168)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def set_placeholder(self, text):
        self._pix = None
        self._file = None
        self._placeholder = text
        self.update()

    def set_pixmap(self, pix):
        self._pix = pix
        self._file = None
        self.update()

    def set_file(self, path, name=None, mime=None):
        self._file = {"path": path, "name": name or os.path.basename(path)}
        self._pix = None
        if path and os.path.isfile(path) and cat_of(path) == "image":
            reader = QImageReader(path)
            reader.setAutoTransform(True)
            size = reader.size()
            if size.isValid() and (size.width() > 1800 or size.height() > 1800):
                reader.setScaledSize(size.scaled(1800, 1800, Qt.KeepAspectRatio))
            img = reader.read()
            if not img.isNull():
                self._pix = QPixmap.fromImage(img)
        self.update()

    def clear(self, text="Recovered payload will appear here"):
        self.set_placeholder(text)

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        r = QRectF(0.75, 0.75, self.width() - 1.5, self.height() - 1.5)
        path = QPainterPath()
        path.addRoundedRect(r, 12, 12)
        p.fillPath(path, QColor(C["inset"]))
        p.setPen(QPen(QColor(C["border"]), 1))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)

        w, h = self.width(), self.height()
        margin = 16
        if self._pix and not self._pix.isNull():
            area = QRectF(margin, margin, w - margin * 2, h - margin * 2)
            pm = self._pix.scaled(int(area.width()), int(area.height()),
                                  Qt.KeepAspectRatio, Qt.SmoothTransformation)
            x = area.x() + (area.width() - pm.width()) / 2
            y = area.y() + (area.height() - pm.height()) / 2
            p.drawPixmap(int(x), int(y), pm)
        elif self._file:
            f = self._file
            ex = ext_label(f["name"])
            doc = QRectF(w / 2 - 26, h / 2 - 52, 52, 62)
            p.setPen(QPen(alpha_color(C["accent"], 80), 1))
            p.setBrush(QColor(C["card"]))
            p.drawRoundedRect(doc, 8, 8)
            p.setFont(ui_font(11 if len(ex) <= 4 else 8, QFont.Black, 0.4, mono=True))
            p.setPen(QColor(C["accent"]))
            p.drawText(QRectF(doc.x(), doc.y() + 15, doc.width(), 22),
                       Qt.AlignCenter, ex)
            p.setFont(ui_font(6, QFont.Bold, 1.2, mono=True))
            p.setPen(QColor(C["text3"]))
            p.drawText(QRectF(doc.x(), doc.y() + 38, doc.width(), 12),
                       Qt.AlignCenter, "FILE")
            p.setFont(ui_font(10, QFont.DemiBold, 0.2))
            fm = QFontMetrics(p.font())
            elided = fm.elidedText(f["name"], Qt.ElideMiddle, int(w - 56))
            p.setPen(QColor(C["text"]))
            p.drawText(QRectF(24, doc.bottom() + 12, w - 48, 18),
                       Qt.AlignCenter, elided)
        else:
            p.setFont(ui_font(9, QFont.Normal, 0.3))
            p.setPen(QColor(C["text3"]))
            p.drawText(self.rect(), Qt.AlignCenter, self._placeholder)

        # scanner corner brackets
        p.setPen(QPen(alpha_color(C["accent"], 90), 1.5))
        m, ln = 10, 14
        for x1, y1, dx, dy in ((m, m, 1, 1), (w - m, m, -1, 1),
                               (m, h - m, 1, -1), (w - m, h - m, -1, -1)):
            p.drawLine(QPointF(x1, y1), QPointF(x1 + ln * dx, y1))
            p.drawLine(QPointF(x1, y1), QPointF(x1, y1 + ln * dy))
        p.end()


class ProbeRow(QWidget):
    def __init__(self, text, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 5, 0, 5)
        lay.setSpacing(8)
        self.dot = QLabel("•")
        self.dot.setFixedWidth(10)
        self.dot.setStyleSheet(f"color:{C['text3']}; background:transparent; border:none;")
        self.label = label(text, 9, C["text2"], QFont.Medium, 0.2)
        self.state = Tag("IDLE", C["text3"])
        lay.addWidget(self.dot)
        lay.addWidget(self.label, 1)
        lay.addWidget(self.state)

    def set_state(self, state):
        mapping = {
            "match": ("FOUND", C["accent"]),
            "none": ("NONE", C["text3"]),
            "unsupported": ("N/A", C["text3"]),
            "scanning": ("SCANNING", C["gold"]),
            "error": ("ERROR", C["red"]),
            "valid": ("VALID", C["accent"]),
            "idle": ("IDLE", C["text3"]),
        }
        text, color = mapping.get(state, ("IDLE", C["text3"]))
        self.state.set_colors(color, text)
        self.dot.setStyleSheet(f"color:{color}; background:transparent; border:none;")


class ResultCard(Card):
    inspectRequested = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent, bg=C["card"], border=C["border"], radius=14,
                         accent=C["accent"], accent_side="left")
        self._path = None
        self.setVisible(False)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(13)

        top = QHBoxLayout()
        top.setSpacing(12)
        plate = QLabel()
        plate.setFixedSize(38, 38)
        plate.setPixmap(glyph_pixmap("check", C["accent"], 22))
        plate.setAlignment(Qt.AlignCenter)
        plate.setStyleSheet(
            f"background:{rgba(C['accent'], 24)}; border:1px solid {rgba(C['accent'], 80)};"
            "border-radius:10px;"
        )
        info = QVBoxLayout()
        info.setContentsMargins(0, 0, 0, 0)
        info.setSpacing(2)
        info.addWidget(micro("PAYLOAD SEALED", C["accent"]))
        self.path_lbl = label("", 10, C["text"], QFont.Medium, 0.1, mono=True)
        info.addWidget(self.path_lbl)
        self.method_tag = Tag("—", C["accent"])
        top.addWidget(plate)
        top.addLayout(info, 1)
        top.addWidget(self.method_tag, 0, Qt.AlignTop)
        lay.addLayout(top)

        lay.addWidget(Hairline())

        stats = QHBoxLayout()
        stats.setSpacing(18)
        self.s_out = Stat("OUTPUT SIZE")
        self.s_payload = Stat("SEALED PAYLOAD")
        self.s_files = Stat("FILES")
        self.s_used = Stat("CAPACITY USED")
        for i, st in enumerate((self.s_out, self.s_payload, self.s_files, self.s_used)):
            stats.addWidget(st, 1)
            if i < 3:
                stats.addWidget(Hairline(vertical=True))
        lay.addLayout(stats)

        btns = QHBoxLayout()
        btns.setSpacing(8)
        self.open_btn = PButton("OPEN LOCATION", "ghost", C["text2"], "folder", 36)
        self.open_btn.setFixedWidth(160)
        self.inspect_btn = PButton("INSPECT OUTPUT", "tint", C["accent"], "scan", 36)
        self.inspect_btn.setFixedWidth(170)
        self.open_btn.clicked.connect(self._open)
        self.inspect_btn.clicked.connect(self._inspect)
        btns.addWidget(self.open_btn)
        btns.addWidget(self.inspect_btn)
        btns.addStretch()
        lay.addLayout(btns)

    def set_result(self, stats):
        self._path = stats["output_path"]
        self.path_lbl.setText(self._path)
        self.method_tag.set_colors(
            C["accent"] if stats["method"] == SE.METHOD_LSB else C["violet"],
            stats["method_name"].upper(),
        )
        self.s_out.set(fmt_bytes(stats["output_size"]))
        self.s_payload.set(fmt_bytes(stats["container_bytes"]))
        self.s_files.set(str(stats["file_count"]))
        used = stats.get("capacity_used")
        if stats["method"] == SE.METHOD_LSB and used is not None:
            self.s_used.set(f"{used:.1f}%", C["accent"] if used < 82 else C["gold"])
        else:
            self.s_used.set("N/A", C["text3"])
        self.setVisible(True)

    def _open(self):
        if self._path:
            open_path(self._path, folder=True)

    def _inspect(self):
        if self._path:
            self.inspectRequested.emit(self._path)
# ═══════════════════════════════════════════════════════════════
#  PREFLIGHT / WORKERS
# ═══════════════════════════════════════════════════════════════

class InfoBlock(Card):
    def __init__(self, parent=None):
        super().__init__(parent, bg=C["card"], border=C["border"], radius=11,
                         accent=C["accent"], accent_side="left")
        self.setVisible(False)
        self._action_cb = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 11, 14, 11)
        lay.setSpacing(5)
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(8)
        self._icon = QLabel()
        self._icon.setFixedSize(16, 16)
        self._icon.setStyleSheet("background:transparent; border:none;")
        self._title = label("", 9, C["accent"], QFont.Bold, 1.3)
        self._action = PButton("", "tint", C["accent"], None, 28)
        self._action.setVisible(False)
        self._action.clicked.connect(self._run_action)
        top.addWidget(self._icon)
        top.addWidget(self._title, 1)
        top.addWidget(self._action)
        self._body = label("", 9, C["text2"], QFont.Normal, 0.1, wrap=True, rich=True)
        lay.addLayout(top)
        lay.addWidget(self._body)

    def _run_action(self):
        if self._action_cb:
            self._action_cb()

    def show_block(self, title, body, color, icon="shield",
                   action_text=None, action_cb=None, action_color=None):
        col = qcolor(color)
        self._icon.setPixmap(glyph_pixmap(icon, col.name(), 16))
        self._title.setText(title.upper())
        self._title.setStyleSheet(
            f"color:{col.name()}; background:transparent; border:none;"
        )
        self._body.setText(body)
        self._body.setStyleSheet(
            f"color:{C['text2']}; background:transparent; border:none;"
        )
        self.set_colors(bg=blend(C["card"], col.name(), 0.07),
                        border=rgba(col.name(), 78))
        self.set_accent_color(col.name())
        if action_text:
            self._action_cb = action_cb
            self._action.setText(action_text)
            self._action.set_accent(qcolor(action_color or col).name())
            self._action.setVisible(True)
        else:
            self._action_cb = None
            self._action.setVisible(False)
        self.setVisible(True)

    def set_accent_color(self, color):
        self._accent = qcolor(color)
        self.update()

    def hide_block(self):
        self.setVisible(False)


class PreflightWorker(QThread):
    done = pyqtSignal(dict)
    failed = pyqtSignal(str)

    def __init__(self, carrier, payloads, parent=None):
        super().__init__(parent)
        self.carrier = carrier
        self.payloads = list(payloads)

    def run(self):
        try:
            carrier = SE.analyze_carrier(self.carrier)
            payload = SE.estimate_payload(self.payloads)
            fit = SE.fit_report(carrier, payload["container_bytes"])
            self.done.emit({"carrier": carrier, "payload": payload, "fit": fit})
        except Exception as exc:
            self.failed.emit(str(exc))


class EncodeWorker(QThread):
    progress = pyqtSignal(int, str)
    done = pyqtSignal(dict)
    failed = pyqtSignal(object)

    def __init__(self, carrier, payloads, output, password, mode, parent=None):
        super().__init__(parent)
        self.args = (carrier, list(payloads), output, password, mode)

    def run(self):
        try:
            result = SE.encode(
                self.args[0], self.args[1], self.args[2], self.args[3],
                mode=self.args[4],
                progress_cb=lambda v, m: self.progress.emit(v, m),
            )
            self.done.emit(result)
        except Exception as exc:
            self.failed.emit(exc)


class ScanWorker(QThread):
    done = pyqtSignal(dict)
    failed = pyqtSignal(str)

    def __init__(self, path, parent=None):
        super().__init__(parent)
        self.path = path

    def run(self):
        try:
            self.done.emit(SE.detect(self.path))
        except Exception as exc:
            self.failed.emit(str(exc))


class DecodeWorker(QThread):
    progress = pyqtSignal(int, str)
    done = pyqtSignal(dict)
    failed = pyqtSignal(object)

    def __init__(self, path, password, dest, parent=None):
        super().__init__(parent)
        self.path = path
        self.password = password
        self.dest = dest

    def run(self):
        try:
            result = SE.decode(
                self.path, self.password, self.dest,
                progress_cb=lambda v, m: self.progress.emit(v, m),
            )
            self.done.emit(result)
        except Exception as exc:
            self.failed.emit(exc)


class PreflightPanel(Card):
    modeChanged = pyqtSignal(str)
    appendRequested = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent, bg=C["card"], border=C["border"], radius=14)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 15, 18, 15)
        lay.setSpacing(11)

        top = QHBoxLayout()
        top.setSpacing(10)
        top.addWidget(micro("PREFLIGHT ANALYSIS", C["text2"], 8, 1.7))
        top.addWidget(label("// CAPACITY", 7, C["text3"], QFont.Bold, 1.2, mono=True))
        top.addStretch()
        self.mode = Segmented([
            ("auto", "AUTO", "Choose Stealth LSB when it fits; otherwise use Append Envelope."),
            ("lsb", "STEALTH", "Force LSB embedding. Requires a raster image carrier with enough capacity."),
            ("append", "APPEND", "Force the universal Append Envelope channel. No practical size limit."),
        ])
        self.mode.changed.connect(self.modeChanged.emit)
        top.addWidget(self.mode)
        lay.addLayout(top)

        stats_wrap = QWidget()
        stats_wrap.setStyleSheet("background:transparent;")
        self._stats_wrap = stats_wrap
        stats = QHBoxLayout(stats_wrap)
        stats.setContentsMargins(0, 0, 0, 0)
        stats.setSpacing(14)
        self.st_carrier = Stat("CARRIER", "—")
        self.st_capacity = Stat("STEALTH CAPACITY", "—")
        self.st_payload = Stat("SEALED PAYLOAD", "—")
        self.st_channel = Stat("CHANNEL", "—")
        for i, st in enumerate((self.st_carrier, self.st_capacity,
                                self.st_payload, self.st_channel)):
            stats.addWidget(st, 1)
            if i < 3:
                stats.addWidget(Hairline(vertical=True))
        lay.addWidget(stats_wrap)

        meter_wrap = QWidget()
        meter_wrap.setStyleSheet("background:transparent;")
        self._meter_wrap = meter_wrap
        ml = QVBoxLayout(meter_wrap)
        ml.setContentsMargins(0, 0, 0, 0)
        ml.setSpacing(5)
        meter_top = QHBoxLayout()
        meter_top.setSpacing(8)
        meter_top.addWidget(micro("STEALTH CAPACITY UTILIZATION", C["text3"], 7, 1.4))
        meter_top.addStretch()
        self.pct_label = label("—", 8, C["text2"], QFont.Bold, 1.0, mono=True)
        meter_top.addWidget(self.pct_label)
        self.meter = Meter()
        ml.addLayout(meter_top)
        ml.addWidget(self.meter)
        lay.addWidget(meter_wrap)

        self.info = InfoBlock()
        lay.addWidget(self.info)

        self.reset()

    # ── presentation ────────────────────────────────────────
    def _show_metrics(self, on):
        self._stats_wrap.setVisible(on)
        self._meter_wrap.setVisible(on)

    def reset(self, text=None):
        for st in (self.st_carrier, self.st_capacity, self.st_payload, self.st_channel):
            st.set("—", C["text3"])
        self.meter.set_pct(0, "idle")
        self.pct_label.setText("—")
        self.pct_label.setStyleSheet(
            f"color:{C['text2']}; background:transparent; border:none;"
        )
        self._show_metrics(False)
        self.info.show_block(
            "AWAITING INPUT",
            text or ("Load a carrier and a payload to run preflight. StegoVault will "
                     "compute the exact sealed size, available stealth capacity, and "
                     "the best concealment channel."),
            C["text3"], "scan",
        )
        self.info.set_accent_color(C["border2"])

    def analyzing(self):
        self._show_metrics(True)
        self.st_payload.set("…", C["gold"])
        self.st_channel.set("…", C["gold"])
        self.meter.set_pct(0, "idle")
        self.pct_label.setText("…")
        self.info.show_block(
            "ANALYZING PAYLOAD",
            "Hashing input files, building the encrypted manifest, and computing the "
            "exact sealed container size. Large payloads can take a moment.",
            C["gold"], "scan",
        )

    def failed(self, msg):
        self._show_metrics(True)
        self.info.show_block("ANALYSIS FAILED", msg, C["red"], "alert")
        self.st_channel.set("ERROR", C["red"])
        self.meter.set_pct(0, "idle")
        self.pct_label.setText("—")

    def set_mode(self, key):
        self.mode.set_key(key)

    def apply(self, data, mode):
        self._show_metrics(True)
        carrier = data["carrier"]
        payload = data["payload"]
        fit = data["fit"]
        req = payload["container_bytes"]
        cap = carrier["lsb_capacity"]
        can_lsb = carrier["can_lsb"]
        fits = fit["fits"]

        if can_lsb:
            self.st_carrier.set(f"{carrier['format']} · {carrier['width']}×{carrier['height']}",
                                C["text"])
        else:
            self.st_carrier.set(f"{carrier['format']} · FILE", C["text"])
        self.st_capacity.set(fmt_bytes(cap) if can_lsb else "N/A",
                             C["accent"] if can_lsb else C["text3"])
        self.st_payload.set(fmt_bytes(req), C["gold"])

        method = SE.METHOD_LSB if (mode == "lsb" or (mode == "auto" and fits)) else SE.METHOD_APPEND
        if mode == "lsb":
            method = SE.METHOD_LSB

        if mode == "lsb" and not can_lsb:
            self.st_channel.set("BLOCKED", C["red"])
            self.meter.set_pct(0, "idle")
            self.pct_label.setText("N/A")
            self.info.show_block(
                "RASTER CARRIER REQUIRED",
                f"<b>{carrier['name']}</b> is not a raster image, so it has no pixel "
                "plane for Stealth LSB. LSB needs a PNG, JPG, BMP, TIFF, WEBP, GIF or "
                "similar raster carrier.<br>Append Envelope works with <b>any</b> file "
                "format and has no carrier-imposed capacity limit.",
                C["red"], "alert", "SWITCH TO APPEND",
                self.appendRequested.emit, C["violet"],
            )
            return

        if mode == "lsb" and not fits:
            ratio = fit.get("ratio") or 0
            min_dims = fit.get("min_dims")
            min_txt = (f"{min_dims[0]:,}×{min_dims[1]:,}" if min_dims else "a larger size")
            self.st_channel.set("BLOCKED", C["red"])
            self.meter.set_pct(min(100, ratio), "over")
            self.pct_label.setText(f"{ratio:.0f}% OF CAP")
            self.pct_label.setStyleSheet(
                f"color:{C['red']}; background:transparent; border:none;"
            )
            self.info.show_block(
                "STEALTH CAPACITY EXCEEDED",
                f"<b>Need {fmt_bytes(req)}</b> · carrier holds <b>{fmt_bytes(cap)}</b> · "
                f"over by <b style='color:{C['red']}'>{fmt_bytes(fit['deficit'])}</b> "
                f"({ratio:.0f}% of capacity).<br>"
                "Stealth LSB stores 3 bits per pixel — one in each R, G and B channel. "
                f"A {carrier['width']}×{carrier['height']} carrier = {fmt_int(carrier['pixels'])} "
                f"pixels → {fmt_bytes(cap)} maximum, before container overhead. At this "
                f"aspect ratio the carrier must be at least <b>{min_txt}</b>.<br>"
                "Recommended: switch to Append Envelope (no carrier-imposed limit), use a "
                "larger carrier, or reduce the payload.",
                C["red"], "alert", "SWITCH TO APPEND",
                self.appendRequested.emit, C["violet"],
            )
            return

        ratio = (req / cap * 100.0) if cap else 0.0
        if method == SE.METHOD_LSB:
            self.st_channel.set("STEALTH", C["accent"])
            self.meter.set_pct(min(100, ratio), "normal")
            self.pct_label.setText(f"{ratio:.1f}%")
            self.pct_label.setStyleSheet(
                f"color:{C['accent']}; background:transparent; border:none;"
            )
            self.info.show_block(
                "STEALTH CHANNEL READY",
                f"Payload fits the carrier's LSB plane — <b>{ratio:.1f}%</b> of "
                f"{fmt_bytes(cap)}. The carrier is re-saved as a <b>lossless PNG</b>; "
                "the change is invisible to the eye and the payload is restored "
                "byte-for-byte on extraction.",
                C["accent"], "check",
            )
            return

        # Append channel
        self.st_channel.set("APPEND", C["violet"])
        self.meter.set_pct(0, "idle")
        self.pct_label.setText("UNMETERED")
        self.pct_label.setStyleSheet(
            f"color:{C['violet']}; background:transparent; border:none;"
        )
        out_size = carrier["size"] + req + 16
        if mode == "auto":
            title = "AUTO → APPEND ENVELOPE"
            if can_lsb:
                prefix = (
                    f"Stealth capacity is {fmt_bytes(cap)}, but the sealed payload needs "
                    f"{fmt_bytes(req)}. Auto mode will use <b>Append Envelope</b> so "
                    "concealment can proceed without resizing anything.<br>"
                )
            else:
                prefix = (
                    "This carrier is not a raster image, so it has no pixel plane for "
                    "Stealth LSB. Auto mode will use <b>Append Envelope</b> — universal, "
                    "with no carrier-imposed capacity limit.<br>"
                )
        else:
            title = "APPEND ENVELOPE READY"
            prefix = ""
        self.info.show_block(
            title,
            prefix +
            f"The encrypted envelope ({fmt_bytes(req)}) is written after the "
            f"carrier's bytes. The carrier keeps its <b>{carrier['format']}</b> format "
            f"and remains usable; nothing is re-compressed. Output grows from "
            f"{fmt_bytes(carrier['size'])} to ~{fmt_bytes(out_size)}. "
            "No practical capacity limit.",
            C["violet"], "layers",
        )


# ═══════════════════════════════════════════════════════════════
#  CONCEAL PAGE
# ═══════════════════════════════════════════════════════════════

class ConcealPage(QWidget):
    def __init__(self, window, parent=None):
        super().__init__(parent)
        self.win = window
        self._carrier = None
        self._payloads = []
        self._preflight = None
        self._mode = "auto"
        self._busy = False
        self._dirty = False
        self._encoding = False
        self._preflight_worker = None
        self._encode_worker = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(280)
        self._timer.timeout.connect(self._start_preflight)
        self._build()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea{background:transparent;border:none;}")
        scroll.viewport().setStyleSheet("background:transparent;")
        content = QWidget()
        content.setStyleSheet("background:transparent;")
        v = QVBoxLayout(content)
        v.setContentsMargins(30, 24, 30, 22)
        v.setSpacing(15)

        right = QWidget()
        rl = QHBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(6)
        rl.addWidget(Tag("ANY → ANY", C["accent"]))
        rl.addWidget(Tag("AES-256-GCM", C["violet"]))
        v.addWidget(PageHeader(
            "OPERATION 01 // SEAL",
            "CONCEAL",
            "Seal any file — or an entire folder — inside any carrier. One passphrase, one output.",
            right,
        ))

        zones = QHBoxLayout()
        zones.setSpacing(16)

        left_col = QVBoxLayout()
        left_col.setSpacing(8)
        left_col.addWidget(SectionHead("01", "CARRIER", [Tag("ANY FILE", C["text2"])]))
        self.carrier_zone = FileDropZone(
            "DROP CARRIER FILE",
            "The public-facing file that will carry the payload",
            C["accent"], multiple=False, icon="layers",
        )
        self.carrier_zone.setMinimumHeight(208)
        self.carrier_zone.setMaximumHeight(300)
        self.carrier_zone.pathsChanged.connect(self._on_carrier)
        left_col.addWidget(self.carrier_zone, 1)
        zones.addLayout(left_col, 5)

        right_col = QVBoxLayout()
        right_col.setSpacing(8)
        folder_btn = TextButton("+ FOLDER", C["accent"])
        folder_btn.setToolTip("Add a folder to the payload bundle")
        folder_btn.clicked.connect(self._pick_folder)
        right_col.addWidget(SectionHead("02", "PAYLOAD", [
            folder_btn, Tag("MULTI-SELECT", C["violet"]),
        ]))
        self.payload_zone = FileDropZone(
            "DROP PAYLOAD",
            "Files or folders · multiple items are bundled",
            C["violet"], multiple=True, icon="file", accept_dirs=True,
        )
        self.payload_zone.setMinimumHeight(208)
        self.payload_zone.setMaximumHeight(300)
        self.payload_zone.pathsChanged.connect(self._on_payload)
        right_col.addWidget(self.payload_zone, 1)
        zones.addLayout(right_col, 5)
        v.addLayout(zones, 1)

        self.preflight = PreflightPanel()
        self.preflight.modeChanged.connect(self._on_mode)
        self.preflight.appendRequested.connect(self._switch_append)
        v.addWidget(self.preflight)

        key_card = Card(accent=C["violet"], accent_side="top")
        kl = QVBoxLayout(key_card)
        kl.setContentsMargins(18, 13, 18, 13)
        kl.setSpacing(8)

        self.clear_btn = TextButton("RESET", C["text3"])
        self.clear_btn.setToolTip("Clear the current operation")
        self.clear_btn.clicked.connect(self._reset_all)
        kl.addWidget(SectionHead("03", "ENCRYPTION KEY", [
            self.clear_btn,
            Tag("AES-256-GCM · PBKDF2 200K", C["violet"]),
        ]))

        key_row = QHBoxLayout()
        key_row.setSpacing(12)
        self.pw = PassField("Passphrase used to derive the 256-bit encryption key…")
        self.pw.changed.connect(lambda _: self._update_cta())
        self.pw.edit.returnPressed.connect(self._seal)
        self.embed_btn = PButton("CONCEAL PAYLOAD", "primary", C["accent"], "conceal", 48)
        self.embed_btn.setFixedWidth(268)
        self.embed_btn.clicked.connect(self._seal)
        key_row.addWidget(self.pw, 1)
        key_row.addWidget(self.embed_btn)
        kl.addLayout(key_row)

        key_foot = QHBoxLayout()
        key_foot.setSpacing(8)
        key_foot.addWidget(label(
            "The passphrase is the only key — it is never stored and cannot be recovered.",
            9, C["text3"], QFont.Normal, 0.1,
        ))
        key_foot.addStretch()
        key_foot.addWidget(micro("OUTPUT REMAINS ON THIS DEVICE", C["text3"], 7, 1.4))
        kl.addLayout(key_foot)
        v.addWidget(key_card)

        self.banner = Alert()
        v.addWidget(self.banner)
        self.progress = ProgressStrip(C["accent"])
        v.addWidget(self.progress)

        self.result = ResultCard()
        self.result.inspectRequested.connect(self.win.load_for_reveal)
        v.addWidget(self.result)

        scroll.setWidget(content)
        root.addWidget(scroll)
        self._update_cta()

    # ── input handling ──────────────────────────────────────
    def _on_carrier(self, paths):
        self._carrier = paths[0] if paths else None
        self._preflight = None
        self.banner.hide_msg()
        self.result.setVisible(False)
        self._schedule_preflight()

    def _on_payload(self, paths):
        self._payloads = list(paths)
        self._preflight = None
        self.banner.hide_msg()
        self.result.setVisible(False)
        self._schedule_preflight()

    def _pick_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Add a payload folder")
        if folder:
            self.payload_zone.set_paths(self.payload_zone.paths() + [folder])

    def _schedule_preflight(self):
        self._timer.stop()
        if not self._carrier or not self._payloads:
            self.preflight.reset()
            self._update_cta()
            return
        self._timer.start()

    def _start_preflight(self):
        if not self._carrier or not self._payloads:
            return
        if self._busy:
            self._dirty = True
            return
        self._busy = True
        self._dirty = False
        self.preflight.analyzing()
        self._update_cta()
        worker = PreflightWorker(self._carrier, self._payloads)
        self._preflight_worker = worker
        worker.done.connect(self._preflight_done)
        worker.failed.connect(self._preflight_failed)
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def _preflight_done(self, data):
        self._preflight_worker = None
        self._busy = False
        current = (
            self._carrier
            and list(data["payload"]["paths"]) == list(self._payloads)
            and data["carrier"]["path"] == self._carrier
        )
        if not current:
            if self._dirty:
                self._dirty = False
                QTimer.singleShot(40, self._start_preflight)
            return
        self._preflight = data
        self.preflight.apply(data, self._mode)
        self._update_cta()
        if self._dirty:
            self._dirty = False
            QTimer.singleShot(40, self._start_preflight)

    def _preflight_failed(self, msg):
        self._preflight_worker = None
        self._busy = False
        self._preflight = None
        self.preflight.failed(msg)
        self._update_cta()

    def _on_mode(self, mode):
        self._mode = mode
        if self._preflight:
            self.preflight.apply(self._preflight, mode)
        self._update_cta()

    def _switch_append(self):
        self.preflight.set_mode("append")
        self._on_mode("append")

    # ── CTA state ───────────────────────────────────────────
    def _update_cta(self):
        if self._encoding:
            self.embed_btn.setEnabled(False)
            self.embed_btn.setText("SEALING…")
            return
        ok = bool(self._carrier and self._payloads and self._preflight and not self._busy)
        if ok and self._mode == "lsb":
            fit = self._preflight["fit"]
            ok = self._preflight["carrier"]["can_lsb"] and fit["fits"]
        self.embed_btn.setEnabled(ok)
        self.embed_btn.setText("CONCEAL PAYLOAD")
        if not ok:
            if self._busy:
                self.embed_btn.setToolTip("Preflight is analyzing the payload.")
            elif not self._carrier:
                self.embed_btn.setToolTip("Select a carrier file.")
            elif not self._payloads:
                self.embed_btn.setToolTip("Select a payload file or folder.")
            else:
                self.embed_btn.setToolTip(
                    "Stealth LSB cannot hold this payload. Switch to APPEND or AUTO."
                )
        else:
            self.embed_btn.setToolTip("Encrypt and embed the payload into the carrier.")

    # ── sealing ─────────────────────────────────────────────
    def _seal(self):
        if self._encoding:
            return
        self.banner.hide_msg()
        if not self._carrier or not self._payloads:
            self.banner.show_msg("warn", "Missing input",
                                 "Select a carrier file and at least one payload item.")
            return
        if not self._preflight or self._busy:
            self.banner.show_msg("warn", "Preflight incomplete",
                                 "Wait for the capacity analysis to finish.")
            return
        pw = self.pw.text().strip()
        if len(pw) < MAX_PASS_MIN:
            self.banner.show_msg(
                "error", "Passphrase too short",
                f"Use at least <b>{MAX_PASS_MIN} characters</b>. This passphrase derives "
                "the 256-bit key — a weak key weakens the entire container.",
            )
            self.pw.edit.setFocus()
            return

        fit = self._preflight["fit"]
        carrier = self._preflight["carrier"]
        if self._mode == "lsb":
            if not carrier["can_lsb"]:
                self.banner.show_msg(
                    "error", "Raster carrier required",
                    "Stealth LSB needs a raster image carrier. Switch the channel to "
                    "<b>APPEND</b> — it accepts any file type.",
                )
                return
            if not fit["fits"]:
                self.banner.show_msg(
                    "error", "Payload exceeds stealth capacity",
                    f"The payload needs <b>{fmt_bytes(fit['required'])}</b> but the carrier "
                    f"holds <b>{fmt_bytes(fit['capacity'])}</b>. Switch to APPEND, use a "
                    "larger carrier, or reduce the payload.",
                )
                return

        use_lsb = (self._mode == "lsb") or (self._mode == "auto" and fit["fits"])
        carrier_path = self._carrier
        stem = Path(carrier_path).stem
        ext = Path(carrier_path).suffix
        if use_lsb:
            suggested = os.path.join(os.path.dirname(carrier_path), stem + "_sealed.png")
            filters = "PNG image (*.png)"
        else:
            suggested = os.path.join(os.path.dirname(carrier_path), stem + "_sealed" + ext)
            filters = "All files (*.*)"
        out_path, _ = QFileDialog.getSaveFileName(
            self, "Write sealed carrier", suggested, filters
        )
        if not out_path:
            return
        if use_lsb:
            if not out_path.lower().endswith(".png"):
                out_path = os.path.splitext(out_path)[0] + ".png"
        else:
            if not os.path.splitext(out_path)[1] and ext:
                out_path += ext
        if os.path.abspath(out_path) == os.path.abspath(carrier_path):
            self.banner.show_msg(
                "error", "Invalid output",
                "The sealed output must use a different path from the carrier.",
            )
            return

        self._encoding = True
        self._update_cta()
        self.clear_btn.setEnabled(False)
        self.progress.start("PREPARING")
        self.progress.set_progress(2, "Preparing")
        worker = EncodeWorker(carrier_path, self._payloads, out_path, pw, self._mode)
        self._encode_worker = worker
        worker.progress.connect(self._encode_progress)
        worker.done.connect(self._encode_done)
        worker.failed.connect(self._encode_failed)
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def _encode_progress(self, value, msg):
        self.progress.set_progress(value, msg)

    def _encode_done(self, stats):
        self._encode_worker = None
        self._encoding = False
        self.clear_btn.setEnabled(True)
        self.progress.finish("SEALED")
        QTimer.singleShot(1600, self.progress.reset)
        self.result.set_result(stats)
        self.banner.hide_msg()
        self._update_cta()
        self.win.set_status(
            f"Sealed {stats['file_count']} {plural(stats['file_count'], 'file')} "
            f"via {stats['method_name']}"
        )
        QTimer.singleShot(120, lambda: self._ensure_visible(self.result))

    def _encode_failed(self, exc):
        self._encode_worker = None
        self._encoding = False
        self.clear_btn.setEnabled(True)
        self.progress.reset()
        self._update_cta()
        if isinstance(exc, SE.CapacityError):
            self.banner.show_msg(
                "error", "Capacity exceeded",
                f"{exc}<br>The carrier's LSB capacity is <b>{fmt_bytes(exc.details.get('capacity', 0))}</b> "
                f"and the payload needs <b>{fmt_bytes(exc.details.get('required', 0))}</b>. "
                "Switch the channel to APPEND or use a larger carrier.",
            )
        elif isinstance(exc, SE.PayloadTooLargeError):
            self.banner.show_msg("error", "Payload too large", str(exc))
        else:
            self.banner.show_msg("error", "Seal failed", str(exc))
        self.win.set_status("Seal failed")

    def _ensure_visible(self, widget):
        try:
            area = self.findChild(QScrollArea)
            if area:
                area.ensureWidgetVisible(widget, 0, 40)
        except Exception:
            pass

    def _reset_all(self):
        if self._encoding:
            return
        self._carrier = None
        self._payloads = []
        self._preflight = None
        self._busy = False
        self._timer.stop()
        self.carrier_zone.clear()
        self.payload_zone.clear()
        self.pw.clear()
        self.preflight.reset()
        self.result.setVisible(False)
        self.banner.hide_msg()
        self.progress.reset()
        self.preflight.set_mode("auto")
        self._mode = "auto"
        self._update_cta()
        self.win.set_status("Ready")

    def shutdown(self):
        self._timer.stop()
        for worker in (self._preflight_worker, self._encode_worker):
            try:
                if worker and worker.isRunning():
                    worker.wait(5000)
            except RuntimeError:
                pass
# ═══════════════════════════════════════════════════════════════
#  REVEAL PAGE
# ═══════════════════════════════════════════════════════════════

class RevealPage(QWidget):
    def __init__(self, window, parent=None):
        super().__init__(parent)
        self.win = window
        self._path = None
        self._detection = None
        self._result = None
        self._workspace = None
        self._scan_worker = None
        self._decode_worker = None
        self._build()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea{background:transparent;border:none;}")
        scroll.viewport().setStyleSheet("background:transparent;")
        content = QWidget()
        content.setStyleSheet("background:transparent;")
        v = QVBoxLayout(content)
        v.setContentsMargins(30, 24, 30, 22)
        v.setSpacing(15)

        right_hdr = QWidget()
        rl = QHBoxLayout(right_hdr)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(6)
        rl.addWidget(Tag("SCAN · DECRYPT", C["gold"]))
        rl.addWidget(Tag("AUTHENTICATED", C["accent"]))
        v.addWidget(PageHeader(
            "OPERATION 02 // RECOVER",
            "REVEAL",
            "Detect a StegoVault container in any file, authenticate it, and restore the original payload.",
            right_hdr,
        ))

        split = QHBoxLayout()
        split.setSpacing(16)

        # ── left: inspection ──────────────────────────────
        left = QVBoxLayout()
        left.setSpacing(9)
        left.addWidget(SectionHead("01", "SUSPECTED FILE", [Tag("ANY FORMAT", C["text2"])]))
        self.zone = FileDropZone(
            "DROP FILE TO INSPECT",
            "PNG · PDF · ZIP · DOCX · MP4 · EXE — any file",
            C["gold"], multiple=False, icon="scan",
        )
        self.zone.setMinimumHeight(194)
        self.zone.pathsChanged.connect(self._on_file)
        left.addWidget(self.zone)

        self.scan_card = Card(accent=C["gold"], accent_side="left")
        sl = QVBoxLayout(self.scan_card)
        sl.setContentsMargins(16, 14, 16, 14)
        sl.setSpacing(8)
        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(micro("SCAN REPORT", C["text2"], 8, 1.6))
        top.addStretch()
        self.scan_tag = Tag("IDLE", C["text3"])
        top.addWidget(self.scan_tag)
        sl.addLayout(top)
        self.scan_title = label("AWAITING CARRIER", 14, C["text"], QFont.DemiBold, 0.4)
        self.scan_sub = label(
            "Upload or drop any file. StegoVault probes the pixel LSB plane and the "
            "append trailer for a signed container.",
            9, C["text2"], QFont.Normal, 0.1, wrap=True,
        )
        sl.addWidget(self.scan_title)
        sl.addWidget(self.scan_sub)
        sl.addWidget(Hairline())
        self.probe_rows = {}
        for key, text in (("lsb", "LSB pixel signature"),
                          ("append", "Appended envelope"),
                          ("crypto", "AES-256-GCM container")):
            row = ProbeRow(text)
            self.probe_rows[key] = row
            sl.addWidget(row)
            if key != "crypto":
                sl.addWidget(Hairline())
        self.scan_note = label(
            "Metadata is encrypted — file identity is revealed only after decryption.",
            8, C["text3"], QFont.Normal, 0.2, wrap=True,
        )
        sl.addWidget(self.scan_note)
        left.addWidget(self.scan_card)
        left.addStretch(1)
        split.addLayout(left, 5)

        # ── right: decryption ─────────────────────────────
        right = QVBoxLayout()
        right.setSpacing(9)
        right.addWidget(SectionHead("02", "DECRYPTION", [
            Tag("AES-256-GCM", C["violet"]),
        ]))
        self.pw = PassField("Enter the passphrase that sealed this carrier…")
        self.pw.edit.returnPressed.connect(self._decrypt)
        right.addWidget(self.pw)
        self.decrypt_btn = PButton("DECRYPT & REVEAL", "primary", C["gold"], "key", 47)
        self.decrypt_btn.setEnabled(False)
        self.decrypt_btn.clicked.connect(self._decrypt)
        right.addWidget(self.decrypt_btn)
        self.progress = ProgressStrip(C["gold"])
        right.addWidget(self.progress)
        self.banner = Alert()
        right.addWidget(self.banner)

        self._verified_tag = Tag("NO PAYLOAD", C["text3"])
        right.addWidget(SectionHead("03", "RECOVERED PAYLOAD", [
            self._verified_tag,
        ]))
        result_card = Card(accent=C["gold"], accent_side="left")
        rc = QVBoxLayout(result_card)
        rc.setContentsMargins(14, 13, 14, 13)
        rc.setSpacing(9)
        self.preview = PreviewBox()
        self.preview.setMinimumHeight(158)
        rc.addWidget(self.preview, 1)
        self.result_meta = label(
            "No payload recovered yet.", 9, C["text3"], QFont.Normal, 0.1, wrap=True,
        )
        rc.addWidget(self.result_meta)

        self.list_scroll = QScrollArea()
        self.list_scroll.setWidgetResizable(True)
        self.list_scroll.setFrameShape(QFrame.NoFrame)
        self.list_scroll.setMaximumHeight(148)
        self.list_scroll.setVisible(False)
        self.list_scroll.setStyleSheet("QScrollArea{background:transparent;border:none;}")
        self.list_scroll.viewport().setStyleSheet("background:transparent;")
        self.list_widget = QWidget()
        self.list_widget.setStyleSheet("background:transparent;")
        self.list_lay = QVBoxLayout(self.list_widget)
        self.list_lay.setContentsMargins(0, 0, 0, 0)
        self.list_lay.setSpacing(0)
        self.list_scroll.setWidget(self.list_widget)
        rc.addWidget(self.list_scroll)

        btns = QHBoxLayout()
        btns.setSpacing(8)
        self.save_btn = PButton("SAVE FILE", "tint", C["gold"], "download", 38)
        self.save_btn.setFixedWidth(178)
        self.save_btn.setEnabled(False)
        self.save_btn.clicked.connect(self._save)
        self.open_btn = PButton("OPEN LOCATION", "ghost", C["text2"], "folder", 38)
        self.open_btn.setFixedWidth(158)
        self.open_btn.setEnabled(False)
        self.open_btn.clicked.connect(self._open_result)
        btns.addWidget(self.save_btn)
        btns.addWidget(self.open_btn)
        btns.addStretch()
        rc.addLayout(btns)

        right.addWidget(result_card, 1)
        split.addLayout(right, 6)
        v.addLayout(split, 1)

        scroll.setWidget(content)
        root.addWidget(scroll)

    # ── scanning ────────────────────────────────────────────
    def load_path(self, path):
        self.zone.set_paths([path])

    def _on_file(self, paths):
        path = paths[0] if paths else None
        self._cleanup_workspace()
        self._path = path
        self._detection = None
        self._result = None
        self._reset_result()
        self.banner.hide_msg()
        self.progress.reset()
        self.decrypt_btn.setEnabled(False)
        if not path:
            self._set_scan("IDLE", "AWAITING CARRIER",
                           "Upload or drop any file to inspect it for a StegoVault "
                           "container.", C["text3"])
            for row in self.probe_rows.values():
                row.set_state("idle")
            return
        self.scan_card.set_accent_color(C["gold"])
        self._set_scan("SCANNING", "SCANNING CARRIER",
                       "Probing the LSB pixel plane and the append trailer…", C["gold"])
        for row in self.probe_rows.values():
            row.set_state("scanning")
        worker = ScanWorker(path)
        self._scan_worker = worker
        worker.done.connect(self._scan_done)
        worker.failed.connect(self._scan_failed)
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def _set_scan(self, tag_text, title, sub, color):
        self.scan_tag.set_colors(color, tag_text)
        self.scan_title.setText(title)
        self.scan_sub.setText(sub)

    def _scan_done(self, info):
        self._scan_worker = None
        self._detection = info
        for probe in info.get("probes", []):
            row = self.probe_rows.get(probe["method"])
            if row:
                row.set_state(probe["state"])
        if info.get("found"):
            self.scan_card.set_accent_color(C["accent"])
            size = fmt_bytes(info["container_bytes"])
            details = info["carrier"]
            dims = ""
            if details.get("is_image"):
                dims = f" · {details['width']}×{details['height']}"
            self._set_scan(
                "DETECTED", "CONTAINER DETECTED",
                f"<b>{info['method_name']}</b> · encrypted envelope {size} · "
                f"carrier {details['format']}{dims}.",
                C["accent"],
            )
            self.scan_sub.setTextFormat(Qt.RichText)
            self.scan_sub.setText(
                f"<b>{info['method_name']}</b> · encrypted envelope {size} · "
                f"carrier {details['format']}{dims}.<br>"
                "Metadata is encrypted — file identity is revealed only after decryption."
            )
            self.decrypt_btn.setEnabled(True)
            self.scan_note.setText(
                "Container authenticated on extraction with AES-256-GCM. "
                "A wrong passphrase will not produce partial output."
            )
            self.pw.edit.setFocus()
        else:
            self.scan_card.set_accent_color(C["border2"])
            self.scan_tag.set_colors(C["text3"], "CLEAN")
            self.scan_title.setText("NO SIGNATURE DETECTED")
            self.scan_sub.setTextFormat(Qt.RichText)
            self.scan_sub.setText(
                "No StegoVault LSB signature or append trailer was found. The file may "
                "be clean, or it may carry another tool's payload — StegoVault only "
                "recognizes its own containers."
            )
            self.scan_note.setText(
                "Absence of a signature is not proof of cleanliness. Other steganography "
                "tools use different formats."
            )
            self.decrypt_btn.setEnabled(False)

    def _scan_failed(self, msg):
        self._scan_worker = None
        self._detection = None
        self.scan_card.set_accent_color(C["red"])
        self._set_scan("ERROR", "SCAN FAILED", msg, C["red"])
        for row in self.probe_rows.values():
            row.set_state("error")
        self.decrypt_btn.setEnabled(False)

    # ── decryption ──────────────────────────────────────────
    def _decrypt(self):
        try:
            if self._decode_worker is not None and self._decode_worker.isRunning():
                return
        except RuntimeError:
            self._decode_worker = None
        self.banner.hide_msg()
        if not self._path or not self._detection or not self._detection.get("found"):
            self.banner.show_msg("warn", "No container",
                                 "Load a file with a detected StegoVault container first.")
            return
        pw = self.pw.text()
        if not pw:
            self.banner.show_msg("warn", "Passphrase required",
                                 "Enter the passphrase used when this carrier was sealed.")
            self.pw.edit.setFocus()
            return
        self._cleanup_workspace()
        self._workspace = tempfile.mkdtemp(prefix="stegovault_")
        self._result = None
        self._reset_result()
        self.zone.setEnabled(False)
        self.decrypt_btn.setEnabled(False)
        self.save_btn.setEnabled(False)
        self.open_btn.setEnabled(False)
        self.progress.start("AUTHENTICATING")
        self.progress.set_progress(4, "Deriving key")
        worker = DecodeWorker(self._path, pw, self._workspace)
        self._decode_worker = worker
        worker.progress.connect(self._decode_progress)
        worker.done.connect(self._decode_done)
        worker.failed.connect(self._decode_failed)
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def _decode_progress(self, value, msg):
        self.progress.set_progress(value, msg)

    def _decode_done(self, result):
        self._decode_worker = None
        self._result = result
        self._workspace = result.get("workspace") or self._workspace
        self.zone.setEnabled(True)
        self.decrypt_btn.setEnabled(True)
        self.save_btn.setEnabled(True)
        self.open_btn.setEnabled(True)
        self.progress.finish("RECOVERED")
        QTimer.singleShot(1800, self.progress.reset)

        n = result["file_count"]
        raw = fmt_bytes(result["raw_total"])
        self.save_btn.setText("SAVE FILE" if n == 1 else f"EXPORT {n} FILES")
        if result["verified"]:
            self._verified_tag.set_colors(C["accent"], "SHA-256 VERIFIED")
        else:
            self._verified_tag.set_colors(C["red"], "HASH MISMATCH")
        created = result.get("created") or ""
        created_txt = ""
        if created:
            created_txt = " · sealed " + created.replace("T", " ").rstrip("Z") + " UTC"
        self.result_meta.setText(
            f"{n} {plural(n, 'file')} · {raw} recovered · {result['method_name']}"
            f"{created_txt}"
        )
        self.result_meta.setStyleSheet(
            f"color:{C['text2']}; background:transparent; border:none;"
        )

        files = result["files"]
        if n == 1:
            self.list_scroll.setVisible(False)
            self.preview.set_file(files[0]["path"], files[0]["name"], files[0].get("mime"))
        else:
            self.preview.set_placeholder(f"{n} files recovered — inspect the bundle below")
            self._populate_list(files)
        self.banner.show_msg(
            "success", "Payload recovered",
            f"Container authenticated with <b>AES-256-GCM</b> · "
            f"{n} {plural(n, 'file')} restored · SHA-256 "
            f"{'verified' if result['verified'] else 'MISMATCH'}.",
        )
        self.win.set_status(
            f"Recovered {n} {plural(n, 'file')} via {result['method_name']}"
        )

    def _decode_failed(self, exc):
        self._decode_worker = None
        self.zone.setEnabled(True)
        self.decrypt_btn.setEnabled(True)
        self.progress.reset()
        if isinstance(exc, SE.WrongPasswordError):
            self.banner.show_msg(
                "error", "Authentication failed",
                "The passphrase is wrong, or the container was modified after sealing. "
                "AES-256-GCM authenticates before decrypting, so no partial data is released.",
            )
        elif isinstance(exc, SE.NoPayloadError):
            self.banner.show_msg("error", "No container", str(exc))
        else:
            self.banner.show_msg("error", "Decryption failed", str(exc))
        self.win.set_status("Decryption failed")

    def _populate_list(self, files):
        self._clear_list()
        for i, item in enumerate(files[:60]):
            row = QWidget()
            row.setStyleSheet("background:transparent;")
            h = QHBoxLayout(row)
            h.setContentsMargins(0, 5, 0, 5)
            h.setSpacing(9)
            chip = QLabel(ext_label(item["name"]))
            chip.setFixedSize(36, 30)
            chip.setAlignment(Qt.AlignCenter)
            chip.setFont(ui_font(7, QFont.Bold, 0.6, mono=True))
            chip.setStyleSheet(
                f"background:{rgba(C['violet'], 20)}; color:{C['violet']};"
                f"border:1px solid {rgba(C['violet'], 60)}; border-radius:6px;"
            )
            name = label(item.get("rel") or item["name"], 9, C["text"], QFont.Medium, 0.1)
            name.setToolTip(item.get("rel") or item["name"])
            name.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            size = label(fmt_bytes(item["size"]), 8, C["text3"], QFont.Bold, 0.8, mono=True)
            ok = QLabel()
            ok.setPixmap(glyph_pixmap("check", C["accent"], 13))
            ok.setFixedSize(13, 13)
            h.addWidget(chip)
            h.addWidget(name, 1)
            h.addWidget(size)
            h.addWidget(ok)
            self.list_lay.addWidget(row)
            if i < min(len(files), 60) - 1:
                self.list_lay.addWidget(Hairline())
        if len(files) > 60:
            self.list_lay.addWidget(label(
                f"+{len(files) - 60} more files", 8, C["text3"], QFont.Bold, 0.8, mono=True
            ))
        self.list_lay.addStretch(1)
        self.list_scroll.setVisible(True)

    def _clear_list(self):
        while self.list_lay.count():
            item = self.list_lay.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()
        self.list_scroll.setVisible(False)

    def _reset_result(self):
        self._clear_list()
        self.preview.clear()
        self.result_meta.setText("No payload recovered yet.")
        self.result_meta.setStyleSheet(
            f"color:{C['text3']}; background:transparent; border:none;"
        )
        self._verified_tag.set_colors(C["text3"], "NO PAYLOAD")
        self.save_btn.setEnabled(False)
        self.save_btn.setText("SAVE FILE")
        self.open_btn.setEnabled(False)

    # ── export ──────────────────────────────────────────────
    def _save(self):
        if not self._result:
            return
        files = self._result["files"]
        if len(files) == 1:
            item = files[0]
            suggested = os.path.join(
                os.path.dirname(self._path or ""), item["name"]
            )
            out, _ = QFileDialog.getSaveFileName(
                self, "Save recovered file", suggested, "All files (*.*)"
            )
            if not out:
                return
            try:
                shutil.copy2(item["path"], out)
            except Exception as exc:
                self.banner.show_msg("error", "Save failed", str(exc))
                return
            self.banner.show_msg("success", "File saved", f"Recovered file written to <b>{out}</b>.")
        else:
            folder = QFileDialog.getExistingDirectory(self, "Export recovered files to folder")
            if not folder:
                return
            count = 0
            try:
                for item in files:
                    rel = os.path.relpath(item["path"], self._workspace)
                    dest = unique_path(os.path.join(folder, rel))
                    os.makedirs(os.path.dirname(dest) or folder, exist_ok=True)
                    shutil.copy2(item["path"], dest)
                    count += 1
            except Exception as exc:
                self.banner.show_msg("error", "Export failed", str(exc))
                return
            self.banner.show_msg(
                "success", "Export complete",
                f"{count} {plural(count, 'file')} written to <b>{folder}</b>.",
            )

    def _open_result(self):
        if self._workspace and os.path.isdir(self._workspace):
            open_path(self._workspace, folder=True)
        elif self._result and self._result["files"]:
            open_path(self._result["files"][0]["path"], folder=True)

    def _cleanup_workspace(self):
        if self._workspace and os.path.isdir(self._workspace):
            shutil.rmtree(self._workspace, ignore_errors=True)
        self._workspace = None

    def shutdown(self):
        for worker in (self._scan_worker, self._decode_worker):
            try:
                if worker and worker.isRunning():
                    worker.wait(5000)
            except RuntimeError:
                pass
        self._cleanup_workspace()
# ═══════════════════════════════════════════════════════════════
#  BRIEFING PAGE
# ═══════════════════════════════════════════════════════════════

class BrandWatermark(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(188, 150)
        self.setMaximumWidth(240)

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w, h = self.width(), self.height()
        cx, cy = w / 2, h / 2
        for scale, alpha in ((0.90, 52), (0.70, 30), (0.50, 20)):
            r = min(w, h) * 0.46 * scale
            path = QPainterPath()
            for i in range(6):
                ang = math.radians(30 + i * 60)
                pt = QPointF(cx + r * math.cos(ang), cy + r * math.sin(ang))
                if i == 0:
                    path.moveTo(pt)
                else:
                    path.lineTo(pt)
            path.closeSubpath()
            grad = QLinearGradient(0, 0, w, h)
            grad.setColorAt(0, QColor(C["accent"]))
            grad.setColorAt(1, QColor(C["violet"]))
            col = QColor(C["accent"])
            col.setAlpha(alpha)
            p.setPen(QPen(col, 1.3))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
            _ = grad
        p.setPen(QPen(alpha_color(C["accent"], 120), 1.4))
        p.setBrush(alpha_color(C["accent"], 40))
        p.drawEllipse(QPointF(cx, cy - 8), 7, 7)
        p.drawLine(QPointF(cx, cy - 1), QPointF(cx, cy + 16))
        p.setFont(ui_font(7, QFont.Bold, 1.8, mono=True))
        p.setPen(QColor(C["text3"]))
        p.drawText(QRectF(0, h - 18, w, 14), Qt.AlignCenter, "LOW OBSERVABILITY")
        p.end()


class BriefingPage(QWidget):
    def __init__(self, window, parent=None):
        super().__init__(parent)
        self.win = window
        self._build()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea{background:transparent;border:none;}")
        scroll.viewport().setStyleSheet("background:transparent;")
        content = QWidget()
        content.setStyleSheet("background:transparent;")
        v = QVBoxLayout(content)
        v.setContentsMargins(30, 24, 30, 26)
        v.setSpacing(16)

        right = QWidget()
        rl = QHBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(6)
        rl.addWidget(Tag("FIELD MANUAL", C["text2"]))
        rl.addWidget(Tag(f"v{VERSION}", C["accent"]))
        v.addWidget(PageHeader(
            "OPERATION 03 // BRIEFING",
            "HOW IT WORKS",
            "Architecture, channel selection, container format, and operating limits.",
            right,
        ))

        # hero
        hero = Card(accent=C["accent"], accent_side="top")
        hl = QHBoxLayout(hero)
        hl.setContentsMargins(26, 22, 24, 22)
        hl.setSpacing(20)
        left = QVBoxLayout()
        left.setSpacing(9)
        brand_row = QHBoxLayout()
        brand_row.setSpacing(12)
        brand_row.addWidget(BrandMark(50))
        wz = QVBoxLayout()
        wz.setSpacing(1)
        wz.addWidget(wordmark_label(30))
        wz.addWidget(label(TAGLINE, 8, C["accent"], QFont.Bold, 2.0, mono=True))
        brand_row.addLayout(wz)
        brand_row.addStretch()
        left.addLayout(brand_row)
        desc = label(
            "A local-only concealment workstation. StegoVault encrypts any payload, "
            "embeds it into a carrier through one of two channels, and restores it "
            "byte-for-byte. Nothing is uploaded, indexed, or telemetered.",
            10, C["text2"], QFont.Normal, 0.1, wrap=True,
        )
        left.addWidget(desc)
        tags = QHBoxLayout()
        tags.setSpacing(6)
        for text, col in (("AES-256-GCM", C["violet"]), ("PBKDF2 · 200K", C["accent2"]),
                          ("LSB 3 BPP", C["accent"]), ("APPEND ENVELOPE", C["gold"]),
                          ("ZERO TELEMETRY", C["accent"])):
            tags.addWidget(Tag(text, col))
        tags.addStretch()
        left.addLayout(tags)
        hl.addLayout(left, 1)
        hl.addWidget(BrandWatermark(), 0, Qt.AlignRight | Qt.AlignVCenter)
        v.addWidget(hero)

        # capability cards
        caps = QHBoxLayout()
        caps.setSpacing(12)
        caps.addWidget(self._cap_card(
            "layers", C["accent"], "STEALTH LSB",
            "For raster carriers. One encrypted bit is written into each RGB channel's "
            "least-significant bit — 3 bits per pixel. The carrier is re-saved as a "
            "lossless PNG and remains visually identical.",
        ))
        caps.addWidget(self._cap_card(
            "scan", C["violet"], "APPEND ENVELOPE",
            "For any carrier. The encrypted container is appended after the carrier's "
            "own bytes with a signed footer. PDF, ZIP, DOCX, MP4, PNG, EXE and every "
            "other format qualify — with no carrier-imposed capacity limit.",
        ))
        caps.addWidget(self._cap_card(
            "lock", C["gold"], "ENCRYPTED MANIFEST",
            "Names, MIME types, sizes, SHA-256 digests and timestamps live inside the "
            "AES-256-GCM ciphertext. A third party cannot learn what the payload is "
            "without the passphrase.",
        ))
        v.addLayout(caps)

        # operational spec
        spec = Card()
        spl = QVBoxLayout(spec)
        spl.setContentsMargins(18, 15, 18, 15)
        spl.setSpacing(10)
        spl.addWidget(SectionHead("A", "OPERATIONAL SPEC", [
            Tag("CONTAINER V2", C["accent"]),
        ]))
        grid = QHBoxLayout()
        grid.setSpacing(28)
        left_items = [
            ("CIPHER", "AES-256-GCM"),
            ("KEY DERIVATION", "PBKDF2-HMAC-SHA256"),
            ("KDF ROUNDS", "200,000"),
            ("COMPRESSION", "zlib level 6"),
            ("INTEGRITY", "GCM tag + SHA-256"),
            ("MANIFEST", "encrypted"),
        ]
        right_items = [
            ("CHANNELS", "LSB · APPEND"),
            ("CARRIERS", "any file format"),
            ("PAYLOADS", "files · folders"),
            ("LSB RATE", "3 bits per pixel"),
            ("MAX / OPERATION", "200 MB"),
            ("OUTPUT", "PNG · original format"),
        ]
        for items in (left_items, right_items):
            col = QVBoxLayout()
            col.setSpacing(0)
            for i, (k, val) in enumerate(items):
                col.addWidget(self._spec_row(k, val))
                if i < len(items) - 1:
                    col.addWidget(Hairline())
            grid.addLayout(col, 1)
        spl.addLayout(grid)
        v.addWidget(spec)

        # format + capacity
        row = QHBoxLayout()
        row.setSpacing(12)
        fmt_card = Card()
        fl = QVBoxLayout(fmt_card)
        fl.setContentsMargins(18, 15, 18, 15)
        fl.setSpacing(9)
        fl.addWidget(SectionHead("B", "CONTAINER FORMAT"))
        diagram = (
            "CONTAINER v2\n"
            "+--------------------------------------------------------------+\n"
            "| magic 6 | flags 1 | channel 1 | salt 16 | nonce 12 | len 8   |\n"
            "+--------------------------------------------------------------+\n"
            "| AES-256-GCM( zlib( manifest-len 4 | manifest | payload ) )   |\n"
            "+--------------------------------------------------------------+\n\n"
            "APPEND CHANNEL\n"
            "[ carrier bytes ][ container ][ u64 length ][ STGVLT2A ]\n\n"
            "LSB CHANNEL\n"
            "[RGB pixel LSBs ... 3 bits per pixel ...]"
        )
        dg = label(diagram, 8, C["text2"], QFont.Normal, 0.0, mono=True)
        dg.setTextFormat(Qt.PlainText)
        dg.setStyleSheet(
            f"color:{C['text2']}; background:{C['inset']};"
            f"border:1px solid {C['border']}; border-radius:8px; padding:12px;"
        )
        fl.addWidget(dg)
        row.addWidget(fmt_card, 6)

        cap_card = Card()
        cl = QVBoxLayout(cap_card)
        cl.setContentsMargins(18, 15, 18, 15)
        cl.setSpacing(9)
        cl.addWidget(SectionHead("C", "CAPACITY MATH"))
        cap_body = label(
            "<b>Stealth LSB</b> hides 1 bit in each R, G and B channel — "
            "<b>3 bits per pixel</b>, or 0.375 bytes per pixel.<br><br>"
            "1,000,000 pixels → 375,000 B (~366 KB)<br>"
            "1920×1080 → 777,600 B (~759 KB)<br>"
            "3840×2160 → 3,110,400 B (~2.96 MB)<br><br>"
            "<b>Append Envelope</b> has no carrier-imposed capacity limit: the output grows "
            "by the sealed container size plus a 16-byte footer.<br><br>"
            "Preflight computes the exact sealed size before you commit, and tells you "
            "the minimum carrier dimensions when a payload does not fit.",
            9, C["text2"], QFont.Normal, 0.1, wrap=True, rich=True,
        )
        cl.addWidget(cap_body)
        cl.addStretch(1)
        row.addWidget(cap_card, 5)
        v.addLayout(row)

        # threat model
        threat = Card()
        tl = QVBoxLayout(threat)
        tl.setContentsMargins(18, 15, 18, 15)
        tl.setSpacing(10)
        tl.addWidget(SectionHead("D", "THREAT MODEL"))
        cols = QHBoxLayout()
        cols.setSpacing(26)
        cols.addLayout(self._bullet_col(
            "WHAT IT PROTECTS", C["accent"], [
                "Confidentiality of the payload and its metadata",
                "Integrity of every byte via authenticated encryption",
                "Exact original file identity, name and extension",
                "Offline operation — no network path exists",
            ],
        ), 1)
        cols.addLayout(self._bullet_col(
            "WHAT IT DOES NOT DO", C["gold"], [
                "Provide anonymity or a covert network channel",
                "Defeat full-file steganalysis by a determined analyst",
                "Survive re-compression, transcoding or format conversion",
                "Recover a payload if the passphrase is lost",
            ],
        ), 1)
        tl.addLayout(cols)
        v.addWidget(threat)

        rules = Card(accent=C["gold"], accent_side="left")
        rl2 = QHBoxLayout(rules)
        rl2.setContentsMargins(18, 14, 18, 14)
        rl2.setSpacing(12)
        rl2.addWidget(glyph_label("alert", C["gold"], 20), 0, Qt.AlignTop)
        body = QVBoxLayout()
        body.setSpacing(3)
        body.addWidget(micro("RULES OF ENGAGEMENT", C["gold"], 8, 1.7))
        body.addWidget(label(
            "Use StegoVault only on files you own or are explicitly authorized to modify. "
            "Concealment is a confidentiality control, not a license to mishandle data. "
            "You are responsible for the lawful use of this tool and for retaining the "
            "passphrase required to recover your own payloads.",
            9, C["text2"], QFont.Normal, 0.1, wrap=True,
        ))
        rl2.addLayout(body, 1)
        v.addWidget(rules)

        foot = QHBoxLayout()
        foot.addWidget(micro(f"STEGOVAULT {VERSION} · BUILT FOR LOCAL OPERATION", C["text3"], 7, 1.6))
        foot.addStretch()
        foot.addWidget(micro("NO TELEMETRY · NO ACCOUNTS · NO CLOUD", C["text3"], 7, 1.6))
        v.addLayout(foot)
        v.addStretch(1)

        scroll.setWidget(content)
        root.addWidget(scroll)

    def _cap_card(self, icon, color, title, body):
        card = Card()
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 15, 16, 15)
        lay.setSpacing(9)
        plate = QLabel()
        plate.setFixedSize(38, 38)
        plate.setPixmap(glyph_pixmap(icon, color, 20))
        plate.setAlignment(Qt.AlignCenter)
        plate.setStyleSheet(
            f"background:{rgba(color, 20)}; border:1px solid {rgba(color, 72)};"
            "border-radius:10px;"
        )
        lay.addWidget(plate)
        lay.addWidget(label(title, 9, color, QFont.Bold, 1.4))
        txt = label(body, 9, C["text2"], QFont.Normal, 0.1, wrap=True)
        lay.addWidget(txt)
        lay.addStretch(1)
        return card

    def _spec_row(self, key, value):
        w = QWidget()
        lay = QHBoxLayout(w)
        lay.setContentsMargins(0, 6, 0, 6)
        lay.setSpacing(10)
        k = label(key, 8, C["text3"], QFont.Bold, 1.1)
        k.setFixedWidth(118)
        val = label(value, 8, C["text"], QFont.Medium, 0.4, mono=True)
        lay.addWidget(k)
        lay.addWidget(val, 1)
        return w

    def _bullet_col(self, title, color, bullets):
        col = QVBoxLayout()
        col.setSpacing(6)
        col.addWidget(label(title, 8, color, QFont.Bold, 1.5))
        for b in bullets:
            row = QHBoxLayout()
            row.setSpacing(8)
            dot = QLabel("▪")
            dot.setFixedWidth(10)
            dot.setStyleSheet(f"color:{color}; background:transparent; border:none;")
            txt = label(b, 9, C["text2"], QFont.Normal, 0.1, wrap=True)
            row.addWidget(dot, 0, Qt.AlignTop)
            row.addWidget(txt, 1)
            col.addLayout(row)
        return col


# ═══════════════════════════════════════════════════════════════
#  WINDOW CHROME
# ═══════════════════════════════════════════════════════════════

class WinButton(QPushButton):
    def __init__(self, kind, parent=None):
        super().__init__(parent)
        self._kind = kind
        self._hover = False
        self.setFixedSize(44, 32)
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setFocusPolicy(Qt.NoFocus)
        self.setAttribute(Qt.WA_Hover, True)

    def enterEvent(self, ev):
        self._hover = True
        self.update()

    def leaveEvent(self, ev):
        self._hover = False
        self.update()

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w, h = self.width(), self.height()
        if self._hover:
            bg = QColor(C["red"] if self._kind == "close" else C["card2"])
            bg.setAlpha(46 if self._kind == "close" else 255)
            p.setPen(Qt.NoPen)
            p.setBrush(bg)
            p.drawRoundedRect(QRectF(2, 2, w - 4, h - 4), 7, 7)
        col = QColor(C["red"] if (self._kind == "close" and self._hover) else C["text2"])
        p.setPen(QPen(col, 1.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        cx, cy = w / 2, h / 2
        if self._kind == "min":
            p.drawLine(QPointF(cx - 5, cy + 1), QPointF(cx + 5, cy + 1))
        elif self._kind == "max":
            if self.window().isMaximized():
                p.drawRect(QRectF(cx - 6, cy - 6, 8, 8))
                p.drawRect(QRectF(cx - 3, cy - 3, 8, 8))
            else:
                p.drawRect(QRectF(cx - 5, cy - 5, 10, 10))
        else:
            p.drawLine(QPointF(cx - 5, cy - 5), QPointF(cx + 5, cy + 5))
            p.drawLine(QPointF(cx + 5, cy - 5), QPointF(cx - 5, cy + 5))
        p.end()


class TitleBar(QFrame):
    def __init__(self, window, parent=None):
        super().__init__(parent)
        self._window = window
        self._drag_offset = None
        self.setFixedHeight(56)
        self.setAttribute(Qt.WA_StyledBackground, False)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(18, 0, 10, 0)
        lay.setSpacing(9)

        mark = BrandMark(23)
        word = wordmark_label(13)
        for wgt in (mark, word):
            wgt.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        ver = Tag(f"V {VERSION}", C["text3"])
        ver.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        sep = Hairline(vertical=True)
        sep.setFixedHeight(16)
        sub = micro("UNIVERSAL CONCEALMENT", C["text3"], 7, 1.8)
        sub.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        status = QWidget()
        stl = QHBoxLayout(status)
        stl.setContentsMargins(0, 0, 0, 0)
        stl.setSpacing(6)
        dot = QLabel("●")
        dot.setStyleSheet(f"color:{C['accent']}; font-size:8px; background:transparent; border:none;")
        st = micro("COVERT CHANNEL · LOCAL", C["accent"], 7, 1.4)
        stl.addWidget(dot)
        stl.addWidget(st)
        status.setAttribute(Qt.WA_TransparentForMouseEvents, True)

        self.btn_min = WinButton("min")
        self.btn_max = WinButton("max")
        self.btn_close = WinButton("close")
        self.btn_min.clicked.connect(window.showMinimized)
        self.btn_max.clicked.connect(window.toggle_maximized)
        self.btn_close.clicked.connect(window.close)

        lay.addWidget(mark)
        lay.addWidget(word)
        lay.addWidget(ver)
        lay.addWidget(sep)
        lay.addWidget(sub)
        lay.addStretch()
        lay.addWidget(status)
        lay.addSpacing(6)
        lay.addWidget(self.btn_min)
        lay.addWidget(self.btn_max)
        lay.addWidget(self.btn_close)

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w = self.width()
        grad = QLinearGradient(0, 0, w, 0)
        c = QColor(C["accent"])
        c.setAlpha(70)
        grad.setColorAt(0, c)
        c2 = QColor(C["violet"])
        c2.setAlpha(35)
        grad.setColorAt(0.55, c2)
        grad.setColorAt(1, QColor(0, 0, 0, 0))
        p.setPen(QPen(QBrush(grad), 1))
        p.drawLine(0, self.height() - 1, w, self.height() - 1)
        p.end()

    def mousePressEvent(self, ev):
        if ev.button() == Qt.LeftButton and not self._window.isMaximized():
            self._drag_offset = ev.globalPos() - self._window.frameGeometry().topLeft()
            ev.accept()

    def mouseMoveEvent(self, ev):
        if self._drag_offset is not None and ev.buttons() & Qt.LeftButton:
            if not self._window.isMaximized():
                self._window.move(ev.globalPos() - self._drag_offset)
            ev.accept()

    def mouseReleaseEvent(self, ev):
        self._drag_offset = None

    def mouseDoubleClickEvent(self, ev):
        if ev.button() == Qt.LeftButton:
            self._window.toggle_maximized()


class NavButton(QPushButton):
    def __init__(self, text, kind, index, parent=None):
        super().__init__(text, parent)
        self.setObjectName("NavBtn")
        self.setCheckable(True)
        self.setFixedHeight(40)
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setFont(ui_font(9, QFont.Bold, 1.2))
        self.setIconSize(QSize(18, 18))
        self._icon_normal = glyph_icon(kind, C["text3"], 18)
        self._icon_active = glyph_icon(kind, C["accent"], 18)
        self.setIcon(self._icon_normal)
        self.toggled.connect(self._sync_icon)
        self.setStyleSheet(
            "QPushButton#NavBtn { background:transparent; border:none;"
            f" border-left:2px solid transparent; border-radius:8px; color:{C['text3']};"
            " text-align:left; padding-left:12px; }"
            f"QPushButton#NavBtn:hover {{ background:{C['card']}; color:{C['text2']}; }}"
            f"QPushButton#NavBtn:checked {{ background:{rgba(C['accent'], 16)};"
            f" color:{C['accent']}; border-left:2px solid {C['accent']}; }}"
        )

    def _sync_icon(self, checked):
        self.setIcon(self._icon_active if checked else self._icon_normal)


class Sidebar(QFrame):
    navigate = pyqtSignal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedWidth(212)
        self.setAttribute(Qt.WA_StyledBackground, False)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 20, 14, 16)
        lay.setSpacing(6)
        lay.addWidget(micro("WORKSPACE", C["text3"], 7, 1.8))
        lay.addSpacing(4)
        self.navs = []
        for i, (text, kind) in enumerate((
            ("CONCEAL", "conceal"), ("REVEAL", "reveal"), ("BRIEFING", "briefing"),
        )):
            btn = NavButton(text, kind, i)
            btn.clicked.connect(lambda _=False, idx=i: self.navigate.emit(idx))
            lay.addWidget(btn)
            self.navs.append(btn)
        self.navs[0].setChecked(True)

        lay.addSpacing(12)
        engine = Card(bg=C["card"], border=C["border"], radius=12)
        el = QVBoxLayout(engine)
        el.setContentsMargins(12, 11, 12, 11)
        el.setSpacing(7)
        head = QHBoxLayout()
        head.setSpacing(6)
        head.addWidget(micro("ENGINE", C["text2"], 7, 1.5))
        head.addStretch()
        head.addWidget(glyph_label("shield", C["accent"], 12))
        el.addLayout(head)
        for k, val in (("CIPHER", "AES-256-GCM"), ("KDF", "PBKDF2 200K"),
                       ("LSB", "3 BITS/PX"), ("APPEND", "ANY FILE")):
            row = QHBoxLayout()
            row.setSpacing(6)
            row.addWidget(micro(k, C["text3"], 6, 1.1))
            row.addStretch()
            row.addWidget(label(val, 7, C["text2"], QFont.Bold, 0.6, mono=True))
            el.addLayout(row)
        el.addWidget(Hairline())
        status = QHBoxLayout()
        status.setSpacing(6)
        dot = QLabel("●")
        dot.setStyleSheet(f"color:{C['accent']}; font-size:7px; background:transparent; border:none;")
        status.addWidget(dot)
        status.addWidget(micro("ZERO TELEMETRY", C["accent"], 6, 1.2))
        status.addStretch()
        el.addLayout(status)
        lay.addWidget(engine)
        lay.addStretch(1)
        lay.addWidget(micro(f"STEGOVAULT {VERSION}", C["text3"], 7, 1.4))
        lay.addWidget(micro("LOCAL-ONLY WORKSTATION", C["text3"], 6, 1.2))

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setPen(QPen(QColor(C["border"]), 1))
        p.drawLine(self.width() - 1, 0, self.width() - 1, self.height())
        p.end()

    def select(self, index):
        if 0 <= index < len(self.navs):
            for i, btn in enumerate(self.navs):
                btn.setChecked(i == index)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"StegoVault — Universal Concealment Suite")
        self.setWindowIcon(brand_icon())
        self.setMinimumSize(1180, 800)
        self.resize(1340, 880)
        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self._shadow = None
        self._build()
        self._global_style()
        QApplication.instance().installEventFilter(self)
        self._status_timer = QTimer(self)
        self._status_timer.setSingleShot(True)
        self._status_timer.timeout.connect(self._reset_status)
        for i, key in enumerate(("Ctrl+1", "Ctrl+2", "Ctrl+3")):
            sc = QShortcut(QKeySequence(key), self)
            sc.activated.connect(lambda idx=i: self.goto_page(idx))
        self.goto_page(0)

    def _build(self):
        shell = QWidget()
        shell.setObjectName("Shell")
        self.setCentralWidget(shell)
        self._shell_lay = QVBoxLayout(shell)
        self._shell_lay.setContentsMargins(14, 14, 14, 14)
        self._shell_lay.setSpacing(0)

        self.root = QFrame()
        self.root.setObjectName("Root")
        self._root_lay = QVBoxLayout(self.root)
        self._root_lay.setContentsMargins(0, 0, 0, 0)
        self._root_lay.setSpacing(0)
        self._shell_lay.addWidget(self.root)

        self._shadow = self._make_shadow()
        self.root.setGraphicsEffect(self._shadow)

        self.titlebar = TitleBar(self)
        self._root_lay.addWidget(self.titlebar)

        body = QWidget()
        body.setStyleSheet("background:transparent;")
        body_lay = QHBoxLayout(body)
        body_lay.setContentsMargins(0, 0, 0, 0)
        body_lay.setSpacing(0)
        self.sidebar = Sidebar()
        self.sidebar.navigate.connect(self.goto_page)
        body_lay.addWidget(self.sidebar)

        self.stack = QStackedWidget()
        self.stack.setStyleSheet("background:transparent;")
        self.conceal = ConcealPage(self)
        self.reveal = RevealPage(self)
        self.briefing = BriefingPage(self)
        for page in (self.conceal, self.reveal, self.briefing):
            page.setStyleSheet("background:transparent;")
            self.stack.addWidget(page)
        body_lay.addWidget(self.stack, 1)
        self._root_lay.addWidget(body, 1)

        self.footer = QFrame()
        self.footer.setFixedHeight(30)
        self.footer.setAttribute(Qt.WA_StyledBackground, False)
        fl = QHBoxLayout(self.footer)
        fl.setContentsMargins(18, 0, 10, 0)
        fl.setSpacing(10)
        fl.addWidget(micro(f"STEGOVAULT {VERSION} · UNIVERSAL CONCEALMENT ENGINE", C["text3"], 7, 1.3))
        self.status_label = micro("READY", C["accent"], 7, 1.4)
        fl.addWidget(self.status_label)
        fl.addStretch()
        fl.addWidget(micro("AES-256-GCM · PBKDF2 · NO TELEMETRY", C["text3"], 7, 1.3))
        grip = QSizeGrip(self.footer)
        grip.setFixedSize(14, 14)
        grip.setStyleSheet("background:transparent;")
        fl.addWidget(grip, 0, Qt.AlignBottom | Qt.AlignRight)
        self._root_lay.addWidget(self.footer)

    def _global_style(self):
        self.setStyleSheet(
            f"* {{ font-family:'{FONT}'; }}"
            f"#Root {{ background:{C['bg']}; border:1px solid {C['border2']};"
            " border-radius:14px; }"
            "QToolTip { background:" + C["card2"] + "; color:" + C["text"] + ";"
            " border:1px solid " + C["border2"] + "; padding:5px 8px; }"
            "QScrollBar:vertical { background:transparent; width:9px; margin:2px; }"
            f"QScrollBar::handle:vertical {{ background:{C['border2']}; border-radius:3px;"
            " min-height:36px; }"
            f"QScrollBar::handle:vertical:hover {{ background:{C['border3']}; }}"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0; }"
            "QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background:transparent; }"
            "QScrollBar:horizontal { height:0; }"
            "QSizeGrip { background:transparent; }"
            f"QMessageBox {{ background:{C['panel']}; }}"
            f"QMessageBox QLabel {{ color:{C['text']}; }}"
            f"QMessageBox QPushButton {{ background:{C['accent']}; color:#04140F;"
            " border:none; border-radius:7px; padding:6px 18px; font-weight:700; }"
        )

    # ── window state ────────────────────────────────────────
    def toggle_maximized(self):
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def changeEvent(self, ev):
        super().changeEvent(ev)
        if ev.type() == QEvent.WindowStateChange:
            self._sync_window_state()

    def _sync_window_state(self):
        if not hasattr(self, "root"):
            return
        maxed = self.isMaximized()
        m = 0 if maxed else 14
        self._shell_lay.setContentsMargins(m, m, m, m)
        if maxed:
            self.root.setStyleSheet(
                f"#Root {{ background:{C['bg']}; border:none; border-radius:0; }}"
            )
            self.root.setGraphicsEffect(None)
            self._shadow = None
        else:
            self.root.setStyleSheet(
                f"#Root {{ background:{C['bg']}; border:1px solid {C['border2']};"
                " border-radius:14px; }"
            )
            self._shadow = self._make_shadow()
            self.root.setGraphicsEffect(self._shadow)
        self.titlebar.btn_max.update()

    def _make_shadow(self):
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(44)
        shadow.setOffset(0, 10)
        shadow.setColor(QColor(0, 0, 0, 190))
        return shadow

    def _edges_at(self, pos):
        if self.isMaximized():
            return 0
        m = 7
        w, h = self.width(), self.height()
        edges = 0
        if pos.x() <= m:
            edges |= Qt.LeftEdge
        elif pos.x() >= w - m - 1:
            edges |= Qt.RightEdge
        if pos.y() <= m:
            edges |= Qt.TopEdge
        elif pos.y() >= h - m - 1:
            edges |= Qt.BottomEdge
        return edges

    @staticmethod
    def _cursor_for(edges):
        left = bool(edges & Qt.LeftEdge)
        right = bool(edges & Qt.RightEdge)
        top = bool(edges & Qt.TopEdge)
        bottom = bool(edges & Qt.BottomEdge)
        if (left and top) or (right and bottom):
            return Qt.SizeFDiagCursor
        if (right and top) or (left and bottom):
            return Qt.SizeBDiagCursor
        if left or right:
            return Qt.SizeHorCursor
        if top or bottom:
            return Qt.SizeVerCursor
        return Qt.ArrowCursor

    def eventFilter(self, obj, ev):
        try:
            if (isinstance(obj, QWidget) and obj.window() is self
                    and not self.isMaximized()):
                if ev.type() == QEvent.MouseMove:
                    edges = self._edges_at(self.mapFromGlobal(ev.globalPos()))
                    if edges:
                        self.setCursor(QCursor(self._cursor_for(edges)))
                    else:
                        self.unsetCursor()
                elif (ev.type() == QEvent.MouseButtonPress
                      and ev.button() == Qt.LeftButton):
                    edges = self._edges_at(self.mapFromGlobal(ev.globalPos()))
                    if edges:
                        handle = self.windowHandle()
                        if handle is not None and hasattr(handle, "startSystemResize"):
                            handle.startSystemResize(edges)
                            return True
        except Exception:
            pass
        return super().eventFilter(obj, ev)

    # ── navigation / status ─────────────────────────────────
    def goto_page(self, index):
        index = max(0, min(len(self.stack) - 1, int(index)))
        self.stack.setCurrentIndex(index)
        self.sidebar.select(index)

    def load_for_reveal(self, path):
        self.reveal.load_path(path)
        self.goto_page(1)

    def set_status(self, text, color=None):
        self.status_label.setText(str(text).upper())
        col = color or C["accent"]
        self.status_label.setStyleSheet(
            f"color:{col}; background:transparent; border:none;"
        )
        self._status_timer.start(7000)

    def _reset_status(self):
        self.status_label.setText("READY")
        self.status_label.setStyleSheet(
            f"color:{C['accent']}; background:transparent; border:none;"
        )

    def closeEvent(self, ev):
        try:
            QApplication.instance().removeEventFilter(self)
        except Exception:
            pass
        for page in (self.conceal, self.reveal):
            try:
                page.shutdown()
            except Exception:
                pass
        ev.accept()


# ═══════════════════════════════════════════════════════════════
#  ENTRY POINT
# ═══════════════════════════════════════════════════════════════

def main():
    os.environ.setdefault("QT_AUTO_SCREEN_SCALE_FACTOR", "1")
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(sys.argv)
    app.setApplicationName("StegoVault")
    app.setApplicationDisplayName("StegoVault")
    app.setApplicationVersion(VERSION)
    app.setStyle("Fusion")
    init_theme()
    app.setFont(ui_font(10))
    pal = app.palette()
    pal.setColor(QPalette.Window, QColor(C["bg"]))
    pal.setColor(QPalette.WindowText, QColor(C["text"]))
    pal.setColor(QPalette.Base, QColor(C["panel"]))
    pal.setColor(QPalette.Text, QColor(C["text"]))
    pal.setColor(QPalette.Button, QColor(C["card"]))
    pal.setColor(QPalette.ButtonText, QColor(C["text"]))
    pal.setColor(QPalette.Highlight, QColor(C["accent"]))
    pal.setColor(QPalette.HighlightedText, QColor("#04140F"))
    app.setPalette(pal)
    win = MainWindow()
    win.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
