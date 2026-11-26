/**
 * RealGenerationView — Geração Observada por Subsistema/Fonte
 * Cockpit ONS-SIN
 * Suporta Eólica, Solar, Hídrica em todos os subsistemas (N, NE, S, SE)
 */

import { useMemo, useState, type FormEvent, type ReactNode } from 'react';
import { Activity, AlertTriangle, CalendarRange, Clock3, Database, Download, RefreshCw, Wind } from 'lucide-react';
import type { GenerationObservation } from '../../services/api';
import type { Subsystem, TimeHorizon } from '../../types';
import { useGenerationObservations } from '../../hooks/useApi';
import { cn } from '../../design-system/utils';
import { ObservedGenerationChart } from '../charts';
import { NetRampSection } from './NetRampSection';
import { ProvenanceBadge } from '../common/ProvenanceBadge';

const formatNumber = (value: number, digits = 1) =>
  new Intl.NumberFormat('pt-BR', { maximumFractionDigits: digits }).format(value);

const displaySourceTime = (value: string | null | undefined) =>
  value ? value.replace('T', ' ').slice(0, 16) : '—';

const quoteCsv = (value: string | number | null) =>
  `"${String(value ?? '').replace(/"/g, '""')}"`;

interface KpiCardProps {
  label: string;
  value: string;
  detail: string;
  icon: ReactNode;
  accent?: string;
}

function KpiCard({ label, value, detail, icon, accent }: KpiCardProps) {
  return (
    <section className="min-w-0 rounded-lg border border-[var(--color-border)] bg-[var(--color-bg-secondary)] px-4 py-3">
      <div className="flex items-center gap-2 text-[var(--color-text-muted)]">
        {icon}
        <h3 className="text-[10px] font-semibold uppercase tracking-[0.12em]">{label}</h3>
      </div>
      <p className={cn('mt-2 truncate font-mono-data text-xl font-semibold tabular-nums text-[var(--color-text-primary)]', accent)}>{value}</p>
      <p className="mt-1 truncate text-[11px] text-[var(--color-text-muted)]">{detail}</p>
    </section>
  );
}

interface RealGenerationViewProps {
  activeSubsystem: Subsystem;
  activeHorizon: TimeHorizon;
  onSubsystemChange: (subsystem: Subsystem) => void;
}

