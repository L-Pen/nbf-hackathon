"""The matching algorithm: turns a crossed order book into Trades.

============================================================================
  WORKSHOP TODO #2  --  THE MATCHING ENGINE
============================================================================
This is the core trading-engine challenge. Implement `match()` below so that
crossing orders trade with each other.

You have a single-symbol OrderBook with these methods already written for you
(see exchange/order_book.py):

    order_book.best_bid()   -> the highest-priced BUY Order  (or None)
    order_book.best_ask()   -> the lowest-priced SELL Order  (or None)
    order_book.remove(id)   -> remove an order from the book by its order_id
    order_book.symbol       -> the symbol this book is for (e.g. "AAPL")

An Order has: .order_id .price .quantity .arrival_sequence .status
A Trade is created as:
    Trade(symbol=..., price=..., quantity=..., buy_order=..., sell_order=...)

RULES for this workshop (kept deliberately simple):
  * The book is "crossed" (a trade is possible) when  best_bid.price >= best_ask.price.
  * FULL FILLS ONLY: when two orders match, remove BOTH from the book
    completely and mark them OrderStatus.FILLED. (Don't worry about leftover
    quantity if their sizes differ -- just report min(bid.qty, ask.qty) as
    the traded quantity.)
  * PRICE comes from the "resting" order -- whichever of the two was in the
    book first, i.e. the one with the LOWER arrival_sequence.
  * Keep matching in a loop: one incoming order might cross several resting
    orders, so re-check best_bid/best_ask after every trade until the book
    is no longer crossed.

Return a list of the Trades you created (empty list if nothing crossed).

Tip: run `pytest tests/test_matching.py` to check your work.
============================================================================
"""

from exchange.order_book import OrderBook
from common.models import Trade, OrderStatus


def match(order_book: OrderBook) -> list[Trade]:
    """Match crossing orders on a single-symbol book. See TODO #2 above."""
    trades: list[Trade] = []

    # TODO #2: implement the matching loop described above.
    #
    # Pseudocode to get you started:
    #   while True:
    #       bid = order_book.best_bid()
    #       ask = order_book.best_ask()
    #       if bid is None or ask is None:      # one side is empty
    #           break
    #       if bid.price < ask.price:           # not crossed -> done
    #           break
    #       # ... compute trade_quantity and trade_price ...
    #       # ... mark both FILLED, remove both from the book ...
    #       # ... append a Trade(...) to `trades` ...

    return trades
