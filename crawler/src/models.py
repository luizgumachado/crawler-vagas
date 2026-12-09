from __future__ import annotations

import hashlib
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field

GroupType = Literal["nacional_remoto", "salvador_rms"]
SeniorityType = Literal[
    "Estágio",
    "Júnior",
    "Bolsa / Pesquisa",
    "Bootcamp / Trainee",
]
CategoryType = Literal[
    "Backend",
    "Fullstack",
    "Frontend",
    "IA & ML",
    "Dados & Analytics",
    "SWE Geral / Cloud",
]
WorkModelType = Literal["Remoto", "Híbrido", "Presencial"]
CrawlHealthType = Literal["ok", "empty", "manual_or_pending", "error"]


class SourceConfig(BaseModel):
    """Configuração flexível de uma estratégia de coleta para uma empresa."""

    type: Literal[
        "greenhouse",
        "gupy",
        "lever",
        "ashby",
        "rss",
        "workday",
        "smartrecruiters",
        "eightfold",
        "solides",
        "successfactors",
        "portal",
        "google_search",
    ]
    slug: Optional[str] = None
    subdomain: Optional[str] = None
    company_search: Optional[str] = None
    company_id: Optional[str] = None
    country_filter: Optional[str] = None
    tenant: Optional[str] = None
    shard: Optional[str] = None
    site: Optional[str] = None
    search_terms: List[str] = Field(default_factory=list)
    host: Optional[str] = None
    domain: Optional[str] = None
    location: Optional[str] = None
    base_url: Optional[str] = None
    search_path: Optional[str] = None
    location_query: Optional[str] = None
    url: Optional[str] = None
    query: Optional[str] = None
    extra: Dict[str, Any] = Field(default_factory=dict)


class CompanyConfig(BaseModel):
    """Representa uma das 50 empresas mapeadas na especificação."""

    id: str
    index: int
    name: str
    group: GroupType
    sector: str
    ats_label: str
    careers_url: str
    notes: str
    sources: List[SourceConfig]


class CatalogFile(BaseModel):
    companies: List[CompanyConfig]


class RawJob(BaseModel):
    """Vaga bruta extraída por qualquer conector antes da normalização/enriquecimento."""

    external_id: str
    title: str
    url: str
    location: str = ""
    work_model_hint: Optional[WorkModelType] = None
    department: str = ""
    employment_type: str = ""
    description: str = ""
    published_at: Optional[str] = None
    source_type: str = "unknown"

    def make_uid(self, company_id: str) -> str:
        raw_key = f"{company_id}::{self.external_id or self.url}".strip().lower()
        digest = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()[:16]
        return f"{company_id}-{digest}"


class EnrichedJob(BaseModel):
    """Vaga validada, normalizada e pronta para persistência e exibição no Angular."""

    uid: str
    company_id: str
    company_index: int
    company_name: str
    group: GroupType
    sector: str
    title: str
    url: str
    location: str
    work_model: WorkModelType
    seniority: SeniorityType
    category: CategoryType
    tech_tags: List[str] = Field(default_factory=list)
    summary_pt: str = ""
    match_keywords: List[str] = Field(default_factory=list)
    source_type: str
    published_at: Optional[str] = None
    first_seen_at: str
    last_seen_at: str
    is_active: bool = True
    enriched_by_ai: bool = False


class CompanyCrawlStatus(BaseModel):
    """Status de saúde e métricas da última varredura de cada empresa."""

    company_id: str
    index: int
    name: str
    group: GroupType
    sector: str
    ats_label: str
    careers_url: str
    notes: str
    active_source: str = "-"
    status: CrawlHealthType = "manual_or_pending"
    raw_found: int = 0
    active_filtered_count: int = 0
    last_checked_at: str
    message: str = ""
