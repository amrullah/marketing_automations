"""App logging. uvicorn only configures its own loggers, so ours need a handler or messages vanish."""

import logging
import os

_FORMAT = "%(asctime)s %(levelname)-7s %(name)s: %(message)s"


def setup_logging() -> None:
    """Attach one stderr handler to the app's logger tree. Idempotent. LOG_LEVEL (default INFO) controls verbosity."""
    logger = logging.getLogger("marketing_automations")
    if any(getattr(h, "_ma_handler", False) for h in logger.handlers):
        return
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter(_FORMAT))
    handler._ma_handler = True  # type: ignore[attr-defined]
    logger.addHandler(handler)
    logger.setLevel(os.environ.get("LOG_LEVEL", "INFO").upper())
    logger.propagate = False  # avoid duplicate lines if the root logger is configured too
