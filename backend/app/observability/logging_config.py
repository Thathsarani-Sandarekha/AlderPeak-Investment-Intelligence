"""Structured stdout logs suitable for ECS awslogs; no prompts, secrets or evidence text."""
import json
import logging
import sys
from datetime import datetime, timezone

logger = logging.getLogger("alderpeak.pipeline")
logger.setLevel(logging.INFO)
if not logger.handlers:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(handler)
    logger.propagate = False


def log_event(event_type: str, **fields):
    permitted = {"run_id", "agent", "action", "elapsed_ms", "tokens", "llm_used",
                 "model_error", "execution_mode", "error_code", "review_version"}
    msg = {"timestamp": datetime.now(timezone.utc).isoformat(), "event": event_type,
           **{k: v for k, v in fields.items() if k in permitted}}
    logger.info(json.dumps(msg, ensure_ascii=True, default=str))
