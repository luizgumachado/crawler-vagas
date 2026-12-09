from __future__ import annotations

import asyncio
import os
from typing import Dict, List, Optional, Tuple
from pydantic import BaseModel, Field

from .filters import build_heuristic_summary, clean_html_text
from .models import (
    CategoryType,
    CompanyConfig,
    EnrichedJob,
    RawJob,
    SeniorityType,
    WorkModelType,
)


class AIJobVerdict(BaseModel):
    uid: str
    is_target_profile: bool = Field(
        description=(
            "True SOMENTE se for vaga/programa de entrada (Estágio, Júnior, Bolsista P&D, Bootcamp/Trainee) "
            "nas áreas de Engenharia de Software, Desenvolvimento, IA/ML, Dados ou Cloud/TI. "
            "False se exigir nível Pleno/Sênior/Especialista/Gestão ou for área não-técnica."
        )
    )
    seniority: SeniorityType
    category: CategoryType
    work_model: WorkModelType
    tech_tags: List[str] = Field(default_factory=list, description="Até 6 tecnologias principais padronizadas")
    summary_pt: str = Field(
        description="Resumo objetivo em português (máximo 220 caracteres) com foco técnico, requisitos e local/modelo."
    )


class BatchVerdictResponse(BaseModel):
    verdicts: List[AIJobVerdict]


class GeminiJobEnricher:
    """
    Estágio 2 do Pipeline: classifica e resume em lote APENAS vagas inéditas que passaram
    pelo pré-filtro determinístico. Possui limite rígido de chamadas por execução para
    nunca estourar a cota gratuita do Google AI Studio / Google AI Pro.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        batch_size: int = 10,
        max_calls_per_run: int = 12,
    ) -> None:
        self.api_key = (api_key or os.getenv("GEMINI_API_KEY") or "").strip()
        self.batch_size = batch_size
        self.max_calls_per_run = max_calls_per_run
        self.calls_made = 0
        self.model_candidates = [
            os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
            "gemini-2.5-flash-lite",
        ]

    @property
    def enabled(self) -> bool:
        return bool(self.api_key)

    async def enrich_new_jobs(
        self,
        candidates: List[Tuple[CompanyConfig, RawJob, EnrichedJob]],
    ) -> Tuple[List[EnrichedJob], List[EnrichedJob]]:
        """
        Recebe lista de (company, raw_job, heuristic_enriched_job) inéditas.
        Retorna (accepted_jobs, rejected_by_ai_jobs).
        Se GEMINI_API_KEY não estiver definida ou a cota preventiva terminar,
        mantém o resultado determinístico com resumo heurístico.
        """
        if not candidates or not self.enabled:
            return [item[2] for item in candidates], []

        accepted: List[EnrichedJob] = []
        rejected: List[EnrichedJob] = []

        for start in range(0, len(candidates), self.batch_size):
            chunk = candidates[start : start + self.batch_size]
            if self.calls_made >= self.max_calls_per_run:
                # Preserva os restantes com classificação determinística sem estourar cota
                accepted.extend(item[2] for item in chunk)
                continue

            verdict_map = await asyncio.to_thread(self._call_gemini_batch_sync, chunk)
            self.calls_made += 1

            if verdict_map is None:
                accepted.extend(item[2] for item in chunk)
                continue

            for comp, raw_job, draft_job in chunk:
                verdict = verdict_map.get(draft_job.uid)
                if verdict is None:
                    accepted.append(draft_job)
                    continue

                # Validação adicional de regra geográfica do Grupo 1 (Nacional 100% Remoto)
                if comp.group == "nacional_remoto" and verdict.work_model != "Remoto":
                    loc_low = draft_job.location.lower()
                    if "salvador" not in loc_low and "bahia" not in loc_low and "camaçari" not in loc_low:
                        rejected.append(draft_job)
                        continue

                if not verdict.is_target_profile:
                    rejected.append(draft_job)
                    continue

                draft_job.seniority = verdict.seniority
                draft_job.category = verdict.category
                draft_job.work_model = verdict.work_model
                if verdict.tech_tags:
                    draft_job.tech_tags = verdict.tech_tags[:8]
                if verdict.summary_pt:
                    draft_job.summary_pt = verdict.summary_pt.strip()
                else:
                    draft_job.summary_pt = build_heuristic_summary(
                        comp,
                        raw_job,
                        draft_job.seniority,
                        draft_job.category,
                        draft_job.work_model,
                        draft_job.tech_tags,
                        clean_html_text(raw_job.description, 600),
                    )
                draft_job.enriched_by_ai = True
                accepted.append(draft_job)

        return accepted, rejected

    def _call_gemini_batch_sync(
        self,
        chunk: List[Tuple[CompanyConfig, RawJob, EnrichedJob]],
    ) -> Optional[Dict[str, AIJobVerdict]]:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=self.api_key)
        entries_text = []
        for comp, raw, draft in chunk:
            desc_snippet = clean_html_text(raw.description, max_chars=900)
            entries_text.append(
                f"UID: {draft.uid}\n"
                f"Empresa: {comp.name} (Grupo: {comp.group})\n"
                f"Título: {raw.title}\n"
                f"Local/Modelo bruto: {raw.location} | {raw.employment_type}\n"
                f"Departamento: {raw.department}\n"
                f"Descrição (trecho): {desc_snippet}\n"
            )

        prompt = (
            "Você é um classificador rigoroso de vagas de tecnologia no Brasil.\n"
            "Avalie cada vaga abaixo para um radar focado EXCLUSIVAMENTE em:\n"
            "- Nível: Estágio, Júnior, Bolsa de Pesquisa/Iniciação Tecnológica ou Bootcamp/Trainee de entrada.\n"
            "- Áreas: Engenharia de Software (Backend, Frontend, Fullstack, Mobile, Cloud/DevOps/QA), "
            "Inteligência Artificial / Machine Learning, ou Dados & Analytics.\n"
            "- Rejeite (is_target_profile = false) qualquer vaga que exija experiência de nível Pleno, Sênior, "
            "Tech Lead, Especialista ou Gestão, ou que não seja de Computação/Dados/IA.\n\n"
            "VAGAS PARA AVALIAR:\n---\n"
            + "\n---\n".join(entries_text)
        )

        for model_name in dict.fromkeys(self.model_candidates):
            try:
                resp = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        temperature=0.1,
                        response_mime_type="application/json",
                        response_schema=BatchVerdictResponse,
                    ),
                )
                parsed = BatchVerdictResponse.model_validate_json(resp.text or "{}")
                return {v.uid: v for v in parsed.verdicts}
            except Exception:
                continue
        return None
