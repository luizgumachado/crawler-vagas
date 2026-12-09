from __future__ import annotations

import html
from typing import List

from ..models import CompanyConfig, RawJob, SourceConfig
from .base import BaseConnector, BoardNotAvailableError, ConnectorResult, PoliteHttpClient


class GreenhouseConnector(BaseConnector):
    """Conector oficial da Job Board API pública do Greenhouse (JSON sem autenticação)."""

    async def fetch(
        self,
        company: CompanyConfig,
        source: SourceConfig,
        http: PoliteHttpClient,
    ) -> ConnectorResult:
        slug = (source.slug or "").strip()
        if not slug:
            raise BoardNotAvailableError("Greenhouse slug ausente")

        api_url = f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs"
        resp = await http.get(
            api_url,
            params={"content": "true"},
            headers={"Accept": "application/json"},
        )
        if resp.status_code == 404:
            raise BoardNotAvailableError(f"Board Greenhouse '{slug}' não encontrado (404)")
        if resp.status_code != 200:
            raise BoardNotAvailableError(f"Greenhouse HTTP {resp.status_code} para '{slug}'")

        data = resp.json()
        raw_list = data.get("jobs")
        if not isinstance(raw_list, list):
            raise BoardNotAvailableError(f"Payload inesperado do Greenhouse para '{slug}'")

        jobs: List[RawJob] = []
        for item in raw_list:
            job_id = str(item.get("id") or "")
            title = str(item.get("title") or "").strip()
            job_url = str(item.get("absolute_url") or company.careers_url).strip()
            loc_obj = item.get("location") or {}
            location = str(loc_obj.get("name") or "").strip()

            depts = item.get("departments") or []
            dept_names = ", ".join(
                str(d.get("name") or "") for d in depts if isinstance(d, dict) and d.get("name")
            )

            # Extrai metadados extras (ex: Employment Type / Workplace Type)
            emp_type_parts: List[str] = []
            for meta in item.get("metadata") or []:
                if isinstance(meta, dict):
                    m_name = str(meta.get("name") or "").lower()
                    m_val = meta.get("value")
                    if m_val and any(k in m_name for k in ("employment", "type", "seniority", "workplace", "location", "modelo")):
                        emp_type_parts.append(str(m_val))

            raw_content = str(item.get("content") or "")
            unescaped_desc = html.unescape(raw_content)

            jobs.append(
                RawJob(
                    external_id=f"gh-{slug}-{job_id}",
                    title=title,
                    url=job_url,
                    location=location,
                    department=dept_names,
                    employment_type=" | ".join(emp_type_parts),
                    description=unescaped_desc,
                    published_at=item.get("updated_at") or item.get("first_published"),
                    source_type=f"greenhouse:{slug}",
                )
            )

        return ConnectorResult(
            jobs=jobs,
            source_label=f"Greenhouse API ({slug})",
            note=f"{len(jobs)} vagas totais lidas via JSON oficial",
        )
