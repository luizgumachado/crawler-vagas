from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional

from ..models import CompanyConfig, RawJob, SourceConfig, WorkModelType
from .base import BaseConnector, BoardNotAvailableError, ConnectorResult, PoliteHttpClient


class LeverConnector(BaseConnector):
    """Conector oficial da Postings API pública da Lever (JSON sem autenticação)."""

    async def fetch(
        self,
        company: CompanyConfig,
        source: SourceConfig,
        http: PoliteHttpClient,
    ) -> ConnectorResult:
        slug = (source.slug or "").strip()
        if not slug:
            raise BoardNotAvailableError("Lever slug ausente")

        endpoints = [
            f"https://api.lever.co/v0/postings/{slug}",
            f"https://api.eu.lever.co/v0/postings/{slug}",
        ]

        data = None
        for api_url in endpoints:
            resp = await http.get(
                api_url,
                params={"mode": "json"},
                headers={"Accept": "application/json"},
            )
            if resp.status_code == 200:
                parsed = resp.json()
                if isinstance(parsed, list):
                    data = parsed
                    break

        if data is None:
            raise BoardNotAvailableError(f"Board Lever '{slug}' não encontrado")

        jobs: List[RawJob] = []
        for item in data:
            if not isinstance(item, dict):
                continue
            job_id = str(item.get("id") or "")
            title = str(item.get("text") or "").strip()
            job_url = str(item.get("hostedUrl") or item.get("applyUrl") or company.careers_url).strip()
            cats = item.get("categories") or {}
            location = str(cats.get("location") or "").strip()
            all_locs = cats.get("allLocations") or []
            if isinstance(all_locs, list) and all_locs:
                location = ", ".join(str(x) for x in all_locs)

            dept = " / ".join(
                str(cats.get(k) or "") for k in ("department", "team") if cats.get(k)
            )
            commitment = str(cats.get("commitment") or "")
            workplace = str(item.get("workplaceType") or "").lower()
            hint: Optional[WorkModelType] = None
            if workplace == "remote":
                hint = "Remoto"
            elif workplace == "hybrid":
                hint = "Híbrido"
            elif workplace == "onsite":
                hint = "Presencial"

            created_ms = item.get("createdAt")
            pub_iso = None
            if isinstance(created_ms, (int, float)) and created_ms > 0:
                pub_iso = datetime.fromtimestamp(created_ms / 1000.0, tz=timezone.utc).isoformat()

            desc = str(item.get("descriptionPlain") or item.get("description") or "")

            jobs.append(
                RawJob(
                    external_id=f"lever-{slug}-{job_id}",
                    title=title,
                    url=job_url,
                    location=location,
                    work_model_hint=hint,
                    department=dept,
                    employment_type=commitment,
                    description=desc,
                    published_at=pub_iso,
                    source_type=f"lever:{slug}",
                )
            )

        return ConnectorResult(
            jobs=jobs,
            source_label=f"Lever API ({slug})",
            note=f"{len(jobs)} vagas lidas via Lever Postings API",
        )
