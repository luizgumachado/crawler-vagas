# Radar & Crawler de Vagas — Estágio, Júnior & Bolsas (SWE / IA / Dados)

Ecossistema **100% gratuito** de coleta diária, filtragem inteligente e visualização de oportunidades de entrada (**Estágio**, **Júnior**, **Bolsas de P&D** e **Bootcamps/Trainee**) nas áreas de **Engenharia de Software, Inteligência Artificial e Dados**, monitorando as **50 empresas-alvo** definidas em [`especifica_o_de_crawler_vagas_swe.md`](./especifica_o_de_crawler_vagas_swe.md):

- **Grupo 1 — Radar Nacional 100% Remoto (35 empresas):** Big Techs, Bancos, Fintechs, Gigantes Digitais, Consultorias Globais e Scale-ups Remote-First.
- **Grupo 2 — Radar Salvador & Região Metropolitana (15 empresas):** Startups nascidas na Bahia, Institutos de P&D do Parque Tecnológico (SENAI CIMATEC, CEPEDI, IRT, etc.) e Grandes Operações Corporativas na Bahia/Polo de Camaçari.

---

## Arquitetura Anti-Bloqueio & Custo Zero

1. **Coleta API-First (Zero Headless Browser / Zero Violação Anti-Bot):**
   - **Ashby Posting API:** Nubank
   - **Greenhouse Job Board API:** C6 Bank, Stone, QuintoAndar, VTEX, RD Station, Jusbrasil
   - **Gupy SSR (`__NEXT_DATA__`) & Portal API:** PagBank, Creditas, Grupo Boticário, Ambev Tech, Vivo, RD Saúde, Lojas Renner, Compass UOL, Stefanini
   - **SmartRecruiters API:** Serasa Experian
   - **Lever Postings API:** CI&T
   - **Workday CXS JSON:** Motorola Solutions, Accenture Brasil
   - **Eightfold PCSX API:** Mercado Livre
   - **Teamtailor XML/RSS Feed:** Loft
   - **SAP SuccessFactors & Portais JSON-LD/ETag:** Nestlé, GFT, EY, iFood, Thoughtworks, SENAI CIMATEC, CEPEDI, Softwell, B3, PicPay, DBC
   - **Gemini + Google Search Grounding (1 única chave Google):** Descoberta indexada em lote para empresas locais focadas em LinkedIn ou portais dinâmicos (IRT, ZCR Informática, TW2 Sistemas, i4sea, Caffeine Army, Escavador, Cubos, Hub Salvador, etc.).

2. **Economia Extrema de Cota da Gemini API:**
   - **Estágio 1 (Python determinístico, 0 tokens):** Deduplicação em SQLite (`crawler_state.db`) + corte imediato de cargos Pleno/Sênior/Gestão, áreas não-tech e vagas presenciais fora da Bahia.
   - **Estágio 2 (Batch Gemini 2.5 Flash):** Apenas vagas **inéditas** aprovadas no Estágio 1 são enviadas em lotes de 10 por requisição, com trava máxima por execução e fallback heurístico caso `GEMINI_API_KEY` não esteja configurada.

3. **Frontend Angular 21 + Material Design 3 (Material You):**
   - Visual inspirado na linguagem **Material You / Android** (tonal surfaces, pill search bar estilo Pixel Launcher, Material Symbols Rounded, Dark/Light mode).
   - Filtros instantâneos em memória via **Angular Signals**, Drawer lateral de detalhes, diretório de saúde das 50 empresas e controle pessoal de candidaturas (*Salvas*, *Candidatadas*, *Ocultas*) em `localStorage` com exportação/importação JSON.

---

## Como Rodar Localmente

### 1. Crawler em Python
```bash
python3 -m venv crawler/.venv
crawler/.venv/bin/pip install -r crawler/requirements.txt

# (Opcional) Defina sua chave gratuita do Google AI Studio para ativar enriquecimento + Busca Google:
export GEMINI_API_KEY="sua-chave-aqui"

# Executar varredura completa das 50 empresas (gera data/*.json e frontend/public/data/*.json)
crawler/.venv/bin/python3 crawler/run.py

# Rodar suíte de testes
crawler/.venv/bin/pytest crawler/tests/ -v
```

### 2. Frontend Angular Material 3
```bash
cd frontend
npm install
npm start
# Acesse http://localhost:4200
```

---

## Ativação Automática no GitHub Pages (100% Gratuito)

1. No repositório público do GitHub, acesse **Settings → Pages** e em **Build and deployment → Source** selecione **GitHub Actions**.
2. Para habilitar o enriquecimento com IA e a descoberta via Busca Google (centralizado na sua conta Google, sem contas externas):
   - Gere uma chave de API gratuita em [Google AI Studio](https://aistudio.google.com/apikey).
   - No GitHub, acesse **Settings → Secrets and variables → Actions → New repository secret** e crie `GEMINI_API_KEY`.
3. O workflow [`.github/workflows/crawl-and-deploy.yml`](./.github/workflows/crawl-and-deploy.yml) rodará automaticamente **todos os dias às 07:30 (horário de Brasília)** e também pode ser disparado manualmente na aba **Actions → Run workflow**.
