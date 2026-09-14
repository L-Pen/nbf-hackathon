"""Locate bundled resources and a writable working directory.

The project runs two ways:
  * From source ("python -m exchange.main") -- resources live in the project
    tree and the current directory is already writable.
  * As a PyInstaller executable -- bundled data (the FIX44 dictionary, the
    config files) is unpacked into a temporary sys._MEIPASS folder, and the
    directory the user launched the binary from may not be writable.

These helpers paper over that difference so the rest of the code doesn't have
to care whether it's frozen or not.
"""

import os
import sys
import tempfile


def is_frozen() -> bool:
    """True when running from a PyInstaller-built executable."""
    return getattr(sys, "frozen", False)


def resource_path(*parts: str) -> str:
    """Absolute path to a bundled read-only resource (e.g. the data
    dictionary or a config file). Works both frozen and from source.
    """
    if is_frozen():
        base = sys._MEIPASS  # PyInstaller unpack dir
    else:
        # project root = the directory that contains the 'common' package
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, *parts)


def data_dictionary_path() -> str:
    """Absolute path to the bundled FIX 4.4 data dictionary."""
    return resource_path("exchange", "spec", "FIX44.xml")


def executable_dir() -> str:
    """The folder the running program lives in.

    Frozen: the directory containing the executable the user launched (their
    Downloads folder, say) -- this is where we keep the editable student/
    folder and write store/log, so everything is discoverable next to the
    binary. From source: the project root.
    """
    if is_frozen():
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def prepare_runtime_cwd() -> None:
    """When frozen, switch the working directory to the folder the executable
    lives in, so the relative store/, log/, config/generated/ and student/
    paths land next to the binary no matter where the user launched it from
    (e.g. double-clicked, where cwd would otherwise be '/'). If that folder
    isn't writable, fall back to a temp dir. No-op when running from source.
    """
    if not is_frozen():
        return
    target = executable_dir()
    if not os.access(target, os.W_OK):
        target = os.path.join(tempfile.gettempdir(), "fix-workshop")
        os.makedirs(target, exist_ok=True)
    os.chdir(target)
