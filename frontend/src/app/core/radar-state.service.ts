import { Injectable, computed, inject, signal } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { forkJoin, of } from 'rxjs';
import { catchError } from 'rxjs/operators';
import {
  CategoryType,
  CompanyStatusItem,
  CrawlHealthType,
  JobItem,
  RadarMeta,
  SeniorityType,
  UserTrackRecord,
  UserTrackState,
  WorkModelType,
} from './models';

const TRACKER_STORAGE_KEY = 'radar_vagas_swe_tracker_v1';
const THEME_STORAGE_KEY = 'radar_vagas_swe_theme_v1';

@Injectable({ providedIn: 'root' })
export class RadarStateService {
  private readonly http = inject(HttpClient);

  // Dados carregados dos JSONs estáticos gerados pelo crawler Python
  readonly jobs = signal<JobItem[]>([]);
  readonly companies = signal<CompanyStatusItem[]>([]);
  readonly meta = signal<RadarMeta | null>(null);
  readonly loading = signal<boolean>(true);
  readonly loadError = signal<string | null>(null);

  // Navegação & UI
  readonly activeView = signal<'jobs' | 'companies' | 'tracker'>('jobs');
  readonly selectedJob = signal<JobItem | null>(null);
  readonly darkMode = signal<boolean>(this.initTheme());

  // Filtros da aba de Vagas
  readonly searchQuery = signal<string>('');
  readonly scopeFilter = signal<'all' | 'nacional_remoto' | 'salvador_rms' | 'recent48h'>('all');
  readonly selectedSeniorities = signal<SeniorityType[]>([]);
  readonly selectedCategories = signal<CategoryType[]>([]);
  readonly selectedWorkModels = signal<WorkModelType[]>([]);
  readonly selectedCompanyId = signal<string>('all');
  readonly selectedTech = signal<string>('all');
  readonly showHidden = signal<boolean>(false);

  // Filtros da aba de Empresas (50 empresas)
  readonly companySearch = signal<string>('');
  readonly companyGroupFilter = signal<'all' | 'nacional_remoto' | 'salvador_rms'>('all');
  readonly companyHealthFilter = signal<'all' | CrawlHealthType>('all');

  // Filtro da aba Minhas Candidaturas
  readonly trackerFilter = signal<'applied' | 'saved' | 'hidden'>('applied');

  // Estado pessoal no localStorage
  readonly trackerMap = signal<Record<string, UserTrackRecord>>(this.loadTrackerFromStorage());

  // Listas auxiliares computadas
  readonly availableTechTags = computed(() => {
    const counts = new Map<string, number>();
    for (const j of this.jobs()) {
      for (const tag of j.tech_tags) {
        counts.set(tag, (counts.get(tag) ?? 0) + 1);
      }
    }
    const defaults = ['Java', 'Python', 'Angular', 'TypeScript', 'SQL', 'IA / ML', 'AWS'];
    for (const d of defaults) {
      if (!counts.has(d)) counts.set(d, 0);
    }
    return Array.from(counts.entries())
      .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
      .map(([tag]) => tag)
      .slice(0, 12);
  });

  readonly filteredJobs = computed(() => {
    const q = this.normalize(this.searchQuery());
    const scope = this.scopeFilter();
    const seniorities = this.selectedSeniorities();
    const categories = this.selectedCategories();
    const models = this.selectedWorkModels();
    const compId = this.selectedCompanyId();
    const tech = this.selectedTech();
    const includeHidden = this.showHidden();
    const tracker = this.trackerMap();
    const nowMs = Date.now();

    return this.jobs().filter((job) => {
      const tState = tracker[job.uid]?.state;
      if (!includeHidden && tState === 'hidden') {
        return false;
      }

      if (scope === 'nacional_remoto' && job.group !== 'nacional_remoto') return false;
      if (scope === 'salvador_rms' && job.group !== 'salvador_rms') return false;
      if (scope === 'recent48h') {
        const seenMs = Date.parse(job.first_seen_at);
        if (!Number.isNaN(seenMs) && nowMs - seenMs > 48 * 3600 * 1000) return false;
      }

      if (seniorities.length > 0 && !seniorities.includes(job.seniority)) return false;
      if (categories.length > 0 && !categories.includes(job.category)) return false;
      if (models.length > 0 && !models.includes(job.work_model)) return false;
      if (compId !== 'all' && job.company_id !== compId) return false;
      if (tech !== 'all' && !job.tech_tags.includes(tech)) return false;

      if (q) {
        const haystack = this.normalize(
          `${job.title} ${job.company_name} ${job.location} ${job.category} ${job.seniority} ${job.tech_tags.join(' ')} ${job.summary_pt}`
        );
        if (!haystack.includes(q)) return false;
      }

      return true;
    });
  });

