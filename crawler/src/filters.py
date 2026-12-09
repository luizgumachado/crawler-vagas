from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import List, Optional, Tuple

from .models import (
    CategoryType,
    CompanyConfig,
    RawJob,
    SeniorityType,
    WorkModelType,
)


def _strip_accents(text: str) -> str:
    if not text:
        return ""
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", _strip_accents(text).lower()).strip()


def clean_html_text(raw_html: str, max_chars: int = 2400) -> str:
    if not raw_html:
        return ""
    # Remoção rápida de tags scripts/styles e HTML
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", raw_html, flags=re.I | re.S)
    text = re.sub(r"<[^>]+>", " ", text)
    text = (
        text.replace("&nbsp;", " ")
        .replace("&amp;", "&")
        .replace("&lt;", "<")
        .replace("&gt;", ">")
        .replace("&quot;", '"')
        .replace("&#39;", "'")
    )
    text = re.sub(r"\s+", " ", text).strip()
    return text[:max_chars]


# ---------------------------------------------------------------------------
# Padrões de Senioridade
# ---------------------------------------------------------------------------
INTERN_PATTERNS = re.compile(
    r"\b("
    r"estagio|estagiario|estagiaria|estagiarios|estagiar|"
    r"intern|internship|summer intern|working student"
    r")\b"
)

RESEARCH_GRANT_PATTERNS = re.compile(
    r"\b("
    r"bolsa|bolsista|iniciacao cientifica|pesquisador jr|"
    r"pesquisa e desenvolvimento|edital de bolsa|residente tech|residencia em ti"
    r")\b"
)

BOOTCAMP_TRAINEE_PATTERNS = re.compile(
    r"\b("
    r"bootcamp|it bootcamp|trainee|vem ser dbc|recruta stone|"
    r"jovem aprendiz|aprendiz ti|aprendiz tecnologia|programa de formacao|"
    r"early career|new grad|graduate program|talentos tech"
    r")\b"
)

JUNIOR_PATTERNS = re.compile(
    r"\b("
    r"junior|jr|entry[- ]level|associate software|associate data|associate engineer|"
    r"desenvolvedor i|desenvolvedora i|software engineer i|data analyst i|"
    r"data engineer i|engenheiro de software i|engenheira de software i|"
    r"analista de sistemas i|analista de dados i|analista de ti jr|dev i"
    r")\b"
)

SENIOR_REJECT_PATTERNS = re.compile(
    r"\b("
    r"senior|sr|pleno|pl|mid[- ]level|"
    r"staff|principal|distinguished|fellow|"
    r"tech lead|team lead|lead software|lead data|lead engineer|lider tecnico|lideranca|"
    r"especialista|specialist|arquiteto|architect|"
    r"gerente|manager|engineering manager|coordenador|coordenadora|coordinator|"
    r"diretor|diretora|director|head of|vp|vice president|c-level|cto|"
    r"iii|iv|engineer ii|desenvolvedor ii|analista ii|data engineer ii|analytics ii"
    r")\b"
)

DESCRIPTION_ENTRY_HINTS = re.compile(
    r"\b("
    r"cursando graduacao|estudantes de|ensino superior em andamento|undergraduate|"
    r"nivel junior|vaga para junior|perfil junior|0 a 2 anos|ate 2 anos|0-2 years|"
    r"recem[- ]formado|inicio de carreira|primeira oportunidade|sem experiencia"
    r")\b"
)

# ---------------------------------------------------------------------------
# Padrões de Área (SWE / IA / Dados) e Exclusão Não-Tech
# ---------------------------------------------------------------------------
NON_TECH_TITLE_REJECT = re.compile(
    r"\b("
    r"vendedor|vendas|comercial|account executive|sdr|bdr|inside sales|"
    r"advogado|juridico|paralegal|contabil|contabilidade|fiscal|tributario|auditoria externa|"
    r"recursos humanos|recrutador|talent acquisition|people partner|departamento pessoal|"
    r"enfermagem|enfermeiro|farmaceutico|medico|nutricionista|psicologo|"
    r"motorista|empilhadeira|operador de loja|atendente de loja|caixa|repositor|estoque|"
    r"manutencao mecanica|manutencao eletrica|eletricista|soldador|caldeireiro|quimico industrial|"
    r"telemarketing|cobranca|recepcionista|secretaria|facilities|limpeza|"
    r"comprador|suprimentos|folha de pagamento|tesouraria"
    r")\b"
)

