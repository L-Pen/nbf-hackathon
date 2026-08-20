"""Inbound FIX message dispatch.

============================================================================
  WORKSHOP TODO #1  --  FIX MESSAGE PARSING & DISPATCH
============================================================================
This is the FIX-side challenge. A raw FIX message has arrived at the
exchange; your job is to figure out what it is and do the right thing with
it. Everything you need is already written -- you're wiring it together.

The building blocks available to you:

  Reading the message (see exchange/fix_parser.py):
    get_header_field(message, TAG_MSG_TYPE)      -> "D", "F", ... (the type)
    get_header_field(message, TAG_SENDER_COMP_ID)-> the client's id
    parse_new_order_single(message, session_id, sender_comp_id, arrival_seq)
                                                 -> a domain Order
    parse_cancel(message)                        -> (orig_cl_ord_id, symbol)

  The exchange object (see exchange/acceptor.py) gives you:
    exchange.next_arrival_sequence()             -> server-assigned sequence
    exchange.get_book(symbol)                    -> the OrderBook for a symbol
    exchange.register_order(order_id, symbol, session_id)  -> remember owner
    exchange.session_for_order(order_id)         -> look up who owns an order

  The order book (see exchange/order_book.py):
    book.add(order)          book.cancel(order_id)

  Building/sending replies (see exchange/execution_report.py):
    send_execution_report(build_new_ack(order),    session_id)
    send_execution_report(build_cancel_ack(order),  session_id)
    send_execution_report(build_fill(order, qty, px), session_id)

  Matching (your TODO #2):
    match(book)  -> list[Trade];  each Trade has .buy_order .sell_order
                    .quantity .price

WHAT handle_message SHOULD DO:
  1. Read the MsgType(35) header field.
  2. If it's a NewOrderSingle ("D"):
       - assign a server-side arrival_sequence,
       - parse the order, add it to the right book, register who owns it,
       - send a NEW ack back to the sender,
       - run match() and send a FILLED report to BOTH sides of each trade.
  3. If it's an OrderCancelRequest ("F"):
       - parse out the original order id + symbol,
       - cancel it in the right book,
       - if an order was actually cancelled, send a CANCELED ack.
  4. Anything else: ignore it (don't crash).

The exchange wraps this function in a try/except, so a mistake here won't
take down the venue -- but aim to handle the happy path cleanly. Run
`pytest` and use the live client to see your orders appear and trade.
============================================================================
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
    """Route one inbound application message. See TODO #1 above."""

    # TODO #1: implement message parsing + dispatch.
    #
    #   msg_type = get_header_field(message, TAG_MSG_TYPE)
    #   if msg_type == MSG_TYPE_NEW_ORDER_SINGLE:
    #       ... handle a new order (parse, add, ack, match, report fills) ...
    #   elif msg_type == MSG_TYPE_ORDER_CANCEL_REQUEST:
    #       ... handle a cancel (parse, cancel, ack) ...
    #   else:
    #       ... ignore unsupported message types ...
    #
    # Until you implement this, nothing happens to inbound orders: submit an
    # order from the client and you'll see it does NOT appear in the live
    # book. That's your cue -- make it appear!
    pass


def _report_trade(trade, exchange) -> None:
    """Send a FILLED ExecutionReport to both sides of a trade.

    (Provided for you -- routing a fill back to each participant's session is
    boilerplate. You can call this from handle_message once you have trades.)
    """
    buy_session = exchange.session_for_order(trade.buy_order.order_id)
    sell_session = exchange.session_for_order(trade.sell_order.order_id)

    if buy_session is not None:
        send_execution_report(build_fill(trade.buy_order, trade.quantity, trade.price), buy_session)
    if sell_session is not None:
        send_execution_report(build_fill(trade.sell_order, trade.quantity, trade.price), sell_session)
