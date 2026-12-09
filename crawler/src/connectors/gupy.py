from __future__ import annotations

import json
from typing import Any, Dict, List, Optional
from bs4 import BeautifulSoup

from ..models import CompanyConfig, RawJob, SourceConfig, WorkModelType
from .base import BaseConnector, BoardNotAvailableError, ConnectorResult, PoliteHttpClient


class GupyConnector(BaseConnector):
    """
    Conector anti-bloqueio para Gupy:
    1) Consulta a API pública do portal Gupy (`portal.api.gupy.io/api/v1/jobs` / `api/job`)
       filtrando pela página de carreira / nome da empresa;
    2) Faz fallback/complemento via leitura SSR de `<script id="__NEXT_DATA__">` em `{subdomain}.gupy.io`.
    Zero headless browser, 1 a 2 requisições HTTP leves por empresa.
    """

    async def fetch(
        self,
        company: CompanyConfig,
        source: SourceConfig,
        http: PoliteHttpClient,
    ) -> ConnectorResult:
        subdomain = (source.subdomain or "").strip().lower()
        company_search = (source.company_search or company.name).strip()

        # Estratégia A: Página oficial {subdomain}.gupy.io (SSR __NEXT_DATA__ + descoberta de careerPageId)
        next_jobs: List[RawJob] = []
        board_exists = False
        career_page_name_exact: Optional[str] = None

        if subdomain:
            page_url = f"https://{subdomain}.gupy.io/"
            try:
                resp = await http.get(page_url)
                if resp.status_code == 200 and ("gupy" in resp.text.lower()):
                    board_exists = True
                    next_jobs, career_page_name_exact = self._parse_next_data(
                        resp.text, subdomain, page_url
                    )
            except Exception:
                pass

        if next_jobs:
            return ConnectorResult(
                jobs=next_jobs,
                source_label=f"Gupy SSR ({subdomain}.gupy.io)",
                note=f"{len(next_jobs)} vagas extraídas via __NEXT_DATA__",
            )

        # Estratégia B: API pública do Portal Gupy (portal.api.gupy.io)
        portal_jobs, api_worked = await self._query_portal_api(
            http=http,
            subdomain=subdomain,
            company_search=career_page_name_exact or company_search,
            fallback_url=company.careers_url,
        )
        if api_worked and (portal_jobs or board_exists):
            label_target = f"{subdomain}.gupy.io" if subdomain else company_search
            return ConnectorResult(
                jobs=portal_jobs,
                source_label=f"Gupy Portal API ({label_target})",
                note=f"{len(portal_jobs)} vagas retornadas pela API pública do Portal Gupy",
            )

        if board_exists:
            return ConnectorResult(
                jobs=[],
                source_label=f"Gupy ({subdomain}.gupy.io)",
                note="Portal Gupy ativo, sem vagas abertas listadas no momento",
            )

        raise BoardNotAvailableError(
            f"Portal Gupy não confirmado para subdomain='{subdomain}' / busca='{company_search}'"
        )

    def _parse_next_data(
        self,
        html_text: str,
        subdomain: str,
        base_url: str,
    ) -> tuple[List[RawJob], Optional[str]]:
        soup = BeautifulSoup(html_text, "html.parser")
        script = soup.find("script", id="__NEXT_DATA__")
        if not script or not script.string:
            return [], None

        try:
            payload = json.loads(script.string)
        except json.JSONDecodeError:
            return [], None

        page_props = (payload.get("props") or {}).get("pageProps") or {}
        career_page = page_props.get("careerPage") or {}
        cp_name = career_page.get("name") if isinstance(career_page, dict) else None

        raw_jobs = page_props.get("jobs")
        if not isinstance(raw_jobs, list):
            # Alguns templates aninham em initialState ou jobList
            raw_jobs = (page_props.get("initialState") or {}).get("jobs")

        if not isinstance(raw_jobs, list):
            return [], cp_name

        parsed: List[RawJob] = []
        for item in raw_jobs:
            if not isinstance(item, dict):
                continue
            if item.get("isPublished") is False:
                continue
            parsed.append(self._map_gupy_item(item, subdomain, base_url))
        return parsed, cp_name

    async def _query_portal_api(
        self,
        http: PoliteHttpClient,
        subdomain: str,
        company_search: str,
        fallback_url: str,
    ) -> tuple[List[RawJob], bool]:
        # Endpoint público v1 do Portal Gupy usado pelo buscador oficial portal.gupy.io
        api_endpoints = [
            "https://portal.api.gupy.io/api/v1/jobs",
            "https://portal.api.gupy.io/api/job",
        ]

        search_term = company_search
        collected: Dict[str, RawJob] = {}
        api_ok = False

        for api_url in api_endpoints:
            try:
                resp = await http.get(
                    api_url,
                    params={"jobName": search_term, "limit": 100, "offset": 0}
                    if "v1/jobs" in api_url
                    else {"name": search_term, "limit": 100, "offset": 0},
                    headers={"Accept": "application/json"},
                )
            except Exception:
                continue

            if resp.status_code != 200:
                continue

            try:
                body = resp.json()
            except Exception:
                continue

            items = body.get("data")
            if not isinstance(items, list):
                continue

            api_ok = True
            norm_sub = subdomain.lower()
            norm_comp = company_search.lower()

            for item in items:
                if not isinstance(item, dict):
                    continue
                job_url = str(item.get("jobUrl") or "")
                cp_name = str(item.get("careerPageName") or "").lower()
                cp_url = str(item.get("careerPageUrl") or "").lower()

                # Garante que a vaga pertence de fato à empresa-alvo e não a homônimos
                belongs = False
                if norm_sub and (
                    f"://{norm_sub}.gupy.io" in job_url.lower()
                    or f"://{norm_sub}.gupy.io" in cp_url
                ):
                    belongs = True
                elif norm_comp and (norm_comp in cp_name or cp_name in norm_comp) and len(cp_name) >= 2:
                    belongs = True

                if not belongs:
                    continue

                mapped = self._map_gupy_item(item, subdomain or "portal", fallback_url)
                collected[mapped.external_id] = mapped

            if api_ok:
                break

        return list(collected.values()), api_ok

    def _map_gupy_item(self, item: Dict[str, Any], subdomain: str, fallback_url: str) -> RawJob:
        job_id = str(item.get("id") or "")
        title = str(item.get("title") or item.get("name") or "").strip()
        job_url = str(item.get("jobUrl") or "").strip()
        if not job_url and job_id and subdomain and subdomain != "portal":
            job_url = f"https://{subdomain}.gupy.io/jobs/{job_id}"
        if not job_url:
            job_url = fallback_url

        # Suporta tanto o schema novo (__NEXT_DATA__ com objeto `workplace`) quanto o legado
        workplace_obj = item.get("workplace") if isinstance(item.get("workplace"), dict) else {}
        addr_obj = (
            workplace_obj.get("address")
            if isinstance(workplace_obj.get("address"), dict)
            else (item.get("address") if isinstance(item.get("address"), dict) else {})
        )

        is_remote = bool(item.get("isRemoteWork"))
        workplace_type = str(
            workplace_obj.get("workplaceType") or item.get("workplaceType") or ""
        ).lower()

        hint: Optional[WorkModelType] = None
        if is_remote or workplace_type in ("remote", "remoto"):
            hint = "Remoto"
            is_remote = True
        elif workplace_type in ("hybrid", "híbrido", "hibrido"):
            hint = "Híbrido"
        elif workplace_type in ("on-site", "onsite", "presencial"):
            hint = "Presencial"

        city = str(addr_obj.get("city") or item.get("city") or "").strip()
        state = str(
            addr_obj.get("stateShortName")
            or addr_obj.get("state")
            or item.get("state")
            or ""
        ).strip()
        country = str(addr_obj.get("country") or item.get("country") or "").strip()
        loc_parts = [p for p in (city, state, country) if p]
        if is_remote and "Remoto" not in loc_parts:
            loc_parts.append("Remoto")
        elif hint == "Híbrido":
            loc_parts.append("Híbrido")
        elif hint == "Presencial":
            loc_parts.append("Presencial")
        location = " - ".join(loc_parts)

        raw_type = str(item.get("type") or "")
        emp_type = raw_type
        if "internship" in raw_type.lower():
            emp_type = "internship / estágio"
        elif "trainee" in raw_type.lower():
            emp_type = "trainee"
        elif "apprentice" in raw_type.lower():
            emp_type = "aprendiz"

        dept_val = item.get("department")
        if isinstance(dept_val, dict):
            dept_str = str(dept_val.get("name") or "")
        else:
            dept_str = str(dept_val or item.get("departmentName") or item.get("careerPageName") or "")

        desc = str(item.get("description") or "")
        pub_date = item.get("publishedDate") or item.get("DisclosedDate")

        return RawJob(
            external_id=f"gupy-{job_id or title}",
            title=title,
            url=job_url,
            location=location,
            work_model_hint=hint,
            department=dept_str,
            employment_type=emp_type,
            description=desc,
            published_at=str(pub_date) if pub_date else None,
            source_type=f"gupy:{subdomain}",
        )
