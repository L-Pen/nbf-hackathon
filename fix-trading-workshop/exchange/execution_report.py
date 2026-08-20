"""Build and route outbound application messages the exchange sends:
ExecutionReport(35=8) and MarketDataSnapshotFullRefresh(35=W).

Message construction and networking are kept separate on purpose:
  - build_execution_report(...) / build_market_data_snapshot(...) -- pure
    message construction, no networking.
  - send_execution_report(...) / send_market_data_snapshot(...) -- the one
    line of networking (quickfix.Session.sendToTarget) that actually puts a
    built message on the wire to a given session.

Callers (the dispatcher, for exec reports; exchange/acceptor.py's
broadcast_book scaffold, for market data) typically use the small
convenience wrappers (build_new_ack / build_cancel_ack / build_fill) which
pick sensible ExecType/OrdStatus/quantity combinations for the three
situations this workshop exchange cares about: acknowledging a new order,
filling an order, and cancelling an order.
"""

import itertools

import quickfix as fix
import quickfix44 as fix44

from common.messages import (
    FIX_EXEC_TYPE_CANCELED,
    FIX_EXEC_TYPE_NEW,
    FIX_EXEC_TYPE_TRADE,
    FIX_MD_ENTRY_TYPE_BID,
    FIX_MD_ENTRY_TYPE_OFFER,
    FIX_ORD_STATUS_CANCELED,
    FIX_ORD_STATUS_FILLED,
    FIX_ORD_STATUS_NEW,
    MD_REQ_ID_BOOK_SNAPSHOT,
    generate_exec_id,
    side_to_fix,
)
from common.models import Order

# Monotonically increasing counter used to generate unique ExecID(17) values.
# A plain module-level itertools.count is fine here: the exchange is single
# threaded (see exchange/acceptor.py), so there's no concurrent-increment risk.
_exec_id_sequence = itertools.count(1)


def build_execution_report(
    order: Order,
    exec_type: str,
    ord_status: str,
    last_qty: float = 0,
    last_px: float = 0.0,
    leaves_qty: float = None,
    cum_qty: float = None,
) -> "fix44.ExecutionReport":
    """Build a quickfix ExecutionReport(35=8) message describing `order`.

    OrderID(37) and ClOrdID(11) are both set to order.order_id: this
    workshop exchange doesn't mint a separate exchange-side order id, it
    just echoes the client's ClOrdID back (a common simplification -- real
    venues usually assign their own OrderID).

    If leaves_qty/cum_qty aren't given explicitly they're derived from
    ord_status using the obvious rule for this workshop's "orders fill
    completely or not at all" model: FILLED means fully consumed (leaves=0,
    cum=order.quantity), NEW/CANCELED mean nothing has traded yet.
    """
    if leaves_qty is None:
        leaves_qty = 0 if ord_status == FIX_ORD_STATUS_FILLED else order.quantity
        if ord_status == FIX_ORD_STATUS_CANCELED:
            leaves_qty = 0
    if cum_qty is None:
        cum_qty = order.quantity if ord_status == FIX_ORD_STATUS_FILLED else 0

    avg_px = last_px if ord_status == FIX_ORD_STATUS_FILLED else 0.0

    report = fix44.ExecutionReport()
    header = report.getHeader()
    header.setField(fix.MsgType(fix.MsgType_ExecutionReport))

    report.setField(fix.OrderID(order.order_id))
    report.setField(fix.ClOrdID(order.order_id))
    report.setField(fix.ExecID(generate_exec_id(next(_exec_id_sequence))))
    report.setField(fix.ExecType(exec_type))
    report.setField(fix.OrdStatus(ord_status))
    report.setField(fix.Symbol(order.symbol))
    report.setField(fix.Side(side_to_fix(order.side)))
    report.setField(fix.LeavesQty(leaves_qty))
    report.setField(fix.CumQty(cum_qty))
    report.setField(fix.AvgPx(avg_px))
    report.setField(fix.LastQty(last_qty))
    report.setField(fix.LastPx(last_px))
    report.setField(fix.OrderQty(order.quantity))

    return report


def build_new_ack(order: Order) -> "fix44.ExecutionReport":
    """ExecutionReport acknowledging that a new order was accepted into the book."""
    return build_execution_report(
        order, exec_type=FIX_EXEC_TYPE_NEW, ord_status=FIX_ORD_STATUS_NEW
    )


