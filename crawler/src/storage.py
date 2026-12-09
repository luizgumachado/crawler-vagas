from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

from .models import CompanyCrawlStatus, EnrichedJob


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class CrawlerStorage:
    """Camada de persistência SQLite para deduplicação, cache HTTP e ciclo de vida das vagas."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.db_path))
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self.conn:
            self.conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS jobs (
                    uid TEXT PRIMARY KEY,
                    company_id TEXT NOT NULL,
                    company_index INTEGER NOT NULL,
                    company_name TEXT NOT NULL,
                    group_type TEXT NOT NULL,
                    sector TEXT NOT NULL,
                    title TEXT NOT NULL,
                    url TEXT NOT NULL,
                    location TEXT NOT NULL,
                    work_model TEXT NOT NULL,
                    seniority TEXT NOT NULL,
                    category TEXT NOT NULL,
                    tech_tags_json TEXT NOT NULL,
                    summary_pt TEXT NOT NULL,
                    match_keywords_json TEXT NOT NULL,
                    source_type TEXT NOT NULL,
                    published_at TEXT,
                    first_seen_at TEXT NOT NULL,
                    last_seen_at TEXT NOT NULL,
                    missed_runs INTEGER NOT NULL DEFAULT 0,
                    is_active INTEGER NOT NULL DEFAULT 1,
                    enriched_by_ai INTEGER NOT NULL DEFAULT 0,
                    rejected_by_ai INTEGER NOT NULL DEFAULT 0
                );

                CREATE INDEX IF NOT EXISTS idx_jobs_company_active
                    ON jobs(company_id, is_active);

                CREATE TABLE IF NOT EXISTS http_cache (
                    url TEXT PRIMARY KEY,
                    etag TEXT,
                    last_modified TEXT,
                    body TEXT,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS company_status (
                    company_id TEXT PRIMARY KEY,
                    company_index INTEGER NOT NULL,
                    payload_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                """
            )

    def close(self) -> None:
        self.conn.close()

    # ------------------------------------------------------------------
    # Cache HTTP Condicional (ETag / Last-Modified)
    # ------------------------------------------------------------------
    def get_http_cache(self, url: str) -> Optional[Tuple[Optional[str], Optional[str], Optional[str]]]:
        row = self.conn.execute(
            "SELECT etag, last_modified, body FROM http_cache WHERE url = ?",
            (url,),
        ).fetchone()
        if not row:
            return None
        return row["etag"], row["last_modified"], row["body"]

    def set_http_cache(
        self,
        url: str,
        etag: Optional[str],
        last_modified: Optional[str],
        body: str,
    ) -> None:
        with self.conn:
            self.conn.execute(
                """
                INSERT INTO http_cache (url, etag, last_modified, body, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(url) DO UPDATE SET
                    etag = excluded.etag,
                    last_modified = excluded.last_modified,
                    body = excluded.body,
                    updated_at = excluded.updated_at
                """,
                (url, etag, last_modified, body, utc_now_iso()),
            )

    # ------------------------------------------------------------------
    # Histórico e Deduplicação de Vagas
    # ------------------------------------------------------------------
    def get_existing_job_state(self, uid: str) -> Optional[Dict[str, object]]:
        row = self.conn.execute(
            """
            SELECT uid, first_seen_at, enriched_by_ai, rejected_by_ai,
                   work_model, seniority, category, tech_tags_json, summary_pt
            FROM jobs WHERE uid = ?
            """,
            (uid,),
        ).fetchone()
        if not row:
            return None
        return dict(row)

    def mark_rejected_by_ai(self, job: EnrichedJob) -> None:
        with self.conn:
            self.conn.execute(
                """
                INSERT INTO jobs (
                    uid, company_id, company_index, company_name, group_type, sector,
                    title, url, location, work_model, seniority, category,
                    tech_tags_json, summary_pt, match_keywords_json, source_type,
                    published_at, first_seen_at, last_seen_at, missed_runs,
                    is_active, enriched_by_ai, rejected_by_ai
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, 1, 1)
                ON CONFLICT(uid) DO UPDATE SET
                    last_seen_at = excluded.last_seen_at,
                    is_active = 0,
                    enriched_by_ai = 1,
                    rejected_by_ai = 1
                """,
                (
                    job.uid,
                    job.company_id,
                    job.company_index,
                    job.company_name,
                    job.group,
                    job.sector,
                    job.title,
                    job.url,
                    job.location,
                    job.work_model,
                    job.seniority,
                    job.category,
                    json.dumps(job.tech_tags, ensure_ascii=False),
                    job.summary_pt,
                    json.dumps(job.match_keywords, ensure_ascii=False),
                    job.source_type,
                    job.published_at,
                    job.first_seen_at,
                    job.last_seen_at,
                ),
            )

    def upsert_jobs(self, jobs: List[EnrichedJob]) -> None:
        if not jobs:
            return
        with self.conn:
            for job in jobs:
                self.conn.execute(
                    """
                    INSERT INTO jobs (
                        uid, company_id, company_index, company_name, group_type, sector,
                        title, url, location, work_model, seniority, category,
                        tech_tags_json, summary_pt, match_keywords_json, source_type,
                        published_at, first_seen_at, last_seen_at, missed_runs,
                        is_active, enriched_by_ai, rejected_by_ai
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 1, ?, 0)
                    ON CONFLICT(uid) DO UPDATE SET
                        title = excluded.title,
                        url = excluded.url,
                        location = excluded.location,
                        work_model = excluded.work_model,
                        seniority = excluded.seniority,
                        category = excluded.category,
                        tech_tags_json = excluded.tech_tags_json,
                        summary_pt = excluded.summary_pt,
                        match_keywords_json = excluded.match_keywords_json,
                        source_type = excluded.source_type,
                        published_at = COALESCE(excluded.published_at, jobs.published_at),
                        last_seen_at = excluded.last_seen_at,
                        missed_runs = 0,
                        is_active = 1,
                        enriched_by_ai = MAX(jobs.enriched_by_ai, excluded.enriched_by_ai)
                    """,
                    (
                        job.uid,
                        job.company_id,
                        job.company_index,
                        job.company_name,
                        job.group,
                        job.sector,
                        job.title,
                        job.url,
                        job.location,
                        job.work_model,
                        job.seniority,
                        job.category,
                        json.dumps(job.tech_tags, ensure_ascii=False),
                        job.summary_pt,
                        json.dumps(job.match_keywords, ensure_ascii=False),
                        job.source_type,
                        job.published_at,
                        job.first_seen_at,
                        job.last_seen_at,
                        1 if job.enriched_by_ai else 0,
                    ),
                )

    def reconcile_company_jobs(self, company_id: str, seen_uids: Set[str], max_missed_runs: int = 1) -> None:
        """Desativa vagas que deixaram de aparecer quando a coleta da empresa foi bem-sucedida."""
        rows = self.conn.execute(
            "SELECT uid, missed_runs FROM jobs WHERE company_id = ? AND is_active = 1",
            (company_id,),
        ).fetchall()
        with self.conn:
            for row in rows:
                uid = row["uid"]
                if uid not in seen_uids:
                    new_missed = int(row["missed_runs"]) + 1
                    is_active = 0 if new_missed >= max_missed_runs else 1
                    self.conn.execute(
                        "UPDATE jobs SET missed_runs = ?, is_active = ? WHERE uid = ?",
                        (new_missed, is_active, uid),
                    )

    def get_active_jobs(self) -> List[EnrichedJob]:
        rows = self.conn.execute(
            """
            SELECT * FROM jobs
            WHERE is_active = 1 AND rejected_by_ai = 0
            ORDER BY first_seen_at DESC, company_index ASC, title ASC
            """
        ).fetchall()
        result: List[EnrichedJob] = []
        for r in rows:
            result.append(
                EnrichedJob(
                    uid=r["uid"],
                    company_id=r["company_id"],
                    company_index=r["company_index"],
                    company_name=r["company_name"],
                    group=r["group_type"],
                    sector=r["sector"],
                    title=r["title"],
                    url=r["url"],
                    location=r["location"],
                    work_model=r["work_model"],
                    seniority=r["seniority"],
                    category=r["category"],
                    tech_tags=json.loads(r["tech_tags_json"]),
                    summary_pt=r["summary_pt"],
                    match_keywords=json.loads(r["match_keywords_json"]),
                    source_type=r["source_type"],
                    published_at=r["published_at"],
                    first_seen_at=r["first_seen_at"],
                    last_seen_at=r["last_seen_at"],
                    is_active=bool(r["is_active"]),
                    enriched_by_ai=bool(r["enriched_by_ai"]),
                )
            )
        return result

    def count_active_jobs_for_company(self, company_id: str) -> int:
        row = self.conn.execute(
            "SELECT COUNT(*) AS cnt FROM jobs WHERE company_id = ? AND is_active = 1 AND rejected_by_ai = 0",
            (company_id,),
        ).fetchone()
        return int(row["cnt"]) if row else 0

    # ------------------------------------------------------------------
    # Status das 50 Empresas
    # ------------------------------------------------------------------
    def save_company_status(self, status: CompanyCrawlStatus) -> None:
        with self.conn:
            self.conn.execute(
                """
                INSERT INTO company_status (company_id, company_index, payload_json, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(company_id) DO UPDATE SET
                    company_index = excluded.company_index,
                    payload_json = excluded.payload_json,
                    updated_at = excluded.updated_at
                """,
                (
                    status.company_id,
                    status.index,
                    status.model_dump_json(),
                    status.last_checked_at,
                ),
            )

    def get_all_company_statuses(self) -> List[CompanyCrawlStatus]:
        rows = self.conn.execute(
            "SELECT payload_json FROM company_status ORDER BY company_index ASC"
        ).fetchall()
        return [CompanyCrawlStatus.model_validate_json(r["payload_json"]) for r in rows]
