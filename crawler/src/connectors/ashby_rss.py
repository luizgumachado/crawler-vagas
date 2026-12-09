from __future__ import annotations

import xml.etree.ElementTree as ET
from typing import List, Optional

from ..models import CompanyConfig, RawJob, SourceConfig, WorkModelType
from .base import BaseConnector, BoardNotAvailableError, ConnectorResult, PoliteHttpClient


class AshbyConnector(BaseConnector):
    """Conector oficial da Posting API pública da AshbyHQ (ex.: Nubank)."""

    async def fetch(
        self,
        company: CompanyConfig,
        source: SourceConfig,
        http: PoliteHttpClient,
    ) -> ConnectorResult:
        slug = (source.slug or "").strip()
        if not slug:
            raise BoardNotAvailableError("Ashby slug ausente")

        api_url = f"https://api.ashbyhq.com/posting-api/job-board/{slug}"
        resp = await http.get(api_url, headers={"Accept": "application/json"})
        if resp.status_code != 200:
            raise BoardNotAvailableError(f"Ashby HTTP {resp.status_code} para '{slug}'")

        data = resp.json()
        raw_list = data.get("jobs")
        if not isinstance(raw_list, list):
            raise BoardNotAvailableError(f"Payload inválido da Ashby para '{slug}'")

        jobs: List[RawJob] = []
        for item in raw_list:
            if not isinstance(item, dict) or item.get("isListed") is False:
                continue
            jid = str(item.get("id") or "")
            title = str(item.get("title") or "").strip()
            if not title:
                continue

            jurl = str(item.get("jobUrl") or item.get("applyUrl") or company.careers_url)
            loc = str(item.get("location") or "").strip()
            sec_locs = item.get("secondaryLocations") or []
            if isinstance(sec_locs, list) and sec_locs:
                extra_locs = [
                    str(sl.get("location") if isinstance(sl, dict) else sl)
                    for sl in sec_locs
                ]
                loc = ", ".join([loc] + [x for x in extra_locs if x]).strip(", ")

            wp = str(item.get("workplaceType") or "").lower()
            is_rem = bool(item.get("isRemote"))
            hint: Optional[WorkModelType] = None
            if wp == "remote" or (is_rem and wp not in ("hybrid", "onsite")):
                hint = "Remoto"
            elif wp == "hybrid":
                hint = "Híbrido"
            elif wp == "onsite":
                hint = "Presencial"

            dept = " / ".join(
                str(item.get(k) or "") for k in ("department", "team") if item.get(k)
            )
            emp_type = str(item.get("employmentType") or "")
            desc = str(item.get("descriptionPlain") or item.get("descriptionHtml") or "")

            jobs.append(
                RawJob(
                    external_id=f"ashby-{slug}-{jid}",
                    title=title,
                    url=jurl,
                    location=loc,
                    work_model_hint=hint,
                    department=dept,
                    employment_type=emp_type,
                    description=desc,
                    published_at=item.get("publishedAt"),
                    source_type=f"ashby:{slug}",
                )
            )

        return ConnectorResult(
            jobs=jobs,
            source_label=f"Ashby API ({slug})",
            note=f"{len(jobs)} vagas lidas via Ashby Posting API",
        )


class RssJobFeedConnector(BaseConnector):
    """Conector para feeds XML/RSS públicos de vagas (ex.: Teamtailor `/jobs.rss` usado pela Loft)."""

    async def fetch(
        self,
        company: CompanyConfig,
        source: SourceConfig,
        http: PoliteHttpClient,
    ) -> ConnectorResult:
        feed_url = (source.url or "").strip()
        if not feed_url:
            raise BoardNotAvailableError("RSS URL ausente")

        resp = await http.get(feed_url, use_cache=True)
        if resp.status_code != 200:
            raise BoardNotAvailableError(f"RSS HTTP {resp.status_code} em {feed_url}")

        try:
            root = ET.fromstring(resp.text)
        except ET.ParseError as exc:
            raise BoardNotAvailableError(f"XML inválido em {feed_url}: {exc}") from exc

        ns = {"tt": "https://teamtailor.com/locations"}
        jobs: List[RawJob] = []

        for item in root.findall(".//item"):
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or company.careers_url).strip()
            guid = (item.findtext("guid") or link).strip()
            desc = (item.findtext("description") or "").strip()
            pub_date = (item.findtext("pubDate") or "").strip() or None

            remote_status = ""
            locs: List[str] = []
            for child in list(item):
                tag_low = child.tag.lower()
                if tag_low.endswith("remotestatus") and child.text:
                    remote_status = child.text.strip().lower()
                elif tag_low.endswith("location") or tag_low.endswith("city") or tag_low.endswith("country"):
                    txt = "".join(child.itertext()).strip()
                    if txt:
                        locs.append(txt)

            hint: Optional[WorkModelType] = None
            if "fully" in remote_status or remote_status == "remote":
                hint = "Remoto"
            elif "hybrid" in remote_status:
                hint = "Híbrido"
            elif "none" in remote_status:
                hint = "Presencial"

            loc_str = " - ".join(locs) if locs else ("Remoto - Brasil" if hint == "Remoto" else "")
            if not title:
                continue

            jobs.append(
                RawJob(
                    external_id=f"rss-{company.id}-{guid}",
                    title=title,
                    url=link,
                    location=loc_str,
                    work_model_hint=hint,
                    description=desc,
                    published_at=pub_date,
                    source_type="rss_feed",
                )
            )

        return ConnectorResult(
            jobs=jobs,
            source_label="RSS Job Feed (XML)",
            note=f"{len(jobs)} vagas lidas do feed RSS oficial",
        )