TECH_TITLE_KEYWORDS = re.compile(
    r"\b("
    r"software|desenvolvedor|desenvolvedora|developer|dev|programador|programadora|"
    r"engenharia de software|software engineer|software engineering|swe|"
    r"backend|back[- ]end|frontend|front[- ]end|fullstack|full[- ]stack|"
    r"java|spring|kotlin|python|django|fastapi|flask|angular|typescript|javascript|react|node\.?js|"
    r"c#|dotnet|\.net|golang|\bgo\b|rust|php|ruby|mobile|android|ios|flutter|"
    r"dados|data|analytics|bi|business intelligence|etl|sql|spark|databricks|snowflake|"
    r"ciencia de dados|data science|data scientist|cientista de dados|engenheiro de dados|data engineer|"
    r"ia|ai|inteligencia artificial|artificial intelligence|machine learning|ml|deep learning|"
    r"llm|genai|ia generativa|nlp|visao computacional|computer vision|"
    r"cloud|aws|azure|gcp|devops|sre|plataforma|automacao|rpa|qa|testes de software|"
    r"sistemas|tecnologia da informacao|\bti\b|computacao|maker"
    r")\b"
)

GENERIC_PROGRAM_TITLE = re.compile(
    r"\b("
    r"programa de estagio|banco de talentos estagio|estagio 202\d|"
    r"programa trainee|bolsa de pesquisa|edital"
    r")\b"
)

# ---------------------------------------------------------------------------
# Padrões Geográficos e Modelo de Trabalho
# ---------------------------------------------------------------------------
REMOTE_SIGNALS = re.compile(
    r"\b("
    r"remoto|remote|home[- ]?office|anywhere|100%\s*remoto|trabalho remoto|"
    r"work from anywhere|teletrabalho|loft anywhere|brazil remote"
    r")\b"
)

HYBRID_SIGNALS = re.compile(r"\b(hibrido|hibrida|hybrid)\b")
ONSITE_SIGNALS = re.compile(r"\b(presencial|on[- ]?site|in[- ]?office)\b")

SALVADOR_RMS_SIGNALS = re.compile(
    r"\b("
    r"salvador|camacari|lauro de freitas|simoes filho|candeias|dias d.?avila|"
    r"mata de sao joao|polo industrial|parque tecnologico da bahia|bahia"
    r")\b|(?:[-/,(\s]ba\b)"
)

FOREIGN_ONLY_LOCATIONS = re.compile(
    r"\b("
    r"united states|\busa\b|mexico|colombia|argentina|chile|peru|uruguay|"
    r"spain|portugal|germany|poland|india|uk|united kingdom|canada|romania|china|switzerland|"
    r"bogota|ciudad de mexico|buenos aires|mexico city|madrid|lisbon|berlin|london|zurich|toronto|amsterdam|dublin|"
    r"new york|california|texas|palo alto|virginia|miami|seattle|austin|boston|chicago|san francisco"
    r")\b"
)

BRAZIL_SIGNALS = re.compile(
    r"\b("
    r"brasil|brazil|sao paulo|rio de janeiro|belo horizonte|curitiba|porto alegre|"
    r"recife|fortaleza|florianopolis|campinas|brasilia|goiania|salvador|bahia"
    r")\b"
)

# Empresas com cultura assumidamente remote-first no Brasil quando a vaga diz apenas "Brazil"
REMOTE_FIRST_COMPANIES = {
    "nubank",
    "quintoandar",
    "ifood",
    "ciandt",
    "thoughtworks",
    "compass-uol",
    "dbc-company",
    "vtex",
    "hotmart",
    "loft",
    "rd-station",
    "solides",
    "jusbrasil",
    "ambev-tech",
}

