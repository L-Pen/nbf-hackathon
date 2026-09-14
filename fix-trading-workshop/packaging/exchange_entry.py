"""PyInstaller entry point for the exchange executable.

Kept as a tiny shim (PyInstaller freezes a script, not a `-m` module). All the
real logic -- including loading the editable student/ TODO files when frozen --
lives in exchange/main.py.
"""

from exchange.main import main

if __name__ == "__main__":
    main()
