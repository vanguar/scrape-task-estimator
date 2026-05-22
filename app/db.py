from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


DB_PATH = Path("data")
DB_FILE = DB_PATH / "evaluations.db"


def get_connection() -> sqlite3.Connection:
    DB_PATH.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn


def ensure_column_exists_with_conn(
    conn: sqlite3.Connection,
    table_name: str,
    column_name: str,
    column_definition: str,
) -> None:
    rows = conn.execute(f"PRAGMA table_info({table_name})").fetchall()
    existing_columns = {row["name"] for row in rows}
    if column_name not in existing_columns:
        conn.execute(
            f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_definition}"
        )


def init_db() -> None:
    conn = get_connection()
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS evaluations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                request_json TEXT NOT NULL,
                report_json TEXT NOT NULL,
                task_summary TEXT NOT NULL,
                task_type TEXT NOT NULL,
                complexity_level TEXT NOT NULL,
                complexity_score INTEGER NOT NULL,
                bid_recommendation TEXT NOT NULL,
                price_min INTEGER NOT NULL,
                price_max INTEGER NOT NULL
            )
            """
        )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS pipeline_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                request_json TEXT NOT NULL,
                task_type TEXT NOT NULL,
                exploration_summary TEXT NOT NULL,
                build_summary TEXT NOT NULL,
                runner_status TEXT NOT NULL,
                cleaner_status TEXT NOT NULL,
                quality_report_json TEXT NOT NULL,
                export_format TEXT NOT NULL,
                export_filename TEXT NOT NULL,
                export_file_path TEXT NOT NULL
            )
            """
        )

        for column_name, column_definition in [
            ("strategy_decision_json", "TEXT"),
            ("self_healing_summary_json", "TEXT"),
            ("final_runtime_mode", "TEXT"),
            ("output_records", "INTEGER NOT NULL DEFAULT 0"),
            ("pages_fetched", "INTEGER NOT NULL DEFAULT 0"),
            ("listing_pages_processed", "INTEGER NOT NULL DEFAULT 0"),
            ("detail_pages_processed", "INTEGER NOT NULL DEFAULT 0"),
            ("warnings_count", "INTEGER NOT NULL DEFAULT 0"),
            ("errors_count", "INTEGER NOT NULL DEFAULT 0"),
            ("adaptive_switch_used", "INTEGER NOT NULL DEFAULT 0"),
            ("stage_timings_json", "TEXT"),
            ("diagnostics_notes_json", "TEXT"),
        ]:
            ensure_column_exists_with_conn(conn, "pipeline_runs", column_name, column_definition)

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS domain_config_memory (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                domain TEXT NOT NULL,
                site_type TEXT NOT NULL,
                runtime_mode TEXT NOT NULL,
                traversal_mode TEXT NOT NULL,
                pagination_mode TEXT NOT NULL,
                config_json TEXT NOT NULL,
                notes_json TEXT NOT NULL,
                success_count INTEGER NOT NULL DEFAULT 1,
                last_success_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(domain, site_type)
            )
            """
        )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS domain_failure_memory (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                domain TEXT NOT NULL,
                site_type TEXT NOT NULL,
                failure_kind TEXT NOT NULL,
                runtime_mode TEXT NOT NULL,
                traversal_mode TEXT NOT NULL,
                signals_json TEXT NOT NULL,
                sample_urls_json TEXT NOT NULL,
                notes_json TEXT NOT NULL,
                fail_count INTEGER NOT NULL DEFAULT 1,
                last_failure_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(domain, site_type, failure_kind)
            )
            """
        )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS recovery_artifacts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                pipeline_run_id TEXT NOT NULL,
                run_id INTEGER,
                domain TEXT NOT NULL,
                failure_kind TEXT NOT NULL,
                runtime_mode TEXT,
                traversal_mode TEXT,
                failing_html_sample TEXT,
                working_config_snapshot TEXT,
                signals_json TEXT NOT NULL DEFAULT '[]',
                notes_json TEXT NOT NULL DEFAULT '[]'
            )
            """
        )

        for column_name, column_definition in [
            ("run_id", "INTEGER"),
            ("runtime_mode", "TEXT"),
            ("traversal_mode", "TEXT"),
            ("failing_html_sample", "TEXT"),
            ("working_config_snapshot", "TEXT"),
            ("signals_json", "TEXT NOT NULL DEFAULT '[]'"),
            ("notes_json", "TEXT NOT NULL DEFAULT '[]'"),
        ]:
            ensure_column_exists_with_conn(
                conn,
                "recovery_artifacts",
                column_name,
                column_definition,
            )

        conn.commit()
    finally:
        conn.close()


def save_evaluation(request_data: dict[str, Any], report_data: dict[str, Any]) -> int:
    conn = get_connection()
    try:
        cursor = conn.execute(
            """
            INSERT INTO evaluations (
                request_json,
                report_json,
                task_summary,
                task_type,
                complexity_level,
                complexity_score,
                bid_recommendation,
                price_min,
                price_max
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                json.dumps(request_data, ensure_ascii=False),
                json.dumps(report_data, ensure_ascii=False),
                report_data["task_summary"],
                report_data["task_analysis"]["task_type"],
                report_data["complexity"]["level"],
                report_data["complexity"]["score"],
                report_data["task_analysis"]["bid_recommendation"],
                report_data["price_estimate"]["fixed_price_min"],
                report_data["price_estimate"]["fixed_price_max"],
            ),
        )
        conn.commit()
        return int(cursor.lastrowid)
    finally:
        conn.close()


