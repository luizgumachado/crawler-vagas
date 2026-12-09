from __future__ import annotations

import argparse
import asyncio
import logging
import time
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple
import yaml

from .connectors.ashby_rss import AshbyConnector, RssJobFeedConnector
from .connectors.base import (
    BaseConnector,
    BoardNotAvailableError,
    ConnectorResult,
    PoliteHttpClient,
)
from .connectors.eightfold_solides import EightfoldConnector, SolidesConnector
from .connectors.generic_portal import GenericPortalConnector, SuccessFactorsConnector
from .connectors.greenhouse import GreenhouseConnector
from .connectors.gupy import GupyConnector
from .connectors.lever import LeverConnector
from .connectors.search_discovery import GoogleSearchGroundingDiscovery
from .connectors.workday import SmartRecruitersConnector, WorkdayConnector
from .enricher import GeminiJobEnricher
from .exporter import export_static_feeds
from .filters import build_heuristic_summary, clean_html_text, evaluate_raw_job
from .models import (
    CatalogFile,
    CompanyConfig,
    CompanyCrawlStatus,
    EnrichedJob,
    RawJob,
)
from .storage import CrawlerStorage, utc_now_iso

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("crawler-vagas")


CONNECTOR_REGISTRY: Dict[str, BaseConnector] = {
    "greenhouse": GreenhouseConnector(),
    "gupy": GupyConnector(),
    "lever": LeverConnector(),
    "ashby": AshbyConnector(),
    "rss": RssJobFeedConnector(),
    "workday": WorkdayConnector(),
    "smartrecruiters": SmartRecruitersConnector(),
    "eightfold": EightfoldConnector(),
    "solides": SolidesConnector(),
    "successfactors": SuccessFactorsConnector(),
    "portal": GenericPortalConnector(),
}


def load_catalog(config_path: Path) -> List[CompanyConfig]:
    raw = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    catalog = CatalogFile.model_validate(raw)
    return sorted(catalog.companies, key=lambda c: c.index)


async def crawl_single_company(
    company: CompanyConfig,
    http: PoliteHttpClient,
    sem: asyncio.Semaphore,
) -> Tuple[CompanyConfig, Optional[ConnectorResult], Optional[str], Optional[str]]:
    """
    Percorre a lista ordenada de `sources` de uma empresa.
    Se uma fonte primária responder com sucesso, utiliza-a.
    Se a única fonte restante (ou fallback complementar) for `google_search`,
    retorna a query pendente para execução agrupada em lote.
    """
    async with sem:
        pending_search_query: Optional[str] = None
        errors: List[str] = []

        for src in company.sources:
            if src.type == "google_search":
                pending_search_query = src.query or f"{company.name} vaga tecnologia estágio júnior"
                continue

            connector = CONNECTOR_REGISTRY.get(src.type)
            if connector is None:
                continue

            try:
                res = await connector.fetch(company, src, http)
                # Se for portal HTML genérico que veio vazio E a empresa possui fallback google_search,
                # permite complementar via busca Google se habilitada
                if src.type == "portal" and not res.jobs:
                    has_gsearch = any(s.type == "google_search" for s in company.sources)
                    if has_gsearch:
                        pending_search_query = next(
                            (s.query for s in company.sources if s.type == "google_search"),
                            f"{company.name} vaga tecnologia",
                        )
                return company, res, pending_search_query, None
            except BoardNotAvailableError as exc:
                errors.append(f"{src.type}: {exc}")
                continue
            except Exception as exc:
                errors.append(f"{src.type}: {type(exc).__name__}: {exc}")
                continue

        err_msg = "; ".join(errors) if errors else None
        return company, None, pending_search_query, err_msg


