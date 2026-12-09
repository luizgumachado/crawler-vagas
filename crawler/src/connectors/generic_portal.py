from __future__ import annotations

import json
import re
from typing import Any, Dict, List
from urllib.parse import urljoin
from bs4 import BeautifulSoup

from ..models import CompanyConfig, RawJob, SourceConfig
from .base import BaseConnector, BoardNotAvailableError, ConnectorResult, PoliteHttpClient

JOB_HREF_PATTERNS = re.compile(
    r"(?:/job/|/jobs/|/vaga/|/vagas/|/carreira/|/careers/.+/|/edital|/oportunidade)",
    re.I,
)

NOISE_LINK_TITLES = {
    "vagas",
    "ver vagas",
    "todas as vagas",
    "carreiras",
    "trabalhe conosco",
    "saiba mais",
    "leia mais",
    "apply",
    "apply now",
    "candidatar-se",
    "login",
    "entrar",
    "cadastre-se",
}


class SuccessFactorsConnector(BaseConnector):
    """
    Conector para SAP SuccessFactors Career Site Builder (ex.: GFT, EY, Nestlé).
    Lê a tabela SSR padrão (`tr.data-row` / `a.jobTitle-link`) com cache condicional.
    """

    async def fetch(
        self,
        company: CompanyConfig,
        source: SourceConfig,
        http: PoliteHttpClient,
    ) -> ConnectorResult:
        base_url = (source.base_url or company.careers_url).rstrip("/")
        search_path = source.search_path or "/search/"
        loc_q = source.location_query or "Brazil"

        url = f"{base_url}{search_path}"
        resp = await http.get(
            url,
            params={"q": "", "locationsearch": loc_q, "startrow": "0"},
        )
        if resp.status_code != 200:
            raise BoardNotAvailableError(f"SuccessFactors HTTP {resp.status_code} em {url}")

        soup = BeautifulSoup(resp.text, "html.parser")
        rows = soup.select("tr.data-row")
        jobs: Dict[str, RawJob] = {}

        for row in rows:
            link = row.select_one("a.jobTitle-link") or row.find("a", href=True)
            if not link:
                continue
            title = link.get_text(" ", strip=True)
            href = urljoin(base_url + "/", str(link.get("href") or ""))
            loc_el = row.select_one("span.jobLocation") or row.select_one(".jobLocation")
            loc_text = loc_el.get_text(" ", strip=True) if loc_el else loc_q
            dept_el = row.select_one("span.jobDepartment") or row.select_one("span.jobFacility")
            dept_text = dept_el.get_text(" ", strip=True) if dept_el else ""

            if title:
                raw = RawJob(
                    external_id=f"sf-{company.id}-{href}",
                    title=title,
                    url=href,
                    location=loc_text,
                    department=dept_text,
                    source_type="successfactors",
                )
                jobs[raw.external_id] = raw

        if not rows and "jobTitle-link" not in resp.text and "SAP" not in resp.text and "career" not in resp.text.lower():
            raise BoardNotAvailableError(f"Layout SuccessFactors não detectado em {url}")

        return ConnectorResult(
            jobs=list(jobs.values()),
            source_label=f"SAP SuccessFactors ({base_url.replace('https://', '')})",
            note=f"{len(jobs)} vagas encontradas para {loc_q}",
        )