def save_pipeline_run(
    request_data: dict[str, Any],
    task_type: str,
    exploration_summary: str,
    build_summary: str,
    runner_status: str,
    cleaner_status: str,
    quality_report: dict[str, Any],
    export_format: str,
    export_filename: str,
    export_file_path: str,
    strategy_decision: dict[str, Any] | None = None,
    self_healing_summary: dict[str, Any] | None = None,
    final_runtime_mode: str | None = None,
    output_records: int = 0,
    pages_fetched: int = 0,
    listing_pages_processed: int = 0,
    detail_pages_processed: int = 0,
    warnings_count: int = 0,
    errors_count: int = 0,
    adaptive_switch_used: bool = False,
    stage_timings: dict[str, Any] | None = None,
    diagnostics_notes: list[str] | None = None,
) -> int:
    conn = get_connection()
    try:
        cursor = conn.execute(
            """
            INSERT INTO pipeline_runs (
                request_json,
                task_type,
                exploration_summary,
                build_summary,
                runner_status,
                cleaner_status,
                quality_report_json,
                export_format,
                export_filename,
                export_file_path,
                strategy_decision_json,
                self_healing_summary_json,
                final_runtime_mode,
                output_records,
                pages_fetched,
                listing_pages_processed,
                detail_pages_processed,
                warnings_count,
                errors_count,
                adaptive_switch_used,
                stage_timings_json,
                diagnostics_notes_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                json.dumps(request_data, ensure_ascii=False),
                task_type,
                exploration_summary,
                build_summary,
                runner_status,
                cleaner_status,
                json.dumps(quality_report, ensure_ascii=False),
                export_format,
                export_filename,
                export_file_path,
                json.dumps(strategy_decision, ensure_ascii=False) if strategy_decision is not None else None,
                json.dumps(self_healing_summary, ensure_ascii=False) if self_healing_summary is not None else None,
                final_runtime_mode,
                int(output_records or 0),
                int(pages_fetched or 0),
                int(listing_pages_processed or 0),
                int(detail_pages_processed or 0),
                int(warnings_count or 0),
                int(errors_count or 0),
                1 if adaptive_switch_used else 0,
                json.dumps(stage_timings, ensure_ascii=False) if stage_timings is not None else None,
                json.dumps(diagnostics_notes or [], ensure_ascii=False),
            ),
        )
        conn.commit()
        return int(cursor.lastrowid)
    finally:
        conn.close()
        
def save_recovery_artifact(
    pipeline_run_id: str,
    domain: str,
    failure_kind: str,
    run_id: int | None = None,
    runtime_mode: str | None = None,
    traversal_mode: str | None = None,
    failing_html_sample: str | None = None,
    working_config_snapshot: dict[str, Any] | None = None,
    signals: list[str] | None = None,
    notes: list[str] | None = None,
) -> int:
    normalized_domain = str(domain or "").strip().lower() or "unknown"

    conn = get_connection()
    try:
        cursor = conn.execute(
            """
            INSERT INTO recovery_artifacts (
                pipeline_run_id,
                run_id,
                domain,
                failure_kind,
                runtime_mode,
                traversal_mode,
                failing_html_sample,
                working_config_snapshot,
                signals_json,
                notes_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                pipeline_run_id,
                run_id,
                normalized_domain,
                failure_kind,
                runtime_mode,
                traversal_mode,
                failing_html_sample[:2000] if failing_html_sample else None,
                json.dumps(working_config_snapshot, ensure_ascii=False) if working_config_snapshot else None,
                json.dumps(signals or [], ensure_ascii=False),
                json.dumps(notes or [], ensure_ascii=False),
            ),
        )
        conn.commit()
        return int(cursor.lastrowid)
    finally:
        conn.close()