# Catálogo de tags de tecnologia para extração determinística
TECH_TAG_PATTERNS: List[Tuple[str, re.Pattern[str]]] = [
    ("Java", re.compile(r"\bjava\b")),
    ("Spring Boot", re.compile(r"\bspring(?:\s*boot)?\b")),
    ("Python", re.compile(r"\bpython\b")),
    ("Angular", re.compile(r"\bangular\b")),
    ("TypeScript", re.compile(r"\btypescript\b")),
    ("JavaScript", re.compile(r"\bjavascript\b")),
    ("React", re.compile(r"\breact(?:\.?js)?\b")),
    ("Node.js", re.compile(r"\bnode(?:\.?js)?\b")),
    ("C# / .NET", re.compile(r"(?:\bc#|\bdotnet|\.net\b)")),
    ("Go", re.compile(r"\b(?:golang|go\s+language)\b")),
    ("Kotlin", re.compile(r"\bkotlin\b")),
    ("SQL", re.compile(r"\b(?:sql|postgresql|postgres|mysql|oracle)\b")),
    ("Dados / ETL", re.compile(r"\b(?:etl|spark|databricks|airflow|power\s*bi|tableau|analytics)\b")),
    ("IA / ML", re.compile(r"\b(?:machine learning|deep learning|inteligencia artificial|genai|llm|nlp|visao computacional|pytorch|tensorflow)\b")),
    ("AWS", re.compile(r"\baws\b")),
    ("GCP", re.compile(r"\b(?:gcp|google cloud)\b")),
    ("Azure", re.compile(r"\bazure\b")),
    ("Docker / K8s", re.compile(r"\b(?:docker|kubernetes|k8s)\b")),
    ("Git / CI/CD", re.compile(r"\b(?:ci/cd|github actions|gitlab)\b")),
]


@dataclass
class FilterDecision:
    accepted: bool
    reason: str
    seniority: Optional[SeniorityType] = None
    category: Optional[CategoryType] = None
    work_model: Optional[WorkModelType] = None
    tech_tags: Optional[List[str]] = None
    matched_keywords: Optional[List[str]] = None


def detect_seniority(job: RawJob, norm_title: str, norm_emp: str, norm_desc: str) -> Optional[SeniorityType]:
    # 1. Rejeita imediatamente se o título contiver senioridade alta explícita
    if SENIOR_REJECT_PATTERNS.search(norm_title):
        return None

    # 2. Sinais explícitos no título ou tipo de contrato do ATS
    if RESEARCH_GRANT_PATTERNS.search(norm_title) or RESEARCH_GRANT_PATTERNS.search(norm_emp):
        return "Bolsa / Pesquisa"

    if (
        INTERN_PATTERNS.search(norm_title)
        or "internship" in norm_emp
        or "intern" in norm_emp.split()
        or "estagio" in norm_emp
    ):
        return "Estágio"

    if BOOTCAMP_TRAINEE_PATTERNS.search(norm_title) or "trainee" in norm_emp or "apprentice" in norm_emp:
        return "Bootcamp / Trainee"

    if JUNIOR_PATTERNS.search(norm_title):
        return "Júnior"

    # 3. Título sem senioridade explícita (ex: "Desenvolvedor Backend Python"):
    # aceita apenas se a descrição curta ou metadados trouxerem indício explícito de vaga de entrada
    if norm_desc and not SENIOR_REJECT_PATTERNS.search(norm_desc[:400]):
        if RESEARCH_GRANT_PATTERNS.search(norm_desc[:600]):
            return "Bolsa / Pesquisa"
        if DESCRIPTION_ENTRY_HINTS.search(norm_desc[:1200]):
            if INTERN_PATTERNS.search(norm_desc[:500]):
                return "Estágio"
            return "Júnior"

    return None


