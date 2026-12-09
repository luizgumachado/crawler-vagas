from __future__ import annotations

import json
from typing import Dict, List
from bs4 import BeautifulSoup

from ..models import CompanyConfig, RawJob, SourceConfig
from .base import BaseConnector, BoardNotAvailableError, ConnectorResult, PoliteHttpClient


class EightfoldConnector(BaseConnector):
    """Conector para portais Eightfold AI (ex.: Mercado Livre `mercadolibre.eightfold.ai`)."""

    async def fetch(
        self,
        company: CompanyConfig,
        source: SourceConfig,
        http: PoliteHttpClient,
    ) -> ConnectorResult:
        host = (source.host or "mercadolibre.eightfold.ai").strip()
        domain = (source.domain or "mercadolibre.com").strip()
        location = (source.location or "Brazil").strip()

        endpoints = [
            (
                f"https://{host}/api/pcsx/search",
                {"domain": domain, "query": "", "location": location, "start": 0},
            ),
            (
                f"https://{host}/api/apply/v2/jobs",
                {"domain": domain, "location": location, "start": 0, "num": 50},
            ),
        ]

        jobs: Dict[str, RawJob] = {}
        valid = False

        for api_url, base_params in endpoints:
            for start in (0, 10, 20, 30):
                params = dict(base_params)
                params["start"] = start
                try:
                    resp = await http.get(
                        api_url,
                        params=params,
                        headers={"Accept": "application/json"},
                    )
                except Exception:
                    break

                if resp.status_code != 200:
                    break

                try:
                    payload = resp.json()
                except Exception:
                    break

                positions = (
                    (payload.get("data") or {}).get("positions")
                    if isinstance(payload.get("data"), dict)
                    else payload.get("positions")
                )
                if not isinstance(positions, list):
                    break

                valid = True
                if not positions:
                    break

                for pos in positions:
                    if not isinstance(pos, dict):
                        continue
                    pos_id = str(pos.get("id") or pos.get("ats_job_id") or "")
                    title = str(pos.get("name") or pos.get("title") or "").strip()
                    if not title:
                        continue
                    locs = pos.get("locations") or []
                    loc_str = (
                        ", ".join(str(x) for x in locs)
                        if isinstance(locs, list) and locs
                        else str(pos.get("location") or location)
                    )
                    pos_url = str(pos.get("canonicalPositionUrl") or pos.get("positionUrl") or "")
                    if pos_url and pos_url.startswith("/"):
                        pos_url = f"https://{host}{pos_url}"
                    if not pos_url:
                        pos_url = f"https://{host}/careers?pid={pos_id}&domain={domain}"

                    dept = str(pos.get("department") or "")
                    work_loc_opt = str(pos.get("work_location_option") or "").lower()
                    hint = "Remoto" if "remote" in work_loc_opt else ("Híbrido" if "hybrid" in work_loc_opt else None)

                    raw = RawJob(
                        external_id=f"ef-{pos_id or title}",
                        title=title,
                        url=pos_url,
                        location=loc_str,
                        work_model_hint=hint,
                        department=dept,
                        description=str(pos.get("job_description") or ""),
                        source_type=f"eightfold:{host}",
                    )
                    jobs[raw.external_id] = raw

                if len(positions) < 10:
                    break

            if valid:
                break

        if not valid:
            raise BoardNotAvailableError(f"Eightfold API indisponível em {host}")

        return ConnectorResult(
            jobs=list(jobs.values()),
            source_label=f"Eightfold API ({host})",
            note=f"{len(jobs)} vagas lidas para {location}",
        )


class SolidesConnector(BaseConnector):
    """Conector para portais Sólides Vagas / Talentos."""

    async def fetch(
        self,
        company: CompanyConfig,
        source: SourceConfig,
        http: PoliteHttpClient,
    ) -> ConnectorResult:
        slug = (source.slug or "solides").strip()
        target_url = (source.url or f"https://vagas.solides.com.br/{slug}").strip()

        # Tenta API pública da Sólides Vagas e fallback SSR/__NEXT_DATA__
        api_candidates = [
            f"https://apigw.solides.com.br/jobs/v1/portal/{slug}/vacancies?page=1&take=50",
            f"https://vagas.solides.com.br/api/v1/vacancies?companySlug={slug}",
        ]
        for api_url in api_candidates:
            try:
                resp = await http.get(api_url, headers={"Accept": "application/json"})
                if resp.status_code == 200 and "application/json" in resp.headers.get("content-type", ""):
                    body = resp.json()
                    items = body.get("data") if isinstance(body, dict) else body
                    if isinstance(items, dict):
                        items = items.get("data") or items.get("records")
                    if isinstance(items, list):
                        jobs: List[RawJob] = []
                        for it in items:
                            if not isinstance(it, dict):
                                continue
                            jid = str(it.get("id") or it.get("slug") or "")
                            title = str(it.get("title") or it.get("name") or "").strip()
                            if not title:
                                continue
                            jurl = str(it.get("url") or it.get("link") or f"{target_url}/vaga/{jid}")
                            loc = str(it.get("location") or it.get("city") or "Remoto")
                            jobs.append(
                                RawJob(
                                    external_id=f"solides-{slug}-{jid}",
                                    title=title,
                                    url=jurl,
                                    location=loc,
                                    description=str(it.get("description") or ""),
                                    source_type=f"solides:{slug}",
                                )
                            )
                        return ConnectorResult(
                            jobs=jobs,
                            source_label=f"Sólides API ({slug})",
                            note=f"{len(jobs)} vagas obtidas da Sólides",
                        )
            except Exception:
                continue

        # Fallback: SSR HTML / __NEXT_DATA__ na página da Sólides
        resp = await http.get(target_url, use_cache=True)
        if resp.status_code != 200:
            raise BoardNotAvailableError(f"Sólides portal HTTP {resp.status_code}")

        soup = BeautifulSoup(resp.text, "html.parser")
        next_tag = soup.find("script", id="__NEXT_DATA__")
        if next_tag and next_tag.string:
            try:
                nd = json.loads(next_tag.string)
                props = (nd.get("props") or {}).get("pageProps") or {}
                vacancies = props.get("vacancies") or props.get("jobs") or []
                if isinstance(vacancies, dict):
                    vacancies = vacancies.get("data") or []
                if isinstance(vacancies, list):
                    jobs = []
                    for it in vacancies:
                        if not isinstance(it, dict):
                            continue
                        jid = str(it.get("id") or "")
                        title = str(it.get("title") or it.get("name") or "").strip()
                        if not title:
                            continue
                        jobs.append(
                            RawJob(
                                external_id=f"solides-{slug}-{jid or title}",
                                title=title,
                                url=f"{target_url}/vaga/{jid}" if jid else target_url,
                                location=str(it.get("city") or it.get("model") or ""),
                                description=str(it.get("description") or ""),
                                source_type=f"solides:{slug}",
                            )
                        )
                    return ConnectorResult(
                        jobs=jobs,
                        source_label=f"Sólides SSR ({slug})",
                        note=f"{len(jobs)} vagas extraídas do portal Sólides",
                    )
            except Exception:
                pass

        raise BoardNotAvailableError(f"Não foi possível extrair JSON estruturado de {target_url}")
