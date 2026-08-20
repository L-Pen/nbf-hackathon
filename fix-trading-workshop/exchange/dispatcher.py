"""Inbound FIX message dispatch -- THE SOLUTION to workshop TODO #1.

This is the piece the workshop asks students to write themselves: given an
inbound application-level FIX message, figure out what kind of message it
is and do the right thing with it. The starter/exercise version of this
repo blanks this function's body out as "TODO #1"; this file is the
reference implementation.

Everything here is intentionally readable top-to-bottom rather than clever:
    1. Look at MsgType(35) to decide what kind of message this is.
    2. NewOrderSingle(D)  -> parse it into an Order, add it to the right
       book, remember which session owns it, then try to match the book.
    3. OrderCancelRequest(F) -> parse it, cancel the order in the right
       book if it's still live, and acknowledge the cancel.
    4. Anything else -> ignored (a real exchange would reject unknown/
       unsupported message types; out of scope for this workshop).
"""

import quickfix as fix

from common.messages import (
    MSG_TYPE_NEW_ORDER_SINGLE,
    MSG_TYPE_ORDER_CANCEL_REQUEST,
    TAG_MSG_TYPE,
    TAG_SENDER_COMP_ID,
)
from exchange.execution_report import build_cancel_ack, build_fill, build_new_ack, send_execution_report
from exchange.fix_parser import get_header_field, parse_cancel, parse_new_order_single
from exchange.matching_engine import match


def handle_message(message: "fix.Message", session_id: "fix.SessionID", exchange) -> None:
    """Route one inbound application message to the right handler.

    `exchange` is the running exchange.acceptor.Exchange instance -- it owns
    the order books, the order_id -> (symbol, session) map, and the
    server-side arrival_sequence counter. We mutate/query it rather than
    holding any state in this module, so this function stays a pure "given
    a message and the exchange, do the right thing" dispatcher.
    """
    msg_type = get_header_field(message, TAG_MSG_TYPE)

    if msg_type == MSG_TYPE_NEW_ORDER_SINGLE:
        _handle_new_order_single(message, session_id, exchange)
    elif msg_type == MSG_TYPE_ORDER_CANCEL_REQUEST:
        _handle_cancel_request(message, session_id, exchange)
    else:
        # Unsupported/unknown message type for this workshop -- ignore it
        # rather than crash the exchange.
        print(f"[dispatcher] ignoring unsupported MsgType={msg_type!r}")


def _handle_new_order_single(message: "fix.Message", session_id: "fix.SessionID", exchange) -> None:
    # The client that sent this order is identified by the session's
    # SenderCompID header field -- never trust a client-asserted identity
    # field inside the message body for this.
    sender_comp_id = get_header_field(message, TAG_SENDER_COMP_ID)

    # Server assigns arrival_sequence at the moment the order arrives; this
    # is what gives price-time priority its "time" component, and it must
    # never come from the client.
    arrival_sequence = exchange.next_arrival_sequence()

    order = parse_new_order_single(message, session_id, sender_comp_id, arrival_sequence)

    # Route to (or create) the book for this symbol, and add the order.
    book = exchange.get_book(order.symbol)
    book.add(order)

    # Remember which session owns this order so cancels and fill reports
    # can find their way back to the right participant later.
    exchange.register_order(order.order_id, order.symbol, session_id)

    # Acknowledge receipt (ExecType=NEW) before attempting to match, so a
    # participant always sees a NEW ack even if their order fills instantly.
    send_execution_report(build_new_ack(order), session_id)

    # Try to match the book now that a new order has entered it. This may
    # produce zero, one, or several trades (e.g. one big incoming order
    # sweeping several resting orders).
    trades = match(book)
    for trade in trades:
        _report_trade(trade, exchange)


def _handle_cancel_request(message: "fix.Message", session_id: "fix.SessionID", exchange) -> None:
    orig_cl_ord_id, symbol = parse_cancel(message)

    book = exchange.get_book(symbol)
    cancelled_order = book.cancel(orig_cl_ord_id)

    if cancelled_order is None:
        # Nothing to cancel (already filled, already cancelled, or unknown
        # id) -- silently ignore for this workshop rather than sending a
        # Cancel Reject message.
        print(f"[dispatcher] cancel request for unknown/inactive order {orig_cl_ord_id!r}")
        return

    send_execution_report(build_cancel_ack(cancelled_order), session_id)


def _report_trade(trade, exchange) -> None:
    """Send a FILLED ExecutionReport to both sides of a trade."""
    buy_session = exchange.session_for_order(trade.buy_order.order_id)
    sell_session = exchange.session_for_order(trade.sell_order.order_id)

    if buy_session is not None:
        send_execution_report(build_fill(trade.buy_order, trade.quantity, trade.price), buy_session)
    if sell_session is not None:
        send_execution_report(build_fill(trade.sell_order, trade.quantity, trade.price), sell_session)
