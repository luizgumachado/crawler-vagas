export type GroupType = 'nacional_remoto' | 'salvador_rms';

export type SeniorityType =
  | 'Estágio'
  | 'Júnior'
  | 'Bolsa / Pesquisa'
  | 'Bootcamp / Trainee';

export type CategoryType =
  | 'Backend'
  | 'Fullstack'
  | 'Frontend'
  | 'IA & ML'
  | 'Dados & Analytics'
  | 'SWE Geral / Cloud';

export type WorkModelType = 'Remoto' | 'Híbrido' | 'Presencial';

export type CrawlHealthType = 'ok' | 'empty' | 'manual_or_pending' | 'error';

export interface JobItem {
  uid: string;
  company_id: string;
  company_index: number;
  company_name: string;
  group: GroupType;
  sector: string;
  title: string;
  url: string;
  location: string;
  work_model: WorkModelType;
  seniority: SeniorityType;
  category: CategoryType;
  tech_tags: string[];
  summary_pt: string;
  match_keywords: string[];
  source_type: string;
  published_at: string | null;
  first_seen_at: string;
  last_seen_at: string;
  is_active: boolean;
  enriched_by_ai: boolean;
}

export interface CompanyStatusItem {
  company_id: string;
  index: number;
  name: string;
  group: GroupType;
  sector: string;
  ats_label: string;
  careers_url: string;
  notes: string;
  active_source: string;
  status: CrawlHealthType;
  raw_found: number;
  active_filtered_count: number;
  last_checked_at: string;
  message: string;
}

export interface RadarMeta {
  generated_at: string;
  total_active_jobs: number;
  nacional_remoto_jobs: number;
  salvador_rms_jobs: number;
  total_companies: number;
  automated_companies_ok: number;
  run_stats?: {
    duration_seconds?: number;
    companies_scanned?: number;
    raw_jobs_inspected?: number;
    gemini_enrichment_enabled?: boolean;
  };
}

export type UserTrackState = 'saved' | 'applied' | 'hidden';

export interface UserTrackRecord {
  uid: string;
  state: UserTrackState;
  updatedAt: string;
  jobSnapshot?: {
    title: string;
    company_name: string;
    url: string;
    location: string;
    seniority: string;
    work_model: string;
  };
}
