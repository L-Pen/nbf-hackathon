"""Exchange entrypoint. Run from inside fix-trading-workshop/ with:

    python -m exchange.main [--config config/acceptor.cfg]

Starts a quickfix SocketAcceptor running the Exchange application defined
in exchange/acceptor.py, and blocks until interrupted (Ctrl+C).

Note on paths: quickfix resolves relative paths in the .cfg file (like
DataDictionary=exchange/spec/FIX44.xml and FileStorePath=store/exchange)
relative to the process's current working directory, not relative to the
.cfg file's own location. That's why this whole project is designed to be
run with fix-trading-workshop/ as the cwd (`python -m exchange.main`) --
running it from anywhere else will make quickfix fail to find the data
dictionary / store paths.
"""

import argparse
import os
import time

import quickfix as fix

from exchange.acceptor import Exchange


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the workshop FIX exchange (acceptor).")
    parser.add_argument(
        "--config",
        default="config/acceptor.cfg",
        help="Path to the acceptor session settings file (default: config/acceptor.cfg)",
    )
    args = parser.parse_args()

    # The .cfg file points FileStorePath/FileLogPath at store/ and log/
    # (relative to cwd); quickfix does NOT create these directories itself,
    # so make sure they exist before starting the acceptor.
    os.makedirs("store", exist_ok=True)
    os.makedirs("log", exist_ok=True)

    settings = fix.SessionSettings(args.config)
    application = Exchange()
    store_factory = fix.FileStoreFactory(settings)
    log_factory = fix.FileLogFactory(settings)

    acceptor = fix.SocketAcceptor(application, store_factory, settings, log_factory)

    print(f"[exchange] starting acceptor using {args.config} ...")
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