  readonly filteredCompanies = computed(() => {
    const q = this.normalize(this.companySearch());
    const grp = this.companyGroupFilter();
    const health = this.companyHealthFilter();

    return this.companies().filter((c) => {
      if (grp !== 'all' && c.group !== grp) return false;
      if (health !== 'all' && c.status !== health) return false;
      if (q) {
        const hay = this.normalize(
          `${c.index} ${c.name} ${c.sector} ${c.ats_label} ${c.active_source} ${c.notes}`
        );
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  });

  readonly trackerCounts = computed(() => {
    const records = Object.values(this.trackerMap());
    return {
      saved: records.filter((r) => r.state === 'saved').length,
      applied: records.filter((r) => r.state === 'applied').length,
      hidden: records.filter((r) => r.state === 'hidden').length,
    };
  });

  readonly trackedList = computed(() => {
    const target = this.trackerFilter();
    const activeByUid = new Map(this.jobs().map((j) => [j.uid, j]));
    return Object.values(this.trackerMap())
      .filter((rec) => rec.state === target)
      .sort((a, b) => b.updatedAt.localeCompare(a.updatedAt))
      .map((rec) => ({
        record: rec,
        liveJob: activeByUid.get(rec.uid) ?? null,
      }));
  });

  readonly totalRawInspected = computed(() => {
    const fromMeta = this.meta()?.run_stats?.raw_jobs_inspected;
    if (typeof fromMeta === 'number' && fromMeta > 0) return fromMeta;
    return this.companies().reduce((acc, c) => acc + (c.raw_found || 0), 0);
  });

  readonly highlightedPortals = computed(() => {
    const priorityIds = new Set([
      'senai-cimatec',
      'cepedi',
      'jusbrasil',
      'mercado-livre',
      'vivo',
      'stone',
    ]);
    return this.companies().filter((c) => priorityIds.has(c.company_id));
  });

  loadAllData(): void {
    this.loading.set(true);
    this.loadError.set(null);

    const cacheBust = `?t=${Math.floor(Date.now() / 60000)}`;
    forkJoin({
      jobs: this.http.get<JobItem[]>(`data/jobs.json${cacheBust}`).pipe(catchError(() => of([]))),
      companies: this.http
        .get<CompanyStatusItem[]>(`data/companies_status.json${cacheBust}`)
        .pipe(catchError(() => of([]))),
      meta: this.http.get<RadarMeta | null>(`data/meta.json${cacheBust}`).pipe(catchError(() => of(null))),
    }).subscribe({
      next: ({ jobs, companies, meta }) => {
        this.jobs.set(jobs);
        this.companies.set(companies);
        this.meta.set(meta);
        this.loading.set(false);
      },
      error: () => {
        this.loadError.set('Não foi possível carregar os feeds JSON do radar.');
        this.loading.set(false);
      },
    });
  }

  toggleTheme(): void {
    const next = !this.darkMode();
    this.darkMode.set(next);
    document.documentElement.classList.toggle('dark-theme', next);
    localStorage.setItem(THEME_STORAGE_KEY, next ? 'dark' : 'light');
  }

  resetJobFilters(): void {
    this.searchQuery.set('');
    this.scopeFilter.set('all');
    this.selectedSeniorities.set([]);
    this.selectedCategories.set([]);
    this.selectedWorkModels.set([]);
    this.selectedCompanyId.set('all');
    this.selectedTech.set('all');
  }

  filterByCompany(companyId: string): void {
    this.resetJobFilters();
    this.selectedCompanyId.set(companyId);
    this.activeView.set('jobs');
  }

  getTrackState(uid: string): UserTrackState | null {
    return this.trackerMap()[uid]?.state ?? null;
  }

  setTrackState(job: JobItem, state: UserTrackState | null): void {
    const next = { ...this.trackerMap() };
    if (state === null || next[job.uid]?.state === state) {
      delete next[job.uid];
    } else {
      next[job.uid] = {
        uid: job.uid,
        state,
        updatedAt: new Date().toISOString(),
        jobSnapshot: {
          title: job.title,
          company_name: job.company_name,
          url: job.url,
          location: job.location,
          seniority: job.seniority,
          work_model: job.work_model,
        },
      };
    }
    this.trackerMap.set(next);
    localStorage.setItem(TRACKER_STORAGE_KEY, JSON.stringify(next));
  }

  removeTrackRecord(uid: string): void {
    const next = { ...this.trackerMap() };
    delete next[uid];
    this.trackerMap.set(next);
    localStorage.setItem(TRACKER_STORAGE_KEY, JSON.stringify(next));
  }

  exportTrackerJson(): void {
    const payload = JSON.stringify(this.trackerMap(), null, 2);
    const blob = new Blob([payload], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `radar-vagas-candidaturas-${new Date().toISOString().slice(0, 10)}.json`;
    a.click();
    URL.revokeObjectURL(url);
  }

  importTrackerJson(file: File): Promise<number> {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => {
        try {
          const parsed = JSON.parse(String(reader.result || '{}'));
          if (typeof parsed !== 'object' || parsed === null || Array.isArray(parsed)) {
            throw new Error('Formato inválido');
          }
          const merged = { ...this.trackerMap(), ...parsed };
          this.trackerMap.set(merged);
          localStorage.setItem(TRACKER_STORAGE_KEY, JSON.stringify(merged));
          resolve(Object.keys(parsed).length);
        } catch (e) {
          reject(e);
        }
      };
      reader.onerror = () => reject(reader.error);
      reader.readAsText(file);
    });
  }

  getCompanyForJob(job: JobItem): CompanyStatusItem | undefined {
    return this.companies().find((c) => c.company_id === job.company_id);
  }

  isRecentJob(isoDate: string, hours = 48): boolean {
    const ms = Date.parse(isoDate);
    if (Number.isNaN(ms)) return false;
    return Date.now() - ms <= hours * 3600 * 1000;
  }

  private normalize(val: string): string {
    return (val || '')
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '')
      .toLowerCase()
      .trim();
  }

  private initTheme(): boolean {
    const saved = localStorage.getItem(THEME_STORAGE_KEY);
    const prefersDark =
      saved === 'dark' ||
      (!saved && typeof window !== 'undefined' && window.matchMedia?.('(prefers-color-scheme: dark)').matches);
    if (typeof document !== 'undefined') {
      document.documentElement.classList.toggle('dark-theme', prefersDark);
    }
    return prefersDark;
  }

  private loadTrackerFromStorage(): Record<string, UserTrackRecord> {
    try {
      const raw = localStorage.getItem(TRACKER_STORAGE_KEY);
      return raw ? JSON.parse(raw) : {};
    } catch {
      return {};
    }
  }
}
