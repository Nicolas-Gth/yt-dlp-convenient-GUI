"""
Theme management utilities.

Provides dark / light / paper palette definitions and system-preference detection
so the controller stays lean.
"""
import os
import re
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

from PySide6.QtWidgets import QApplication, QProxyStyle, QStyle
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
        "primary": "#1f7a3d", "primary_hover": "#2c8f52", "primary_text": "#ffffff",
    },
    "dark": {
        "accent": "#b89761", "accent_text": "#241a10",
        "primary": "#1f7a3d", "primary_hover": "#2c8f52", "primary_text": "#ffffff",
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

class _LibrettoStyle(QProxyStyle):
    """Fusion style with plain dialog buttons (no checkmark/cross icons)."""

    def styleHint(self, hint, option=None, widget=None, returnData=None):
        if hint == QStyle.SH_DialogButtonBox_ButtonsHaveIcons:
            return 0
        return super().styleHint(hint, option, widget, returnData)


# Resolved theme currently applied to the application ("light", "dark" or "paper").
_ACTIVE_THEME = "light"
_ACTIVE_COLORS = dict(THEME_COLORS["light"])

# GNOME accent-color setting names (GNOME 47+)
_GNOME_ACCENT_COLORS = {
    "blue": "#3584e4",
    "teal": "#2190a4",
    "green": "#3a944a",
    "yellow": "#c88800",
    "orange": "#ed5b00",
    "red": "#e62d42",
    "pink": "#d56199",
    "purple": "#9141ac",
    "slate": "#6f8396",
}

# macOS AppleAccentColor indexes
_MACOS_ACCENT_COLORS = {
    "-1": "#8e8e93",  # graphite
    "0": "#ff453a",   # red
    "1": "#ff9f0a",   # orange
    "2": "#ffd60a",   # yellow
    "3": "#32d74b",   # green
    "4": "#0a84ff",   # blue
    "5": "#bf5af2",   # purple
    "6": "#ff375f",   # pink
}


def _parse_rgb(value: str):
    """Parse a KDE-style 'r,g,b' colour string into a QColor, or None."""
    value = value.strip()
    if not value:
        return None
    if value.startswith("#"):
        color = QColor(value)
        return color if color.isValid() else None
    parts = [part.strip() for part in value.split(",")]
    if len(parts) < 3:
        return None
    try:
        r, g, b = (int(round(float(part))) for part in parts[:3])
    except ValueError:
        return None
    if not all(0 <= channel <= 255 for channel in (r, g, b)):
        return None
    return QColor(r, g, b)


def _read_kde_value(group: str, key: str):
    """Read a value from kdeglobals via kreadconfig or the config file."""
    for command in ("kreadconfig6", "kreadconfig5"):
        try:
            out = subprocess.check_output(
                [command, "--file", "kdeglobals", "--group", group, "--key", key],
                stderr=subprocess.DEVNULL, timeout=2,
            ).decode().strip()
            if out:
                return out
        except Exception:
            pass
    try:
        import configparser

        parser = configparser.ConfigParser(interpolation=None)
        parser.read(Path.home() / ".config" / "kdeglobals", encoding="utf-8")
        return parser.get(group, key, fallback="")
    except Exception:
        return ""


def _read_kde_accent():
    """Read KDE's selection background (its darkened accent), else AccentColor."""
    selection = _parse_rgb(_read_kde_value("Colors:Selection", "BackgroundNormal"))
    if selection is not None:
        return selection
    return _parse_rgb(_read_kde_value("General", "AccentColor"))


def _read_gnome_accent():
    """Read the GNOME accent colour name from gsettings."""
    try:
        out = subprocess.check_output(
            ["gsettings", "get", "org.gnome.desktop.interface", "accent-color"],
            stderr=subprocess.DEVNULL, timeout=2,
        ).decode().strip().strip("'\"")
    except Exception:
        return None
    hex_color = _GNOME_ACCENT_COLORS.get(out.lower())
    if hex_color:
        return QColor(hex_color)
    parsed = _parse_rgb(out)
    return parsed if parsed is not None and parsed.isValid() else None


def _read_portal_accent():
    """Read the XDG desktop portal accent colour as an RGB float triple."""
    try:
        out = subprocess.check_output(
            ["gdbus", "call", "--session",
             "--dest", "org.freedesktop.portal.Desktop",
             "--object-path", "/org/freedesktop/portal/desktop",
             "--method", "org.freedesktop.portal.Settings.Read",
             "org.freedesktop.appearance", "accent-color"],
            stderr=subprocess.DEVNULL, timeout=3,
        ).decode()
    except Exception:
        return None
    numbers = re.findall(r"-?\d*\.?\d+", out)
    if len(numbers) < 3:
        return None
    try:
        r, g, b = (max(0, min(255, round(float(n) * 255))) for n in numbers[:3])
    except ValueError:
        return None
    if r == 0 and g == 0 and b == 0:
        return None
    return QColor(r, g, b)


def _read_linux_accent():
    desktop = os.environ.get("XDG_CURRENT_DESKTOP", "").upper()
    if "KDE" in desktop or "PLASMA" in desktop:
        return _read_kde_accent() or _read_portal_accent()
    if "GNOME" in desktop:
        return _read_gnome_accent() or _read_portal_accent()
    return _read_kde_accent() or _read_gnome_accent() or _read_portal_accent()


def _read_windows_accent():
    """Read the Windows DWM accent colour (stored as 0xAABBGGRR)."""
    try:
        import winreg
    except ImportError:
        return None
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\DWM") as key:
            value, _ = winreg.QueryValueEx(key, "AccentColor")
    except OSError:
        return None
    value = int(value)
    r = value & 0xFF
    g = (value >> 8) & 0xFF
    b = (value >> 16) & 0xFF
    if r == 0 and g == 0 and b == 0:
        return None
    return QColor(r, g, b)


def _read_macos_accent():
    """Read the macOS accent / highlight colour."""
    try:
        out = subprocess.check_output(
            ["defaults", "read", "-g", "AppleAccentColor"],
            stderr=subprocess.DEVNULL, timeout=2,
        ).decode().strip()
        hex_color = _MACOS_ACCENT_COLORS.get(out)
        if hex_color:
            return QColor(hex_color)
    except Exception:
        pass
    try:
        parts = subprocess.check_output(
            ["defaults", "read", "-g", "AppleHighlightColor"],
            stderr=subprocess.DEVNULL, timeout=2,
        ).decode().strip().split()
        if len(parts) >= 3:
            r, g, b = (max(0, min(255, round(float(v) * 255))) for v in parts[:3])
            return QColor(r, g, b)
    except Exception:
        pass
    # macOS default accent colour is blue
    return QColor(_MACOS_ACCENT_COLORS["4"])


def detect_system_accent():
    """Return the OS accent colour as a QColor, or None if unavailable."""
    try:
        if sys.platform == "win32":
            return _read_windows_accent()
        if sys.platform == "darwin":
            return _read_macos_accent()
        return _read_linux_accent()
    except Exception:
        return None


def _relative_luminance(color: QColor) -> float:
    def channel(value: int) -> float:
        value = value / 255.0
        return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4

    return (
        0.2126 * channel(color.red())
        + 0.7152 * channel(color.green())
        + 0.0722 * channel(color.blue())
    )


def _contrast_text_color(background: QColor) -> str:
    """Pick white or dark ink, whichever contrasts best with *background*."""
    light = QColor("#ffffff")
    dark = QColor("#14100c")
    light_lum = _relative_luminance(light)
    bg_lum = _relative_luminance(background)
    light_ratio = (light_lum + 0.05) / (bg_lum + 0.05)
    dark_ratio = (bg_lum + 0.05) / (_relative_luminance(dark) + 0.05)
    return light.name() if light_ratio >= dark_ratio else dark.name()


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


def _build_dark_palette(colors=None) -> QPalette:
    """Build the dark Fusion palette."""
    palette = QPalette()
    bg = QColor('#333333')
    dark = QColor('#2a2a2a')
    mid = QColor('#444444')
    text = QColor('white')
    colors = colors or THEME_COLORS["dark"]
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


def _build_light_palette(colors=None) -> QPalette:
    """Build the light Fusion palette."""
    palette = QPalette()
    bg = QColor('#f0f0f0')
    base = QColor('#ffffff')
    alt = QColor('#e8e8e8')
    text = QColor('#1a1a1a')
    colors = colors or THEME_COLORS["light"]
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


def _build_paper_palette(colors=None) -> QPalette:
    """Build the warm, yellowed-paper palette with browned text."""
    palette = QPalette()
    bg = QColor('#f2e8cf')
    base = QColor('#fbf4e2')
    alt = QColor('#ece0c4')
    text = QColor('#5a4632')
    colors = colors or THEME_COLORS["paper"]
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
    return _ACTIVE_COLORS["primary_text"]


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
    colors = _ACTIVE_COLORS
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
    global _ACTIVE_THEME, _ACTIVE_COLORS
    if not isinstance(app.style(), _LibrettoStyle):
        app.setStyle(_LibrettoStyle('Fusion'))
    if name == 'dark':
        resolved = 'dark'
    elif name == 'light':
        resolved = 'light'
    elif name == 'paper':
        resolved = 'paper'
    else:
        resolved = 'dark' if system_prefers_dark() else 'light'
    colors = dict(THEME_COLORS[resolved])
    if resolved != 'paper':
        system_color = detect_system_accent()
        if system_color is not None and system_color.isValid():
            colors.update({
                "accent": system_color.name(),
                "accent_text": _contrast_text_color(system_color),
            })
    _ACTIVE_COLORS = colors
    _ACTIVE_THEME = resolved
    if resolved == 'dark':
        app.setPalette(_build_dark_palette(colors))
    elif resolved == 'paper':
        app.setPalette(_build_paper_palette(colors))
    else:
        app.setPalette(_build_light_palette(colors))
