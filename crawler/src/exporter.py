from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List

from .models import CompanyConfig, CompanyCrawlStatus, EnrichedJob
from .storage import CrawlerStorage, utc_now_iso


def export_static_feeds(
    storage: CrawlerStorage,
    catalog_companies: List[CompanyConfig],
    output_dirs: List[Path],
    run_stats: Dict[str, object],
) -> Dict[str, object]:
    """Exporta jobs.json, companies_status.json e meta.json para consumo estático pelo Angular."""
    active_jobs = storage.get_active_jobs()
    saved_statuses = {s.company_id: s for s in storage.get_all_company_statuses()}

    now_iso = utc_now_iso()
    full_statuses: List[CompanyCrawlStatus] = []
    for comp in sorted(catalog_companies, key=lambda c: c.index):
        active_cnt = storage.count_active_jobs_for_company(comp.id)
        if comp.id in saved_statuses:
            st = saved_statuses[comp.id]
            st.active_filtered_count = active_cnt
            full_statuses.append(st)
        else:
            full_statuses.append(
                CompanyCrawlStatus(
                    company_id=comp.id,
                    index=comp.index,
                    name=comp.name,
                    group=comp.group,
                    sector=comp.sector,
                    ats_label=comp.ats_label,
                    careers_url=comp.careers_url,
                    notes=comp.notes,
                    active_source="-",
                    status="manual_or_pending",
                    raw_found=0,
                    active_filtered_count=active_cnt,
                    last_checked_at=now_iso,
                    message="Aguardando primeira execução",
                )
            )

    nacional_count = sum(1 for j in active_jobs if j.group == "nacional_remoto")
    salvador_count = sum(1 for j in active_jobs if j.group == "salvador_rms")
    ok_companies = sum(1 for s in full_statuses if s.status in ("ok", "empty"))

    meta_payload = {
        "generated_at": now_iso,
        "total_active_jobs": len(active_jobs),
        "nacional_remoto_jobs": nacional_count,
        "salvador_rms_jobs": salvador_count,
        "total_companies": len(catalog_companies),
        "automated_companies_ok": ok_companies,
        "run_stats": run_stats,
    }

    jobs_payload = [j.model_dump() for j in active_jobs]
    statuses_payload = [s.model_dump() for s in full_statuses]

    for out_dir in output_dirs:
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "jobs.json").write_text(
            json.dumps(jobs_payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        (out_dir / "companies_status.json").write_text(
            json.dumps(statuses_payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        (out_dir / "meta.json").write_text(
            json.dumps(meta_payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    return meta_payload