def build_cancel_ack(order: Order) -> "fix44.ExecutionReport":
    """ExecutionReport confirming an order was cancelled."""
    return build_execution_report(
        order, exec_type=FIX_EXEC_TYPE_CANCELED, ord_status=FIX_ORD_STATUS_CANCELED
    )


def build_fill(order: Order, last_qty: float, last_px: float) -> "fix44.ExecutionReport":
    """ExecutionReport reporting a (full) fill of `order` against a trade."""
    return build_execution_report(
        order,
        exec_type=FIX_EXEC_TYPE_TRADE,
        ord_status=FIX_ORD_STATUS_FILLED,
        last_qty=last_qty,
        last_px=last_px,
    )


def build_market_data_snapshot(
    symbol: str,
    bid_levels: list[tuple[float, float]],
    ask_levels: list[tuple[float, float]],
) -> "fix44.MarketDataSnapshotFullRefresh":
    """Build a MarketDataSnapshotFullRefresh(35=W) for one symbol's book.

    `bid_levels`/`ask_levels` are lists of (price, aggregated_size) tuples,
    one per distinct price level, in the order the caller wants them to
    appear (exchange/acceptor.py's broadcast_book passes them pre-sorted:
    bids highest price first, asks lowest price first). Each level becomes
    one NoMDEntries(268) group entry: MDEntryType(269)=0 for a bid level,
    =1 for an ask level; MDEntryPx(270)/MDEntrySize(271) carry the level's
    price and total resting quantity.

    This is unsolicited market data (the exchange broadcasts it on its own
    after every inbound message, nobody sends a MarketDataRequest for it),
    so MDReqID(262) -- while not required by the FIX44 dictionary for this
    message type -- is set to a constant dummy value for compatibility.
    """
    snapshot = fix44.MarketDataSnapshotFullRefresh()
    header = snapshot.getHeader()
    header.setField(fix.MsgType(fix.MsgType_MarketDataSnapshotFullRefresh))

    snapshot.setField(fix.MDReqID(MD_REQ_ID_BOOK_SNAPSHOT))
    snapshot.setField(fix.Symbol(symbol))

    if not bid_levels and not ask_levels:
        # An empty book still needs a valid snapshot so clients can clear
        # their display after everything cancels/fills. NoMDEntries(268) is a
        # REQUIRED field on MarketDataSnapshotFullRefresh; addGroup() would
        # normally set it, but with zero groups we must set it to 0 ourselves
        # or the FIX44 dictionary rejects the outbound message (and the client
        # would be stuck showing a stale book).
        snapshot.setField(fix.NoMDEntries(0))
        return snapshot

    for price, size in bid_levels:
        _add_md_entry(snapshot, FIX_MD_ENTRY_TYPE_BID, price, size)
    for price, size in ask_levels:
        _add_md_entry(snapshot, FIX_MD_ENTRY_TYPE_OFFER, price, size)

    return snapshot


def _add_md_entry(
    snapshot: "fix44.MarketDataSnapshotFullRefresh", entry_type: str, price: float, size: float
) -> None:
    entry = fix44.MarketDataSnapshotFullRefresh.NoMDEntries()
    entry.setField(fix.MDEntryType(entry_type))
    entry.setField(fix.MDEntryPx(price))
    entry.setField(fix.MDEntrySize(size))
    snapshot.addGroup(entry)


def send_execution_report(message: "fix44.ExecutionReport", session_id: "fix.SessionID") -> None:
    """Send a built ExecutionReport to a specific session."""
    _send(message, session_id, label="execution report")


def send_market_data_snapshot(
    message: "fix44.MarketDataSnapshotFullRefresh", session_id: "fix.SessionID"
) -> None:
    """Send a built MarketDataSnapshotFullRefresh to a specific session."""
    _send(message, session_id, label="market data snapshot")


def _send(message: "fix.Message", session_id: "fix.SessionID", label: str) -> None:
    """Shared sendToTarget wrapper for both message kinds this module builds.

    quickfix.Session.sendToTarget looks up the live Session by SessionID and
    queues the message for delivery; it raises SessionNotFound if that
    session isn't currently logged on, which we swallow (and log) since a
    disconnected participant simply won't receive the message -- this is a
    teaching exchange, not a durable message queue.
    """
    try:
        fix.Session.sendToTarget(message, session_id)
    except fix.SessionNotFound:
        print(f"[execution_report] SessionNotFound: could not deliver {label} to {session_id}")