def detect_category(norm_title: str, norm_dept: str, norm_desc: str) -> CategoryType:
    combined_header = f"{norm_title} {norm_dept}"

    if re.search(
        r"\b(ia|ai|inteligencia artificial|artificial intelligence|machine learning|ml|llm|genai|nlp|visao computacional|computer vision|deep learning)\b",
        combined_header,
    ):
        return "IA & ML"

    if re.search(
        r"\b(dados|data|analytics|bi|business intelligence|cientista de dados|data scientist|data engineer|engenheiro de dados|etl)\b",
        combined_header,
    ):
        return "Dados & Analytics"

    if re.search(r"\b(fullstack|full[- ]stack)\b", combined_header) or (
        re.search(r"\b(java|python|spring|node)\b", combined_header)
        and re.search(r"\b(angular|react|frontend|front[- ]end)\b", combined_header)
    ):
        return "Fullstack"

    if re.search(r"\b(frontend|front[- ]end|angular|react|ui developer|web developer)\b", combined_header):
        return "Frontend"

    if re.search(
        r"\b(backend|back[- ]end|java|spring|python|kotlin|golang|c#|dotnet|\.net|api)\b",
        combined_header,
    ):
        return "Backend"

    # Fallback olhando a descrição
    if re.search(r"\b(machine learning|inteligencia artificial|llm|genai)\b", norm_desc[:800]):
        return "IA & ML"
    if re.search(r"\b(ciencia de dados|engenharia de dados|data analytics|power bi|spark)\b", norm_desc[:800]):
        return "Dados & Analytics"

    return "SWE Geral / Cloud"


def extract_tech_tags(raw_text: str) -> List[str]:
    norm = normalize_text(raw_text)
    found: List[str] = []
    for label, pattern in TECH_TAG_PATTERNS:
        if pattern.search(norm):
            found.append(label)
    return found[:8]


def evaluate_location_and_model(
    company: CompanyConfig,
    job: RawJob,
    norm_title: str,
    norm_loc: str,
    norm_desc: str,
) -> Tuple[bool, Optional[WorkModelType], str]:
    header_loc = f"{norm_title} {norm_loc}"
    is_salvador_rms = bool(SALVADOR_RMS_SIGNALS.search(header_loc) or SALVADOR_RMS_SIGNALS.search(norm_desc[:500]))
    is_remote = bool(
        job.work_model_hint == "Remoto"
        or REMOTE_SIGNALS.search(header_loc)
        or REMOTE_SIGNALS.search(norm_desc[:500])
    )
    is_hybrid = bool(job.work_model_hint == "Híbrido" or HYBRID_SIGNALS.search(header_loc))
    is_onsite = bool(job.work_model_hint == "Presencial" or ONSITE_SIGNALS.search(header_loc))

    # Rejeita vagas internacionais (EUA, Europa, LatAm hispânica) sem menção ao Brasil
    if FOREIGN_ONLY_LOCATIONS.search(norm_loc) and not BRAZIL_SIGNALS.search(norm_loc) and not is_salvador_rms:
        return False, None, "foreign_location"

    if company.group == "salvador_rms":
        # Grupo 2: Salvador/RMS aceita Presencial, Híbrido e Remoto na região, ou Remoto Brasil
        if is_salvador_rms:
            if is_remote and not is_hybrid and not is_onsite:
                return True, "Remoto", "salvador_remote"
            if is_hybrid:
                return True, "Híbrido", "salvador_hybrid"
            return True, "Presencial" if is_onsite else ("Híbrido" if is_hybrid else "Presencial"), "salvador_local"

        if is_remote:
            return True, "Remoto", "salvador_company_remote"

        # Se a localidade vier vazia em uma empresa sediada em Salvador (ex: CEPEDI, IRT, Escavador, Softwell)
        if not norm_loc or norm_loc in ("brasil", "brazil"):
            # Corporações nacionais do Grupo 2 (Braskem, Neoenergia) exigem menção explícita a BA/Remoto
            if company.id in ("braskem", "neoenergia-coelba") and norm_loc:
                return False, None, "corp_outside_salvador"
            return True, "Híbrido", "salvador_hq_default"

        return False, None, "outside_salvador_rms"

    # Grupo 1: Radar Nacional 100% Remoto (também aceita se por acaso for em Salvador/RMS!)
    if is_salvador_rms:
        model: WorkModelType = "Remoto" if is_remote else ("Híbrido" if is_hybrid else "Presencial")
        return True, model, "nacional_in_salvador"

    if is_onsite or is_hybrid:
        # Presencial/Híbrido fora de Salvador/RMS não entra no Radar Nacional 100% Remoto
        if not is_remote:
            return False, None, "onsite_or_hybrid_outside_ba"

    if is_remote:
        return True, "Remoto", "nacional_explicit_remote"

    # Empresas remote-first com location genérica "Brazil" / "Brasil" ou vazia
    if company.id in REMOTE_FIRST_COMPANIES and (
        not norm_loc or norm_loc in ("brasil", "brazil", "br", "latam", "latin america") or "brazil" in norm_loc or "brasil" in norm_loc
    ):
        return True, "Remoto", "remote_first_brazil"

    return False, None, "not_confirmed_remote"


