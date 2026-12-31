import os


class TrashUnavailableError(RuntimeError):
    """Raised when the system trash cannot be used because send2trash is missing."""


def move_to_trash(path):
    """Move *path* to the system trash (Recycle Bin, Trash, ...)."""
    try:
        from send2trash import send2trash
    except ImportError as exc:
        raise TrashUnavailableError("send2trash is not installed") from exc
    send2trash(os.fspath(path))
