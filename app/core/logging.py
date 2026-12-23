# app/core/logging.py
import logging
import sys

import structlog

from app.core.enums import LogFormat, LogLevel


def setup_logging(level: LogLevel, log_format: LogFormat) -> None:
    """Send every log line to one place, in one format."""
    # Libraries (openai, httpx, ...) only report warnings and errors
    logging.basicConfig(level=logging.WARNING, stream=sys.stderr)

    # Our own code: every line is an event name plus named fields
    if log_format == LogFormat.JSON:
        # an error's traceback becomes one text field inside the JSON object
        renderers = [structlog.processors.format_exc_info, structlog.processors.JSONRenderer()]
    else:
        renderers = [structlog.dev.ConsoleRenderer()]

    structlog.configure(
        processors=[
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            *renderers,
        ],
        wrapper_class=structlog.make_filtering_bound_logger(level),
        logger_factory=structlog.PrintLoggerFactory(sys.stderr),
    )