class GenericPortalConnector(BaseConnector):
    """
    Conector resiliente para portais próprios e murais de institutos (ex.: CEPEDI, Softwell, Escavador, Stone):
    1) JSON-LD Schema.org (`@type: JobPosting`)
    2) Endpoint JSON direto (ex.: Thoughtworks `/rest/careers/jobs`)
    3) Dados SSR `__NEXT_DATA__`
    4) Links estruturados de vagas/editais no HTML estático (com cache ETag).
    """

    async def fetch(
        self,
        company: CompanyConfig,
        source: SourceConfig,
        http: PoliteHttpClient,
    ) -> ConnectorResult:
        target_url = (source.url or company.careers_url).strip()
        resp = await http.get(target_url, use_cache=True)
        if resp.status_code >= 400:
            raise BoardNotAvailableError(f"Portal {target_url} retornou HTTP {resp.status_code}")

        content_type = resp.headers.get("content-type", "").lower()
        if "application/json" in content_type:
            json_jobs = self._parse_direct_json(company, target_url, resp.text)
            if json_jobs is not None:
                return ConnectorResult(
                    jobs=json_jobs,
                    source_label="Portal JSON Feed",
                    note=f"{len(json_jobs)} vagas lidas do JSON do portal",
                )

        soup = BeautifulSoup(resp.text, "html.parser")

        # 1. Schema.org JobPosting (application/ld+json)
        ld_jobs = self._extract_json_ld_jobs(company, target_url, soup)
        if ld_jobs:
            return ConnectorResult(
                jobs=ld_jobs,
                source_label="Portal Schema.org (JSON-LD)",
                note=f"{len(ld_jobs)} vagas extraídas via metadados JobPosting",
            )

        # 2. Next.js __NEXT_DATA__ genérico
        nd_jobs = self._extract_generic_next_data(company, target_url, soup)
        if nd_jobs:
            return ConnectorResult(
                jobs=nd_jobs,
                source_label="Portal SSR (__NEXT_DATA__)",
                note=f"{len(nd_jobs)} vagas extraídas do payload SSR",
            )

        # 3. Links estruturados de vagas/editais no HTML
        anchor_jobs = self._extract_anchor_jobs(company, target_url, soup)
        return ConnectorResult(
            jobs=anchor_jobs,
            source_label="Portal Oficial (HTML/ETag)",
            note=(
                f"{len(anchor_jobs)} links de vagas/editais detectados"
                if anchor_jobs
                else "Portal acessível (sem links individuais de vagas no HTML inicial)"
            ),
        )

    def _parse_direct_json(self, company: CompanyConfig, base_url: str, raw_text: str) -> List[RawJob] | None:
        try:
            data = json.loads(raw_text)
        except Exception:
            return None

        items = None
        if isinstance(data, list):
            items = data
        elif isinstance(data, dict):
            for key in ("jobs", "data", "results", "postings", "vacancies"):
                if isinstance(data.get(key), list):
                    items = data[key]
                    break
        if items is None:
            return None

        jobs: List[RawJob] = []
        for it in items:
            if not isinstance(it, dict):
                continue
            country = str(it.get("country") or "").lower()
            if country and "brazil" not in country and "brasil" not in country and country != "br":
                continue
            jid = str(it.get("id") or it.get("sourceSystemId") or it.get("slug") or "")
            title = str(it.get("name") or it.get("title") or "").strip()
            if not title:
                continue
            loc = str(it.get("location") or it.get("city") or it.get("country") or "")
            link = str(it.get("url") or it.get("link") or "")
            if not link and jid and "thoughtworks.com" in base_url:
                link = f"https://www.thoughtworks.com/pt-br/careers/jobs/{jid}"
            elif link.startswith("/"):
                link = urljoin(base_url, link)
            elif not link:
                link = company.careers_url

            jobs.append(
                RawJob(
                    external_id=f"json-{company.id}-{jid or title}",
                    title=title,
                    url=link,
                    location=loc,
                    work_model_hint="Remoto" if it.get("remoteEligible") or it.get("isRemote") else None,
                    department=str(it.get("role") or it.get("department") or ""),
                    published_at=str(it.get("updatedAt") or "") or None,
                    source_type="portal_json",
                )
            )
        return jobs

    def _extract_json_ld_jobs(
        self,
        company: CompanyConfig,
        base_url: str,
        soup: BeautifulSoup,
    ) -> List[RawJob]:
        jobs: List[RawJob] = []
        for tag in soup.find_all("script", type="application/ld+json"):
            if not tag.string:
                continue
            try:
                parsed = json.loads(tag.string)
            except Exception:
                continue
            nodes = parsed if isinstance(parsed, list) else [parsed]
            for node in nodes:
                if isinstance(node, dict) and "@graph" in node and isinstance(node["@graph"], list):
                    nodes.extend(node["@graph"])
            for node in nodes:
                if not isinstance(node, dict):
                    continue
                ntype = str(node.get("@type") or "")
                if "JobPosting" not in ntype:
                    continue
                title = str(node.get("title") or node.get("name") or "").strip()
                if not title:
                    continue
                url = str(node.get("url") or base_url).strip()
                loc_str = ""
                jloc = node.get("jobLocation")
                if isinstance(jloc, dict):
                    addr = jloc.get("address") or {}
                    if isinstance(addr, dict):
                        loc_str = " - ".join(
                            str(addr.get(k) or "")
                            for k in ("addressLocality", "addressRegion", "addressCountry")
                            if addr.get(k)
                        )
                if str(node.get("jobLocationType") or "").upper() == "TELECOMMUTE":
                    loc_str = f"{loc_str} - Remoto".strip(" -")

                jobs.append(
                    RawJob(
                        external_id=f"ld-{company.id}-{url}-{title}",
                        title=title,
                        url=urljoin(base_url, url),
                        location=loc_str,
                        employment_type=str(node.get("employmentType") or ""),
                        description=str(node.get("description") or ""),
                        published_at=str(node.get("datePosted") or "") or None,
                        source_type="json_ld",
                    )
                )
        return jobs

    def _extract_generic_next_data(
        self,
        company: CompanyConfig,
        base_url: str,
        soup: BeautifulSoup,
    ) -> List[RawJob]:
        tag = soup.find("script", id="__NEXT_DATA__")
        if not tag or not tag.string:
            return []
        try:
            payload = json.loads(tag.string)
        except Exception:
            return []

        found_lists: List[List[Dict[str, Any]]] = []

        def _walk(obj: Any, depth: int = 0) -> None:
            if depth > 6:
                return
            if isinstance(obj, dict):
                for k, v in obj.items():
                    if k.lower() in ("jobs", "positions", "vacancies", "openings", "vagas") and isinstance(v, list):
                        dict_items = [x for x in v if isinstance(x, dict) and (x.get("title") or x.get("name"))]
                        if dict_items:
                            found_lists.append(dict_items)
                    else:
                        _walk(v, depth + 1)
            elif isinstance(obj, list) and len(obj) <= 30:
                for item in obj:
                    _walk(item, depth + 1)

        _walk(payload)
        if not found_lists:
            return []

        jobs: List[RawJob] = []
        for item in found_lists[0]:
            title = str(item.get("title") or item.get("name") or "").strip()
            if not title:
                continue
            jid = str(item.get("id") or item.get("slug") or title)
            url = str(item.get("url") or item.get("absolute_url") or item.get("jobUrl") or base_url)
            loc = item.get("location")
            if isinstance(loc, dict):
                loc = loc.get("name") or loc.get("city") or ""
            jobs.append(
                RawJob(
                    external_id=f"next-{company.id}-{jid}",
                    title=title,
                    url=urljoin(base_url, str(url)),
                    location=str(loc or ""),
                    department=str(item.get("department") or item.get("area") or ""),
                    description=str(item.get("description") or ""),
                    source_type="portal_next_data",
                )
            )
        return jobs

    def _extract_anchor_jobs(
        self,
        company: CompanyConfig,
        base_url: str,
        soup: BeautifulSoup,
    ) -> List[RawJob]:
        jobs: Dict[str, RawJob] = {}
        for a in soup.find_all("a", href=True):
            href = str(a.get("href") or "").strip()
            if not href or href.startswith(("#", "javascript:", "mailto:")):
                continue
            full_url = urljoin(base_url, href)
            text = a.get_text(" ", strip=True)
            if not text or len(text) < 6 or len(text) > 140:
                continue
            if text.lower().strip() in NOISE_LINK_TITLES:
                continue

            is_external_ats = any(
                dom in full_url.lower()
                for dom in ("gupy.io/jobs/", "greenhouse.io/", "jobs.lever.co/", "solides.com.br/vaga")
            )
            if not (JOB_HREF_PATTERNS.search(full_url) or is_external_ats):
                continue

            raw = RawJob(
                external_id=f"html-{company.id}-{full_url}",
                title=text,
                url=full_url,
                location="Salvador / BA" if company.group == "salvador_rms" else "",
                source_type="portal_html",
            )
            jobs[raw.external_id] = raw
        return list(jobs.values())
