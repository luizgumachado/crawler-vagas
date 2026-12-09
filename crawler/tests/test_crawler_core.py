from __future__ import annotations

from pathlib import Path
from src.exporter import export_static_feeds
from src.filters import evaluate_raw_job
from src.main import load_catalog
from src.models import RawJob
from src.storage import CrawlerStorage

REPO_ROOT = Path(__file__).resolve().parents[2]
COMPANIES_YAML = REPO_ROOT / "crawler" / "config" / "companies.yaml"


def test_catalog_has_all_50_companies() -> None:
    companies = load_catalog(COMPANIES_YAML)
    assert len(companies) == 50
    indices = [c.index for c in companies]
    assert indices == list(range(1, 51))
    nacional = [c for c in companies if c.group == "nacional_remoto"]
    salvador = [c for c in companies if c.group == "salvador_rms"]
    assert len(nacional) == 35
    assert len(salvador) == 15


def test_filter_accepts_remote_intern_and_junior_nacional() -> None:
    companies = {c.id: c for c in load_catalog(COMPANIES_YAML)}

    totvs = companies["totvs"]
    job_jr = RawJob(
        external_id="101",
        title="Pessoa Desenvolvedora Backend Java/Angular Júnior",
        url="https://totvs.gupy.io/jobs/101",
        location="Remoto - Brasil",
        work_model_hint="Remoto",
        description="Atuação com Java, Spring Boot, Angular e SQL.",
    )
    dec = evaluate_raw_job(totvs, job_jr)
    assert dec.accepted is True
    assert dec.seniority == "Júnior"
    assert dec.work_model == "Remoto"
    assert "Java" in (dec.tech_tags or [])
    assert "Angular" in (dec.tech_tags or [])


def test_filter_rejects_senior_and_onsite_sp_in_nacional() -> None:
    companies = {c.id: c for c in load_catalog(COMPANIES_YAML)}
    nubank = companies["nubank"]

    senior_job = RawJob(
        external_id="201",
        title="Senior Software Engineer - Backend",
        url="https://job-boards.greenhouse.io/nubank/jobs/201",
        location="Brazil - Remote",
    )
    assert evaluate_raw_job(nubank, senior_job).accepted is False

    onsite_sp_job = RawJob(
        external_id="202",
        title="Estágio em Engenharia de Software",
        url="https://pagseguro.gupy.io/jobs/202",
        location="São Paulo - SP (Presencial)",
        work_model_hint="Presencial",
    )
    assert evaluate_raw_job(companies["pagbank"], onsite_sp_job).accepted is False


def test_filter_salvador_rms_rules() -> None:
    companies = {c.id: c for c in load_catalog(COMPANIES_YAML)}

    cimatec = companies["senai-cimatec"]
    bolsa_ia = RawJob(
        external_id="301",
        title="Bolsista de Pesquisa em Inteligência Artificial e Visão Computacional",
        url="https://senaicimatec.com.br/vagas/301",
        location="Salvador - BA (Híbrido)",
        work_model_hint="Híbrido",
        description="Projeto de P&D com Python e Deep Learning.",
    )
    dec = evaluate_raw_job(cimatec, bolsa_ia)
    assert dec.accepted is True
    assert dec.seniority == "Bolsa / Pesquisa"
    assert dec.category == "IA & ML"
    assert dec.work_model == "Híbrido"

    braskem = companies["braskem"]
    camacari_intern = RawJob(
        external_id="302",
        title="Estágio em Dados & Automação Digital",
        url="https://braskem.gupy.io/jobs/302",
        location="Camaçari - BA",
        work_model_hint="Presencial",
    )
    assert evaluate_raw_job(braskem, camacari_intern).accepted is True

    maceio_intern = RawJob(
        external_id="303",
        title="Estágio em Dados & Automação Digital",
        url="https://braskem.gupy.io/jobs/303",
        location="Maceió - AL",
        work_model_hint="Presencial",
    )
    assert evaluate_raw_job(braskem, maceio_intern).accepted is False


def test_storage_lifecycle_and_export(tmp_path: Path) -> None:
    companies = load_catalog(COMPANIES_YAML)
    db_file = tmp_path / "test.db"
    out_dir = tmp_path / "out"

    storage = CrawlerStorage(db_file)
    meta = export_static_feeds(
        storage=storage,
        catalog_companies=companies,
        output_dirs=[out_dir],
        run_stats={"test": True},
    )
    storage.close()

    assert meta["total_companies"] == 50
    assert (out_dir / "jobs.json").exists()
    assert (out_dir / "companies_status.json").exists()
    assert (out_dir / "meta.json").exists()


def test_gupy_nested_workplace_mapping() -> None:
    from src.connectors.gupy import GupyConnector

    connector = GupyConnector()
    raw = connector._map_gupy_item(
        {
            "id": 998877,
            "title": "Desenvolvedor(a) Python Júnior",
            "type": "vacancy_type_effective",
            "department": "Tecnologia e Dados",
            "workplace": {
                "address": {
                    "country": "Brasil",
                    "stateShortName": "BA",
                    "city": "Salvador",
                },
                "workplaceType": "remote",
            },
        },
        subdomain="empresaexemplo",
        fallback_url="https://empresaexemplo.gupy.io/",
    )
    assert raw.title == "Desenvolvedor(a) Python Júnior"
    assert raw.work_model_hint == "Remoto"
    assert "Salvador" in raw.location
    assert "Remoto" in raw.location
    assert raw.department == "Tecnologia e Dados"