def fetch_recovery_artifacts_for_run_id(run_id: int) -> list[dict[str, Any]]:
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT
                id,
                recorded_at,
                pipeline_run_id,
                domain,
                failure_kind,
                runtime_mode,
                traversal_mode,
                failing_html_sample,
                working_config_snapshot,
                signals_json,
                notes_json
            FROM recovery_artifacts
            WHERE run_id = ?
            ORDER BY id DESC
            """,
            (run_id,),
        ).fetchall()

        return [
            {
                "id": int(row["id"]),
                "recorded_at": row["recorded_at"],
                "pipeline_run_id": row["pipeline_run_id"],
                "domain": row["domain"],
                "failure_kind": row["failure_kind"],
                "runtime_mode": row["runtime_mode"],
                "traversal_mode": row["traversal_mode"],
                "has_html_sample": row["failing_html_sample"] is not None,
                "has_config_snapshot": row["working_config_snapshot"] is not None,
                "signals": json.loads(row["signals_json"]) if row["signals_json"] else [],
                "notes": json.loads(row["notes_json"]) if row["notes_json"] else [],
            }
            for row in rows
        ]
    finally:
        conn.close()


def fetch_recovery_artifacts_for_pipeline_run_id(pipeline_run_id: str) -> list[dict[str, Any]]:
    normalized_pipeline_run_id = str(pipeline_run_id or "").strip()
    if not normalized_pipeline_run_id:
        return []

    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT
                id,
                recorded_at,
                pipeline_run_id,
                run_id,
                domain,
                failure_kind,
                runtime_mode,
                traversal_mode,
                failing_html_sample,
                working_config_snapshot,
                signals_json,
                notes_json
            FROM recovery_artifacts
            WHERE pipeline_run_id = ?
            ORDER BY id DESC
            """,
            (normalized_pipeline_run_id,),
        ).fetchall()

        return [
            {
                "id": int(row["id"]),
                "recorded_at": row["recorded_at"],
                "pipeline_run_id": row["pipeline_run_id"],
                "run_id": int(row["run_id"]) if row["run_id"] is not None else None,
                "domain": row["domain"],
                "failure_kind": row["failure_kind"],
                "runtime_mode": row["runtime_mode"],
                "traversal_mode": row["traversal_mode"],
                "has_html_sample": row["failing_html_sample"] is not None,
                "has_config_snapshot": row["working_config_snapshot"] is not None,
                "signals": json.loads(row["signals_json"]) if row["signals_json"] else [],
                "notes": json.loads(row["notes_json"]) if row["notes_json"] else [],
            }
            for row in rows
        ]
    finally:
        conn.close()       

