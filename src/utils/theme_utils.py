"""
Theme management utilities.

Provides dark / light / paper palette definitions and system-preference detection
so the controller stays lean.
"""
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QByteArray, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtSvg import QSvgRenderer

_ASSETS_DIR = Path(__file__).resolve().parents[2] / "assets"
_UI_ICON_DIR = _ASSETS_DIR / "ui"
_HICOLOR_ICON_DIR = _ASSETS_DIR / "icons" / "hicolor"

# Theme colours: "accent" drives selection/focus, "primary" drives action buttons.
THEME_COLORS = {
    "light": {
        "accent": "#8f6b3d", "accent_text": "#fff8eb",
        "primary": "#8f6b3d", "primary_hover": "#997443", "primary_text": "#fff8eb",
    },
    "dark": {
        "accent": "#b89761", "accent_text": "#241a10",
        "primary": "#b89761", "primary_hover": "#c2a16e", "primary_text": "#241a10",
    },
    "paper": {
        "accent": "#8b6b4a", "accent_text": "#fff8eb",
        "primary": "#a05a2c", "primary_hover": "#b87333", "primary_text": "#fff8eb",
    },
}

# Semantic colours shared across themes.
DANGER = "#a63333"
DANGER_HOVER = "#c94444"
DANGER_TEXT = "#ffffff"
DISABLED_BUTTON = "#666666"
DISABLED_TEXT = "#ffffff"

# Resolved theme currently applied to the application ("light", "dark" or "paper").
_ACTIVE_THEME = "light"


def system_prefers_dark() -> bool:
    """Detect if the OS is using a dark colour scheme."""
    if sys.platform.startswith('linux'):
        try:
            out = subprocess.check_output(
                ['gsettings', 'get', 'org.gnome.desktop.interface', 'color-scheme'],
                stderr=subprocess.DEVNULL, timeout=2
            ).decode().strip().strip("'")
            if 'dark' in out:
                return True
            if 'light' in out or 'default' in out:
                return False
        except Exception:
            pass
        try:
            out = subprocess.check_output(
                ['gsettings', 'get', 'org.gnome.desktop.interface', 'gtk-theme'],
                stderr=subprocess.DEVNULL, timeout=2
            ).decode().strip().strip("'")
            if 'dark' in out.lower():
                return True
        except Exception:
            pass
    hints = QApplication.instance().styleHints()
    if hasattr(hints, 'colorScheme'):
        scheme = hints.colorScheme()
        if scheme == Qt.ColorScheme.Dark:
            return True
        if scheme == Qt.ColorScheme.Light:
            return False
    return False


def _build_dark_palette() -> QPalette:
    """Build the dark Fusion palette."""
    palette = QPalette()
    bg = QColor('#333333')
    dark = QColor('#2a2a2a')
    mid = QColor('#444444')
    text = QColor('white')
    colors = THEME_COLORS["dark"]
    highlight = QColor(colors["accent"])
    palette.setColor(QPalette.Window, bg)
    palette.setColor(QPalette.WindowText, text)
    palette.setColor(QPalette.Base, mid)
    palette.setColor(QPalette.AlternateBase, dark)
    palette.setColor(QPalette.ToolTipBase, QColor('#222222'))
    palette.setColor(QPalette.ToolTipText, text)
    palette.setColor(QPalette.Text, text)
    palette.setColor(QPalette.Button, mid)
    palette.setColor(QPalette.ButtonText, text)
    palette.setColor(QPalette.BrightText, QColor('red'))
    palette.setColor(QPalette.Highlight, highlight)
    palette.setColor(QPalette.HighlightedText, QColor(colors["accent_text"]))
    palette.setColor(QPalette.Mid, QColor('#666666'))
    palette.setColor(QPalette.Dark, QColor('#888888'))
    palette.setColor(QPalette.Shadow, QColor('#111111'))
    palette.setColor(QPalette.Midlight, QColor('#555555'))
    palette.setColor(QPalette.Light, QColor('#666666'))
    palette.setColor(QPalette.PlaceholderText, QColor('#999999'))
    palette.setColor(QPalette.Disabled, QPalette.Text, QColor('#888888'))
    palette.setColor(QPalette.Disabled, QPalette.ButtonText, QColor('#888888'))
    return palette


