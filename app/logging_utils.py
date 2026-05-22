from __future__ import annotations

import json
import logging
import time
import uuid
from typing import Any

from app.config import settings


_logger = logging.getLogger("scrape_pipeline")


def get_logger() -> logging.Logger:
    if not _logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(message)s"))
        _logger.addHandler(handler)
        _logger.propagate = False

    level_name = str(settings.log_level or "INFO").upper().strip()
    level = getattr(logging, level_name, logging.INFO)
    _logger.setLevel(level)
    return _logger


def new_pipeline_run_id() -> str:
    return uuid.uuid4().hex[:12]


def is_pipeline_debug_enabled() -> bool:
    return bool(settings.pipeline_debug)


def get_debug_sample_limit() -> int:
    try:
        value = int(settings.pipeline_debug_sample_limit or 5)
    except Exception:
        value = 5
    return max(1, value)


def _emit(payload: dict[str, Any]) -> None:
    get_logger().info(json.dumps(payload, ensure_ascii=False))


def log_debug_probe(event: str, **extra: Any) -> None:
    if not is_pipeline_debug_enabled():
        return

    _emit(
        {
            "event": event,
            "debug": True,
            **extra,
        }
    )


def log_stage_start(pipeline_run_id: str, stage: str, **extra: Any) -> float:
    started_at = time.perf_counter()
    _emit(
        {
            "event": "pipeline_stage_started",
            "pipeline_run_id": pipeline_run_id,
            "stage": stage,
            **extra,
        }
    )
    return started_at


def log_stage_done(pipeline_run_id: str, stage: str, started_at: float, **extra: Any) -> None:
    duration_ms = round((time.perf_counter() - started_at) * 1000, 2)
    _emit(
        {
            "event": "pipeline_stage_completed",
            "pipeline_run_id": pipeline_run_id,
            "stage": stage,
            "duration_ms": duration_ms,
            **extra,
        }
    )


def classify_error_type(stage: str, message: str, runtime_mode: str | None = None) -> str:
    text = (message or "").lower()

    if "playwright" in text or "render" in text or runtime_mode == "browser":
        return "browser_error"
    if "graphql" in text or "json" in text or "api" in text:
        return "api_error"
    if "fetch" in text or "timeout" in text or "status " in text or "failed to fetch" in text:
        return "fetch_error"
    if "parse" in text or "selector" in text or "extract" in text:
        return "parse_error"
    if "quality" in text or "validation" in text or stage == "clean":
        return "validation_error" if stage != "clean" else "clean_error"
    if stage == "evaluate":
        return "probe_error"
    if stage == "explore":
        return "explore_error"
    if stage == "build":
        return "build_error"
    if stage == "api_enrich":
        return "api_enrich_error"
    if stage == "strategy_validate":
        return "strategy_error"
    if stage == "save_pipeline_run":
        return "db_error"
    if stage == "export":
        return "export_error"
    return "unknown_error"


def log_pipeline_error(
    pipeline_run_id: str,
    stage: str,
    message: str,
    *,
    runtime_mode: str | None = None,
    **extra: Any,
) -> None:
    _emit(
        {
            "event": "pipeline_error",
            "pipeline_run_id": pipeline_run_id,
            "stage": stage,
            "error_type": classify_error_type(stage, message, runtime_mode=runtime_mode),
            "runtime_mode": runtime_mode,
            "message": message,
            **extra,
        }
    )


def log_pipeline_event(event: str, pipeline_run_id: str, **extra: Any) -> None:
    _emit({"event": event, "pipeline_run_id": pipeline_run_id, **extra})