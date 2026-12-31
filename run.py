#!/usr/bin/env python3
"""
Single-click launcher for Libretto.

This script handles the full bootstrap:
  1. Creates a virtual environment if needed
  2. Installs PySide6 (the only dep required to show the GUI)
  3. Launches the application

On Windows, all GUI feedback uses ctypes (Win32 API) so that
pythonw.exe can show dialogs without ever spawning a console window.
On Linux, zenity is used. On macOS, osascript.
"""
import os
import sys


def _report_startup_error() -> None:
    """Write startup failures to a log and show a dialog (pythonw is silent)."""
    try:
        import traceback
        details = traceback.format_exc()
    except Exception:
        details = repr(sys.exc_info()[1])

    log_dir = os.path.join(
        os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "libretto"
    )
    log_path = os.path.join(log_dir, "startup-error.log")
    try:
        os.makedirs(log_dir, exist_ok=True)
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(details + "\n")
    except Exception:
        pass

    try:
        from utils.crash_logging import log_message
        log_message("ERROR", "Libretto could not start:\n" + details)
    except Exception:
        pass

    summary = details.strip().splitlines()[-1] if details.strip() else "Unknown error"
    message = (
        "Libretto could not start.\n\n"
        f"Details were written to:\n{log_path}\n\n{summary}"
    )
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, message, "Libretto", 0x10)
        except Exception:
            pass
    else:
        try:
            sys.stderr.write(details + "\n")
            sys.stderr.flush()
        except Exception:
            pass


try:
    import subprocess
    import shutil

    SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
    VENV_DIR = os.path.join(SCRIPT_DIR, "venv")
    SRC_DIR = os.path.join(SCRIPT_DIR, "src")

    # The Windows embeddable Python does not put the script directory on
    # sys.path by default, so add it explicitly for _bootstrap_win32 and utils.
    sys.path.insert(0, SCRIPT_DIR)
    sys.path.insert(0, SRC_DIR)

    from utils.crash_logging import setup_crash_logging
    setup_crash_logging()

    # i18n is available without PySide6 — reuse the existing module.
    from utils.i18n_utils import t as _bootstrap_t

    # Platform-specific bootstrap GUI
    if sys.platform == "win32":
        import _bootstrap_win32 as _gui
    else:
        import _bootstrap_unix as _gui
except Exception:
    if __name__ == "__main__":
        _report_startup_error()
        sys.exit(1)
    raise

# ---------------------------------------------------------------------------
# Bootstrap helpers
# ---------------------------------------------------------------------------

def _venv_python() -> str:
    """Return the path to the venv Python interpreter."""
    if sys.platform == "win32":
        return os.path.join(VENV_DIR, "Scripts", "python.exe")
    return os.path.join(VENV_DIR, "bin", "python")


def _venv_pythonw() -> str:
    """Return the path to the windowless venv Python interpreter (Windows)."""
    if sys.platform == "win32":
        pw = os.path.join(VENV_DIR, "Scripts", "pythonw.exe")
        if os.path.isfile(pw):
            return pw
    return _venv_python()


def _bundled_python() -> str | None:
    """Return the Python interpreter bundled by the Windows installer, if any."""
    if sys.platform != "win32":
        return None
    python_dir = os.path.join(SCRIPT_DIR, "python")
    for name in ("pythonw.exe", "python.exe"):
        candidate = os.path.join(python_dir, name)
        if os.path.isfile(candidate):
            return candidate
    return None


def _running_from_bundled_python() -> bool:
    bundled = _bundled_python()
    if not bundled:
        return False
    current = os.path.abspath(sys.executable).lower()
    bundled_dir = os.path.abspath(os.path.dirname(bundled)).lower()
    return current.startswith(bundled_dir)


def _win_no_window_kwargs() -> dict:
    """Return subprocess kwargs that prevent any console window on Windows."""
    if sys.platform != "win32":
        return {}
    si = subprocess.STARTUPINFO()
    si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    return {
        "startupinfo": si,
        "creationflags": subprocess.CREATE_NO_WINDOW,
    }


def _find_best_python() -> str | None:
    """On macOS, find a Python 3.10+ interpreter (prefer Homebrew).
    Returns the path if found, None otherwise.
    """
    if sys.platform != "darwin":
        return None
    for candidate in ["/opt/homebrew/bin/python3", "/usr/local/bin/python3"]:
        if os.path.isfile(candidate):
            try:
                r = subprocess.run(
                    [candidate, "-c",
                     "import sys; print(sys.version_info >= (3,10))"],
                    capture_output=True, text=True, timeout=5,
                )
                if r.stdout.strip() == "True":
                    return candidate
            except Exception:
                continue
    return None


def _running_from_venv() -> bool:
    """Return True when the current process is running from our venv."""
    current = os.path.abspath(sys.executable).lower()
    venv_dir = os.path.abspath(VENV_DIR).lower()
    try:
        return os.path.commonpath([current, venv_dir]) == venv_dir
    except ValueError:
        return False


