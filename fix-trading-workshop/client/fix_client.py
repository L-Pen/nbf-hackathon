"""The participant side of the workshop FIX platform: a quickfix.Application
that connects to the exchange, sends NewOrderSingle/OrderCancelRequest
messages, and renders a LIVE order book plus execution reports in the
terminal.

One TradingClient instance == one participant (one SenderCompID, one
SocketInitiator session to the exchange).

Live book: the exchange broadcasts a MarketDataSnapshotFullRefresh(35=W)
after every change (see exchange/acceptor.py). This client caches the latest
snapshot per symbol and re-draws a book view whenever one arrives, so a
participant literally watches their orders appear/fill in real time. All of
that display logic lives here; client/cli.py just drives the input prompts.

Robustness note (demo-proofing): every quickfix callback here is wrapped so
that a malformed/unexpected inbound message can never crash the client or
tear down the session -- worst case, we note it in the on-screen activity log
and carry on.
"""

import itertools
import threading
from collections import deque

import quickfix as fix
import quickfix44 as fix44

from common.messages import (
    FIX_HANDL_INST_AUTOMATED_NO_INTERVENTION,
    FIX_ORD_STATUS_CANCELED,
    FIX_ORD_STATUS_FILLED,
    FIX_ORD_STATUS_NEW,
    FIX_ORD_TYPE_LIMIT,
    MSG_TYPE_EXECUTION_REPORT,
    MSG_TYPE_MARKET_DATA_SNAPSHOT_FULL_REFRESH,
    TAG_CL_ORD_ID,
    TAG_LAST_PX,
    TAG_LAST_QTY,
    TAG_MSG_TYPE,
    TAG_ORDER_ID,
    TAG_ORD_STATUS,
    generate_cl_ord_id,
    side_to_fix,
)
from common.models import Side
from exchange.fix_parser import parse_market_data_snapshot

_ORD_STATUS_LABELS = {
    FIX_ORD_STATUS_NEW: "NEW",
    FIX_ORD_STATUS_FILLED: "FILLED",
    FIX_ORD_STATUS_CANCELED: "CANCELED",
}

_CLEAR_SCREEN = "\033[2J\033[H"  # ANSI: clear screen + move cursor home


