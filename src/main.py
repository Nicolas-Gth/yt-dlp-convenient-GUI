"""
Main entry point for the Libretto application.

Libretto is a library manager for your audio collection, with a secondary
download tab powered by yt-dlp and Soulseek.

Architecture:
- main.py: Entry point
- config.py: Configuration and constants
- models/: Data models and structures
- views/: GUI components and layouts
- controllers/: Business logic and coordination
- utils/: Utility functions and helpers

Author: Nicolas-Gth
"""

import sys
import os

# Add the src directory to the Python path so we can import our modules
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def main():
    """Main entry point for the application.

    The startup dialog only depends on PySide6 + lightweight utils so it can
    run *before* heavy third-party packages (Pillow, mutagen, yt-dlp) are
    available.  ApplicationController is imported lazily, after the dialog
    has confirmed (and possibly installed) all dependencies.
    """
    from utils.crash_logging import (
        install_qt_message_handler,
        log_message,
        setup_crash_logging,
    )
    setup_crash_logging()

    # Suppress Qt multimedia / ffmpeg debug noise
    if 'QT_LOGGING_RULES' not in os.environ:
        os.environ['QT_LOGGING_RULES'] = 'qt.multimedia.ffmpeg.debug=false;qt.multimedia.ffmpeg.info=false'
    if 'AV_LOG_LEVEL' not in os.environ:
        os.environ['AV_LOG_LEVEL'] = 'quiet'

    install_qt_message_handler()
    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore import QCoreApplication, qVersion
    log_message("INFO", f"Qt {qVersion()} initialised")
    from utils.i18n_utils import init as i18n_init
    from utils.settings_utils import settings_manager
    from utils.theme_utils import app_icon, apply_theme
    from startup_view import StartupDialog

    # Tell Qt our application name so it doesn't default to "pythonw.exe"
    QCoreApplication.setApplicationName("Libretto")
    QCoreApplication.setOrganizationName("nicolasgth")

    app = QApplication.instance() or QApplication(sys.argv)
    app.setDesktopFileName('libretto')
    app.setWindowIcon(app_icon())

    # Set the AppUserModelID AFTER QApplication is constructed because
    # Qt's Windows integration overwrites it with the executable name
    # during QApplication init.  Calling SetCurrentProcessExplicitAppUserModelID
    # again here overrides Qt and gives the taskbar button our identity.
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "nicolasgth.libretto")

    # Apply saved theme & language so the startup dialog is translated
    saved_theme = settings_manager.get_setting('theme', 'system')
    apply_theme(app, saved_theme)
    saved_language = settings_manager.get_setting('language', 'system')
    i18n_init(saved_language)

    # Show startup dialog (dependency checks, updates)
    startup = StartupDialog()
    if startup.exec() != StartupDialog.Accepted:
        sys.exit(0)

    # Now that all deps are guaranteed, import the full controller
    from controllers import ApplicationController
    controller = ApplicationController()
    controller.run()

if __name__ == "__main__":
    main()