def fetch_history(limit: int = 20) -> list[dict[str, Any]]:
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT
                id,
                created_at,
                task_summary,
                task_type,
                complexity_level,
                complexity_score,
                bid_recommendation,
                price_min,
                price_max
            FROM evaluations
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

        return [
            {
                "id": int(row["id"]),
                "created_at": row["created_at"],
                "task_summary": row["task_summary"],
                "task_type": row["task_type"],
                "complexity_level": row["complexity_level"],
                "complexity_score": int(row["complexity_score"]),
                "bid_recommendation": row["bid_recommendation"],
                "price_min": int(row["price_min"]),
                "price_max": int(row["price_max"]),
            }
            for row in rows
        ]
    finally:
        conn.close()


def fetch_evaluation_by_id(evaluation_id: int) -> dict[str, Any] | None:
    conn = get_connection()
    try:
        row = conn.execute(
            """
            SELECT
                id,
                created_at,
                request_json,
                report_json
            FROM evaluations
            WHERE id = ?
            """,
            (evaluation_id,),
        ).fetchone()

        if row is None:
            return None

        return {
            "id": int(row["id"]),
            "created_at": row["created_at"],
            "request": json.loads(row["request_json"]),
            "report": json.loads(row["report_json"]),
        }
    finally:
        conn.close()

def _extract_primary_target(request_data: dict[str, Any] | None) -> str | None:
    if not isinstance(request_data, dict):
        return None

    targets = request_data.get("targets")
    if not isinstance(targets, list):
        return None

    for raw in targets:
        value = str(raw or "").strip()
        if value:
            return value

    return None


def _extract_primary_domain(target: str | None) -> str | None:
    value = str(target or "").strip()
    if not value:
        return None

    parsed = urlparse(value)
    domain = (parsed.netloc or parsed.path or value).strip().lower()
    return domain or None        


def fetch_pipeline_history(limit: int = 20) -> list[dict[str, Any]]:
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT
                id,
                created_at,
                request_json,
                task_type,
                final_runtime_mode,
                runner_status,
                cleaner_status,
                output_records,
                pages_fetched,
                listing_pages_processed,
                detail_pages_processed,
                warnings_count,
                errors_count,
                adaptive_switch_used,
                export_format,
                export_filename,
                diagnostics_notes_json
            FROM pipeline_runs
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

        items: list[dict[str, Any]] = []

        for row in rows:
            request_data = json.loads(row["request_json"]) if row["request_json"] else {}
            diagnostics_notes = json.loads(row["diagnostics_notes_json"]) if row["diagnostics_notes_json"] else []

            primary_target = _extract_primary_target(request_data)
            primary_domain = _extract_primary_domain(primary_target)

            budget_note = None
            for note in diagnostics_notes:
                note_str = str(note)
                if note_str.startswith("Budget hits:"):
                    budget_note = note_str
                    break

            has_budget_hit = bool(budget_note and "hit(" in budget_note)
            has_api_promotion = any(
                str(note).startswith("API discovery promoted")
                for note in diagnostics_notes
            )

            budget_hit_summary = None
            if budget_note:
                budget_hit_summary = budget_note.removeprefix("Budget hits: ").strip()

            items.append(
                {
                    "id": int(row["id"]),
                    "created_at": row["created_at"],
                    "task_type": row["task_type"],
                    "final_runtime_mode": row["final_runtime_mode"],
                    "runner_status": row["runner_status"],
                    "cleaner_status": row["cleaner_status"],
                    "output_records": int(row["output_records"] or 0),
                    "pages_fetched": int(row["pages_fetched"] or 0),
                    "listing_pages_processed": int(row["listing_pages_processed"] or 0),
                    "detail_pages_processed": int(row["detail_pages_processed"] or 0),
                    "warnings_count": int(row["warnings_count"] or 0),
                    "errors_count": int(row["errors_count"] or 0),
                    "adaptive_switch_used": bool(row["adaptive_switch_used"]),
                    "export_format": row["export_format"],
                    "export_filename": row["export_filename"],
                    "diagnostics_count": len(diagnostics_notes),
                    "has_budget_hit": has_budget_hit,
                    "has_api_promotion": has_api_promotion,
                    "budget_hit_summary": budget_hit_summary,
                    "primary_target": primary_target,
                    "primary_domain": primary_domain,
                }
            )

        return items
    finally:
        conn.close()


