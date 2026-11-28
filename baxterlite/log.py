"""Logging set-up shared by all scripts.

Log messages go to stderr so that stdout stays usable for tabular output.
"""

import logging
import sys

_FORMAT = "{levelname}: {message}"


def get_logger(name: str, verbose: bool) -> logging.Logger:
    """Return a logger writing to stderr, at DEBUG level if `verbose`, otherwise INFO."""
    logger = logging.getLogger(name)
    logger.setLevel(logging.DEBUG if verbose else logging.INFO)
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(logging.Formatter(_FORMAT, style="{"))
        logger.addHandler(handler)
    logger.propagate = False
    return logger
