"""Structured logging with automatic token redaction."""

from __future__ import annotations

import logging
import re
import sys

from utils.config import get_config

_TOKEN_PATTERNS = [
    re.compile(r"(gh[pousr]_[A-Za-z0-9_]{10,})"),
    re.compile(r"(github_pat_[A-Za-z0-9_]{10,})"),
    re.compile(r"(Bearer\s+)[A-Za-z0-9_\-\.]+", re.IGNORECASE),
    re.compile(r"(Basic\s+)[A-Za-z0-9+/=]{8,}", re.IGNORECASE),
    re.compile(r"(token\s+)[A-Za-z0-9_\-\.]+", re.IGNORECASE),
    re.compile(r"([?&](?:access_token|token)=)[^&\s]+", re.IGNORECASE),
]


class TokenRedactionFilter(logging.Filter):
    """Redact GitHub tokens and authorization headers from log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_secrets(record.msg)
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(
                    redact_secrets(a) if isinstance(a, str) else a for a in record.args
                )
            elif isinstance(record.args, dict):
                record.args = {
                    k: redact_secrets(v) if isinstance(v, str) else v
                    for k, v in record.args.items()
                }
        return True


def redact_secrets(text: str) -> str:
    """Replace any token-like substrings with a redacted placeholder."""
    sanitized = text
    for pattern in _TOKEN_PATTERNS:
        sanitized = pattern.sub(
            lambda m: f"{m.group(1)}***REDACTED***"
            if m.lastindex and m.group(1).lower().startswith(("bearer", "basic", "token", "?", "&"))
            else "***REDACTED***",
            sanitized,
        )
    return sanitized


def get_logger(name: str) -> logging.Logger:
    """Return a configured logger with token redaction enabled."""
    logger = logging.getLogger(name)
    if not logger.handlers:
        config = get_config()
        level = getattr(logging, config.log_level.upper(), logging.INFO)
        logger.setLevel(level)

        handler = logging.StreamHandler(sys.stdout)
        handler.setLevel(level)
        formatter = logging.Formatter(
            "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        handler.setFormatter(formatter)
        handler.addFilter(TokenRedactionFilter())
        logger.addHandler(handler)
        logger.propagate = False
    return logger
