# Miniature FIX Trading Platform — Workshop

A small, authentic electronic trading platform you build in a 30-minute
hands-on workshop. It uses a **real FIX engine** (QuickFIX/Python, FIX.4.4) so
you see genuine FIX sessions, orders, cancels, and execution reports — but the
infrastructure (networking, sessions, order book, live market-data view) is
already written, so you spend your time on the two ideas that matter:

> **FIX message → parse → dispatch → order book → matching → execution report**

You run the whole thing **on your own laptop**: your own exchange *and* your
own client. Finish the two coding tasks and your system comes alive in front
of you — orders appear in a live order book, then start trading.

---

## What you implement

Just two functions. Everything else is provided.

| Task | File | Function | What it does |
|------|------|----------|--------------|
| **TODO #1** | [`exchange/dispatcher.py`](exchange/dispatcher.py) | `handle_message` | Read an inbound FIX message, decide its type, and drive the order book |
| **TODO #2** | [`exchange/matching_engine.py`](exchange/matching_engine.py) | `match` | Cross the best bid/ask and produce trades |

Each file opens with a detailed, self-contained guide.

### The system reveals itself in stages

Because the live order-book feed is part of the scaffold, you *watch* your code
come alive:

1. **Before you start** — submit an order; it does **not** appear in the book.
2. **After TODO #1** — your orders show up live in the book, with `NEW` acks.
3. **After TODO #2** — crossing orders trade; fills fire and matched orders
   vanish from the book.

---

## Quick start

Requires **Python 3.10+**.

```bash
# 1. from inside this folder (fix-trading-workshop/), create a venv + install
python3 -m venv .venv
source .venv/bin/activate         # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

> `quickfix` ships a prebuilt wheel on most platforms; on some systems it
> compiles from source and needs a C++ toolchain (Xcode CLT on macOS,
> `build-essential` on Debian/Ubuntu).

Open **two terminals** (both with the venv activated, both in this folder).

**Terminal 1 — your exchange:**

```bash
python -m exchange.main
```

**Terminal 2 — your client:**

```bash
python -m client.main
```

You'll get a live order-book view with a menu below it. Submit a buy and a
sell that cross and watch them trade. Everything trades a **single security
(AAPL)**, so you're never asked for a symbol — it keeps the order book simple
and everyone looking at the same book. You don't pick a client id either: the
client automatically grabs a free one.

> **Important:** always run from *inside* this `fix-trading-workshop/` folder —
> QuickFIX resolves the paths in the `.cfg` files relative to your current
> directory.

### Trading with the group (optional)

Everything above is fully local. To trade on a **shared** book with other
people, point your client at the instructor's machine instead of your own:

```bash
python -m client.main --host 10.0.0.42 --port 9000
```

That's it — no id to coordinate. Each client automatically claims a free slot
(the exchange supports up to **50 participants**), so nobody hits an "id
already in use" error. If you ever want a specific id you can still pass
`--client-id CLIENT_07`.

---

## Running as a prebuilt executable (no Python, no install)

For participants who'd rather not install Python and dependencies, the same
exchange and client ship as **standalone executables** — just download and run.

- **`fix-client`** — run it (optionally `--host <exchange-ip>`) and trade.
  Nothing to install, nothing to edit.
- **`fix-exchange`** — on first launch it creates a **`student/` folder next to
  itself** containing the two files you edit: `dispatcher.py` (TODO #1) and
  `matching_engine.py` (TODO #2). Edit those with any text editor and **re-run
  the executable** — your changes take effect immediately, no rebuild and no
  Python required. Same progressive reveal as the source version.

```
your-folder/
├── fix-exchange          run this
└── student/              created on first run
    ├── dispatcher.py     <-- edit TODO #1 here
    └── matching_engine.py<-- edit TODO #2 here
```

> **macOS:** the binaries are unsigned, so Gatekeeper blocks them on first
> launch. Right-click → Open (once), or clear the quarantine flag:
> `xattr -dr com.apple.quarantine fix-exchange fix-client`.

### Building the executables

Executables are OS-specific and built with `packaging/build.sh` on the target
OS (the machine needs Python with `quickfix` installed — it gets bundled in):

```bash
bash packaging/build.sh      # outputs dist/fix-exchange and dist/fix-client
```

Run it on macOS for the Mac binaries, on Windows (Git Bash) for the `.exe`s,
and on Linux for Linux binaries. Build the **participant** binaries from the
`nbf-workshop` branch so the seeded `student/` files are the blank exercise
(building from `nbf-workshop-solution` would seed the completed answers).

---

## The client screen

```
==================================================================
  MINI-FIX EXCHANGE    client: CLIENT_01    server: localhost:9000    [connected]
==================================================================

  ORDER BOOK  AAPL
  +----------------------------+----------------------------+
  |        BIDS (size @ px)    |        ASKS (px @ size)    |
  +----------------------------+----------------------------+
  |        100 @ 101.00        |        101.50 @ 75         |
  |        250 @ 100.50        |        102.00 @ 200        |
  +----------------------------+----------------------------+

  RECENT ACTIVITY
    SENT   BUY 100 AAPL @ 101.00  (CLIENT_01-1)
    NEW    CLIENT_01-1  (accepted into book)

  ------------------------------------------------------------
  1) Submit order      2) Cancel order      3) Exit
  Choice:
