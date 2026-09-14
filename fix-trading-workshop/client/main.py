"""Client entrypoint. Run from inside fix-trading-workshop/ with:

    python -m client.main                         # auto-picks a free client id
    python -m client.main --host 10.0.0.42        # join a shared exchange
    python -m client.main --client-id CLIENT_05   # force a specific id

By default you do NOT choose an id: the client grabs a random unused slot from
the pool the exchange pre-declares (CLIENT_01..CLIENT_50), so participants
never collide on an "id already in use" error. Pass --client-id only if you
want a specific one.

config/client.cfg.template contains placeholders __CLIENT_ID__, __HOST__ and
__PORT__; this entrypoint fills them in to a concrete per-client .cfg (so
different clients don't collide on the same store/log files) before handing it
to quickfix.SessionSettings.
"""

import argparse
import os
import random
import socket
import sys
import time

import quickfix as fix

from client.cli import run_cli
from client.fix_client import TradingClient
from common import resources

GENERATED_DIR = "config/generated"

# Must match the number of [SESSION] blocks pre-declared in config/acceptor.cfg.
POOL_SIZE = 50

# How long to wait for a candidate id to log on before assuming it's taken.
LOGON_TIMEOUT_SECONDS = 3.0


def _render_config(template_path: str, client_id: str, host: str, port: int) -> str:
    """Substitute __CLIENT_ID__/__HOST__/__PORT__ into the template and write a
    concrete per-client .cfg file, returning its path. Also ensures the
    store/log directories this generated config points at actually exist,
    since quickfix does not create them itself.
    """
    with open(template_path, "r") as f:
        contents = f.read()

    rendered = (
        contents.replace("__CLIENT_ID__", client_id)
        .replace("__HOST__", host)
        .replace("__PORT__", str(port))
        .replace("__DATA_DICTIONARY__", resources.data_dictionary_path())
    )

    os.makedirs(GENERATED_DIR, exist_ok=True)
    out_path = os.path.join(GENERATED_DIR, f"{client_id}.cfg")
    with open(out_path, "w") as f:
        f.write(rendered)

    os.makedirs(f"store/{client_id}", exist_ok=True)
    os.makedirs(f"log/{client_id}", exist_ok=True)

    return out_path


def _pool_ids() -> list:
    """All ids the exchange is willing to accept: CLIENT_01 .. CLIENT_50."""
    return [f"CLIENT_{i:02d}" for i in range(1, POOL_SIZE + 1)]


def _reachable(host: str, port: int, timeout: float = 2.0) -> bool:
    """Quick TCP check that the exchange is actually listening, so we can give
    a clear 'unreachable' error instead of silently cycling through every id.
    """
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def _try_connect(client_id, template, host, port):
    """Start an initiator for `client_id` and wait briefly for logon.

    Returns (app, initiator) if it logs on (the id was free), or (None, None)
    if it doesn't within LOGON_TIMEOUT_SECONDS (the id is already in use) --
    stopping the initiator in that case so we can try another id.
    """
    config_path = _render_config(template, client_id, host, port)
    settings = fix.SessionSettings(config_path)
    app = TradingClient(client_id, host=host, port=port)
    store_factory = fix.FileStoreFactory(settings)
    log_factory = fix.FileLogFactory(settings)
    initiator = fix.SocketInitiator(app, store_factory, settings, log_factory)

    initiator.start()
    deadline = time.time() + LOGON_TIMEOUT_SECONDS
    while time.time() < deadline:
        if app.connected:
            return app, initiator
        time.sleep(0.05)

    initiator.stop()
    return None, None


def _connect(client_id, template, host, port):
    """Connect to the exchange, auto-assigning a free id when client_id is None.

    Returns (app, initiator). Exits with a clear message if the exchange is
    unreachable, the requested id is taken, or every slot is in use.
    """
    if not _reachable(host, port):
        print(
            f"Could not reach an exchange at {host}:{port}.\n"
            f"  * For a local run, start one first:  python -m exchange.main\n"
            f"  * For the group demo, check the --host address and that you're "
            f"on the same network."
        )
        sys.exit(1)

    if client_id is not None:
        # Explicit id requested -- try just that one.
        app, initiator = _try_connect(client_id, template, host, port)
        if app is None:
            print(f"Could not connect as {client_id!r} -- that id is already in use. "
                  f"Omit --client-id to be assigned a free one automatically.")
            sys.exit(1)
        return app, initiator

    # Auto-assign: try free ids in random order until one logs on.
    candidates = _pool_ids()
    random.shuffle(candidates)
    print(f"[client] connecting to {host}:{port} and finding a free id ...")
    for candidate in candidates:
        app, initiator = _try_connect(candidate, template, host, port)
        if app is not None:
            return app, initiator

    print(f"All {POOL_SIZE} client slots are currently in use -- please wait for "
          f"someone to disconnect, or ask the instructor to raise the limit.")
    sys.exit(1)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a workshop FIX trading client.")
    parser.add_argument(
        "--client-id",
        default=None,
        help="Force a specific SenderCompID (CLIENT_01..CLIENT_50). "
        "Omit to be assigned a free id automatically (recommended).",
    )
    parser.add_argument(
        "--host",
        default="localhost",
        help="Exchange host to connect to (default: localhost -- your own machine). "
        "Point this at the instructor's machine for the shared group demo.",
    )
    parser.add_argument("--port", type=int, default=9000, help="Exchange port (default: 9000)")
    parser.add_argument(
        "--config",
        default=None,
        help="Path to the client config template (defaults to the bundled one).",
    )
    args = parser.parse_args()

    # When frozen, run from the executable's own folder so store/log land there.
    resources.prepare_runtime_cwd()

    template = args.config or resources.resource_path("config", "client.cfg.template")
    app, initiator = _connect(args.client_id, template, args.host, args.port)
    app._log(f"connected as {app.client_id}")

    try:
        run_cli(app)
    finally:
        initiator.stop()


if __name__ == "__main__":
    main()
