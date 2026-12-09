# Especificação de Crawler — Vagas de Estágio & Júnior (SWE / IA / Dados)

Este documento mapeia as **50 empresas-alvo** (35 nacionais remotas + 15 locais em Salvador/RMS) com seus respectivos portais oficiais de carreiras e sistemas de recrutamento (ATS), estruturado para servir de entrada para um crawler semanal.

---

## Notas Técnicas para o Crawler

* **Reaproveitamento por ATS:** Grande parte das empresas abaixo utiliza os mesmos provedores. Criar módulos dedicados para **Gupy**, **Greenhouse** (possui API pública em JSON: `https://boards-api.greenhouse.io/v1/boards/{company}/jobs`), **Workday** e **LinkedIn Jobs** já cobre a maioria da lista.
* **Palavras-chave recomendadas (Whitelist):** `estágio`, `estagiário`, `intern`, `internship`, `software`, `desenvolvedor`, `developer`, `backend`, `fullstack`, `java`, `python`, `angular`, `ai`, `ia`, `inteligência artificial`, `dados`, `data`, `júnior`, `jr`.
* **Filtros de Localidade:**
  * **Grupo 1 (Nacional):** Filtrar por `Remoto`, `Remote`, `Home Office`, `Brasil` ou `Anywhere`.
  * **Grupo 2 (Salvador/RMS):** Aceitar `Salvador`, `Camaçari`, `Lauro de Freitas`, `Bahia`, `Híbrido`, `Presencial` e `Remoto`.

---

## Parte 1: Radar Nacional 100% Remoto (35 Empresas)

### Big Techs, Bancos, Fintechs & Dados

| # | Empresa | Plataforma / ATS | URL de Carreiras / Vagas | Observação para o Crawler |
| :- | :--- | :--- | :--- | :--- |
| 01 | **Serasa Experian** | Portal Próprio / SmartRecruiters | https://www.serasaexperian.com.br/carreiras/ | Filtrar por *Remoto* e *Programa de Estágio* |
| 02 | **Motorola Solutions** | Workday | https://motorolasolutions.wd5.myworkdayjobs.com/pt-BR/Careers | Filtrar por `Brazil Remote Work` |
| 03 | **Nubank** | Greenhouse | https://job-boards.greenhouse.io/nubank | Suporta coleta direta via Greenhouse API |
| 04 | **PagBank (PagSeguro)** | Gupy | https://pagseguro.gupy.io/ | Filtrar por `Remoto` + `Estágio` / `Efetivo` |
| 05 | **PicPay** | Portal Próprio / Gupy | https://picpay.com/pt-br/institucional/carreira | Checar redirecionamento de vagas para Gupy |
| 06 | **C6 Bank** | Gupy | https://c6bank.gupy.io/ | Filtrar por área de Tecnologia e Dados |
| 07 | **Stone Co.** | Portal Próprio (Jornada) | https://jornada.stone.com.br/ | Monitorar *Tecnologia* e *Recruta Stone* |
| 08 | **Creditas** | Greenhouse / Portal Próprio | https://carreiras.creditas.com/ | Checar vagas em Engenharia e Dados |
| 09 | **B3 (Bolsa do Brasil)** | Portal Próprio / Gupy | https://www.b3.com.br/pt_br/b3/institucional/trabalhe-na-b3/vagas.htm | Possui botão específico *Quero estagiar na B3* |
| 10 | **Boa Vista / Equifax** | Workday / Portal Próprio | https://careers.equifax.com/ | Filtrar localização por `Brazil` |

### Gigantes de Produto Digital & Consumo

