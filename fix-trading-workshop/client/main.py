"""Client entrypoint. Run from inside fix-trading-workshop/ with:

    python -m client.main --client-id CLIENT_01 [--config config/client.cfg.template]

config/client.cfg.template contains the placeholder __CLIENT_ID__ in place
of a concrete SenderCompID (and store/log paths, so multiple clients run
from the same template don't collide on the same files). This entrypoint
substitutes --client-id into a concrete .cfg file (written next to the
template) before handing it to quickfix.SessionSettings.
"""

import argparse
import os
import time

import quickfix as fix

from client.cli import run_cli
from client.fix_client import TradingClient

DEFAULT_TEMPLATE = "config/client.cfg.template"
GENERATED_DIR = "config/generated"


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
    )

    os.makedirs(GENERATED_DIR, exist_ok=True)
    out_path = os.path.join(GENERATED_DIR, f"{client_id}.cfg")
    with open(out_path, "w") as f:
        f.write(rendered)

    os.makedirs(f"store/{client_id}", exist_ok=True)
    os.makedirs(f"log/{client_id}", exist_ok=True)

    return out_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a workshop FIX trading client.")
    parser.add_argument("--client-id", default="CLIENT_01", help="SenderCompID for this client (default: CLIENT_01)")
    parser.add_argument(
        "--host",
        default="localhost",
        help="Exchange host to connect to (default: localhost -- your own machine). "
        "Point this at the instructor's machine for the shared group demo.",
    )
    parser.add_argument("--port", type=int, default=9000, help="Exchange port (default: 9000)")
    parser.add_argument(
        "--config",
        default=DEFAULT_TEMPLATE,
        help=f"Path to the client config template (default: {DEFAULT_TEMPLATE})",
    )
    args = parser.parse_args()

    config_path = _render_config(args.config, args.client_id, args.host, args.port)

    settings = fix.SessionSettings(config_path)
    application = TradingClient(args.client_id, host=args.host, port=args.port)
    store_factory = fix.FileStoreFactory(settings)
    log_factory = fix.FileLogFactory(settings)

    initiator = fix.SocketInitiator(application, store_factory, settings, log_factory)

    print(f"[client] connecting as {args.client_id} using {config_path} ...")
    initiator.start()

    # Give the initiator a moment to log on before dropping into the menu,
    # so "Connected to EXCHANGE / SenderCompID: ..." has a chance to print
    # before the first prompt.
    time.sleep(1)

    try:
        run_cli(application)
    finally:
        initiator.stop()


if __name__ == "__main__":
    main()
