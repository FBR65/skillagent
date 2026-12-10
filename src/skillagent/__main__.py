"""Allow `python -m skillagent`."""

from __future__ import annotations

from skillagent.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