```

The book redraws live as snapshots arrive from the exchange. To cancel, you
only need your order's ClOrdID — the client remembers the rest.

---

## Project layout

```
fix-trading-workshop/
├── README.md
├── requirements.txt
├── docker-compose.yml        # optional: run the exchange in a container
├── Dockerfile
│
├── client/                   # the participant app (scaffold — no TODOs)
│   ├── main.py               #   entrypoint: --client-id / --host / --port
│   ├── cli.py                #   terminal menu (validated, crash-proof input)
│   └── fix_client.py         #   FIX client + live order-book rendering
│
├── exchange/                 # the venue
│   ├── main.py               #   entrypoint: python -m exchange.main
│   ├── acceptor.py           #   the FIX acceptor + live-book broadcast (scaffold)
│   ├── dispatcher.py         #   >>> TODO #1 <<<
│   ├── matching_engine.py    #   >>> TODO #2 <<<
│   ├── order_book.py         #   price-time-priority order book (scaffold)
│   ├── fix_parser.py         #   pull fields out of FIX messages (scaffold)
│   ├── execution_report.py   #   build/route 35=8 and 35=W messages (scaffold)
│   └── spec/FIX44.xml        #   the FIX 4.4 data dictionary
│
├── common/
│   ├── models.py             #   Order, Side, OrderStatus, Trade
│   └── messages.py           #   FIX tag constants + conversions
│
├── config/
│   ├── acceptor.cfg          #   exchange session settings (50 client sessions)
│   └── client.cfg.template   #   per-client session settings
│
└── tests/                    #   pytest suite (see below)
```

> **Where's the solution?** This is the **starter** branch — the two TODO
> functions are intentionally blank. The complete, working implementation
> lives on a **separate branch, `nbf-workshop-solution`**, so the answers
> aren't sitting next to the exercise. See "For the instructor" below.

---

## Running the tests

```bash
pytest -q
```

- `tests/test_order_book.py` and `tests/test_parser.py` pass out of the box
  (that code is scaffold).
- `tests/test_matching.py` **fails until you implement TODO #2** — use it to
  drive your work, then watch it go green.

### For the instructor

The complete solution is a **separate git branch**. To run a fully-working
exchange (for the shared group demo, or to debug a participant), check it out:

```bash
git checkout nbf-workshop-solution   # all tests pass, exchange fully working
python -m exchange.main
git checkout nbf-workshop             # back to the exercise
```

To see just the answers, diff the branches:

```bash
git diff nbf-workshop..nbf-workshop-solution -- exchange/dispatcher.py exchange/matching_engine.py
```

---

## How it fits together

```
 Client (your laptop)                 Exchange (your laptop)
 ─────────────────────                ──────────────────────
  menu / live book                     acceptor.py  (FIX sessions)
        │  35=D NewOrderSingle              │
        │  35=F OrderCancelRequest          ▼
        └───────────────────────►   dispatcher.handle_message   ← TODO #1
                                            │
                                            ▼
                                        order_book.add / cancel
                                            │
                                            ▼
                                     matching_engine.match       ← TODO #2
                                            │
        ◄───────────────────────────────────┤ 35=8 ExecutionReport
        │  live book (35=W snapshot) ◄───────┘ broadcast after every change
        ▼
   your terminal redraws
```

Ordering is deterministic: the **exchange** assigns a server-side
`arrival_sequence` to every order as it arrives (never trusting a client
clock), which gives price-time priority its "time" component.

---

## Built to survive a live demo

The scaffold is hardened so a room full of people mashing keys can't break it:

- Every client prompt validates its input and re-asks — bad prices, empty
  fields, or unknown menu keys never crash the client.
- The exchange wraps your `handle_message` (TODO #1) in a guard: even an
  unfinished or buggy implementation, or a malformed/unexpected message, is
  logged and skipped — **the venue stays up and keeps serving everyone.**
- Cancelling an unknown order, or trading before you've connected, produces a
  friendly message rather than a stack trace.

---

## Talking points: what a real low-latency venue does differently

This is intentionally simple. Use it to discuss what production changes:

- Why a **single-threaded event loop** (no locks, deterministic replay)?
- Why assign **ordering at the server**, not from client timestamps?
- Order-book data structures: heaps here vs. array-of-price-levels / intrusive
  lists for cache-friendliness and O(1) top-of-book.
- Where **serialization/parsing** cost comes from, and why it's on the hot path.
- Partial fills, market/stop orders, risk checks — all omitted here.
- Why the matching core might be **C++/Rust/Java**, not Python.
- Measuring **throughput vs. latency**, and p50/p99/p99.9.

> Low latency isn't one fast function — it's minimizing the *whole* path from
> network message → parse → state mutation → match → response.
