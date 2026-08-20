"""A single-symbol limit order book with price-time priority.

Data-structure choices (worth discussing in the workshop's low-latency
segment):

- We keep TWO heaps, one for bids and one for asks. A heap gives us O(log n)
  insert and O(log n) "pop the best order" while staying simple to read and
  reason about -- real exchanges often use much fancier structures (arrays
  of price-level buckets, intrusive linked lists, etc.) for lower latency,
  but a heap is the right teaching tool here.
- Python's `heapq` module only implements a MIN-heap. Asks want "lowest
  price first", which is a min-heap on price directly. Bids want "highest
  price first", so we push (-price, ...) to flip a min-heap into a
  max-heap.
- Ties at the same price are broken by `arrival_sequence` ascending (the
  order that arrived first has priority) -- so the heap key is always the
  tuple (price-for-ordering, arrival_sequence). Because arrival_sequence is
  unique and monotonically increasing, it also acts as a tiebreaker for
  Python's heap comparisons themselves (it never needs to compare Order
  objects directly).
- Cancelling/removing an order in the middle of a heap is expensive to do
  eagerly (heaps aren't designed for arbitrary-element removal). Instead we
  use "lazy deletion": we keep a dict of order_id -> Order as the source of
  truth, and when we pop from a heap we check whether that order is still
  live (present in the dict and still OPEN) before trusting it. Stale heap
  entries for removed orders are simply skipped and discarded.
"""

from typing import Optional
import heapq

from common.models import Order, OrderStatus, Side


class OrderBook:
    """Order book for exactly one symbol. Create one instance per symbol."""

    def __init__(self, symbol: str):
        self.symbol = symbol

        # Source of truth for "which orders are currently live in the book".
        # O(1) lookup by order_id, used by cancel()/remove() and by the lazy
        # heap-cleanup logic in best_bid()/best_ask().
        self._orders: dict[str, Order] = {}

        # Max-heap on price (via negated price), then min on arrival_sequence.
        # Entries: (-price, arrival_sequence, order_id)
        self._bid_heap: list[tuple[float, int, str]] = []

        # Min-heap on price, then min on arrival_sequence.
        # Entries: (price, arrival_sequence, order_id)
        self._ask_heap: list[tuple[float, int, str]] = []

    def add(self, order: Order) -> None:
        """Insert an order into the book, respecting price-time priority."""
        self._orders[order.order_id] = order
        if order.side == Side.BUY:
            heapq.heappush(
                self._bid_heap, (-order.price, order.arrival_sequence, order.order_id)
            )
        else:
            heapq.heappush(
                self._ask_heap, (order.price, order.arrival_sequence, order.order_id)
            )

    def cancel(self, order_id: str) -> Optional[Order]:
        """Remove an order by id, mark it CANCELLED, and return it.

        Returns None if no live order with that id exists in the book.
        The stale entry left behind in the heap is cleaned up lazily the
        next time best_bid()/best_ask() (or the internal peek helper) runs.
        """
        order = self._orders.pop(order_id, None)
        if order is None:
            return None
        order.status = OrderStatus.CANCELLED
        return order

    def remove(self, order_id: str) -> Optional[Order]:
        """Remove an order by id WITHOUT changing its status.

        Used by the matching engine, which sets status to FILLED itself
        after removing both sides of a trade.
        """
        return self._orders.pop(order_id, None)

    def best_bid(self) -> Optional[Order]:
        """Highest-price BUY order; ties broken by earliest arrival."""
        return self._peek_best(self._bid_heap)

    def best_ask(self) -> Optional[Order]:
        """Lowest-price SELL order; ties broken by earliest arrival."""
        return self._peek_best(self._ask_heap)

    def _peek_best(self, heap: list[tuple[float, int, str]]) -> Optional[Order]:
        """Pop stale (removed/cancelled) entries off the top of `heap` until
        we find one that's still live, and return that order without
        removing it from the heap (peek, not pop).
        """
        while heap:
            _, _, order_id = heap[0]
            order = self._orders.get(order_id)
            if order is not None and order.status == OrderStatus.OPEN:
                return order
            # Stale entry (was cancelled/removed) -- discard and keep looking.
            heapq.heappop(heap)
        return None

    def bids(self) -> list[Order]:
        """All live BUY orders, best (highest price, then earliest) first."""
        return self._live_orders_sorted(Side.BUY)

    def asks(self) -> list[Order]:
        """All live SELL orders, best (lowest price, then earliest) first."""
        return self._live_orders_sorted(Side.SELL)

    def _live_orders_sorted(self, side: Side) -> list[Order]:
        orders = [
            o for o in self._orders.values() if o.side == side and o.status == OrderStatus.OPEN
        ]
        # Always break ties by arrival_sequence ascending (earlier wins).
        # For bids we want highest price first, so negate the price; for
        # asks we want lowest price first, so sort on price directly.
        if side == Side.BUY:
            orders.sort(key=lambda o: (-o.price, o.arrival_sequence))
        else:
            orders.sort(key=lambda o: (o.price, o.arrival_sequence))
        return orders

    def __repr__(self) -> str:
        bid_strs = [f"{o.quantity}@{o.price}" for o in self.bids()]
        ask_strs = [f"{o.quantity}@{o.price}" for o in self.asks()]
        return f"OrderBook({self.symbol!r}, bids={bid_strs}, asks={ask_strs})"