def build_heuristic_summary(
    company: CompanyConfig,
    job: RawJob,
    seniority: SeniorityType,
    category: CategoryType,
    work_model: WorkModelType,
    tech_tags: List[str],
    clean_desc: str,
) -> str:
    loc_label = job.location.strip() or ("Salvador / BA" if company.group == "salvador_rms" else "Brasil (Remoto)")
    stack_part = f" Stack identificada: {', '.join(tech_tags[:5])}." if tech_tags else ""
    if clean_desc:
        snippet = clean_desc[:170].rsplit(" ", 1)[0].strip(" .,-;:") + "..."
        return f"Oportunidade de {seniority} em {category} ({work_model} — {loc_label}).{stack_part} {snippet}"
    return (
        f"Oportunidade de {seniority} na trilha de {category} em {company.name} "
        f"({work_model} — {loc_label}).{stack_part}"
    )


def evaluate_raw_job(company: CompanyConfig, job: RawJob) -> FilterDecision:
    """Executa o Estágio 1 (determinístico, custo zero) sobre uma vaga bruta."""
    clean_desc = clean_html_text(job.description, max_chars=2400)
    norm_title = normalize_text(job.title)
    norm_dept = normalize_text(job.department)
    norm_emp = normalize_text(job.employment_type)
    norm_loc = normalize_text(job.location)
    norm_desc = normalize_text(clean_desc)

    if not norm_title or len(norm_title) < 3:
        return FilterDecision(False, "empty_title")

    # 1. Corte imediato de cargos claramente não-tech no título
    if NON_TECH_TITLE_REJECT.search(norm_title) and not TECH_TITLE_KEYWORDS.search(norm_title):
        return FilterDecision(False, "non_tech_title")

    # 2. Verifica senioridade alvo (Estágio / Júnior / Bolsa / Bootcamp)
    seniority = detect_seniority(job, norm_title, norm_emp, norm_desc)
    if seniority is None:
        return FilterDecision(False, "seniority_mismatch")

    # 3. Verifica aderência à área (SWE / IA / Dados)
    has_tech_header = bool(TECH_TITLE_KEYWORDS.search(norm_title) or TECH_TITLE_KEYWORDS.search(norm_dept))
    is_generic_entry_program = bool(GENERIC_PROGRAM_TITLE.search(norm_title))
    has_tech_desc = bool(TECH_TITLE_KEYWORDS.search(norm_desc[:1500]))

    if not has_tech_header:
        if is_generic_entry_program and (has_tech_desc or not norm_desc):
            pass
        elif seniority in ("Estágio", "Bolsa / Pesquisa", "Bootcamp / Trainee") and has_tech_desc:
            pass
        else:
            return FilterDecision(False, "not_tech_area")

    # 4. Verifica localidade e modelo de trabalho de acordo com o Grupo (1 ou 2)
    loc_ok, work_model, loc_reason = evaluate_location_and_model(
        company, job, norm_title, norm_loc, norm_desc
    )
    if not loc_ok or work_model is None:
        return FilterDecision(False, loc_reason)

    category = detect_category(norm_title, norm_dept, norm_desc)
    tech_tags = extract_tech_tags(f"{job.title} {job.department} {clean_desc[:1600]}")

    matched = sorted(
        set(
            m.group(0)
            for m in TECH_TITLE_KEYWORDS.finditer(f"{norm_title} {norm_dept}")
        )
    )[:6]

    return FilterDecision(
        accepted=True,
        reason="accepted",
        seniority=seniority,
        category=category,
        work_model=work_model,
        tech_tags=tech_tags,
        matched_keywords=matched,
    )
