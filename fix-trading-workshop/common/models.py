"""Core domain models shared by the exchange and FIX/networking layers.

These are deliberately plain dataclasses with no behavior attached: the
matching engine and order book operate ON these objects rather than the
objects operating on themselves. Keeping "data" and "logic" separate like
this makes the matching algorithm easy to read top-to-bottom (see
exchange/matching_engine.py) and easy to unit test in isolation.
"""

from enum import Enum
from dataclasses import dataclass, field


class Side(Enum):
    BUY = "BUY"
    SELL = "SELL"


class OrderStatus(Enum):
    OPEN = "OPEN"
    FILLED = "FILLED"
    CANCELLED = "CANCELLED"


@dataclass
class Order:
    order_id: str          # ClOrdID (FIX tag 11)
    client_id: str         # originating session's SenderCompID (for routing exec reports)
    symbol: str
    side: Side
    price: float
    quantity: int
    arrival_sequence: int = 0
    status: OrderStatus = OrderStatus.OPEN


@dataclass
class Trade:
    symbol: str
    price: float
    quantity: int
    buy_order: Order       # the BUY Order that matched
    sell_order: Order      # the SELL Order that matched