class TradingClient(fix.Application):
    def __init__(self, client_id: str, host: str = "localhost", port: int = 9000):
        super().__init__()
        self.client_id = client_id
        self.host = host
        self.port = port
        self.session_id: "fix.SessionID" = None
        self.connected = False

        self._cl_ord_id_sequence = itertools.count(1)

        # Live display state, all guarded by _render_lock because the quickfix
        # network thread (fromApp) and the main input thread (cli) both touch
        # it. book: symbol -> (bid_levels, ask_levels), each a list of
        # (price, size). my_orders: our own still-open orders, so "cancel"
        # only needs an order id (we remember its symbol/side/price/qty).
        self._render_lock = threading.RLock()
        self.book: dict[str, tuple[list, list]] = {}
        self.my_orders: "dict[str, dict]" = {}
        self.events: deque = deque(maxlen=8)

        # While the user is typing a multi-field entry (submit/cancel details)
        # we suppress background re-draws so incoming snapshots don't wipe the
        # half-typed form. State still updates; the next explicit render shows
        # it. At the main menu this is True, so the book updates live.
        self._render_enabled = True

    # -- outbound message builders ----------------------------------------

    def _next_cl_ord_id(self) -> str:
        return generate_cl_ord_id(self.client_id, next(self._cl_ord_id_sequence))

    def send_new_order(self, symbol: str, side: Side, price: float, quantity: int) -> str:
        """Build and send a NewOrderSingle(35=D). Returns the ClOrdID used.

        Raises quickfix.SessionNotFound if we're not logged on yet; the CLI
        catches that and tells the user to wait a moment.
        """
        cl_ord_id = self._next_cl_ord_id()

        order = fix44.NewOrderSingle()
        header = order.getHeader()
        header.setField(fix.MsgType(fix.MsgType_NewOrderSingle))

        order.setField(fix.ClOrdID(cl_ord_id))
        order.setField(fix.Symbol(symbol))
        order.setField(fix.Side(side_to_fix(side)))
        order.setField(fix.OrderQty(quantity))
        order.setField(fix.Price(price))
        order.setField(fix.OrdType(FIX_ORD_TYPE_LIMIT))
        order.setField(fix.TransactTime())
        order.setField(fix.HandlInst(FIX_HANDL_INST_AUTOMATED_NO_INTERVENTION))

        fix.Session.sendToTarget(order, self.session_id)

        with self._render_lock:
            self.my_orders[cl_ord_id] = {
                "symbol": symbol,
                "side": side,
                "price": price,
                "quantity": quantity,
            }
        self._log(f"SENT   {side.value:4} {quantity} {symbol} @ {price:.2f}  ({cl_ord_id})")
        return cl_ord_id

    def cancel_order(self, orig_cl_ord_id: str) -> str:
        """Cancel one of *our* still-open orders by its ClOrdID.

        We look the order up in my_orders to recover its symbol and side
        (the FIX44 dictionary requires Side on an OrderCancelRequest, even
        though the exchange cancels purely by id), so the participant only has
        to remember the order id. Raises KeyError if we have no open order
        with that id -- the CLI turns that into a friendly message.
        """
        with self._render_lock:
            info = self.my_orders.get(orig_cl_ord_id)
        if info is None:
            raise KeyError(orig_cl_ord_id)

        cl_ord_id = self._next_cl_ord_id()

        cancel = fix44.OrderCancelRequest()
        header = cancel.getHeader()
        header.setField(fix.MsgType(fix.MsgType_OrderCancelRequest))

        cancel.setField(fix.OrigClOrdID(orig_cl_ord_id))
        cancel.setField(fix.ClOrdID(cl_ord_id))
        cancel.setField(fix.Symbol(info["symbol"]))
        cancel.setField(fix.Side(side_to_fix(info["side"])))
        cancel.setField(fix.TransactTime())

        fix.Session.sendToTarget(cancel, self.session_id)
        self._log(f"CANCEL request for {orig_cl_ord_id}  ({cl_ord_id})")
        return cl_ord_id

    def open_order_ids(self) -> list[str]:
        """ClOrdIDs of our orders that are still open (not filled/cancelled)."""
        with self._render_lock:
            return list(self.my_orders.keys())

    # -- quickfix.Application callbacks ------------------------------------

    def onCreate(self, session_id):
        self.session_id = session_id

    def onLogon(self, session_id):
        self.session_id = session_id
        self.connected = True
        self._log("connected to EXCHANGE")
        self.render()

    def onLogout(self, session_id):
        self.connected = False
        self._log("disconnected from EXCHANGE")

    def toAdmin(self, message, session_id):
        pass

    def fromAdmin(self, message, session_id):
        pass

    def toApp(self, message, session_id):
        pass

    def fromApp(self, message, session_id):
        # DEMO-PROOFING: never let a bad inbound message crash the client.
        try:
            msg_type = message.getHeader().getField(TAG_MSG_TYPE)
            if msg_type == MSG_TYPE_MARKET_DATA_SNAPSHOT_FULL_REFRESH:
                self._on_market_data(message)
            elif msg_type == MSG_TYPE_EXECUTION_REPORT:
                self._on_execution_report(message)
            # Anything else is simply ignored -- not every message needs a view.
        except Exception as exc:  # noqa: BLE001 -- display must survive bad input
            self._log(f"(ignored malformed message: {exc})")

    # -- inbound message handling -----------------------------------------

    def _on_market_data(self, message: "fix.Message") -> None:
        symbol, bid_levels, ask_levels = parse_market_data_snapshot(message)
        with self._render_lock:
            self.book[symbol] = (bid_levels, ask_levels)
        self.render()

    def _on_execution_report(self, message: "fix.Message") -> None:
        def field(tag, default=""):
            try:
                return message.getField(tag)
            except fix.FieldNotFound:
                return default

        order_id = field(TAG_ORDER_ID) or field(TAG_CL_ORD_ID)
        ord_status = field(TAG_ORD_STATUS)
        status_label = _ORD_STATUS_LABELS.get(ord_status, ord_status or "?")
        last_px = field(TAG_LAST_PX)
        last_qty = field(TAG_LAST_QTY)

        if ord_status == FIX_ORD_STATUS_FILLED:
            self._log(f"FILLED {order_id}  {_fmt_num(last_qty)} @ {_fmt_num(last_px)}")
            self._forget_order(order_id)
        elif ord_status == FIX_ORD_STATUS_CANCELED:
            self._log(f"CANCELED {order_id}  (confirmed)")
            self._forget_order(order_id)
        elif ord_status == FIX_ORD_STATUS_NEW:
            self._log(f"NEW    {order_id}  (accepted into book)")
        else:
            self._log(f"REPORT {order_id}  status={status_label}")

        self.render()

    def _forget_order(self, order_id: str) -> None:
        with self._render_lock:
            self.my_orders.pop(order_id, None)

    # -- rendering ---------------------------------------------------------

    def _log(self, text: str) -> None:
        with self._render_lock:
            self.events.append(text)

    def suspend_render(self) -> None:
        """Pause background re-draws while the CLI collects multi-field input."""
        self._render_enabled = False

    def resume_render(self) -> None:
        """Re-enable background re-draws and redraw once immediately."""
        self._render_enabled = True
        self.render()

    def render(self) -> None:
        """Clear the screen and draw: header, live book(s), recent activity,
        and the menu. Safe to call from either thread; a lock serializes the
        writes so the network thread and the input thread never interleave
        output. Suppressed while the CLI is mid-form (see suspend_render).
        """
        with self._render_lock:
            if not self._render_enabled:
                return
            print(self._frame(), end="", flush=True)

    def _frame(self) -> str:
        status = "connected" if self.connected else "connecting..."
        lines = [
            _CLEAR_SCREEN,
            "==================================================================",
            f"  MINI-FIX EXCHANGE    client: {self.client_id}    "
            f"server: {self.host}:{self.port}    [{status}]",
            "==================================================================",
            "",
        ]

        if not self.book:
            lines.append("  (order book empty -- submit an order to see it appear here)")
            lines.append("")
        else:
            for symbol in sorted(self.book):
                lines.extend(self._book_lines(symbol))

        lines.append("  RECENT ACTIVITY")
        if self.events:
            lines.extend(f"    {e}" for e in self.events)
        else:
            lines.append("    (nothing yet)")
        lines.append("")
        lines.append("  ------------------------------------------------------------")
        lines.append("  1) Submit order      2) Cancel order      3) Exit")
        lines.append("  Choice: ")
        return "\n".join(lines)

    def _book_lines(self, symbol: str) -> list[str]:
        bids, asks = self.book[symbol]
        lines = [
            f"  ORDER BOOK  {symbol}",
            "  +----------------------------+----------------------------+",
            "  |        BIDS (size @ px)    |        ASKS (px @ size)    |",
            "  +----------------------------+----------------------------+",
        ]
        rows = max(len(bids), len(asks))
        if rows == 0:
            lines.append(f"  |{'-- empty --':^28}|{'-- empty --':^28}|")
        for i in range(rows):
            left = f"{int(bids[i][1])} @ {bids[i][0]:.2f}" if i < len(bids) else ""
            right = f"{asks[i][0]:.2f} @ {int(asks[i][1])}" if i < len(asks) else ""
            lines.append(f"  |{left:^28}|{right:^28}|")
        lines.append("  +----------------------------+----------------------------+")
        lines.append("")
        return lines


def _fmt_num(value: str) -> str:
    """Render a numeric FIX field (which arrives as a string like '100.0')
    without a trailing '.0' when it's really an integer, purely for display.
    """
    try:
        f = float(value)
    except (TypeError, ValueError):
        return str(value)
    return str(int(f)) if f == int(f) else str(f)
