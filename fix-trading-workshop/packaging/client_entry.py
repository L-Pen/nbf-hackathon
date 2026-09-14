"""PyInstaller entry point for the client executable.

Tiny shim (PyInstaller freezes a script, not a `-m` module); the real logic
lives in client/main.py.
"""

from client.main import main

if __name__ == "__main__":
    main()
