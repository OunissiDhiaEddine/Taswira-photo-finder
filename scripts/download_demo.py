#!/usr/bin/env python
"""Download ~50 free-licence demo photos into demo_photos/ (see taswira/demo.py)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from taswira.demo import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
