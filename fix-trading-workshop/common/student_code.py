"""Load the two editable workshop TODO files at runtime.

When the exchange runs as a bundled executable, the participant can't edit code
baked into the binary -- so instead we keep the two files they work on,
`dispatcher.py` (TODO #1) and `matching_engine.py` (TODO #2), as plain editable
files in a `student/` folder next to the executable. This module loads them and
registers them as `exchange.dispatcher` / `exchange.matching_engine` so the rest
of the (frozen) code uses the participant's versions.

Workflow for participants: edit student/dispatcher.py and
student/matching_engine.py, then re-run the exchange -- their changes take
effect on the next launch, no rebuild and no Python install required.

This is only used in the frozen build; running from source imports the two
files normally from the source tree (which the participant edits directly).
"""

import importlib.util
import os
import shutil
import sys

from common import resources

STUDENT_DIR = "student"

# (filename, module name it must be registered as). Order matters:
# matching_engine is registered BEFORE dispatcher so that dispatcher's
# `from exchange.matching_engine import match` binds to the editable version.
_STUDENT_MODULES = [
    ("matching_engine.py", "exchange.matching_engine"),
    ("dispatcher.py", "exchange.dispatcher"),
]


def _load_module_from_file(path: str, module_name: str):
    spec = importlib.util.spec_from_file_location(module_name, path)
    module = importlib.util.module_from_spec(spec)
    # Register BEFORE executing so intra-package imports (and the next
    # student module) resolve to this editable instance, not the frozen one.
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


def ensure_student_files() -> str:
    """Make sure student/dispatcher.py and student/matching_engine.py exist
    next to the executable, seeding them from the bundled starter templates on
    first run. Returns the absolute path to the student/ folder.
    """
    os.makedirs(STUDENT_DIR, exist_ok=True)
    for filename, _ in _STUDENT_MODULES:
        dest = os.path.join(STUDENT_DIR, filename)
        if not os.path.exists(dest):
            template = resources.resource_path("student_template", filename)
            shutil.copyfile(template, dest)
    return os.path.abspath(STUDENT_DIR)


def load_student_code() -> None:
    """Load the editable TODO files and register them as the exchange's
    dispatcher/matching_engine. Call this BEFORE importing exchange.acceptor
    so the acceptor picks up the editable dispatcher.
    """
    for filename, module_name in _STUDENT_MODULES:
        _load_module_from_file(os.path.join(STUDENT_DIR, filename), module_name)
