"""FIX tag constants and small domain<->FIX conversion helpers.

This module is deliberately dumb: it holds no networking code and knows
nothing about quickfix.Application, sessions, or sockets. It just centralizes
"what tag number means what" and "how do our domain enums map to the FIX
wire values" so that exchange/fix_parser.py, exchange/execution_report.py,
and client/fix_client.py all agree on the same constants instead of each
hard-coding magic numbers/strings.

FIX.4.4 tag numbers used by this workshop (see FIX44.xml for the full spec):
"""

from common.models import Side

# --- FIX tag numbers (subset used by this workshop) ------------------------

# Header
TAG_MSG_TYPE = 35            # 35=D NewOrderSingle, 35=F OrderCancelRequest, 35=8 ExecutionReport
TAG_SENDER_COMP_ID = 49
TAG_TARGET_COMP_ID = 56

# NewOrderSingle (35=D) / shared order fields
TAG_CL_ORD_ID = 11
TAG_SYMBOL = 55
TAG_SIDE = 54
TAG_ORDER_QTY = 38
TAG_PRICE = 44
TAG_ORD_TYPE = 40
TAG_TRANSACT_TIME = 60
TAG_HANDL_INST = 21

# OrderCancelRequest (35=F)
TAG_ORIG_CL_ORD_ID = 41

# ExecutionReport (35=8)
TAG_ORDER_ID = 37
TAG_EXEC_ID = 17
TAG_EXEC_TYPE = 150
TAG_ORD_STATUS = 39
TAG_LEAVES_QTY = 151
TAG_CUM_QTY = 14
TAG_AVG_PX = 6
TAG_LAST_QTY = 32
TAG_LAST_PX = 31

# MarketDataSnapshotFullRefresh (35=W)
TAG_MD_REQ_ID = 262
TAG_NO_MD_ENTRIES = 268
TAG_MD_ENTRY_TYPE = 269
TAG_MD_ENTRY_PX = 270
TAG_MD_ENTRY_SIZE = 271

# --- MsgType (35) values -----------------------------------------------------

MSG_TYPE_NEW_ORDER_SINGLE = "D"
MSG_TYPE_ORDER_CANCEL_REQUEST = "F"
MSG_TYPE_EXECUTION_REPORT = "8"
MSG_TYPE_MARKET_DATA_SNAPSHOT_FULL_REFRESH = "W"

# --- Side (54) values --------------------------------------------------------

FIX_SIDE_BUY = "1"
FIX_SIDE_SELL = "2"

# --- OrdType (40) values ------------------------------------------------------

FIX_ORD_TYPE_LIMIT = "2"

# --- HandlInst (21) values ----------------------------------------------------

FIX_HANDL_INST_AUTOMATED_NO_INTERVENTION = "1"

# --- ExecType (150) / OrdStatus (39) values -----------------------------------
# We only use a handful of the full FIX execution-type vocabulary in this
# workshop: acknowledging a new order, filling it, and cancelling it.

FIX_EXEC_TYPE_NEW = "0"
FIX_EXEC_TYPE_CANCELED = "4"
FIX_EXEC_TYPE_TRADE = "F"

FIX_ORD_STATUS_NEW = "0"
FIX_ORD_STATUS_CANCELED = "4"
FIX_ORD_STATUS_FILLED = "2"

# --- MDEntryType (269) values --------------------------------------------------

FIX_MD_ENTRY_TYPE_BID = "0"
FIX_MD_ENTRY_TYPE_OFFER = "1"

# MDReqID(262) is not required by the FIX44 dictionary for an unsolicited
# MarketDataSnapshotFullRefresh, but a constant dummy value is harmless to
# include and keeps stricter FIX engines happy -- this workshop exchange
# broadcasts snapshots unprompted (no participant ever sends a
# MarketDataRequest), so there's no real request id to echo back.
MD_REQ_ID_BOOK_SNAPSHOT = "BOOK"


# --- Workshop configuration --------------------------------------------------
# The workshop trades a SINGLE security so the order book stays simple and
# everyone is looking at the same book. The client always sends this symbol;
# change it here if you want a different ticker.
WORKSHOP_SYMBOL = "AAPL"


def side_to_fix(side: Side) -> str:
    """Convert our domain Side enum to the FIX(54) wire value."""
    return FIX_SIDE_BUY if side == Side.BUY else FIX_SIDE_SELL


def fix_to_side(value: str) -> Side:
    """Convert a FIX(54) wire value back to our domain Side enum."""
    if value == FIX_SIDE_BUY:
        return Side.BUY
    if value == FIX_SIDE_SELL:
        return Side.SELL
    raise ValueError(f"Unrecognized FIX Side(54) value: {value!r}")


def generate_cl_ord_id(client_id: str, sequence: int) -> str:
    """Build a unique ClOrdID(11) for an outgoing order/cancel from a client.

    Kept trivially simple for the workshop: "<client_id>-<n>" where n is a
    per-client counter the client increments for every order/cancel it sends.
    """
    return f"{client_id}-{sequence}"


def generate_exec_id(sequence: int) -> str:
    """Build a unique ExecID(17) for an outgoing ExecutionReport from the exchange."""
    return f"EXEC-{sequence}"