| # | Empresa | Plataforma / ATS | URL de Carreiras / Vagas | Observação para o Crawler |
| :- | :--- | :--- | :--- | :--- |
| 11 | **Grupo Boticário** | Gupy / Portal Próprio | https://www.grupoboticario.com.br/carreiras/ | Monitorar *GB Tech* e *Programa de Estágio* |
| 12 | **iFood** | Portal Próprio / Greenhouse | https://carreiras.ifood.com.br/ | Filtrar por Engenharia, Dados e AI |
| 13 | **Mercado Livre (Meli)** | Eightfold / Portal Próprio | https://careers-meli.mercadolibre.com/ | Filtrar por `Brazil` + *IT Bootcamp* / *Estágio* |
| 14 | **Ambev Tech** | Gupy | https://ambevtech.gupy.io/ | Usar o subdomínio `ambevtech` (foco em TI) |
| 15 | **Nestlé Brasil** | SAP SuccessFactors / Portal | https://www.nestle.com.br/carreiras | Monitorar *Estágio* em TI e Automação |
| 16 | **Vivo (Telefônica)** | Gupy | https://vivo.gupy.io/ | Monitorar *Programa de Estágio Vivo* |
| 17 | **RD Saúde (RaiaDrogasil)** | Gupy | https://rdsaude.gupy.io/ | Filtrar por *RD Tech* / Corporativo Remoto |
| 18 | **Lojas Renner** | Gupy | https://lojasrenner.gupy.io/ | Filtrar por Tecnologia / Realize |
| 19 | **Natura &Co** | SAP SuccessFactors / Portal | https://www.natura.com.br/carreiras | Checar trilhas de Tecnologia Digital |
| 20 | **QuintoAndar** | Lever / Greenhouse / Portal | https://carreiras.quintoandar.com.br/ | Cultura remote-first para Engenharia |

### Consultorias Globais & Fábricas de Software

| # | Empresa | Plataforma / ATS | URL de Carreiras / Vagas | Observação para o Crawler |
| :- | :--- | :--- | :--- | :--- |
| 21 | **CI&T** | Portal Próprio / Lever | https://ciandt.com/br/pt-br/carreiras | Alta volume em Java, Angular e GenAI |
| 22 | **Thoughtworks** | Greenhouse / Portal Próprio | https://www.thoughtworks.com/pt-br/careers/jobs | Filtrar localização por `Brazil` |
| 23 | **GFT Technologies** | SAP SuccessFactors | https://jobs.gft.com/ | Filtrar país `Brazil` + `Remote` |
| 24 | **DBC Company** | Portal Próprio | https://vagas.dbccompany.com.br/ | Monitorar também o programa *Vem Ser DBC* |
| 25 | **Compass UOL** | Gupy / Portal Próprio | https://compass.uol/pt/carreiras/ | Forte em bolsas/estágio AWS, Java e IA |
| 26 | **Accenture Brasil** | Portal Próprio | https://www.accenture.com/br-pt/careers | Filtrar por *Estágio* e *Tecnologia* |
| 27 | **EY (Ernst & Young)** | SAP SuccessFactors | https://careers.ey.com/ | Filtrar por `Brazil` + *Technology Consulting* |
| 28 | **Deloitte Brasil** | Portal Próprio | https://www2.deloitte.com/br/pt/careers/job-search.html | Filtrar por *Estágio* / *Consultoria Tech* |
| 29 | **Stefanini** | Portal Próprio / Gupy | https://stefanini.com/pt-br/carreiras | Fluxo contínuo de vagas remotas em TI |
| 30 | **TOTVS** | Gupy | https://totvs.gupy.io/ | Filtrar por `Remoto` e `Desenvolvimento` |

### Startups & Scale-ups Remote-First

| # | Empresa | Plataforma / ATS | URL de Carreiras / Vagas | Observação para o Crawler |
| :- | :--- | :--- | :--- | :--- |
| 31 | **VTEX** | Lever / Portal Próprio | https://careers.vtex.com/ | Filtrar por *Software Engineering* / *Brazil* |
| 32 | **Hotmart** | Portal Próprio / Greenhouse | https://hotmart.com/pt-br/trabalhe-conosco/vagas | Checar *AI Engineer* e *Software Engineering* |
| 33 | **Loft** | Lever / Greenhouse / Portal | https://carreiras.loft.com.br/ | Modelo *Loft Anywhere* (remoto) |
| 34 | **RD Station** | Gupy / Greenhouse | https://www.rdstation.com/trabalhe-conosco/ | Foco em SaaS, Engenharia e Dados |
| 35 | **Sólides** | Sólides Vagas | https://solides.com.br/trabalhe-conosco/ | Usa a própria plataforma Sólides |

