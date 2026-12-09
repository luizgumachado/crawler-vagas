#!/usr/bin/env python3
from __future__ import annotations

import sys
from pathlib import Path

CRAWLER_ROOT = Path(__file__).resolve().parent
if str(CRAWLER_ROOT) not in sys.path:
    sys.path.insert(0, str(CRAWLER_ROOT))

from src.main import main  # noqa: E402

if __name__ == "__main__":
    main()
