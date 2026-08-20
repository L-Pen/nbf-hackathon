from common.models import Order, Side, OrderStatus
from exchange.order_book import OrderBook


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


def test_empty_book_has_no_best_bid_or_ask():
    book = OrderBook("ABC")
    assert book.best_bid() is None
    assert book.best_ask() is None


def test_add_single_bid_and_ask():
    book = OrderBook("ABC")
    bid = make_order("B1", Side.BUY, 100.0, 10, 1)
    ask = make_order("A1", Side.SELL, 105.0, 10, 2)
    book.add(bid)
    book.add(ask)

    assert book.best_bid() is bid
    assert book.best_ask() is ask


def test_best_bid_is_highest_price():
    book = OrderBook("ABC")
    low = make_order("B1", Side.BUY, 99.0, 10, 1)
    high = make_order("B2", Side.BUY, 101.0, 10, 2)
    mid = make_order("B3", Side.BUY, 100.0, 10, 3)
    book.add(low)
    book.add(high)
    book.add(mid)

    assert book.best_bid() is high


def test_best_ask_is_lowest_price():
    book = OrderBook("ABC")
    high = make_order("A1", Side.SELL, 105.0, 10, 1)
    low = make_order("A2", Side.SELL, 101.0, 10, 2)
    mid = make_order("A3", Side.SELL, 103.0, 10, 3)
    book.add(high)
    book.add(low)
    book.add(mid)

    assert book.best_ask() is low


def test_multiple_price_levels_bids():
    book = OrderBook("ABC")
    for i, price in enumerate([100.0, 102.0, 101.0, 99.0]):
        book.add(make_order(f"B{i}", Side.BUY, price, 10, i))

    prices = [o.price for o in book.bids()]
    assert prices == [102.0, 101.0, 100.0, 99.0]


def test_multiple_price_levels_asks():
    book = OrderBook("ABC")
    for i, price in enumerate([105.0, 103.0, 104.0, 106.0]):
        book.add(make_order(f"A{i}", Side.SELL, price, 10, i))

    prices = [o.price for o in book.asks()]
    assert prices == [103.0, 104.0, 105.0, 106.0]


def test_price_time_tiebreak_bids_earlier_arrival_wins():
    book = OrderBook("ABC")
    first = make_order("B1", Side.BUY, 100.0, 10, arrival_sequence=1)
    second = make_order("B2", Side.BUY, 100.0, 10, arrival_sequence=2)
    # Insert out of order to make sure insertion order doesn't matter,
    # only arrival_sequence does.
    book.add(second)
    book.add(first)

    assert book.best_bid() is first
    assert [o.order_id for o in book.bids()] == ["B1", "B2"]


def test_price_time_tiebreak_asks_earlier_arrival_wins():
    book = OrderBook("ABC")
    first = make_order("A1", Side.SELL, 100.0, 10, arrival_sequence=5)
    second = make_order("A2", Side.SELL, 100.0, 10, arrival_sequence=6)
    book.add(second)
    book.add(first)

    assert book.best_ask() is first
    assert [o.order_id for o in book.asks()] == ["A1", "A2"]


def test_cancel_removes_order_and_returns_it():
    book = OrderBook("ABC")
    bid = make_order("B1", Side.BUY, 100.0, 10, 1)
    book.add(bid)

    cancelled = book.cancel("B1")

    assert cancelled is bid
    assert cancelled.status == OrderStatus.CANCELLED
    assert book.best_bid() is None
    assert book.bids() == []


def test_cancel_updates_best_bid_to_next_best():
    book = OrderBook("ABC")
    high = make_order("B1", Side.BUY, 101.0, 10, 1)
    low = make_order("B2", Side.BUY, 100.0, 10, 2)
    book.add(high)
    book.add(low)

    book.cancel("B1")

    assert book.best_bid() is low


def test_cancel_missing_id_returns_none():
    book = OrderBook("ABC")
    book.add(make_order("B1", Side.BUY, 100.0, 10, 1))

    assert book.cancel("does-not-exist") is None
    # existing order untouched
    assert book.best_bid() is not None


def test_remove_does_not_mark_cancelled():
    book = OrderBook("ABC")
    bid = make_order("B1", Side.BUY, 100.0, 10, 1)
    book.add(bid)

    removed = book.remove("B1")

    assert removed is bid
    assert removed.status == OrderStatus.OPEN  # unchanged by remove()
    assert book.best_bid() is None


def test_remove_missing_id_returns_none():
    book = OrderBook("ABC")
    assert book.remove("nope") is None


def test_repr_does_not_error_and_mentions_symbol():
    book = OrderBook("XYZ")
    book.add(make_order("B1", Side.BUY, 100.0, 10, 1, symbol="XYZ"))
    text = repr(book)
    assert "XYZ" in text