def fetch_pipeline_run_by_id(run_id: int) -> dict[str, Any] | None:
    conn = get_connection()
    try:
        row = conn.execute(
            """
            SELECT
                id,
                created_at,
                request_json,
                task_type,
                exploration_summary,
                build_summary,
                runner_status,
                cleaner_status,
                quality_report_json,
                export_format,
                export_filename,
                export_file_path,
                strategy_decision_json,
                self_healing_summary_json,
                final_runtime_mode,
                output_records,
                pages_fetched,
                listing_pages_processed,
                detail_pages_processed,
                warnings_count,
                errors_count,
                adaptive_switch_used,
                stage_timings_json,
                diagnostics_notes_json
            FROM pipeline_runs
            WHERE id = ?
            """,
            (run_id,),
        ).fetchone()

        if row is None:
            return None

        request_data = json.loads(row["request_json"]) if row["request_json"] else {}
        quality_report = json.loads(row["quality_report_json"]) if row["quality_report_json"] else {}
        strategy_decision = json.loads(row["strategy_decision_json"]) if row["strategy_decision_json"] else None
        self_healing_summary = json.loads(row["self_healing_summary_json"]) if row["self_healing_summary_json"] else {}
        stage_timings = json.loads(row["stage_timings_json"]) if row["stage_timings_json"] else {}
        diagnostics_notes = json.loads(row["diagnostics_notes_json"]) if row["diagnostics_notes_json"] else []

        primary_target = _extract_primary_target(request_data)
        primary_domain = _extract_primary_domain(primary_target)

        return {
            "id": int(row["id"]),
            "created_at": row["created_at"],
            "request": request_data,
            "task_type": row["task_type"],
            "exploration_summary": row["exploration_summary"],
            "build_summary": row["build_summary"],
            "runner_status": row["runner_status"],
            "cleaner_status": row["cleaner_status"],
            "quality_report": quality_report,
            "export_format": row["export_format"],
            "export_filename": row["export_filename"],
            "export_file_path": row["export_file_path"],
            "strategy_decision": strategy_decision,
            "self_healing_summary": self_healing_summary,
            "final_runtime_mode": row["final_runtime_mode"],
            "output_records": int(row["output_records"] or 0),
            "pages_fetched": int(row["pages_fetched"] or 0),
            "listing_pages_processed": int(row["listing_pages_processed"] or 0),
            "detail_pages_processed": int(row["detail_pages_processed"] or 0),
            "warnings_count": int(row["warnings_count"] or 0),
            "errors_count": int(row["errors_count"] or 0),
            "adaptive_switch_used": bool(row["adaptive_switch_used"]),
            "stage_timings": stage_timings,
            "diagnostics_notes": diagnostics_notes,
            "primary_target": primary_target,
            "primary_domain": primary_domain,
            "stats": {
                "pages_fetched": int(row["pages_fetched"] or 0),
                "listing_pages_processed": int(row["listing_pages_processed"] or 0),
                "detail_pages_processed": int(row["detail_pages_processed"] or 0),
                "records_extracted": int(row["output_records"] or 0),
                "errors_count": int(row["errors_count"] or 0),
                "selector_used_count": 0,
                "heuristic_used_count": 0,
                "json_ld_used_count": 0,
                "embedded_json_used_count": 0,
                "table_used_count": 0,
                "detail_fetch_success_count": 0,
                "detail_fetch_fail_count": 0,
                "pagination_next_count": 0,
                "api_used_count": 0,
                "api_pages_processed": 0,
                "api_records_mapped_count": 0,
            },
            "export": {
                "format": row["export_format"],
                "filename": row["export_filename"],
                "file_path": row["export_file_path"],
                "preview_records": [],
            },
        }
    finally:
        conn.close()
