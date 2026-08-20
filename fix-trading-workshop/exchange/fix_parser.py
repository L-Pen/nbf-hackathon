"""Pure helpers for pulling fields out of a quickfix.Message.

Nothing in this file touches the network, a Session, or an Application --
it just reads fields off an already-received (or already-built) quickfix
Message object. That makes it trivial to unit test: build a message by hand
with quickfix44 field setters, then assert what these helpers extract from
it (see tests/test_parser.py).
"""

from typing import Optional

import quickfix as fix
import quickfix44 as fix44

from common.messages import (
    FIX_MD_ENTRY_TYPE_BID,
    TAG_CL_ORD_ID,
    TAG_MD_ENTRY_PX,
    TAG_MD_ENTRY_SIZE,
    TAG_MD_ENTRY_TYPE,
    TAG_NO_MD_ENTRIES,
    TAG_ORDER_QTY,
    TAG_ORIG_CL_ORD_ID,
    TAG_PRICE,
    TAG_SIDE,
    TAG_SYMBOL,
    fix_to_side,
)
from common.models import Order, OrderStatus


def get_field(message: "fix.Message", tag: int) -> Optional[str]:
    """Return the string value of body field `tag`, or None if not set.

    quickfix's Python binding lets you call message.getField(tag) with a
    plain int and get the raw string value back (no need to construct a
    typed Field object first) -- this is the simplest way to read a field
    when you don't care about type-specific validation.
    """
    try:
        return message.getField(tag)
    except fix.FieldNotFound:
        return None


def get_header_field(message: "fix.Message", tag: int) -> Optional[str]:
    """Same as get_field, but reads from the message's Header (e.g. SenderCompID)."""
    try:
        return message.getHeader().getField(tag)
    except fix.FieldNotFound:
        return None


def parse_new_order_single(
    message: "fix.Message",
    session_id: "fix.SessionID",
    sender_comp_id: str,
    arrival_sequence: int,
) -> Order:
    """Turn a NewOrderSingle(35=D) quickfix.Message into a domain Order.

    `session_id` is accepted (and available to callers/tests) for symmetry
    with the exchange's id->session bookkeeping, even though building the
    Order itself only needs `sender_comp_id` (the client_id) and the
    server-assigned `arrival_sequence` -- never trust a client-supplied
    sequence number, the exchange assigns this when the order arrives.
    """
    del session_id  # not needed to build the Order itself; kept for callers/tests

    cl_ord_id = get_field(message, TAG_CL_ORD_ID)
    symbol = get_field(message, TAG_SYMBOL)
    side_value = get_field(message, TAG_SIDE)
    qty_value = get_field(message, TAG_ORDER_QTY)
    price_value = get_field(message, TAG_PRICE)

    return Order(
        order_id=cl_ord_id,
        client_id=sender_comp_id,
        symbol=symbol,
        side=fix_to_side(side_value),
        price=float(price_value),
        quantity=int(float(qty_value)),
        arrival_sequence=arrival_sequence,
        status=OrderStatus.OPEN,
    )


def parse_cancel(message: "fix.Message") -> tuple[str, str]:
    """Extract (orig_cl_ord_id, symbol) from an OrderCancelRequest(35=F)."""
    orig_cl_ord_id = get_field(message, TAG_ORIG_CL_ORD_ID)
    symbol = get_field(message, TAG_SYMBOL)
    return orig_cl_ord_id, symbol


def parse_market_data_snapshot(
    message: "fix.Message",
) -> tuple[str, list[tuple[float, float]], list[tuple[float, float]]]:
    """Extract (symbol, bid_levels, ask_levels) from a
    MarketDataSnapshotFullRefresh(35=W).

    Each of bid_levels/ask_levels is a list of (price, size) tuples, one per
    NoMDEntries(268) group entry, in wire order (the exchange sends bids
    highest-first and asks lowest-first -- see exchange/acceptor.py's
    broadcast_book -- so this parser doesn't need to re-sort anything, it
    just splits entries by MDEntryType(269) while preserving order).
    """
    symbol = get_field(message, TAG_SYMBOL)

    no_entries_value = get_field(message, TAG_NO_MD_ENTRIES)
    entry_count = int(no_entries_value) if no_entries_value is not None else 0

    bid_levels: list[tuple[float, float]] = []
    ask_levels: list[tuple[float, float]] = []

    group = fix44.MarketDataSnapshotFullRefresh.NoMDEntries()
    for i in range(1, entry_count + 1):
        message.getGroup(i, group)
        entry_type = group.getField(TAG_MD_ENTRY_TYPE)
        price = float(group.getField(TAG_MD_ENTRY_PX))
        size = float(group.getField(TAG_MD_ENTRY_SIZE))

        if entry_type == FIX_MD_ENTRY_TYPE_BID:
            bid_levels.append((price, size))
        else:
            ask_levels.append((price, size))

    return symbol, bid_levels, ask_levels
