"""The exchange itself: a quickfix.Application that accepts FIX sessions
from participant clients and dispatches inbound orders/cancels.

This class owns all exchange-side state:
  - `books`: one OrderBook per symbol, created lazily on first use.
  - `_order_locations`: order_id -> (symbol, SessionID), so a later cancel
    or a fill resulting from matching can find its way back to the right
    book and the right participant's FIX session.
  - `_session_by_client`: client SenderCompID -> SessionID, built as
    sessions log on. (order_id -> SessionID via _order_locations is what
    dispatcher/execution_report actually use to route reports, since it's
    correct even if a client logs on/off multiple times; this map is kept
    too since the contract calls for it and it's handy for ad-hoc lookups.)
  - `_arrival_sequence`: a monotonically increasing counter assigned to
    every order AS IT ARRIVES. This is what gives price-time priority its
    "time" component -- it is always assigned server-side, never trusted
    from the client.

quickfix.Application is a pure callback interface: quickfix's C++ engine
(via the SWIG binding) calls these methods as session/message events
happen. We only need to do real work in onLogon/onLogout (to maintain the
client->session map) and fromApp (to dispatch inbound application
messages); the rest are required overrides that can stay no-ops for this
workshop.
"""

import itertools
import traceback
from typing import Optional

import quickfix as fix

from common.models import Order
from exchange.dispatcher import handle_message
from exchange.execution_report import build_market_data_snapshot, send_market_data_snapshot
from exchange.order_book import OrderBook


class Exchange(fix.Application):
    def __init__(self):
        super().__init__()
        self.books: dict[str, OrderBook] = {}
        self._order_locations: dict[str, tuple[str, "fix.SessionID"]] = {}
        self._session_by_client: dict[str, "fix.SessionID"] = {}
        self._arrival_sequence_counter = itertools.count(1)

    # -- state helpers used by dispatcher.py -----------------------------

    def get_book(self, symbol: str) -> OrderBook:
        """Return the OrderBook for `symbol`, creating it on first use."""
        book = self.books.get(symbol)
        if book is None:
            book = OrderBook(symbol)
            self.books[symbol] = book
        return book

    def next_arrival_sequence(self) -> int:
        """Assign the next server-side arrival sequence number."""
        return next(self._arrival_sequence_counter)

    def register_order(self, order_id: str, symbol: str, session_id: "fix.SessionID") -> None:
        """Remember which book and which session an order belongs to."""
        self._order_locations[order_id] = (symbol, session_id)

    def session_for_order(self, order_id: str) -> Optional["fix.SessionID"]:
        """Look up the SessionID that owns `order_id`, if known."""
        location = self._order_locations.get(order_id)
        return location[1] if location is not None else None

    def session_for_client(self, client_id: str) -> Optional["fix.SessionID"]:
        """Look up the current SessionID for a client's SenderCompID, if logged on."""
        return self._session_by_client.get(client_id)

    # -- live market-data broadcast (SCAFFOLD, not a student task) --------

    def broadcast_book(self) -> None:
        """Push the current state of every book to every connected client.

        After each inbound message the exchange sends a
        MarketDataSnapshotFullRefresh(35=W) per symbol to all logged-on
        participants, so their terminals can render a *live* order book. This
        is entirely scaffold code -- it runs no matter how complete the
        student's dispatcher/matching code is, which is what makes the
        workshop reveal itself progressively: finish TODO #1 and your orders
        start appearing in the book; finish TODO #2 and matched orders start
        disappearing as trades fire.

        Re-broadcasting all books on every message is deliberately naive; at
        workshop scale (a handful of symbols, <=20 clients) it's trivially
        cheap and impossible to get out of sync.
        """
        sessions = list(self._session_by_client.values())
        if not sessions:
            return

        for symbol, book in self.books.items():
            bid_levels = self._aggregate_levels(book.bids())
            ask_levels = self._aggregate_levels(book.asks())
            snapshot = build_market_data_snapshot(symbol, bid_levels, ask_levels)
            for session_id in sessions:
                send_market_data_snapshot(snapshot, session_id)

    @staticmethod
    def _aggregate_levels(orders: list[Order]) -> list[tuple[float, int]]:
        """Collapse a price-sorted list of orders into (price, total_qty)
        levels -- one entry per distinct price. `orders` is already sorted
        best-first by the OrderBook, so equal prices are adjacent and we can
        group in a single pass.
        """
        levels: list[tuple[float, int]] = []
        for order in orders:
            if levels and levels[-1][0] == order.price:
                price, qty = levels[-1]
                levels[-1] = (price, qty + order.quantity)
            else:
                levels.append((order.price, order.quantity))
        return levels

    # -- quickfix.Application callbacks ----------------------------------

    def onCreate(self, session_id):
        print(f"[exchange] session created: {session_id}")

    def onLogon(self, session_id):
        # From the acceptor's point of view, the *client's* identity is the
        # counterparty CompID of this session, i.e. session_id's
        # TargetCompID (our own identity, EXCHANGE, is the SenderCompID).
        # Note: SessionID.getTargetCompID() returns a typed quickfix Field
        # object (not a plain str) -- it's not hashable as-is, so we pull
        # the raw string out with .getValue() before using it as a dict key.
        client_id = session_id.getTargetCompID().getValue()
        self._session_by_client[client_id] = session_id
        print(f"[exchange] logon: {client_id} ({session_id})")

    def onLogout(self, session_id):
        client_id = session_id.getTargetCompID().getValue()
        self._session_by_client.pop(client_id, None)
        print(f"[exchange] logout: {client_id} ({session_id})")

    def toAdmin(self, message, session_id):
        pass

    def fromAdmin(self, message, session_id):
        pass

    def toApp(self, message, session_id):
        pass

    def fromApp(self, message, session_id):
        # DEMO-PROOFING: the message handler is student code (workshop TODO #1)
        # and the message itself is untrusted participant input. A crash here
        # would take down the whole exchange mid-demo and disconnect everyone,
        # so we isolate it: log any failure and keep serving. The exchange
        # stays up whether a student's handler is unfinished, buggy, or a
        # client sends something malformed/unexpected.
        try:
            handle_message(message, session_id, self)
        except Exception:  # noqa: BLE001 -- deliberately broad; the demo must not die
            print("[exchange] error handling message (ignored, exchange stays up):")
            traceback.print_exc()

        # Always refresh every participant's live book afterwards -- even if
        # handling raised, so clients still get an accurate current snapshot.
        try:
            self.broadcast_book()
        except Exception:  # noqa: BLE001
            print("[exchange] error broadcasting book (ignored):")
            traceback.print_exc()