def _build_light_palette() -> QPalette:
    """Build the light Fusion palette."""
    palette = QPalette()
    bg = QColor('#f0f0f0')
    base = QColor('#ffffff')
    alt = QColor('#e8e8e8')
    text = QColor('#1a1a1a')
    colors = THEME_COLORS["light"]
    highlight = QColor(colors["accent"])
    palette.setColor(QPalette.Window, bg)
    palette.setColor(QPalette.WindowText, text)
    palette.setColor(QPalette.Base, base)
    palette.setColor(QPalette.AlternateBase, alt)
    palette.setColor(QPalette.ToolTipBase, QColor('#ffffdc'))
    palette.setColor(QPalette.ToolTipText, text)
    palette.setColor(QPalette.Text, text)
    palette.setColor(QPalette.Button, bg)
    palette.setColor(QPalette.ButtonText, text)
    palette.setColor(QPalette.BrightText, QColor('red'))
    palette.setColor(QPalette.Highlight, highlight)
    palette.setColor(QPalette.HighlightedText, QColor(colors["accent_text"]))
    palette.setColor(QPalette.Mid, QColor('#b0b0b0'))
    palette.setColor(QPalette.Dark, QColor('#808080'))
    palette.setColor(QPalette.Shadow, QColor('#505050'))
    palette.setColor(QPalette.Midlight, QColor('#d8d8d8'))
    palette.setColor(QPalette.Light, QColor('#ffffff'))
    palette.setColor(QPalette.PlaceholderText, QColor('#888888'))
    palette.setColor(QPalette.Disabled, QPalette.Text, QColor('#aaaaaa'))
    palette.setColor(QPalette.Disabled, QPalette.ButtonText, QColor('#aaaaaa'))
    return palette


def _build_paper_palette() -> QPalette:
    """Build the warm, yellowed-paper palette with browned text."""
    palette = QPalette()
    bg = QColor('#f2e8cf')
    base = QColor('#fbf4e2')
    alt = QColor('#ece0c4')
    text = QColor('#5a4632')
    colors = THEME_COLORS["paper"]
    highlight = QColor(colors["accent"])
    palette.setColor(QPalette.Window, bg)
    palette.setColor(QPalette.WindowText, text)
    palette.setColor(QPalette.Base, base)
    palette.setColor(QPalette.AlternateBase, alt)
    palette.setColor(QPalette.ToolTipBase, QColor('#f7edd4'))
    palette.setColor(QPalette.ToolTipText, text)
    palette.setColor(QPalette.Text, text)
    palette.setColor(QPalette.Button, QColor('#e9dcbd'))
    palette.setColor(QPalette.ButtonText, text)
    palette.setColor(QPalette.BrightText, QColor('#b04a3a'))
    palette.setColor(QPalette.Highlight, highlight)
    palette.setColor(QPalette.HighlightedText, QColor(colors["accent_text"]))
    palette.setColor(QPalette.Mid, QColor('#c9b48e'))
    palette.setColor(QPalette.Dark, QColor('#a08965'))
    palette.setColor(QPalette.Shadow, QColor('#7a6448'))
    palette.setColor(QPalette.Midlight, QColor('#ddd0b3'))
    palette.setColor(QPalette.Light, QColor('#fffaf0'))
    palette.setColor(QPalette.PlaceholderText, QColor('#a08c6e'))
    palette.setColor(QPalette.Disabled, QPalette.Text, QColor('#b3a58c'))
    palette.setColor(QPalette.Disabled, QPalette.ButtonText, QColor('#b3a58c'))
    return palette


def is_dark_mode() -> bool:
    """Check whether the current application palette is dark."""
    app = QApplication.instance()
    if app is None:
        return system_prefers_dark()
    bg = app.palette().color(QPalette.Window)
    return bg.lightness() < 128


def _resolve_icon_color(color=None, role=None) -> QColor:
    """Resolve an explicit colour or a palette role for an icon."""
    if color is not None:
        return QColor(color)
    app = QApplication.instance()
    palette_role = role if role is not None else QPalette.WindowText
    if app is not None:
        return app.palette().color(palette_role)
    return QColor('#000000')


@lru_cache(maxsize=256)
def _render_icon(base_name: str, color_name: str, width: int, height: int) -> QPixmap:
    """Render a Lucide SVG icon tinted with *color_name* at the requested size."""
    svg_path = _UI_ICON_DIR / f"{base_name}-icon.svg"
    svg = svg_path.read_text(encoding="utf-8").replace("currentColor", color_name)
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    pixmap = QPixmap(width, height)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    renderer.render(painter, QRectF(0, 0, width, height))
    painter.end()
    return pixmap


def themed_icon(base_name: str, color=None, role=None) -> QIcon:
    """Return a Lucide icon tinted for the current theme.

    By default the icon uses ``QPalette.WindowText`` so it follows the active
    palette (including the brown text of the Paper theme).  Pass *color* for a
    fixed colour (e.g. white on coloured buttons) or *role* for another palette
    role (e.g. ``QPalette.PlaceholderText`` for muted info icons).
    """
    qcolor = _resolve_icon_color(color, role)
    return QIcon(_render_icon(base_name, qcolor.name(), 128, 128))