async def run_pipeline(
    config_path: Path,
    db_path: Path,
    output_dirs: List[Path],
    company_filter: Optional[str] = None,
    concurrency: int = 6,
    disable_ai: bool = False,
) -> Dict[str, object]:
    t0 = time.monotonic()
    companies = load_catalog(config_path)
    if company_filter:
        wanted = {x.strip().lower() for x in company_filter.split(",") if x.strip()}
        companies = [
            c for c in companies if c.id.lower() in wanted or str(c.index) in wanted
        ]

    logger.info("Iniciando varredura para %d empresas...", len(companies))

    storage = CrawlerStorage(db_path)
    http = PoliteHttpClient(storage=storage)
    sem = asyncio.Semaphore(concurrency)

    enricher = GeminiJobEnricher(api_key="" if disable_ai else None)
    search_discovery = GoogleSearchGroundingDiscovery(api_key="" if disable_ai else None)

    try:
        tasks = [crawl_single_company(comp, http, sem) for comp in companies]
        crawl_outputs = await asyncio.gather(*tasks)

        # Agrupa empresas que necessitam de Google Search Grounding
        search_targets: List[Tuple[CompanyConfig, str]] = []
        interim_results: Dict[str, Tuple[CompanyConfig, Optional[ConnectorResult], Optional[str]]] = {}

        for comp, res, search_q, err_msg in crawl_outputs:
            interim_results[comp.id] = (comp, res, err_msg)
            if search_q and (res is None or not res.jobs):
                search_targets.append((comp, search_q))

        grounded_map: Dict[str, ConnectorResult] = {}
        if search_targets:
            logger.info(
                "Executando descoberta via Busca Google para %d empresas sem feed ATS direto (IA ativa=%s)...",
                len(search_targets),
                search_discovery.enabled,
            )
            grounded_map = await search_discovery.discover_for_companies(search_targets)

        now_iso = utc_now_iso()
        total_raw = 0
        total_stage1_passed = 0
        existing_reused: List[EnrichedJob] = []
        new_for_ai: List[Tuple[CompanyConfig, RawJob, EnrichedJob]] = []
        seen_uids_by_company: Dict[str, Set[str]] = {}
        successful_companies: Set[str] = set()
        pending_statuses: Dict[str, CompanyCrawlStatus] = {}

        for comp in companies:
            _, res, err_msg = interim_results[comp.id]
            g_res = grounded_map.get(comp.id)

            # Decide o melhor resultado consolidado da empresa
            final_res: Optional[ConnectorResult] = res
            if g_res and (final_res is None or (not final_res.jobs and g_res.jobs)):
                final_res = g_res
            elif final_res is None and g_res is not None:
                final_res = g_res

            if final_res is None:
                pending_statuses[comp.id] = CompanyCrawlStatus(
                    company_id=comp.id,
                    index=comp.index,
                    name=comp.name,
                    group=comp.group,
                    sector=comp.sector,
                    ats_label=comp.ats_label,
                    careers_url=comp.careers_url,
                    notes=comp.notes,
                    active_source="-",
                    status="error",
                    raw_found=0,
                    active_filtered_count=storage.count_active_jobs_for_company(comp.id),
                    last_checked_at=now_iso,
                    message=err_msg or "Fonte indisponível temporariamente",
                )
                continue

            is_pending_key = "Aguardando GEMINI_API_KEY" in final_res.source_label
            if not is_pending_key:
                successful_companies.add(comp.id)

            seen_uids_by_company[comp.id] = set()
            total_raw += len(final_res.jobs)

            for raw_job in final_res.jobs:
                decision = evaluate_raw_job(comp, raw_job)
                if not decision.accepted:
                    continue

                total_stage1_passed += 1
                uid = raw_job.make_uid(comp.id)
                seen_uids_by_company[comp.id].add(uid)

                existing = storage.get_existing_job_state(uid)
                if existing and existing.get("rejected_by_ai"):
                    continue

                clean_desc = clean_html_text(raw_job.description, max_chars=700)
                assert decision.seniority is not None
                assert decision.category is not None
                assert decision.work_model is not None
                tags = decision.tech_tags or []

                if existing:
                    # Vaga já conhecida: reaproveita classificação anterior (0 tokens gastos!)
                    existing_reused.append(
                        EnrichedJob(
                            uid=uid,
                            company_id=comp.id,
                            company_index=comp.index,
                            company_name=comp.name,
                            group=comp.group,
                            sector=comp.sector,
                            title=raw_job.title.strip(),
                            url=raw_job.url.strip(),
                            location=raw_job.location.strip()
                            or ("Salvador - BA" if comp.group == "salvador_rms" else "Brasil (Remoto)"),
                            work_model=str(existing["work_model"]),  # type: ignore[arg-type]
                            seniority=str(existing["seniority"]),  # type: ignore[arg-type]
                            category=str(existing["category"]),  # type: ignore[arg-type]
                            tech_tags=tags or [],
                            summary_pt=str(existing["summary_pt"]),
                            match_keywords=decision.matched_keywords or [],
                            source_type=raw_job.source_type,
                            published_at=raw_job.published_at,
                            first_seen_at=str(existing["first_seen_at"]),
                            last_seen_at=now_iso,
                            is_active=True,
                            enriched_by_ai=bool(existing["enriched_by_ai"]),
                        )
                    )
                else:
                    draft = EnrichedJob(
                        uid=uid,
                        company_id=comp.id,
                        company_index=comp.index,
                        company_name=comp.name,
                        group=comp.group,
                        sector=comp.sector,
                        title=raw_job.title.strip(),
                        url=raw_job.url.strip(),
                        location=raw_job.location.strip()
                        or ("Salvador - BA" if comp.group == "salvador_rms" else "Brasil (Remoto)"),
                        work_model=decision.work_model,
                        seniority=decision.seniority,
                        category=decision.category,
                        tech_tags=tags,
                        summary_pt=build_heuristic_summary(
                            comp,
                            raw_job,
                            decision.seniority,
                            decision.category,
                            decision.work_model,
                            tags,
                            clean_desc,
                        ),
                        match_keywords=decision.matched_keywords or [],
                        source_type=raw_job.source_type,
                        published_at=raw_job.published_at,
                        first_seen_at=now_iso,
                        last_seen_at=now_iso,
                        is_active=True,
                        enriched_by_ai=False,
                    )
                    new_for_ai.append((comp, raw_job, draft))

            health: str = (
                "manual_or_pending"
                if is_pending_key
                else ("ok" if len(seen_uids_by_company[comp.id]) > 0 else "empty")
            )
            pending_statuses[comp.id] = CompanyCrawlStatus(
                company_id=comp.id,
                index=comp.index,
                name=comp.name,
                group=comp.group,
                sector=comp.sector,
                ats_label=comp.ats_label,
                careers_url=comp.careers_url,
                notes=comp.notes,
                active_source=final_res.source_label,
                status=health,  # type: ignore[arg-type]
                raw_found=len(final_res.jobs),
                active_filtered_count=0,
                last_checked_at=now_iso,
                message=final_res.note,
            )

        # Estágio 2: Enriquecimento em lote via Gemini Flash apenas para vagas inéditas
        logger.info(
            "Brutas lidas: %d | Aprovadas Estágio 1: %d (Reaproveitadas: %d | Inéditas p/ IA: %d)",
            total_raw,
            total_stage1_passed,
            len(existing_reused),
            len(new_for_ai),
        )
        accepted_new, rejected_ai = await enricher.enrich_new_jobs(new_for_ai)

        for rej in rejected_ai:
            storage.mark_rejected_by_ai(rej)
            if rej.company_id in seen_uids_by_company:
                seen_uids_by_company[rej.company_id].discard(rej.uid)

        storage.upsert_jobs(existing_reused + accepted_new)

        for cid in successful_companies:
            storage.reconcile_company_jobs(cid, seen_uids_by_company.get(cid, set()))

        for cid, st in pending_statuses.items():
            st.active_filtered_count = storage.count_active_jobs_for_company(cid)
            if st.status in ("ok", "empty"):
                st.status = "ok" if st.active_filtered_count > 0 else "empty"
            storage.save_company_status(st)

        elapsed = round(time.monotonic() - t0, 2)
        all_catalog = load_catalog(config_path)
        run_stats = {
            "duration_seconds": elapsed,
            "companies_scanned": len(companies),
            "raw_jobs_inspected": total_raw,
            "stage1_candidates": total_stage1_passed,
            "new_jobs_accepted": len(accepted_new),
            "ai_rejected_count": len(rejected_ai),
            "gemini_enrichment_enabled": enricher.enabled,
            "gemini_calls_used": enricher.calls_made,
        }

        meta = export_static_feeds(
            storage=storage,
            catalog_companies=all_catalog,
            output_dirs=output_dirs,
            run_stats=run_stats,
        )
        logger.info(
            "Concluído em %.2fs! Total de vagas ativas no radar: %s (Nacional: %s | Salvador/RMS: %s)",
            elapsed,
            meta["total_active_jobs"],
            meta["nacional_remoto_jobs"],
            meta["salvador_rms_jobs"],
        )
        return meta
    finally:
        await http.close()
        storage.close()


def main() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description="Crawler de Vagas Estágio & Júnior (SWE / IA / Dados)")
    parser.add_argument(
        "--config",
        type=Path,
        default=repo_root / "crawler" / "config" / "companies.yaml",
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=repo_root / "data" / "crawler_state.db",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        action="append",
        help="Diretório(s) de saída dos arquivos JSON estáticos",
    )
    parser.add_argument(
        "--companies",
        type=str,
        default=None,
        help="Filtro opcional de empresas por id ou índice separado por vírgula (ex: nubank,jusbrasil,30)",
    )
    parser.add_argument("--concurrency", type=int, default=6)
    parser.add_argument("--no-ai", action="store_true", help="Desativa chamadas à Gemini API")

    args = parser.parse_args()
    out_dirs = args.out_dir or [
        repo_root / "data",
        repo_root / "frontend" / "public" / "data",
    ]

    asyncio.run(
        run_pipeline(
            config_path=args.config,
            db_path=args.db,
            output_dirs=out_dirs,
            company_filter=args.companies,
            concurrency=args.concurrency,
            disable_ai=args.no_ai,
        )
    )


if __name__ == "__main__":
    main()
