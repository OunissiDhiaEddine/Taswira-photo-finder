"""Console + rotating file logging shared by the CLI and the app."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler

from .config import LOG_DIR

_FORMAT = "%(asctime)s %(levelname)-7s %(name)s: %(message)s"


def get_logger(name: str = "taswira") -> logging.Logger:
    root = logging.getLogger("taswira")
    if not root.handlers:
        root.setLevel(logging.INFO)
        console = logging.StreamHandler()
        console.setFormatter(logging.Formatter(_FORMAT, "%H:%M:%S"))
        root.addHandler(console)
        try:
            LOG_DIR.mkdir(parents=True, exist_ok=True)
            file = RotatingFileHandler(
                LOG_DIR / "taswira.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8"
            )
            file.setFormatter(logging.Formatter(_FORMAT))
            root.addHandler(file)
        except OSError:
            pass
        root.propagate = False
    return logging.getLogger(name)
