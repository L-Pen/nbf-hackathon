"""Unit tests for exchange/fix_parser.py.

These build quickfix44 messages by hand (the same way the exchange or a
client would) and assert what fix_parser's helpers extract from them.
No networking, no Application, no OrderBook/matching_engine -- these tests
only depend on quickfix + our own common.models/common.messages/
exchange.fix_parser modules, so they run standalone regardless of whether
the other agent's order_book/matching_engine modules exist yet.
"""

import quickfix as fix
import quickfix44 as fix44

from common.messages import FIX_ORD_TYPE_LIMIT, FIX_HANDL_INST_AUTOMATED_NO_INTERVENTION
from common.models import Side, OrderStatus
from exchange.execution_report import build_market_data_snapshot
from exchange.fix_parser import (
    get_field,
    get_header_field,
    parse_cancel,
    parse_market_data_snapshot,
    parse_new_order_single,
)


def _build_new_order_single(cl_ord_id="C1", symbol="AAPL", side=fix.Side_BUY, qty=100, price=150.5,
                             sender_comp_id="CLIENT_01", target_comp_id="EXCHANGE"):
    msg = fix44.NewOrderSingle()
    header = msg.getHeader()
    header.setField(fix.MsgType(fix.MsgType_NewOrderSingle))
    header.setField(fix.SenderCompID(sender_comp_id))
    header.setField(fix.TargetCompID(target_comp_id))

    msg.setField(fix.ClOrdID(cl_ord_id))
    msg.setField(fix.Symbol(symbol))
    msg.setField(fix.Side(side))
    msg.setField(fix.OrderQty(qty))
    msg.setField(fix.Price(price))
    msg.setField(fix.OrdType(FIX_ORD_TYPE_LIMIT))
    msg.setField(fix.TransactTime())
    msg.setField(fix.HandlInst(FIX_HANDL_INST_AUTOMATED_NO_INTERVENTION))
    return msg


def _build_cancel_request(orig_cl_ord_id="C1", cl_ord_id="C2", symbol="AAPL", side=fix.Side_BUY):
    msg = fix44.OrderCancelRequest()
    header = msg.getHeader()
    header.setField(fix.MsgType(fix.MsgType_OrderCancelRequest))

    msg.setField(fix.OrigClOrdID(orig_cl_ord_id))
    msg.setField(fix.ClOrdID(cl_ord_id))
    msg.setField(fix.Symbol(symbol))
    msg.setField(fix.Side(side))
    msg.setField(fix.TransactTime())
    return msg


def test_get_field_returns_value_when_set():
    msg = _build_new_order_single(symbol="MSFT")
    assert get_field(msg, 55) == "MSFT"


def test_get_field_returns_none_when_not_set():
    msg = _build_new_order_single()
    # LeavesQty (151) is never set on a NewOrderSingle.
    assert get_field(msg, 151) is None


def test_get_header_field_reads_sender_comp_id():
    msg = _build_new_order_single(sender_comp_id="CLIENT_07")
    assert get_header_field(msg, 49) == "CLIENT_07"


def test_parse_new_order_single_builds_order():
    msg = _build_new_order_single(
        cl_ord_id="CLIENT_01-1", symbol="AAPL", side=fix.Side_BUY, qty=100, price=150.5
    )
    session_id = fix.SessionID("FIX.4.4", "EXCHANGE", "CLIENT_01")

    order = parse_new_order_single(
        msg, session_id, sender_comp_id="CLIENT_01", arrival_sequence=42
    )

    assert order.order_id == "CLIENT_01-1"
    assert order.client_id == "CLIENT_01"
    assert order.symbol == "AAPL"
    assert order.side == Side.BUY
    assert order.price == 150.5
    assert order.quantity == 100
    assert order.arrival_sequence == 42
    assert order.status == OrderStatus.OPEN


def test_parse_new_order_single_sell_side():
    msg = _build_new_order_single(side=fix.Side_SELL, qty=25, price=99.75)
    session_id = fix.SessionID("FIX.4.4", "EXCHANGE", "CLIENT_02")

    order = parse_new_order_single(msg, session_id, sender_comp_id="CLIENT_02", arrival_sequence=1)

    assert order.side == Side.SELL
    assert order.quantity == 25
    assert order.price == 99.75


def test_parse_new_order_single_quantity_is_int():
    msg = _build_new_order_single(qty=100)
    session_id = fix.SessionID("FIX.4.4", "EXCHANGE", "CLIENT_01")

    order = parse_new_order_single(msg, session_id, sender_comp_id="CLIENT_01", arrival_sequence=1)

    assert isinstance(order.quantity, int)
    assert order.quantity == 100


def test_parse_cancel_extracts_orig_cl_ord_id_and_symbol():
    msg = _build_cancel_request(orig_cl_ord_id="CLIENT_01-1", cl_ord_id="CLIENT_01-2", symbol="AAPL")

    orig_cl_ord_id, symbol = parse_cancel(msg)

    assert orig_cl_ord_id == "CLIENT_01-1"
    assert symbol == "AAPL"


def test_market_data_snapshot_round_trip():
    # Build a 35=W snapshot the way the exchange's broadcast_book does, then
    # parse it back the way the client does -- symbol and price levels must
    # survive the round trip, with bids/asks split by MDEntryType.
    bid_levels = [(101.00, 100), (100.50, 250)]
    ask_levels = [(101.50, 75), (102.00, 200)]

    snapshot = build_market_data_snapshot("AAPL", bid_levels, ask_levels)
    symbol, parsed_bids, parsed_asks = parse_market_data_snapshot(snapshot)

    assert symbol == "AAPL"
    assert parsed_bids == [(101.00, 100.0), (100.50, 250.0)]
    assert parsed_asks == [(101.50, 75.0), (102.00, 200.0)]


def test_market_data_snapshot_empty_book():
    snapshot = build_market_data_snapshot("MSFT", [], [])
    symbol, parsed_bids, parsed_asks = parse_market_data_snapshot(snapshot)

    assert symbol == "MSFT"
    assert parsed_bids == []
    assert parsed_asks == []