def _venv_python_version_ok() -> bool:
    """Check that the venv Python runs and is 3.10+.

    A venv can become unusable even though its interpreter file still exists,
    for example after a distro upgrade removes the libpython shared library it
    was linked against (``libpython3.14.so`` gone after moving to 3.15).
    """
    vpy = _venv_python()
    if not os.path.isfile(vpy):
        # A partially damaged Windows venv may still have pythonw.exe.
        vpy = _venv_pythonw()
        if not os.path.isfile(vpy):
            return True  # no venv yet — will be created fresh
    try:
        r = subprocess.run(
            [vpy, "-c", "import sys; print(sys.version_info >= (3,10))"],
            capture_output=True, text=True, timeout=20,
            **_win_no_window_kwargs(),
        )
    except subprocess.TimeoutExpired:
        # A slow startup (e.g. antivirus scan after an update) does not mean
        # the venv is broken — never destroy it in that case.
        return True
    except Exception:
        return False
    return r.returncode == 0 and r.stdout.strip() == "True"


def _ensure_venv():
    """Create the virtual environment if it doesn't exist or is broken.

    On macOS, prefer a Homebrew Python 3.10+ when the current interpreter is
    too old. On any platform, an existing venv whose interpreter no longer
    runs (e.g. after a system Python upgrade) is recreated.
    """
    has_python = os.path.isfile(_venv_python())
    has_pythonw = (
        sys.platform == "win32"
        and os.path.isfile(os.path.join(VENV_DIR, "Scripts", "pythonw.exe"))
    )
    if has_python or has_pythonw:
        if _venv_python_version_ok():
            return
        # Never delete the venv while this process is running from it:
        # Windows would leave a half-deleted environment behind.
        if _running_from_venv():
            return
        # Broken or outdated venv — remove it and rebuild it below.
        shutil.rmtree(VENV_DIR, ignore_errors=True)

    # Try using a modern Python on macOS
    best = _find_best_python()
    if best:
        subprocess.run(
            [best, "-m", "venv", VENV_DIR],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
    else:
        # Imported lazily: the Windows embeddable Python has no venv module,
        # but it follows the bundled-python branch and never reaches this code.
        import venv
        venv.create(VENV_DIR, with_pip=True)


_MIN_PYSIDE6_VERSION = (6, 12, 1)


def _pyside6_available(python_exe=None) -> bool:
    """Check whether a recent enough PySide6 (with QtWidgets) is importable."""
    python_exe = python_exe or _venv_pythonw()
    probe = (
        "from importlib.metadata import version; import PySide6.QtWidgets; "
        "v = version('PySide6'); "
        "parts = tuple(int(p) for p in v.split('.')[:3]); "
        f"raise SystemExit(0 if parts >= {_MIN_PYSIDE6_VERSION!r} else 1)"
    )
    r = subprocess.run(
        [python_exe, "-c", probe],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        **_win_no_window_kwargs(),
    )
    return r.returncode == 0


def _ensure_pip(python_exe: str) -> bool:
    """Make sure pip is usable in the target runtime, bootstrapping if missing."""
    kw = _win_no_window_kwargs()
    probe = subprocess.run(
        [python_exe, "-m", "pip", "--version"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        **kw,
    )
    if probe.returncode == 0:
        return True
    subprocess.run(
        [python_exe, "-m", "ensurepip", "--upgrade"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        **kw,
    )
    return subprocess.run(
        [python_exe, "-m", "pip", "--version"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        **kw,
    ).returncode == 0


def _pip_install_dependencies(python_exe=None):
    """Run pip to install PySide6 and the project requirements."""
    python_exe = python_exe or _venv_pythonw()
    kw = _win_no_window_kwargs()
    if not _ensure_pip(python_exe):
        return
    subprocess.run(
        [python_exe, "-m", "pip", "install", "--upgrade", "pip"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        **kw,
    )
    subprocess.run(
        [python_exe, "-m", "pip", "install", "PySide6>=6.12.1"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        **kw,
    )
    requirements = os.path.join(SCRIPT_DIR, "requirements.txt")
    if os.path.isfile(requirements):
        subprocess.run(
            [python_exe, "-m", "pip", "install", "-r", requirements],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            **kw,
        )


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    # Must be called BEFORE any window (including the native splash) is
    # created, otherwise the taskbar button picks up the default id and
    # right-click  Pin to taskbar  will pin python/pythonw instead.
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "nicolasgth.libretto")

    _gui.show_splash(_bootstrap_t("startup.loading"))

    bundled_python = _bundled_python()
    if bundled_python:
        # On Windows, the installer provides a dedicated Python runtime.
        # Use it directly instead of creating a virtual environment.
        if not _running_from_bundled_python():
            _gui.close_splash()
            app_main = os.path.join(SRC_DIR, "main.py")
            sys.exit(subprocess.call(
                [bundled_python, app_main],
                **_win_no_window_kwargs(),
            ))
        runtime_python = bundled_python
    else:
        _ensure_venv()
        runtime_python = _venv_pythonw()

    if not _pyside6_available(runtime_python):
        _gui.close_splash()
        _gui.install_pyside6_with_gui(
            lambda: _pip_install_dependencies(runtime_python),
            _bootstrap_t("startup.installing_pyside6"),
        )
        _gui.show_splash(_bootstrap_t("startup.loading"))

    if not bundled_python:
        # Re-launch inside the venv if we're not already in it
        current_exe = os.path.abspath(sys.executable).lower()
        venv_dir_abs = os.path.abspath(VENV_DIR).lower()
        if not current_exe.startswith(venv_dir_abs):
            _gui.close_splash()
            app_main = os.path.join(SRC_DIR, "main.py")
            sys.exit(subprocess.call(
                [runtime_python, app_main],
                **_win_no_window_kwargs(),
            ))

    sys.path.insert(0, SRC_DIR)
    from main import main as app_main
    _gui.close_splash()
    app_main()


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception:
        _report_startup_error()
        sys.exit(1)