export function RealGenerationView({ activeSubsystem, activeHorizon }: RealGenerationViewProps) {
  const [draftStart, setDraftStart] = useState('');
  const [draftEnd, setDraftEnd] = useState('');
  const [appliedStart, setAppliedStart] = useState('');
  const [appliedEnd, setAppliedEnd] = useState('');
  const [filterError, setFilterError] = useState<string | null>(null);
  const [activeTechnology, setActiveTechnology] = useState<'Eólica' | 'Solar fotovoltaica' | 'Hidrelétrica'>('Eólica');
  const [showNetRampCrossing, setShowNetRampCrossing] = useState<boolean>(true);

  const { data, loading, error, refetch } = useGenerationObservations({
    subsystem: activeSubsystem,
    technology: activeTechnology,
    start: appliedStart || undefined,
    end: appliedEnd ? `${appliedEnd}T23:59:59.999999` : undefined,
    limit: 20000,
  });

  const rows = data?.data ?? [];
  const validRows = useMemo(() => rows.filter((row) => row.value_mwmed !== null), [rows]);
  const latest = validRows.length ? validRows[validRows.length - 1] : null;
  const previous = validRows.length > 1 ? validRows[validRows.length - 2] : null;
  const delta = latest && previous ? latest.value_mwmed! - previous.value_mwmed! : null;
  const completeness = data?.quality && data.page.total > 0
    ? (data.quality.complete_observations / data.page.total) * 100
    : null;
  const flaggedRows = useMemo(
    () => rows.filter((row) => row.quality_status === 'incomplete' || row.negative_component_count > 0),
    [rows],
  );

  const applyPeriod = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (draftStart && draftEnd && draftStart > draftEnd) {
      setFilterError('A data inicial precisa ser anterior à data final.');
      return;
    }
    setFilterError(null);
    setAppliedStart(draftStart);
    setAppliedEnd(draftEnd);
  };

  const clearPeriod = () => {
    setDraftStart('');
    setDraftEnd('');
    setAppliedStart('');
    setAppliedEnd('');
    setFilterError(null);
  };

  const exportCsv = () => {
    const techSlug = activeTechnology === 'Eólica' ? 'eolica' : activeTechnology === 'Solar fotovoltaica' ? 'solar' : 'hidrica';
    const header = [
      'din_instante',
      'val_geracao_mwmed',
      'quality_status',
      'quality_flags',
      'source_component_count',
      'missing_component_count',
      'negative_component_count',
    ];
    const body = rows.map((row) => [
      row.source_timestamp,
      row.value_mwmed,
      row.quality_status,
      row.quality_flags.join('|'),
      row.source_component_count,
      row.missing_component_count,
      row.negative_component_count,
    ]);
    const contents = [header, ...body]
      .map((line) => line.map((cell) => quoteCsv(cell)).join(';'))
      .join('\r\n');
    const provenanceComment = `# cockpit-ons-sin-audit-export;version=2.0;subsystem=${activeSubsystem};technology=${activeTechnology};transform=${data?.series?.transform_version ?? 'v1'};time_basis=${data?.series?.source_time_basis ?? 'BRT'}\r\n`;
    const url = URL.createObjectURL(new Blob([`\uFEFF${provenanceComment}${contents}`], { type: 'text/csv;charset=utf-8' }));
    const link = document.createElement('a');
    link.href = url;
    link.download = `ons-${activeSubsystem.toLowerCase()}-${techSlug}-observada.csv`;
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 0);
  };

  const techMeta = {
    'Eólica': { color: 'var(--color-sub-ne)', icon: <Wind size={14} />, label: 'Eólica' },
    'Solar fotovoltaica': { color: 'var(--color-sub-se)', icon: <Activity size={14} />, label: 'Solar' },
    'Hidrelétrica': { color: 'var(--color-sub-s)', icon: <Database size={14} />, label: 'Hídrica' },
  };
  const { color: techColor, label: techLabel } = techMeta[activeTechnology];

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto px-4 pb-4 pt-3">
      {/* Rampa Líquida — cruzamento central (Etapa C) */}
      {showNetRampCrossing && <NetRampSection subsystem={activeSubsystem} />}

      <header className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <span className="rounded border border-[var(--color-border)] bg-[var(--color-bg-secondary)] px-2 py-1 text-[10px] font-semibold uppercase tracking-[0.12em]" style={{ color: techColor }}>
              Observações ONS
            </span>
            <span className="flex items-center gap-1 rounded border border-[var(--color-border)] px-2 py-1 text-[10px] text-[var(--color-text-muted)]">
              <Clock3 size={11} /> Base horária
            </span>
            <span className="rounded border border-[var(--color-border)] px-2 py-1 text-[10px] text-[var(--color-text-muted)]">
              MWmed
            </span>
          </div>
          <h1 className="mt-2 text-xl font-semibold tracking-tight text-[var(--color-text-primary)]">
            {techLabel} observada · {activeSubsystem === 'ALL' ? 'Todos' : activeSubsystem}
          </h1>
          <p className="mt-1 max-w-3xl text-xs leading-5 text-[var(--color-text-secondary)]">
            Série agregada real do banco. Não são previsões, rampas classificadas nem recomendações operacionais.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <ProvenanceBadge />
          <button
            type="button"
            onClick={() => setShowNetRampCrossing((v) => !v)}
            className="inline-flex items-center gap-1.5 rounded-md border border-[var(--color-border)] bg-[var(--color-bg-secondary)] px-3 py-2 text-xs font-medium text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)]"
          >
            <Activity size={13} />
            {showNetRampCrossing ? 'Ocultar Cruzamento Rampa Líquida' : 'Exibir Cruzamento Rampa Líquida'}
          </button>
          <button
            type="button"
            onClick={() => void refetch()}
            disabled={loading}
            className="inline-flex items-center gap-2 rounded-md border border-[var(--color-border)] bg-[var(--color-bg-secondary)] px-3 py-2 text-xs font-medium text-[var(--color-text-secondary)] transition-colors hover:border-[var(--color-border-strong)] hover:text-[var(--color-text-primary)] disabled:cursor-wait disabled:opacity-60 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--color-focus)]"
          >
            <RefreshCw size={13} className={loading ? 'animate-spin' : ''} />
            Atualizar
          </button>
          <button
            type="button"
            onClick={exportCsv}
            disabled={!rows.length}
            className="inline-flex items-center gap-2 rounded-md border border-[var(--color-border)] bg-[var(--color-bg-secondary)] px-3 py-2 text-xs font-medium text-[var(--color-text-secondary)] transition-colors hover:border-[var(--color-border-strong)] hover:text-[var(--color-text-primary)] disabled:cursor-not-allowed disabled:opacity-40 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--color-focus)]"
          >
            <Download size={13} />
            Exportar CSV
          </button>
        </div>
      </header>

      {/* Technology Selector */}
      <div className="flex flex-wrap gap-2 border-b border-[var(--color-border)] pb-2 mb-3">
        {(['Eólica', 'Solar fotovoltaica', 'Hidrelétrica'] as const).map((tech) => (
          <button
            key={tech}
            onClick={() => setActiveTechnology(tech)}
            className={cn(
              'flex items-center gap-2 px-3 py-2 rounded-lg text-sm font-medium transition-colors-fast',
              activeTechnology === tech
                ? 'text-[var(--color-text-primary)] bg-[var(--color-bg-card)] border'
                : 'text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)] hover:bg-[var(--color-bg-hover)] border border-transparent'
            )}
          >
            <span className="shrink-0">{tech === 'Eólica' && <Wind size={14} />}{tech === 'Solar fotovoltaica' && <Activity size={14} />}{tech === 'Hidrelétrica' && <Database size={14} />}</span>
            <span>{tech}</span>
          </button>
        ))}
      </div>

      <form onSubmit={applyPeriod} className="flex flex-wrap items-end gap-3 rounded-lg border border-[var(--color-border)] bg-[var(--color-bg-secondary)] px-3 py-3">
        <div className="mr-auto flex items-center gap-2 self-center text-xs text-[var(--color-text-secondary)]">
          <CalendarRange size={14} style={{ color: techColor }} />
          <span>Período</span>
        </div>
        <label className="flex flex-col gap-1 text-[10px] text-[var(--color-text-muted)]">
          De
          <input type="date" value={draftStart} onChange={(event) => setDraftStart(event.target.value)} className="rounded border border-[var(--color-border)] bg-[var(--color-bg-primary)] px-2 py-1.5 text-xs text-[var(--color-text-primary)] outline-none focus:border-[var(--color-focus)]" />
        </label>
        <label className="flex flex-col gap-1 text-[10px] text-[var(--color-text-muted)]">
          Até
          <input type="date" value={draftEnd} onChange={(event) => setDraftEnd(event.target.value)} className="rounded border border-[var(--color-border)] bg-[var(--color-bg-primary)] px-2 py-1.5 text-xs text-[var(--color-text-primary)] outline-none focus:border-[var(--color-focus)]" />
        </label>
        <button type="submit" className="rounded-md px-3 py-2 text-xs font-semibold transition-colors hover:brightness-110 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--color-focus)]" style={{ backgroundColor: techColor, color: '#0A0E17' }}>
          Aplicar
        </button>
        {(appliedStart || appliedEnd) && (
          <button type="button" onClick={clearPeriod} className="rounded-md px-2 py-2 text-xs text-[var(--color-text-muted)] hover:text-[var(--color-text-primary)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--color-focus)]">
            Limpar
          </button>
        )}
        {filterError && <p role="alert" className="w-full text-xs" style={{ color: 'var(--color-semantic-critical)' }}>{filterError}</p>}
      </form>

      {error ? (
        <section role="alert" className="rounded-lg border border-[var(--color-semantic-critical)]/40 bg-[var(--color-semantic-critical)]/5 p-5">
          <div className="flex items-start gap-3">
            <AlertTriangle size={18} className="mt-0.5 shrink-0" style={{ color: 'var(--color-semantic-critical)' }} />
            <div>
              <h2 className="text-sm font-semibold text-[var(--color-text-primary)]">Não foi possível carregar os dados do banco</h2>
              <p className="mt-1 break-all text-xs text-[var(--color-text-secondary)]">{error}</p>
              <button type="button" onClick={() => void refetch()} className="mt-3 rounded border border-[var(--color-border)] px-3 py-1.5 text-xs text-[var(--color-text-primary)] hover:bg-[var(--color-bg-hover)]">
                Tentar novamente
              </button>
            </div>
          </div>
        </section>
      ) : loading && !data ? (
        <section className="flex min-h-[360px] flex-1 items-center justify-center rounded-lg border border-[var(--color-border)] bg-[var(--color-bg-secondary)]">
          <div className="flex items-center gap-3 text-sm text-[var(--color-text-secondary)]">
            <span className="h-5 w-5 animate-spin rounded-full border-2 border-t-transparent" style={{ borderColor: techColor }} />
            Consultando a série carregada no banco…
          </div>
        </section>
      ) : data && data.page.total === 0 ? (
        <section className="flex min-h-[360px] flex-1 items-center justify-center rounded-lg border border-dashed border-[var(--color-border-strong)] bg-[var(--color-bg-secondary)] p-8 text-center">
          <div>
            <Database size={24} className="mx-auto text-[var(--color-text-muted)]" />
            <h2 className="mt-3 text-sm font-semibold text-[var(--color-text-primary)]">Nenhuma observação neste período</h2>
            <p className="mt-1 text-xs text-[var(--color-text-secondary)]">Amplie o intervalo ou limpe os filtros. Nenhuma série de exemplo será inventada.</p>
          </div>
        </section>
      ) : data ? (
        <>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <KpiCard label="Último registro válido" value={latest ? `${formatNumber(latest.value_mwmed!)} MWmed` : '—'} detail={latest ? displaySourceTime(latest.source_timestamp) : 'Sem valor válido no período'} icon={<Activity size={14} />} accent={`text-[${techColor}]`} />
            <KpiCard label="Variação entre registros válidos" value={delta === null ? '—' : `${delta > 0 ? '+' : ''}${formatNumber(delta)} MWmed`} detail={previous && latest ? `${displaySourceTime(previous.source_timestamp)} → ${displaySourceTime(latest.source_timestamp)}` : 'São necessários dois valores válidos'} icon={<Wind size={14} />} accent={delta === null ? undefined : delta < 0 ? 'text-[var(--color-semantic-info)]' : 'text-[var(--color-semantic-warning)]'} />
            <KpiCard label="Completude do período" value={completeness === null ? '—' : `${formatNumber(completeness, 2)}%`} detail={`${data.quality.complete_observations.toLocaleString('pt-BR')} completos · ${data.quality.incomplete_observations.toLocaleString('pt-BR')} incompletos`} icon={<Database size={14} />} accent="text-[var(--color-semantic-nominal)]" />
            <KpiCard label="Componentes negativos sinalizados" value={data.quality.negative_components.toLocaleString('pt-BR')} detail={`${data.quality.missing_components.toLocaleString('pt-BR')} componentes ausentes no agregado`} icon={<AlertTriangle size={14} />} accent={data.quality.negative_components ? 'text-[var(--color-semantic-warning)]' : 'text-[var(--color-text-primary)]'} />
          </div>

          <section className="min-h-[440px] rounded-lg border border-[var(--color-border)] bg-[var(--color-bg-secondary)] p-3 sm:p-4">
            <div className="mb-3 flex flex-wrap items-start justify-between gap-3">
              <div>
                <h2 className="text-sm font-semibold text-[var(--color-text-primary)]">Potência agregada observada</h2>
                <p className="mt-1 text-[11px] text-[var(--color-text-muted)]">{displaySourceTime(data.quality.first_timestamp)} — {displaySourceTime(data.quality.last_timestamp)} · {data.page.total.toLocaleString('pt-BR')} horários</p>
              </div>
              <div className="flex flex-wrap items-center gap-3 text-[10px] text-[var(--color-text-secondary)]">
                <span className="flex items-center gap-1.5"><span className="h-0.5 w-4" style={{ backgroundColor: techColor }} /> Geração observada</span>
                <span className="flex items-center gap-1.5"><span className="h-2 w-2 rotate-45 bg-[var(--color-semantic-warning)]" /> Componentes negativos</span>
              </div>
            </div>
            <ObservedGenerationChart data={rows} height={390} />
          </section>

          <section className="grid grid-cols-1 gap-3 lg:grid-cols-[1.2fr_0.8fr]">
            <div className="rounded-lg border border-[var(--color-border)] bg-[var(--color-bg-secondary)] p-4">
              <div className="flex items-center gap-2"><Clock3 size={14} style={{ color: techColor }} /><h2 className="text-xs font-semibold text-[var(--color-text-primary)]">Interpretação e qualidade</h2></div>
              <p className="mt-2 text-xs leading-5 text-[var(--color-text-secondary)]">Lacunas incompletas são exibidas como interrupções da linha, nunca convertidas em zero. Leituras negativas em componentes foram preservadas e marcadas; não são, por si só, eventos de rampa.</p>
              <p className="mt-2 text-[11px] leading-5 text-[var(--color-text-muted)]">Timestamp original ONS, sem conversão de fuso: <strong className="font-medium text-[var(--color-text-secondary)]">{data.series.source_time_basis}</strong>. A semântica temporal ainda precisa ser confirmada antes de chamar o próximo ponto de previsão operacional a exatamente 1 hora.</p>
            </div>
            <div className="rounded-lg border border-[var(--color-border)] bg-[var(--color-bg-secondary)] p-4">
              <div className="flex items-center justify-between gap-2"><h2 className="text-xs font-semibold text-[var(--color-text-primary)]">Qualidade a revisar</h2><span className="text-[10px] text-[var(--color-text-muted)]">{flaggedRows.length} horários sinalizados</span></div>
              <div className="mt-3 max-h-36 space-y-2 overflow-y-auto">
                {flaggedRows.slice(0, 8).map((row) => <QualityRow key={`${row.source_timestamp}-${row.quality_flags.join(',')}`} row={row} />)}
                {!flaggedRows.length && <p className="text-xs text-[var(--color-text-muted)]">Nenhum apontamento de qualidade neste período.</p>}
              </div>
              {flaggedRows.length > 8 && <p className="mt-2 text-[10px] text-[var(--color-text-muted)]">Lista resumida; o CSV exporta todos os registros e flags.</p>}
            </div>
          </section>

          <footer className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--color-border)] py-2 text-[10px] text-[var(--color-text-muted)]">
            <span className="flex items-center gap-1.5"><span className="h-1.5 w-1.5 rounded-full" style={{ backgroundColor: techColor }} /> Consulta real ao banco · ONS · {activeSubsystem} {techLabel.toLowerCase()}</span>
            <span>Base horária observada · O horizonte selecionado ({activeHorizon}) não altera a série histórica</span>
          </footer>
        </>
      ) : null}
    </div>
  );
}

function QualityRow({ row }: { row: GenerationObservation }) {
  const label = row.quality_status === 'incomplete'
    ? `${row.missing_component_count} componente(s) ausente(s)`
    : `${row.negative_component_count} componente(s) negativo(s)`;
  return (
    <div className="flex items-start justify-between gap-3 border-t border-[var(--color-border)] pt-2 first:border-0 first:pt-0">
      <div className="min-w-0"><p className="font-mono-data text-[10px] text-[var(--color-text-secondary)]">{displaySourceTime(row.source_timestamp)}</p><p className="mt-0.5 text-[10px] text-[var(--color-text-muted)]">{row.quality_flags.join(' · ')}</p></div>
      <span className="shrink-0 font-mono-data text-[10px] text-[var(--color-text-muted)]">{label}</span>
    </div>
  );
}
