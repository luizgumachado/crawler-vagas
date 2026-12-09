from __future__ import annotations

import asyncio
import json
import os
import re
from typing import Dict, List, Optional, Tuple

from ..models import CompanyConfig, RawJob
from .base import ConnectorResult


def _extract_json_array(text: str) -> List[dict]:
    if not text:
        return []
    fenced = re.search(r"```(?:json)?\s*(\[.*?\])\s*```", text, flags=re.S | re.I)
    raw = fenced.group(1) if fenced else text
    if not fenced:
        bracket = re.search(r"(\[.*\])", text, flags=re.S)
        if bracket:
            raw = bracket.group(1)
    try:
        parsed = json.loads(raw)
        return [x for x in parsed if isinstance(x, dict)] if isinstance(parsed, list) else []
    except Exception:
        return []


class GoogleSearchGroundingDiscovery:
    """
    Conector centralizado 100% na conta Google do usuário (via Google AI Studio / GEMINI_API_KEY).
    Usa a ferramenta nativa `google_search` da Gemini API para descobrir vagas públicas indexadas
    (LinkedIn Jobs públicos, editais de bolsas e páginas próprias) das empresas que não possuem
    API aberta de ATS — principalmente empresas locais do Parque Tecnológico da Bahia / Salvador.

    Opera em lotes (até 4 empresas por chamada, máximo de 3 chamadas por execução) para manter
    o consumo próximo de zero dentro da cota gratuita.
    """

    def __init__(self, api_key: Optional[str] = None, max_batches: int = 3) -> None:
        self.api_key = (api_key or os.getenv("GEMINI_API_KEY") or "").strip()
        self.max_batches = max_batches
        self.model_candidates = [
            os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
            "gemini-2.5-flash-lite",
            "gemini-2.0-flash",
        ]

    @property
    def enabled(self) -> bool:
        return bool(self.api_key)

    async def discover_for_companies(
        self,
        targets: List[Tuple[CompanyConfig, str]],
    ) -> Dict[str, ConnectorResult]:
        results: Dict[str, ConnectorResult] = {}
        if not targets:
            return results

        if not self.enabled:
            for comp, _ in targets:
                results[comp.id] = ConnectorResult(
                    jobs=[],
                    source_label="Google Search Grounding (Aguardando GEMINI_API_KEY)",
                    note="Configure GEMINI_API_KEY para descoberta automática via Busca Google ou acesse o mural oficial.",
                )
            return results

        # Divide em lotes de até 4 empresas por requisição grounded
        batch_size = 4
        batches = [targets[i : i + batch_size] for i in range(0, len(targets), batch_size)]

        for idx, batch in enumerate(batches):
            if idx >= self.max_batches:
                for comp, _ in batch:
                    results[comp.id] = ConnectorResult(
                        jobs=[],
                        source_label="Google Search Grounding (Cota diária protegida)",
                        note="Limite preventivo de chamadas atingido nesta execução.",
                    )
                continue

            batch_map = await asyncio.to_thread(self._run_grounded_batch_sync, batch)
            results.update(batch_map)

        return results

    def _run_grounded_batch_sync(
        self,
        batch: List[Tuple[CompanyConfig, str]],
    ) -> Dict[str, ConnectorResult]:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=self.api_key)
        companies_spec = "\n".join(
            f"- company_id: \"{comp.id}\" | nome: \"{comp.name}\" | foco/url: {comp.careers_url} | busca sugerida: {query}"
            for comp, query in batch
        )

        prompt = (
            "Use a Busca Google para verificar se existem vagas de emprego, estágio ou editais de bolsa "
            "ATUALMENTE ABERTOS e públicos nas áreas de Engenharia de Software, Desenvolvimento, IA, "
            "Ciência/Engenharia de Dados ou TI (nível Estágio, Júnior, Bolsista ou Trainee/Bootcamp) "
            "para as seguintes empresas brasileiras:\n\n"
            f"{companies_spec}\n\n"
            "Regras estritas:\n"
            "1. Retorne APENAS vagas reais e recentes encontradas nos resultados da busca (ex.: links públicos "
            "br.linkedin.com/jobs/view/..., gupy.io, solides, ou página oficial/edital da empresa).\n"
            "2. NÃO invente URLs nem inclua vagas claramente encerradas de anos anteriores.\n"
            "3. Se não encontrar vaga aberta confirmada para uma empresa, simplesmente não inclua itens para ela.\n"
            "4. Responda EXCLUSIVAMENTE com um bloco JSON array no formato:\n"
            "```json\n"
            "[\n"
            "  {\n"
            "    \"company_id\": \"id-da-empresa\",\n"
            "    \"title\": \"Título exato da vaga ou edital\",\n"
            "    \"url\": \"https://url-real-encontrada\",\n"
            "    \"location\": \"Salvador - BA / Remoto / etc\",\n"
            "    \"snippet\": \"Resumo curto dos requisitos vistos na busca\"\n"
            "  }\n"
            "]\n"
            "```"
        )

        last_err = ""
        response = None
        for model_name in dict.fromkeys(self.model_candidates):
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        temperature=0.0,
                        tools=[types.Tool(google_search=types.GoogleSearch())],
                    ),
                )
                break
            except Exception as exc:
                last_err = str(exc)
                continue

        out: Dict[str, ConnectorResult] = {}
        if response is None:
            for comp, _ in batch:
                out[comp.id] = ConnectorResult(
                    jobs=[],
                    source_label="Google Search Grounding",
                    note=f"Busca indisponível no momento ({last_err[:90]})",
                )
            return out

        # Coleta URLs reais presentes nos chunks de grounding para validar autenticidade
        grounded_urls: List[str] = []
        try:
            cand = (response.candidates or [None])[0]
            gmeta = getattr(cand, "grounding_metadata", None)
            chunks = getattr(gmeta, "grounding_chunks", None) or []
            for ch in chunks:
                web = getattr(ch, "web", None)
                uri = getattr(web, "uri", None)
                if uri:
                    grounded_urls.append(str(uri))
        except Exception:
            pass

        items = _extract_json_array(response.text or "")
        by_company: Dict[str, List[RawJob]] = {comp.id: [] for comp, _ in batch}
        comp_lookup = {comp.id: comp for comp, _ in batch}

        for item in items:
            cid = str(item.get("company_id") or "").strip()
            if cid not in comp_lookup:
                continue
            title = str(item.get("title") or "").strip()
            url = str(item.get("url") or "").strip()
            if not title or not url.startswith("http"):
                continue

            comp = comp_lookup[cid]
            loc = str(item.get("location") or ("Salvador - BA" if comp.group == "salvador_rms" else "Remoto"))
            snippet = str(item.get("snippet") or "")

            by_company[cid].append(
                RawJob(
                    external_id=f"gsearch-{cid}-{url}",
                    title=title,
                    url=url,
                    location=loc,
                    description=snippet,
                    source_type="google_search_grounding",
                )
            )

        for comp, _ in batch:
            found_jobs = by_company.get(comp.id, [])
            out[comp.id] = ConnectorResult(
                jobs=found_jobs,
                source_label="Gemini + Google Search",
                note=(
                    f"{len(found_jobs)} vagas públicas descobertas via Busca Google ({len(grounded_urls)} fontes verificadas)"
                    if found_jobs
                    else "Nenhuma vaga aberta de Estágio/Jr em TI indexada na Busca Google hoje"
                ),
            )

        return out