def themed_pixmap(base_name: str, width: int, height: int, color=None, role=None) -> QPixmap:
    """Return a Lucide icon rendered as a pixmap tinted for the current theme."""
    qcolor = _resolve_icon_color(color, role)
    return _render_icon(base_name, qcolor.name(), width, height)


def muted_icon(base_name: str) -> QIcon:
    """Return an icon tinted with the muted placeholder palette colour."""
    return themed_icon(base_name, role=QPalette.PlaceholderText)


def app_icon() -> QIcon:
    """Return the application icon populated with resolution-specific pixmaps."""
    icon = QIcon()
    if sys.platform == "win32":
        ico = _ASSETS_DIR / "icon.ico"
        if ico.is_file():
            icon.addFile(str(ico))
        return icon
    for size in (16, 24, 32, 48, 64, 128, 256, 512):
        png = _HICOLOR_ICON_DIR / f"{size}x{size}" / "apps" / "libretto.png"
        if png.is_file():
            icon.addFile(str(png), QSize(size, size))
    master = _ASSETS_DIR / "libretto_icon.png"
    if master.is_file():
        icon.addFile(str(master), QSize(1024, 1024))
    return icon


def current_theme_name() -> str:
    """Return the resolved theme currently applied ('light', 'dark' or 'paper')."""
    return _ACTIVE_THEME


def primary_text_color() -> str:
    """Return the text/icon colour used on primary (action) buttons."""
    return THEME_COLORS[_ACTIVE_THEME]["primary_text"]


def _mix_color(color: str, other: str, ratio: float) -> str:
    """Blend two hex colours; *ratio* 0 returns *color*, 1 returns *other*."""
    first, second = QColor(color), QColor(other)
    mix = lambda a, b: round(a + (b - a) * ratio)
    return QColor(
        mix(first.red(), second.red()),
        mix(first.green(), second.green()),
        mix(first.blue(), second.blue()),
    ).name()


def _button_stylesheet(base: str, hover: str, text: str) -> str:
    """Build a Fusion-like stylesheet for a coloured push button."""
    border = _mix_color(base, "#000000", 0.32)
    top = _mix_color(base, "#ffffff", 0.14)
    hover_top = _mix_color(hover, "#ffffff", 0.14)
    hover_border = _mix_color(hover, "#000000", 0.25)
    pressed = _mix_color(base, "#000000", 0.18)
    pressed_border = _mix_color(base, "#000000", 0.40)
    focus = _mix_color(base, "#ffffff", 0.50)
    return f"""
        QPushButton {{
            background-color: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                stop:0 {top}, stop:1 {base});
            color: {text};
            border: 1px solid {border};
            border-radius: 3px;
            padding: 7px 15px;
        }}
        QPushButton:hover {{
            background-color: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                stop:0 {hover_top}, stop:1 {hover});
            border-color: {hover_border};
        }}
        QPushButton:pressed {{
            background-color: {pressed};
            border-color: {pressed_border};
        }}
        QPushButton:focus {{
            border-color: {focus};
        }}
        QPushButton:disabled {{
            background-color: palette(mid);
            color: palette(dark);
            border-color: palette(mid);
        }}
    """


def primary_button_style() -> str:
    """Stylesheet for primary (action) push buttons."""
    colors = THEME_COLORS[_ACTIVE_THEME]
    return _button_stylesheet(
        colors["primary"], colors["primary_hover"], colors["primary_text"]
    )


def danger_button_style() -> str:
    """Stylesheet for destructive (red) push buttons."""
    return _button_stylesheet(DANGER, DANGER_HOVER, DANGER_TEXT)


def disabled_button_style() -> str:
    """Stylesheet for a neutral, disabled-looking push button."""
    top = _mix_color(DISABLED_BUTTON, "#ffffff", 0.12)
    border = _mix_color(DISABLED_BUTTON, "#000000", 0.30)
    return f"""
        QPushButton {{
            background-color: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                stop:0 {top}, stop:1 {DISABLED_BUTTON});
            color: {DISABLED_TEXT};
            border: 1px solid {border};
            border-radius: 3px;
            padding: 7px 15px;
        }}
    """


def apply_theme(app: QApplication, name: str):
    """Apply the given theme ('system', 'dark', 'light', or 'paper') to *app*."""
    global _ACTIVE_THEME
    app.setStyle('Fusion')
    if name == 'dark':
        resolved = 'dark'
    elif name == 'light':
        resolved = 'light'
    elif name == 'paper':
        resolved = 'paper'
    else:
        resolved = 'dark' if system_prefers_dark() else 'light'
    _ACTIVE_THEME = resolved
    if resolved == 'dark':
        app.setPalette(_build_dark_palette())
    elif resolved == 'paper':
        app.setPalette(_build_paper_palette())
    else:
        app.setPalette(_build_light_palette())
