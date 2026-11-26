"""Test package bootstrap: never touch the real user configuration."""
import os
import tempfile

os.environ["HOME"] = tempfile.mkdtemp(prefix="gui-tests-home-")
