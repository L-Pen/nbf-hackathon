from common.models import Order, Side, OrderStatus
from exchange.order_book import OrderBook
from exchange.matching_engine import match


def make_order(order_id, side, price, quantity, arrival_sequence, symbol="ABC", client_id="C1"):
    return Order(
        order_id=order_id,
        client_id=client_id,
        symbol=symbol,
        side=side,
        price=price,
        quantity=quantity,
        arrival_sequence=arrival_sequence,
    )


def test_no_cross_produces_no_trades():
    book = OrderBook("ABC")
    book.add(make_order("B1", Side.BUY, 99.0, 10, 1))
    book.add(make_order("A1", Side.SELL, 100.0, 10, 2))

    trades = match(book)

    assert trades == []
    # book left intact
    assert book.best_bid() is not None
    assert book.best_ask() is not None
    assert book.best_bid().status == OrderStatus.OPEN
    assert book.best_ask().status == OrderStatus.OPEN


def test_simple_cross_produces_one_trade():
    book = OrderBook("ABC")
    sell = make_order("A1", Side.SELL, 100.5, 100, arrival_sequence=1)
    buy = make_order("B1", Side.BUY, 101.0, 100, arrival_sequence=2)
    book.add(sell)
    book.add(buy)

    trades = match(book)

    assert len(trades) == 1
    trade = trades[0]
    assert trade.symbol == "ABC"
    assert trade.quantity == 100
    # resting order (sell, arrived first) sets the price
    assert trade.price == 100.5
    assert trade.buy_order is buy
    assert trade.sell_order is sell

    assert buy.status == OrderStatus.FILLED
    assert sell.status == OrderStatus.FILLED
    assert book.best_bid() is None
    assert book.best_ask() is None


def test_resting_order_sets_price_when_buy_arrives_first():
    book = OrderBook("ABC")
    buy = make_order("B1", Side.BUY, 101.0, 100, arrival_sequence=1)
    sell = make_order("A1", Side.SELL, 100.5, 100, arrival_sequence=2)
    book.add(buy)
    book.add(sell)

    trades = match(book)

    assert len(trades) == 1
    # resting order (buy, arrived first) sets the price
    assert trades[0].price == 101.0


def test_equal_price_cross():
    book = OrderBook("ABC")
    sell = make_order("A1", Side.SELL, 100.0, 50, arrival_sequence=1)
    buy = make_order("B1", Side.BUY, 100.0, 50, arrival_sequence=2)
    book.add(sell)
    book.add(buy)

    trades = match(book)

    assert len(trades) == 1
    assert trades[0].price == 100.0
    assert trades[0].quantity == 50


def test_different_quantities_trade_quantity_is_min_and_full_fill_removes_both():
    book = OrderBook("ABC")
    sell = make_order("A1", Side.SELL, 100.0, 300, arrival_sequence=1)
    buy = make_order("B1", Side.BUY, 100.0, 100, arrival_sequence=2)
    book.add(sell)
    book.add(buy)

    trades = match(book)

    assert len(trades) == 1
    assert trades[0].quantity == 100  # min(300, 100)
    # Full-fill semantics: BOTH orders removed even though sell had more
    # quantity remaining.
    assert book.best_bid() is None
    assert book.best_ask() is None
    assert sell.status == OrderStatus.FILLED
    assert buy.status == OrderStatus.FILLED


def test_multiple_sequential_matches_in_one_call():
    book = OrderBook("ABC")
    # Best bid (105) crosses best ask (99) first; after that pair is
    # removed, the NEW best bid (100) still crosses the new best ask (100),
    # producing a second trade in the same match() call.
    book.add(make_order("A1", Side.SELL, 100.0, 10, arrival_sequence=1))
    book.add(make_order("A2", Side.SELL, 99.0, 10, arrival_sequence=2))
    book.add(make_order("B1", Side.BUY, 105.0, 10, arrival_sequence=3))
    book.add(make_order("B2", Side.BUY, 100.0, 10, arrival_sequence=4))

    trades = match(book)

    assert len(trades) == 2
    assert book.best_bid() is None
    assert book.best_ask() is None
    total_quantity = sum(t.quantity for t in trades)
    assert total_quantity == 20


def test_non_crossing_book_left_intact_with_partial_cross():
    book = OrderBook("ABC")
    # One pair crosses, one pair does not.
    crossing_sell = make_order("A1", Side.SELL, 100.0, 10, arrival_sequence=1)
    crossing_buy = make_order("B1", Side.BUY, 100.0, 10, arrival_sequence=2)
    resting_sell = make_order("A2", Side.SELL, 110.0, 10, arrival_sequence=3)
    resting_buy = make_order("B2", Side.BUY, 90.0, 10, arrival_sequence=4)

    book.add(crossing_sell)
    book.add(crossing_buy)
    book.add(resting_sell)
    book.add(resting_buy)

    trades = match(book)

    assert len(trades) == 1
    assert book.best_ask() is resting_sell
    assert book.best_bid() is resting_buy
    assert resting_sell.status == OrderStatus.OPEN
    assert resting_buy.status == OrderStatus.OPEN


def test_match_on_empty_book_returns_empty_list():
    book = OrderBook("ABC")
    assert match(book) == []


def test_match_with_only_bids_returns_empty_list():
    book = OrderBook("ABC")
    book.add(make_order("B1", Side.BUY, 100.0, 10, 1))
    assert match(book) == []
