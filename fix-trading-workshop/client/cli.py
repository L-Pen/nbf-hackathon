"""Terminal menu for the workshop trading client.

Runs entirely in the main thread using input()/print(). quickfix's
SocketInitiator manages its own background thread(s) for network I/O and
calls TradingClient's callbacks (onLogon/fromApp/etc.) from there, so this
blocking input() loop doesn't stop execution reports / book snapshots from
arriving and re-drawing the screen live -- that's the one bit of
"concurrency" in this workshop, and it lives entirely inside the quickfix
library, not in code students write.

Display: the live order book, recent activity, and this menu are all drawn
by TradingClient.render(). While the user is part-way through entering an
order/cancel, we call client.suspend_render() so an incoming snapshot can't
wipe the half-typed form; client.resume_render() redraws once we're done.

Demo-proofing: every prompt validates and re-asks on bad input, and every
network send is wrapped so a transient error (e.g. not logged on yet) prints
a friendly message instead of crashing the loop.
"""

import quickfix as fix

from client.fix_client import TradingClient
from common.models import Side


def _prompt_nonempty(label: str) -> str:
    while True:
        raw = input(f"{label}: ").strip()
        if raw:
            return raw
        print("  Please enter a value.")


def _prompt_symbol() -> str:
    return _prompt_nonempty("  Symbol (e.g. AAPL)").upper()


def _prompt_side() -> Side:
    while True:
        raw = input("  Side (BUY/SELL): ").strip().upper()
        if raw in ("BUY", "B"):
            return Side.BUY
        if raw in ("SELL", "S"):
            return Side.SELL
        print("  Please enter BUY or SELL.")


def _prompt_positive_float(label: str) -> float:
    while True:
        raw = input(f"{label}: ").strip()
        try:
            value = float(raw)
        except ValueError:
            print("  Please enter a number (e.g. 101.25).")
            continue
        if value <= 0:
            print("  Please enter a value greater than 0.")
            continue
        return value


def _prompt_positive_int(label: str) -> int:
    while True:
        raw = input(f"{label}: ").strip()
        try:
            value = int(raw)
        except ValueError:
            print("  Please enter a whole number (e.g. 100).")
            continue
        if value <= 0:
            print("  Please enter a value greater than 0.")
            continue
        return value


def _submit_flow(client: TradingClient) -> None:
    client.suspend_render()
    try:
        print("\n  -- New order --")
        symbol = _prompt_symbol()
        side = _prompt_side()
        price = _prompt_positive_float("  Price")
        quantity = _prompt_positive_int("  Quantity")
    finally:
        client.resume_render()

    try:
        cl_ord_id = client.send_new_order(symbol, side, price, quantity)
        print(f"  Order submitted (ClOrdID={cl_ord_id}).")
    except fix.SessionNotFound:
        print("  Not connected to the exchange yet -- give it a second and try again.")
    except Exception as exc:  # noqa: BLE001 -- never crash the menu loop
        print(f"  Could not send order: {exc}")


def _cancel_flow(client: TradingClient) -> None:
    open_ids = client.open_order_ids()
    if not open_ids:
        print("\n  You have no open orders to cancel.")
        return

    client.suspend_render()
    try:
        print("\n  -- Cancel order --")
        print("  Your open orders: " + ", ".join(open_ids))
        orig_cl_ord_id = _prompt_nonempty("  ClOrdID to cancel")
    finally:
        client.resume_render()

    try:
        cl_ord_id = client.cancel_order(orig_cl_ord_id)
        print(f"  Cancel sent (ClOrdID={cl_ord_id}, cancelling {orig_cl_ord_id}).")
    except KeyError:
        print(f"  You have no open order with id {orig_cl_ord_id!r}.")
    except fix.SessionNotFound:
        print("  Not connected to the exchange yet -- give it a second and try again.")
    except Exception as exc:  # noqa: BLE001 -- never crash the menu loop
        print(f"  Could not send cancel: {exc}")


def run_cli(client: TradingClient) -> None:
    """Blocking terminal loop. Returns when the user chooses Exit.

    The menu itself is drawn by client.render() (which also draws the live
    book); here we just read the single-key choice and dispatch. Unknown
    input is ignored with a nudge -- it can never crash the loop.
    """
    while True:
        client.render()
        try:
            choice = input().strip()
        except EOFError:
            # e.g. input piped/closed -- exit cleanly rather than spin.
            print("\n  Input closed, exiting.")
            return

        if choice == "1":
            _submit_flow(client)
        elif choice == "2":
            _cancel_flow(client)
        elif choice == "3":
            print("  Exiting.")
            return
        else:
            print("  Please choose 1, 2, or 3.")
