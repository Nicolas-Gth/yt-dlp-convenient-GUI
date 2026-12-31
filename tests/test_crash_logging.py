import os
import signal
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _run_child(code: str):
    work = Path(tempfile.mkdtemp(prefix="libretto-crashlog-"))
    env = os.environ.copy()
    env["HOME"] = str(work / "home")
    env["XDG_DATA_HOME"] = str(work / "data")
    env["XDG_CONFIG_HOME"] = str(work / "config")
    env["PYTHONPATH"] = os.pathsep.join(
        p for p in (str(ROOT / "src"), env.get("PYTHONPATH", "")) if p
    )
    result = subprocess.run(
        [sys.executable, "-c", textwrap.dedent(code)],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    log_path = work / "data" / "libretto" / "logs" / "libretto.log"
    return result, log_path


class CrashLoggingTests(unittest.TestCase):
    def test_streams_exceptions_and_qt_messages_are_logged(self):
        result, log_path = _run_child(
            """
            import faulthandler
            import sys

            from utils.crash_logging import install_qt_message_handler, setup_crash_logging

            setup_crash_logging()
            print("stdout-marker")
            print("stderr-marker", file=sys.stderr)
            print("faulthandler-enabled", faulthandler.is_enabled())
            install_qt_message_handler()
            from PySide6.QtCore import qWarning
            qWarning("qt-warning-marker")
            raise RuntimeError("boom-marker")
            """
        )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("stdout-marker", result.stdout)
        self.assertIn("RuntimeError: boom-marker", result.stderr)
        self.assertTrue(log_path.is_file(), f"missing log file: {log_path}")
        content = log_path.read_text(encoding="utf-8")
        self.assertIn("Libretto ", content)
        self.assertIn("Python ", content)
        self.assertIn("PySide6 ", content)
        self.assertIn("[stdout] stdout-marker", content)
        self.assertIn("[stderr] stderr-marker", content)
        self.assertIn("[stdout] faulthandler-enabled True", content)
        self.assertIn("[Qt:WARNING] qt-warning-marker", content)
        self.assertIn("Unhandled exception", content)
        self.assertIn("Traceback (most recent call last)", content)
        self.assertIn("RuntimeError: boom-marker", content)

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux fatal signal test")
    def test_fatal_signal_writes_python_stack(self):
        result, log_path = _run_child(
            """
            import ctypes
            import os
            import signal

            # Avoid leaving a core dump behind for this intentional crash.
            ctypes.CDLL("libc.so.6").prctl(4, 0, 0, 0, 0)  # PR_SET_DUMPABLE = 0

            from utils.crash_logging import setup_crash_logging

            setup_crash_logging()

            def crash_here():
                os.kill(os.getpid(), signal.SIGSEGV)

            crash_here()
            """
        )

        self.assertEqual(result.returncode, -signal.SIGSEGV)
        content = log_path.read_text(encoding="utf-8")
        self.assertIn("Fatal Python error: Segmentation fault", content)
        self.assertIn("File \"<string>\", line", content)
        self.assertIn("in crash_here", content)


if __name__ == "__main__":
    unittest.main()
