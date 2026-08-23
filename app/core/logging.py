from __future__ import annotations

import json
import logging
import time
import uuid
from contextlib import contextmanager
from typing import Iterator


def configure_logging() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")


@contextmanager
def request_log_context(user_id: str, account_id: str, intent: str = "unknown") -> Iterator[str]:
    request_id = str(uuid.uuid4())
    started = time.perf_counter()
    try:
        yield request_id
    finally:
        logging.getLogger("parcelpilot.request").info(
            json.dumps(
                {
                    "request_id": request_id,
                    "user_id": user_id,
                    "account_id": account_id,
                    "intent": intent,
                    "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                    "success": True,
                }
            )
        )

