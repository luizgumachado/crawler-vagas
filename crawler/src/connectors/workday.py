from __future__ import annotations

from typing import Dict, List, Optional

from ..models import CompanyConfig, RawJob, SourceConfig, WorkModelType
from .base import BaseConnector, BoardNotAvailableError, ConnectorResult, PoliteHttpClient


class WorkdayConnector(BaseConnector):
    """Conector para o endpoint JSON público CXS do Workday (`myworkdayjobs.com`)."""

    async def fetch(
        self,
        company: CompanyConfig,
        source: SourceConfig,
        http: PoliteHttpClient,
    ) -> ConnectorResult:
        tenant = (source.tenant or "").strip()
        shard = (source.shard or "wd5").strip()
        site = (source.site or "Careers").strip()
        if not tenant:
            raise BoardNotAvailableError("Workday tenant ausente")

        base_host = f"https://{tenant}.{shard}.myworkdayjobs.com"
        api_url = f"{base_host}/wday/cxs/{tenant}/{site}/jobs"
        terms = source.search_terms or [""]

        collected: Dict[str, RawJob] = {}
        endpoint_valid = False

        for term in terms:
            offset = 0
            limit = 20
            # Limite cortês de 3 páginas (60 vagas por termo) para evitar rate-limit 429
            for _ in range(3):
                payload = {
                    "appliedFacets": {},
                    "limit": limit,
                    "offset": offset,
                    "searchText": term,
                }
                resp = await http.post_json(
                    api_url,
                    payload,
                    headers={
                        "Origin": base_host,
                        "Referer": f"{base_host}/{site}",
                    },
                )
                if resp.status_code != 200:
                    break

                try:
                    data = resp.json()
                except Exception:
                    break

                postings = data.get("jobPostings")
                if not isinstance(postings, list):
                    break

                endpoint_valid = True
                for post in postings:
                    if not isinstance(post, dict):
                        continue
                    title = str(post.get("title") or "").strip()
                    ext_path = str(post.get("externalPath") or "").strip()
                    if not title or not ext_path:
                        continue

                    full_url = f"{base_host}/pt-BR/{site}{ext_path}"
                    loc_text = str(post.get("locationsText") or "").strip()
                    remote_type = str(post.get("remoteType") or "").lower()
                    hint: Optional[WorkModelType] = None
                    if "remote" in remote_type or "remoto" in remote_type:
                        hint = "Remoto"
                    elif "hybrid" in remote_type or "híbrido" in remote_type:
                        hint = "Híbrido"

                    bullets = post.get("bulletFields") or []
                    bullet_str = " | ".join(str(b) for b in bullets if b)

                    raw = RawJob(
                        external_id=f"wd-{tenant}-{ext_path}",
                        title=title,
                        url=full_url,
                        location=f"{loc_text} ({post.get('remoteType')})" if post.get("remoteType") else loc_text,
                        work_model_hint=hint,
                        description=bullet_str,
                        published_at=None,
                        source_type=f"workday:{tenant}",
                    )
                    collected[raw.external_id] = raw

                total = int(data.get("total") or 0)
                offset += limit
                if len(postings) < limit or (total and offset >= total):
                    break

        if not endpoint_valid:
            raise BoardNotAvailableError(f"Workday CXS indisponível em {api_url}")

        return ConnectorResult(
            jobs=list(collected.values()),
            source_label=f"Workday CXS ({tenant})",
            note=f"{len(collected)} vagas lidas via endpoint JSON CXS",
        )


class SmartRecruitersConnector(BaseConnector):
    """Conector oficial da Posting API pública do SmartRecruiters."""

    async def fetch(
        self,
        company: CompanyConfig,
        source: SourceConfig,
        http: PoliteHttpClient,
    ) -> ConnectorResult:
        comp_id = (source.company_id or "").strip()
        if not comp_id:
            raise BoardNotAvailableError("SmartRecruiters company_id ausente")

        api_url = f"https://api.smartrecruiters.com/v1/companies/{comp_id}/postings"
        country_filter = (source.country_filter or "").strip().lower()

        jobs: List[RawJob] = []
        offset = 0
        limit = 100
        valid = False

        for _ in range(3):
            params: Dict[str, object] = {"limit": limit, "offset": offset}
            resp = await http.get(api_url, params=params, headers={"Accept": "application/json"})
            if resp.status_code != 200:
                break
            data = resp.json()
            content = data.get("content")
            if not isinstance(content, list):
                break

            valid = True
            for item in content:
                if not isinstance(item, dict):
                    continue
                loc = item.get("location") or {}
                country = str(loc.get("country") or "").lower()
                if country_filter and country and country != country_filter:
                    continue

                post_id = str(item.get("id") or item.get("uuid") or "")
                title = str(item.get("name") or "").strip()
                city = str(loc.get("city") or "").strip()
                region = str(loc.get("region") or "").strip()
                is_remote = bool(loc.get("remote"))
                is_hybrid = bool(loc.get("hybrid"))

                hint: Optional[WorkModelType] = (
                    "Remoto" if is_remote else ("Híbrido" if is_hybrid else None)
                )
                loc_str = " - ".join(
                    p for p in (city, region, country.upper(), "Remoto" if is_remote else "") if p
                )
                dept = str((item.get("department") or {}).get("label") or "")
                emp = str((item.get("typeOfEmployment") or {}).get("label") or "")

                jobs.append(
                    RawJob(
                        external_id=f"sr-{comp_id}-{post_id}",
                        title=title,
                        url=f"https://jobs.smartrecruiters.com/{comp_id}/{post_id}",
                        location=loc_str,
                        work_model_hint=hint,
                        department=dept,
                        employment_type=emp,
                        published_at=item.get("releasedDate"),
                        source_type=f"smartrecruiters:{comp_id}",
                    )
                )

            total_found = int(data.get("totalFound") or 0)
            offset += limit
            if len(content) < limit or offset >= total_found:
                break

        if not valid:
            raise BoardNotAvailableError(f"SmartRecruiters '{comp_id}' indisponível")

        return ConnectorResult(
            jobs=jobs,
            source_label=f"SmartRecruiters API ({comp_id})",
            note=f"{len(jobs)} vagas filtradas via SmartRecruiters REST API",
        )
