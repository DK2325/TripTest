"""Framework logger.

Handlers are left to pytest: captured log lines are shown for failing tests, and
`pytest -o log_cli=true` streams them live. The level is set in pyproject (log_level).
"""

import logging


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(f"triptest.{name}")
