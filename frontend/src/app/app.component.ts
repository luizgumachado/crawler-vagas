import { Component, OnInit, inject } from '@angular/core';
import { CommonModule, DatePipe } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MatChipsModule } from '@angular/material/chips';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatSelectModule } from '@angular/material/select';
import { MatInputModule } from '@angular/material/input';
import { MatSidenavModule } from '@angular/material/sidenav';
import { MatMenuModule } from '@angular/material/menu';
import { MatTooltipModule } from '@angular/material/tooltip';
import { MatSnackBar, MatSnackBarModule } from '@angular/material/snack-bar';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { MatRippleModule } from '@angular/material/core';

import { RadarStateService } from './core/radar-state.service';
import {
  CategoryType,
  CompanyStatusItem,
  CrawlHealthType,
  JobItem,
  SeniorityType,
  UserTrackState,
  WorkModelType,
} from './core/models';

@Component({
  selector: 'app-root',
  standalone: true,
  imports: [
    CommonModule,
    FormsModule,
    DatePipe,
    MatButtonModule,
    MatChipsModule,
    MatFormFieldModule,
    MatSelectModule,
    MatInputModule,
    MatSidenavModule,
    MatMenuModule,
    MatTooltipModule,
    MatSnackBarModule,
    MatProgressBarModule,
    MatRippleModule,
  ],
  templateUrl: './app.component.html',
  styleUrl: './app.component.scss',
})
export class AppComponent implements OnInit {
  readonly state = inject(RadarStateService);
  private readonly snack = inject(MatSnackBar);

  readonly seniorityOptions: SeniorityType[] = [
    'Estágio',
    'Júnior',
    'Bolsa / Pesquisa',
    'Bootcamp / Trainee',
  ];

  readonly categoryOptions: CategoryType[] = [
    'Backend',
    'Fullstack',
    'Frontend',
    'IA & ML',
    'Dados & Analytics',
    'SWE Geral / Cloud',
  ];

  readonly workModelOptions: WorkModelType[] = ['Remoto', 'Híbrido', 'Presencial'];

  ngOnInit(): void {
    this.state.loadAllData();
  }

  openJobDetails(job: JobItem): void {
    this.state.selectedJob.set(job);
  }

  closeJobDetails(): void {
    this.state.selectedJob.set(null);
  }

  onTrackAction(event: Event, job: JobItem, targetState: UserTrackState): void {
    event.stopPropagation();
    const current = this.state.getTrackState(job.uid);
    this.state.setTrackState(job, targetState);

    if (current === targetState) {
      this.snack.open('Marcação removida da vaga.', 'OK', { duration: 2200 });
    } else if (targetState === 'applied') {
      this.snack.open('Marcada como Candidatada! Boa sorte!', 'OK', { duration: 2600 });
    } else if (targetState === 'saved') {
      this.snack.open('Vaga salva nos seus favoritos.', 'OK', { duration: 2200 });
    } else {
      this.snack.open('Vaga ocultada da listagem principal.', 'Desfazer', { duration: 3200 })
        .onAction()
        .subscribe(() => this.state.setTrackState(job, null));
    }
  }

  async onImportFileSelected(event: Event): Promise<void> {
    const input = event.target as HTMLInputElement;
    const file = input.files?.[0];
    if (!file) return;
    try {
      const count = await this.state.importTrackerJson(file);
      this.snack.open(`Backup importado com sucesso (${count} registros).`, 'OK', {
        duration: 3000,
      });
    } catch {
      this.snack.open('Arquivo JSON inválido para importação.', 'Fechar', { duration: 3000 });
    } finally {
      input.value = '';
    }
  }

  healthLabel(status: CrawlHealthType): string {
    switch (status) {
      case 'ok':
        return 'Com vagas no perfil';
      case 'empty':
        return 'Monitorado • 0 no perfil';
      case 'manual_or_pending':
        return 'Busca Google / Mural';
      case 'error':
        return 'Acesso restrito';
    }
  }

  healthIcon(status: CrawlHealthType): string {
    switch (status) {
      case 'ok':
        return 'check_circle';
      case 'empty':
        return 'radar';
      case 'manual_or_pending':
        return 'travel_explore';
      case 'error':
        return 'warning';
    }
  }

  formatRelativeTime(iso: string | undefined | null): string {
    if (!iso) return '—';
    const ms = Date.parse(iso);
    if (Number.isNaN(ms)) return '—';
    const diffMin = Math.max(0, Math.floor((Date.now() - ms) / 60000));
    if (diffMin < 1) return 'agora mesmo';
    if (diffMin < 60) return `há ${diffMin} min`;
    const diffH = Math.floor(diffMin / 60);
    if (diffH < 24) return `há ${diffH}h`;
    const diffD = Math.floor(diffH / 24);
    return diffD === 1 ? 'há 1 dia' : `há ${diffD} dias`;
  }

  trackByJob(_index: number, item: JobItem): string {
    return item.uid;
  }

  trackByCompany(_index: number, item: CompanyStatusItem): string {
    return item.company_id;
  }
}
