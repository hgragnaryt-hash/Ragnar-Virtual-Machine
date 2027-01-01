from __future__ import annotations
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
from .paths import ensure_dir


def setup_logger(log_dir: Path, name: str = "rvm") -> logging.Logger:
    ensure_dir(log_dir)
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger
    logger.setLevel(logging.DEBUG)

    fmt = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    file_handler = RotatingFileHandler(
        log_dir / "rvm.log", maxBytes=2 * 1024 * 1024, backupCount=5, encoding="utf-8"
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(fmt)

    console = logging.StreamHandler()
    console.setLevel(logging.INFO)
    console.setFormatter(fmt)

    logger.addHandler(file_handler)
    logger.addHandler(console)
    return logger


def get_logger(name: str = "rvm") -> logging.Logger:
    return logging.getLogger(name)
