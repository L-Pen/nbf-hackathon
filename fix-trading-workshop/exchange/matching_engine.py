"""The matching algorithm: turns a crossed order book into Trades.

This is deliberately the simplest possible matching engine:

- Full fills only. If a 100-share BUY matches a 300-share SELL, we produce
  ONE trade for min(100, 300) = 100 shares and remove BOTH orders from the
  book entirely -- we do NOT keep the SELL order around with 200 shares
  remaining. Real exchanges support partial fills; we skip that bookkeeping
  here to keep the algorithm readable for a 30-minute workshop.
- Price-time priority determines the trade price: whichever of the two
  matched orders arrived first (lower arrival_sequence) is the "resting"
  order, and its price is used as the trade price. This mirrors how real
  matching engines work -- the order that was already sitting in the book
  sets the price; the newly arrived order "takes" that price.
"""

from exchange.order_book import OrderBook
from common.models import Trade, OrderStatus


def match(order_book: OrderBook) -> list[Trade]:
    """Repeatedly match the crossing best bid/ask on a single-symbol book.

    Loops while there is a best bid and best ask and best_bid.price >=
    best_ask.price (i.e. the book is "crossed"). Each iteration produces
    exactly one Trade and removes both matched orders from the book.

    Returns the list of Trades produced, in the order they occurred. Returns
    an empty list if the book was never crossed.
    """
    trades: list[Trade] = []

    while True:
        bid = order_book.best_bid()
        ask = order_book.best_ask()

        if bid is None or ask is None:
            break
        if bid.price < ask.price:
            break  # book is not crossed -- nothing left to match

        trade_quantity = min(bid.quantity, ask.quantity)

        # The resting order (the one that arrived first) sets the price.
        resting = bid if bid.arrival_sequence < ask.arrival_sequence else ask
        trade_price = resting.price

        bid.status = OrderStatus.FILLED
        ask.status = OrderStatus.FILLED
        order_book.remove(bid.order_id)
        order_book.remove(ask.order_id)

        trades.append(
            Trade(
                symbol=order_book.symbol,
                price=trade_price,
                quantity=trade_quantity,
                buy_order=bid,
                sell_order=ask,
            )
        )

    return trades
