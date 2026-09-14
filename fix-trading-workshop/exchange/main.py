"""Exchange entrypoint. Run from inside fix-trading-workshop/ with:

    python -m exchange.main [--config config/acceptor.cfg]

Starts a quickfix SocketAcceptor running the Exchange application defined in
exchange/acceptor.py, and blocks until interrupted (Ctrl+C).

Running from source vs. as a bundled executable
------------------------------------------------
From source, the participant edits exchange/dispatcher.py (TODO #1) and
exchange/matching_engine.py (TODO #2) directly in the tree, and this module
imports them normally.

In the bundled executable those two files can't be baked in and stay editable,
so instead they live as plain files in a `student/` folder next to the
executable. When frozen, we seed that folder from the bundled starter templates
on first run, load the participant's versions, and register them as
exchange.dispatcher / exchange.matching_engine *before* importing the acceptor
-- so the rest of the (frozen) code transparently uses the edited code. The
participant edits student/*.py and just re-runs the exchange; no rebuild, no
Python install.

Path note: quickfix resolves relative paths in the .cfg (FileStorePath, etc.)
against the process cwd, and we rewrite the DataDictionary to an absolute path,
so the exchange works whether launched from source or as a binary.
"""

import argparse
import os
import time

import quickfix as fix

from common import resources


def _render_acceptor_config(source_path: str) -> str:
    """Read the acceptor .cfg, substitute the absolute data-dictionary path,
    and write a concrete config file (in the cwd) for quickfix to load.
    """
    with open(source_path, "r") as f:
        contents = f.read()
    contents = contents.replace("__DATA_DICTIONARY__", resources.data_dictionary_path())

    os.makedirs("config/generated", exist_ok=True)
    out_path = os.path.join("config", "generated", "acceptor.cfg")
    with open(out_path, "w") as f:
        f.write(contents)
    return out_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the workshop FIX exchange (acceptor).")
    parser.add_argument(
        "--config",
        default=None,
        help="Path to the acceptor session settings file (defaults to the bundled one).",
    )
    args = parser.parse_args()

    # When frozen, run from the executable's own folder so store/, log/ and the
    # editable student/ folder are all discoverable next to the binary.
    resources.prepare_runtime_cwd()

    # Frozen build: load the participant's editable TODO files from student/
    # (seeding them on first run) and register them BEFORE importing the
    # acceptor, so the acceptor uses the edited dispatcher/matching engine.
    if resources.is_frozen():
        from common import student_code

        folder = student_code.ensure_student_files()
        student_code.load_student_code()
        print(f"[exchange] using editable TODO files in: {folder}")

    # Imported here (not at module top) so the sys.modules registration above
    # is in place first.
    from exchange.acceptor import Exchange

    config_source = args.config or resources.resource_path("config", "acceptor.cfg")
    config_path = _render_acceptor_config(config_source)

    # quickfix does NOT create these dirs itself.
    os.makedirs("store", exist_ok=True)
    os.makedirs("log", exist_ok=True)

    settings = fix.SessionSettings(config_path)
    application = Exchange()
    store_factory = fix.FileStoreFactory(settings)
    log_factory = fix.FileLogFactory(settings)

    acceptor = fix.SocketAcceptor(application, store_factory, settings, log_factory)

    print(f"[exchange] starting acceptor using {config_path} ...")
    acceptor.start()
    print("[exchange] acceptor started. Waiting for participant connections. Ctrl+C to stop.")

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n[exchange] shutting down...")
    finally:
        acceptor.stop()


if __name__ == "__main__":
    main()