---

## Parte 2: Radar Local — Salvador & Região Metropolitana (15 Empresas)

### Empresas de Produto & Startups Nascidas na Bahia

| # | Empresa | Plataforma / ATS | URL de Carreiras / Vagas | Observação para o Crawler |
| :- | :--- | :--- | :--- | :--- |
| 36 | **Jusbrasil** | Greenhouse | https://job-boards.greenhouse.io/jusbrasil | API JSON do Greenhouse disponível; remoto/hub SSA |
| 37 | **Escavador** | Portal Próprio / LinkedIn | https://www.escavador.com/carreiras | Checar também LinkedIn Jobs da empresa |
| 38 | **Cubos Tecnologia** | Portal Próprio / Gupy | https://cubos.io/carreiras | Sede em Salvador; checar vagas híbridas/remotas |
| 39 | **Caffeine Army** | Gupy / LinkedIn | https://www.linkedin.com/company/caffeinearmy/jobs/ | Sede em Salvador; monitorar vagas no LinkedIn |
| 40 | **i4sea** | Portal Próprio / LinkedIn | https://www.linkedin.com/company/i4sea/jobs/ | Parque Tecnológico da Bahia; foco em Dados/SWE |
| 41 | **Hub Salvador (Ecossistema)** | Portal / Comunidade | https://hubsalvador.com.br/ | Monitorar startups residentes e mural de vagas |

### Institutos de P&D & Software Houses (Parque Tecnológico / Salvador)

| # | Empresa | Plataforma / ATS | URL de Carreiras / Vagas | Observação para o Crawler |
| :- | :--- | :--- | :--- | :--- |
| 42 | **SENAI CIMATEC** | Portal Próprio / Gupy | https://senaicimatec.com.br/trabalhe-conosco/ | Monitorar *Estágio* e *Bolsa de Pesquisa* (IA/SWE) |
| 43 | **Instituto Recôncavo (IRT)** | Portal Próprio / LinkedIn | https://www.linkedin.com/company/instituto-reconcavo-de-tecnologia/jobs/ | Parque Tecnológico; forte em IA e Visão Comp. |
| 44 | **CEPEDI** | Portal Próprio / LinkedIn | https://cepedi.org.br/ | Checar editais de bolsas, projetos e vagas |
| 45 | **Softwell Solutions** | Formulário Próprio / LinkedIn | https://softwell.com.br/trabalhe-conosco/ | Checar *Maker Jobs* e LinkedIn da empresa |
| 46 | **ZCR Informática** | Portal Próprio / LinkedIn | https://www.linkedin.com/company/zcr-informatica/jobs/ | Residente no Parque Tecnológico da Bahia |
| 47 | **TW2 Sistemas** | Portal Próprio / LinkedIn | https://www.linkedin.com/company/tw2-sistemas/jobs/ | Ecossistema de software de Salvador |

### Grandes Operações Corporativas com TI em Salvador/RMS

| # | Empresa | Plataforma / ATS | URL de Carreiras / Vagas | Observação para o Crawler |
| :- | :--- | :--- | :--- | :--- |
| 48 | **Neoenergia Coelba** | Portal Próprio / Gupy | https://www.neoenergia.com/programa-de-estagio | Monitorar abertura anual (geralmente 2º semestre) |
| 49 | **PetroReconcavo** | Gupy | https://petroreconcavo.gupy.io/ | Sede em Salvador; monitorar TI e Dados |
| 50 | **Braskem** | Portal Próprio / Gupy | https://www.braskem.com.br/carreiras | Filtrar por `Salvador` e `Camaçari` (Polo) |