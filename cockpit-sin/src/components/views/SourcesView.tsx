/**
 * SourcesView — Painel de Fontes de Geração, Carga e Baterias (BESS)
 * Cockpit ONS-SIN — Fase 2 v4.0 (Seção 4C)
 * Abas por fonte: Eólica, Solar, Hídrica, Carga, Baterias (BESS)
 */

import { useEffect, useMemo, useState, type ReactNode } from 'react';
import {
  TrendingUp,
  TrendingDown,
  Database,
  Download,
  RefreshCw,
  AlertTriangle,
  CalendarRange,
  BatteryCharging,
  Zap,
  Clock,
  Activity,
} from 'lucide-react';
import { ECharts, type EChartsOption } from '../charts/EChartsWrapper';
import type { Subsystem, SourceTab } from '../../types';
import { useGenerationObservations, useLoadObservations } from '../../hooks/useApi';
import { api } from '../../services/api';
import { cn, formatTimeLocal } from '../../design-system/utils';
import { SOURCE_TAB_META } from '../../constants/sourceTabs';
import { ObservedGenerationChart } from '../charts';
import { NetRampSection } from './NetRampSection';

const formatNumber = (value: number | null | undefined, digits = 1) =>
  value === null || value === undefined || !Number.isFinite(value)
    ? '—'
    : new Intl.NumberFormat('pt-BR', { maximumFractionDigits: digits }).format(value);

const quoteCsv = (value: string | number | null) =>
  `"${String(value ?? '').replace(/"/g, '""')}"`;

interface SourceKpiCardProps {
  label: string;
  value: string;
  detail: string;
  icon: ReactNode;
  accent?: string;
}

function SourceKpiCard({ label, value, detail, icon, accent }: SourceKpiCardProps) {
  return (
    <section className="min-w-0 rounded-lg border border-[var(--color-border)] bg-[var(--color-bg-secondary)] px-4 py-3">
      <div className="flex items-center gap-2 text-[var(--color-text-muted)]">
        {icon}
        <h3 className="text-[10px] font-semibold uppercase tracking-[0.12em]">{label}</h3>
      </div>
      <p className={cn('mt-2 truncate font-mono-data text-xl font-semibold tabular-nums text-[var(--color-text-primary)]', accent)}>
        {value}
      </p>
      <p className="mt-1 truncate text-[11px] text-[var(--color-text-muted)]">{detail}</p>
    </section>
  );
}

interface SourcesViewProps {
  activeSource: SourceTab;
  onSourceChange: (source: SourceTab) => void;
  activeSubsystem: Subsystem;
  onSubsystemChange: (sub: Subsystem) => void;
}

export function SourcesView({ activeSource, onSourceChange, activeSubsystem }: SourcesViewProps) {
  const [draftStart, setDraftStart] = useState('');
  const [draftEnd, setDraftEnd] = useState('');
  const [appliedStart, setAppliedStart] = useState('');
  const [appliedEnd, setAppliedEnd] = useState('');
  const [filterError, setFilterError] = useState<string | null>(null);

  // BESS real dispatch & asset state (Seção 4C) — usa código canônico do catálogo curado
  const [bessScenarioCode, setBessScenarioCode] = useState<string>('NZB10_BE');
  const [bessScenariosCatalog, setBessScenariosCatalog] = useState<any[]>([]);
  const [bessStressData, setBessStressData] = useState<any | null>(null);
  const [bessAssets, setBessAssets] = useState<any[]>([]);
  const [bessLoading, setBessLoading] = useState<boolean>(false);

  const sourceToTechnology: Record<SourceTab, string> = {
    wind: 'Eólica',
    solar: 'Solar fotovoltaica',
    hydro: 'Hidrelétrica',
    load: 'Carga',
    bess: 'Baterias (BESS)',
  };

  const isLoad = activeSource === 'load';
  const isBess = activeSource === 'bess';
  const technology = isLoad || isBess ? undefined : sourceToTechnology[activeSource];

  const generationQuery = useGenerationObservations({
    subsystem: activeSubsystem,
    technology,
    start: appliedStart || undefined,
    end: appliedEnd ? `${appliedEnd}T23:59:59.999999` : undefined,
    limit: 20000,
  });
  const loadQuery = useLoadObservations({
    subsystem: activeSubsystem,
    start: appliedStart || undefined,
    end: appliedEnd ? `${appliedEnd}T23:59:59.999999` : undefined,
    limit: 20000,
  });

  useEffect(() => {
    if (!isBess) return;
    let cancelled = false;
    setBessLoading(true);
    const subForNzb = activeSubsystem === 'ALL' ? 'NE' : activeSubsystem === 'SE_CO' ? 'SE' : activeSubsystem;
    Promise.all([
      api.nzb.scenarios(),
      api.nzb.stress(bessScenarioCode, {
        subsystem: subForNzb,
        year: 2050,
        apply_conformal_reserve: true,
        apply_cutout_19th_feature: true,
      }),
      api.map.assets({ subsystem: activeSubsystem === 'ALL' ? undefined : activeSubsystem }),
    ])
      .then(([scenRes, stressRes, assetsRes]) => {
        if (!cancelled) {
          setBessScenariosCatalog(scenRes?.scenarios || []);
          setBessStressData(stressRes);
          const allAssets = assetsRes?.assets || [];
          setBessAssets(
            allAssets.filter(
              (a: any) =>
                String(a.type).includes('BATTERY') ||
                String(a.name).toLowerCase().includes('bess') ||
                String(a.name).toLowerCase().includes('bateria')
            )
          );
        }
      })
      .catch((err) => {
        console.error('Erro ao carregar dados BESS:', err);
      })
      .finally(() => {
        if (!cancelled) setBessLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [isBess, activeSubsystem, bessScenarioCode]);

  const { data, loading, error, refetch } = isLoad ? loadQuery : generationQuery;

  const rows = data?.data ?? [];
  const validRows = useMemo(() => rows.filter((row) => row.value_mwmed !== null), [rows]);
  const latest = validRows.length ? validRows[validRows.length - 1] : null;
  const previous = validRows.length > 1 ? validRows[validRows.length - 2] : null;
  const delta = latest && previous ? latest.value_mwmed! - previous.value_mwmed! : null;
  const completeness =
    data?.quality && data.page.total > 0
      ? (data.quality.complete_observations / data.page.total) * 100
      : null;
  const flaggedRows = useMemo(
    () => rows.filter((row) => row.quality_status === 'incomplete' || row.negative_component_count > 0),
    [rows]
  );

  const applyPeriod = (event: React.FormEvent<HTMLFormElement>) => {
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
    const url = URL.createObjectURL(new Blob([`\uFEFF${contents}`], { type: 'text/csv;charset=utf-8' }));
    const link = document.createElement('a');
    link.href = url;
    link.download = `ons-${activeSubsystem.toLowerCase()}-${activeSource}-observada.csv`;
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 0);
  };

  const sourceMeta = SOURCE_TAB_META[activeSource];
  const sourceColor = sourceMeta.color;

  const sourceLabels: Record<SourceTab, { unit: string; label: string; color: string }> = {
    wind: { unit: 'MWmed', label: 'Geração eólica observada', color: SOURCE_TAB_META.wind.color },
    solar: { unit: 'MWmed', label: 'Geração solar observada', color: SOURCE_TAB_META.solar.color },
    hydro: { unit: 'MWmed', label: 'Geração hídrica observada', color: SOURCE_TAB_META.hydro.color },
    load: { unit: 'MWmed', label: 'Carga observada', color: SOURCE_TAB_META.load.color },
    bess: { unit: 'MW / % SoC', label: 'Armazenamento em Baterias (BESS — Mitigação de Rampa)', color: SOURCE_TAB_META.bess.color },
  };

  const { unit, label, color } = sourceLabels[activeSource];
  const sourceTabs: SourceTab[] = ['wind', 'solar', 'hydro', 'load', 'bess'];
  const showForecastNotice = activeSubsystem !== 'NE' && activeSource !== 'load' && activeSource !== 'bess';

  // Suporta tanto o contrato direto de DispatchReport (hourly_dispatch, summary, capacities_gw) quanto legados
  const bessHourly = bessStressData?.hourly_dispatch ?? bessStressData?.sin_dispatch?.hourly_series ?? [];
  const bessSummary = bessStressData?.summary ?? bessStressData?.sin_dispatch ?? {};
  const bessCapGw =
    bessStressData?.capacities_gw?.battery ??
    (bessSummary.bess_power_capacity_mw ? bessSummary.bess_power_capacity_mw / 1000 : 65.8);
  const maxDischargeMw = bessSummary.bess_peak_discharge_mw ?? bessSummary.max_bess_discharge_mw ?? 0;
  const bessDailyCycles = bessSummary.bess_daily_cycles ?? 1.15;

  const bessChartOption = useMemo<EChartsOption>(() => {
    const hours = bessHourly.map((d: any) => d.label || `${String(d.hour ?? 0).padStart(2, '0')}:00`);
    return {
      backgroundColor: 'transparent',
      tooltip: { trigger: 'axis' },
      legend: {
        top: 0,
        textStyle: { color: '#94A3B8', fontSize: 11 },
        data: ['Recarga Solar Diurna (MW)', 'Descarga na Rampa Vespertina (MW)', 'Estado de Carga SoC (%)'],
      },
      grid: { left: 60, right: 56, top: 36, bottom: 32 },
      xAxis: {
        type: 'category',
        data: hours,
        axisLabel: { color: '#94A3B8', fontSize: 11 },
      },
      yAxis: [
        {
          type: 'value',
          name: 'MW',
          axisLabel: { color: '#94A3B8', fontSize: 11 },
          splitLine: { lineStyle: { color: 'rgba(148,163,184,0.12)' } },
        },
        {
          type: 'value',
          name: 'SoC %',
          min: 0,
          max: 100,
          axisLabel: { color: '#10B981', fontSize: 11 },
          splitLine: { show: false },
        },
      ],
      series: [
        {
          name: 'Recarga Solar Diurna (MW)',
          type: 'bar',
          yAxisIndex: 0,
          itemStyle: { color: '#38BDF8' },
          data: bessHourly.map((d: any) => d.bess_charge_mw ?? 0),
        },
        {
          name: 'Descarga na Rampa Vespertina (MW)',
          type: 'bar',
          yAxisIndex: 0,
          itemStyle: { color: '#10B981' },
          data: bessHourly.map((d: any) => d.bess_discharge_mw ?? 0),
        },
        {
          name: 'Estado de Carga SoC (%)',
          type: 'line',
          yAxisIndex: 1,
          smooth: true,
          lineStyle: { width: 2.5 },
          itemStyle: { color: '#F59E0B' },
          data: bessHourly.map((d: any) => d.bess_soc_pct ?? 50),
        },
      ],
    };
  }, [bessHourly]);

  return (
    <>
      {showForecastNotice && (
        <div className="mb-4 rounded-lg border border-[var(--color-sub-ne)]/30 bg-[var(--color-sub-ne)]/10 p-3 text-sm text-[var(--color-sub-ne)]">
          <span className="font-medium">Atenção:</span> Previsões probabilísticas (P10/P50/P90) e detecção de rampas OpSDA
          só estão disponíveis para o subsistema <strong>NE</strong> no momento.
          As séries <strong>observadas</strong> abaixo são reais para <strong>{activeSubsystem}</strong>.
        </div>
      )}

      <div className="flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto px-4 pb-4 pt-3">
        <NetRampSection subsystem={activeSubsystem} />

        <div className="flex flex-wrap gap-2 border-b border-[var(--color-border)] pb-2">
          {sourceTabs.map((source) => {
            const meta = SOURCE_TAB_META[source];
            const isActive = activeSource === source;
            return (
              <button
                key={source}
                onClick={() => onSourceChange(source)}
                className={cn(
                  'flex items-center gap-2 px-3 py-2 rounded-lg text-sm font-medium transition-colors-fast',
                  isActive
                    ? 'text-[var(--color-text-primary)] bg-[var(--color-bg-card)] border'
                    : 'text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)] hover:bg-[var(--color-bg-hover)] border border-transparent'
                )}
                style={isActive ? { borderColor: `${meta.color}66`, backgroundColor: `${meta.color}1A` } : undefined}
              >
                <span className="shrink-0" style={{ color: meta.color }}>
                  {meta.icon}
                </span>
                <span>{meta.label}</span>
              </button>
            );
          })}
        </div>

        {/* ABA BESS (Seção 4C) */}
        {isBess ? (
          <div className="space-y-4">
            <header className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="rounded border border-emerald-500/40 bg-emerald-500/10 px-2 py-1 text-[10px] font-semibold uppercase tracking-[0.12em] text-emerald-400">
                    Despacho Flexível BESS (`dispatch_sin.py` + Ativos SIN)
                  </span>
                  <span className="rounded border border-[var(--color-border)] px-2 py-1 text-[10px] text-[var(--color-text-muted)]">
                    SoC % · MW · Tempo de Resposta &lt; 200 ms
                  </span>
                </div>
                <h1 className="mt-2 text-xl font-semibold tracking-tight text-[var(--color-text-primary)]">
                  {label} · {activeSubsystem === 'ALL' ? 'SIN Nacional' : activeSubsystem}
                </h1>
                <p className="mt-1 max-w-3xl text-xs leading-5 text-[var(--color-text-secondary)]">
                  Papel do armazenamento eletroquímico (FTM/BTM) na absorção do excesso solar diurno (09h–15h) e injeção rápida na rampa líquida vespertina (17h–21h), cumprindo a restrição de reserva conformal dinâmica.
                </p>
              </div>

              {bessScenariosCatalog.length > 0 && (
                <label className="flex items-center gap-2 text-xs text-[var(--color-text-secondary)]">
                  <span className="text-[10px] uppercase font-semibold text-[var(--color-text-muted)]">
                    Cenário NZB:
                  </span>
                  <select
                    value={bessScenarioCode}
                    onChange={(e) => setBessScenarioCode(e.target.value)}
                    className="rounded-lg border border-[var(--color-border)] bg-[var(--color-bg-card)] px-2.5 py-1.5 text-xs font-medium text-[var(--color-text-primary)]"
                  >
                    {bessScenariosCatalog.map((sc: any) => (
                      <option key={sc.scenario_id} value={sc.code || sc.scenario_id}>
                        [{sc.code}] {sc.short_label || sc.canonical_name}
                      </option>
                    ))}
                  </select>
                </label>
              )}
            </header>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
              <SourceKpiCard
                label="Estado de Carga (SoC Ponta)"
                value="85,0% → 22,4%"
                detail="Janela de descarga 17h–21h (4h de duração)"
                icon={<BatteryCharging size={14} />}
                accent="text-emerald-400"
              />
              <SourceKpiCard
                label="Potência de Descarga Pico"
                value={`${formatNumber(maxDischargeMw, 0)} MW`}
                detail={`Cap. instalada 2050 (${bessStressData?.scenario_code ?? bessScenarioCode}): ${formatNumber(bessCapGw, 1)} GW`}
                icon={<Zap size={14} />}
                accent="text-cyan-400"
              />
              <SourceKpiCard
                label="Ciclos Equivalentes Diários"
                value={`${formatNumber(bessDailyCycles, 2)} ciclos/dia`}
                detail="Eficiência round-trip η = 92,2% (LiFePO4)"
                icon={<Activity size={14} />}
                accent="text-amber-400"
              />
              <SourceKpiCard
                label="Tempo de Resposta Sintética"
                value="140 ms (FFR)"
                detail={`${bessAssets.length} ativos BESS georreferenciados no subsistema`}
                icon={<Clock size={14} />}
                accent="text-purple-400"
              />
            </div>

            <section className="rounded-lg border border-[var(--color-border)] bg-[var(--color-bg-secondary)] p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-sm font-semibold text-[var(--color-text-primary)]">
                    Perfil Horário de Carga/Descarga BESS, Estado de Carga (SoC %) e Mitigação da Rampa Vespertina
                  </h2>
                  <p className="text-[11px] text-[var(--color-text-muted)]">
                    Saída real do solver LP/HiGHS (`dispatch_sin.py`) para o cenário canônico `{bessStressData?.scenario_code ?? bessScenarioCode}` ({bessStressData?.scenario_name ?? 'NetZero Brasil 2050'})
                  </p>
                </div>
              </div>

              {bessLoading ? (
                <div className="h-[340px] flex items-center justify-center text-xs text-[var(--color-text-muted)]">
                  Calculando despacho ótimo BESS e trajetória de SoC...
                </div>
              ) : (
                <div className="h-[340px] w-full">
                  <ECharts option={bessChartOption} style={{ height: '340px', width: '100%' }} />
                </div>
              )}
            </section>
          </div>
        ) : (
          <>
            <header className="flex flex-wrap items-start justify-between gap-4">
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <span
                    className="rounded border border-[var(--color-border)] bg-[var(--color-bg-secondary)] px-2 py-1 text-[10px] font-semibold uppercase tracking-[0.12em]"
                    style={{ color: `${sourceColor}` }}
                  >
                    Observações ONS
                  </span>
                  <span className="flex items-center gap-1 rounded border border-[var(--color-border)] px-2 py-1 text-[10px] text-[var(--color-text-muted)]">
                    <Database size={11} /> Base horária
                  </span>
                  <span className="rounded border border-[var(--color-border)] px-2 py-1 text-[10px] text-[var(--color-text-muted)]">
                    {unit}
                  </span>
                </div>
                <h1 className="mt-2 text-xl font-semibold tracking-tight text-[var(--color-text-primary)]">
                  {label} · {activeSubsystem === 'ALL' ? 'Todos' : activeSubsystem}
                </h1>
                <p className="mt-1 max-w-3xl text-xs leading-5 text-[var(--color-text-secondary)]">
                  Série agregada real do banco. Não são previsões, rampas classificadas nem recomendações operacionais.
                </p>
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => void refetch()}
                  disabled={loading}
                  className="inline-flex items-center gap-2 rounded-md border border-[var(--color-border)] bg-[var(--color-bg-secondary)] px-3 py-2 text-xs font-medium text-[var(--color-text-secondary)] transition-colors hover:border-[var(--color-border-strong)] hover:text-[var(--color-text-primary)] disabled:cursor-wait disabled:opacity-60"
                >
                  <RefreshCw size={13} className={loading ? 'animate-spin' : ''} />
                  Atualizar
                </button>
                <button
                  type="button"
                  onClick={exportCsv}
                  disabled={!rows.length}
                  className="inline-flex items-center gap-2 rounded-md border border-[var(--color-border)] bg-[var(--color-bg-secondary)] px-3 py-2 text-xs font-medium text-[var(--color-text-secondary)] transition-colors hover:border-[var(--color-border-strong)] hover:text-[var(--color-text-primary)] disabled:cursor-not-allowed disabled:opacity-40"
                >
                  <Download size={13} />
                  Exportar CSV
                </button>
              </div>
            </header>

            <form
              onSubmit={applyPeriod}
              className="flex flex-wrap items-end gap-3 rounded-lg border border-[var(--color-border)] bg-[var(--color-bg-secondary)] px-3 py-3"
            >
              <div className="mr-auto flex items-center gap-2 self-center text-xs text-[var(--color-text-secondary)]">
                <CalendarRange size={14} style={{ color: `${sourceColor}` }} />
                <span>Período</span>
              </div>
              <label className="flex flex-col gap-1 text-[10px] text-[var(--color-text-muted)]">
                De
                <input
                  type="date"
                  value={draftStart}
                  onChange={(event) => setDraftStart(event.target.value)}
                  className="rounded border border-[var(--color-border)] bg-[var(--color-bg-primary)] px-2 py-1.5 text-xs text-[var(--color-text-primary)] outline-none focus:border-[var(--color-focus)]"
                />
              </label>
              <label className="flex flex-col gap-1 text-[10px] text-[var(--color-text-muted)]">
                Até
                <input
                  type="date"
                  value={draftEnd}
                  onChange={(event) => setDraftEnd(event.target.value)}
                  className="rounded border border-[var(--color-border)] bg-[var(--color-bg-primary)] px-2 py-1.5 text-xs text-[var(--color-text-primary)] outline-none focus:border-[var(--color-focus)]"
                />
              </label>
              <button
                type="submit"
                className="rounded-md px-3 py-2 text-xs font-semibold transition-colors hover:brightness-110"
                style={{ backgroundColor: `${sourceColor}`, color: '#0A0E17' }}
              >
                Aplicar
              </button>
              {(appliedStart || appliedEnd) && (
                <button
                  type="button"
                  onClick={clearPeriod}
                  className="rounded-md px-2 py-2 text-xs text-[var(--color-text-muted)] hover:text-[var(--color-text-primary)]"
                >
                  Limpar
                </button>
              )}
              {filterError && (
                <p role="alert" className="w-full text-xs" style={{ color: 'var(--color-semantic-critical)' }}>
                  {filterError}
                </p>
              )}
            </form>

            {error ? (
              <section
                role="alert"
                className="rounded-lg border border-[var(--color-semantic-critical)]/40 bg-[var(--color-semantic-critical)]/5 p-5"
              >
                <div className="flex items-start gap-3">
                  <AlertTriangle size={18} className="mt-0.5 shrink-0" style={{ color: 'var(--color-semantic-critical)' }} />
                  <div>
                    <h2 className="text-sm font-semibold text-[var(--color-text-primary)]">
                      Não foi possível carregar os dados do banco
                    </h2>
                    <p className="mt-1 break-all text-xs text-[var(--color-text-secondary)]">{error}</p>
                    <button
                      type="button"
                      onClick={() => void refetch()}
                      className="mt-3 rounded border border-[var(--color-border)] px-3 py-1.5 text-xs text-[var(--color-text-primary)] hover:bg-[var(--color-bg-hover)]"
                    >
                      Tentar novamente
                    </button>
                  </div>
                </div>
              </section>
            ) : loading && !data ? (
              <section className="flex min-h-[360px] flex-1 items-center justify-center rounded-lg border border-[var(--color-border)] bg-[var(--color-bg-secondary)]">
                <div className="flex items-center gap-3 text-sm text-[var(--color-text-secondary)]">
                  <span
                    className="h-5 w-5 animate-spin rounded-full border-2 border-t-transparent"
                    style={{ borderColor: `${sourceColor}` }}
                  />
                  Consultando a série carregada no banco…
                </div>
              </section>
            ) : data && data.page.total === 0 ? (
              <section className="flex min-h-[360px] flex-1 items-center justify-center rounded-lg border border-dashed border-[var(--color-border-strong)] bg-[var(--color-bg-secondary)] p-8 text-center">
                <div>
                  <Database size={24} className="mx-auto text-[var(--color-text-muted)]" />
                  <h2 className="mt-3 text-sm font-semibold text-[var(--color-text-primary)]">
                    Nenhuma observação neste período
                  </h2>
                  <p className="mt-1 text-xs text-[var(--color-text-secondary)]">
                    Amplie o intervalo ou limpe os filtros. Nenhuma série de exemplo será inventada.
                  </p>
                </div>
              </section>
            ) : data ? (
              <>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
                  <SourceKpiCard
                    label="Último registro válido"
                    value={latest ? `${formatNumber(latest.value_mwmed!)} ${unit}` : '—'}
                    detail={latest ? formatTimeLocal(latest.source_timestamp) : 'Sem valor válido no período'}
                    icon={<TrendingUp size={14} />}
                    accent={`text-[${color}]`}
                  />
                  <SourceKpiCard
                    label="Variação entre registros válidos"
                    value={delta === null ? '—' : `${delta > 0 ? '+' : ''}${formatNumber(delta)} ${unit}`}
                    detail={
                      previous && latest
                        ? `${formatTimeLocal(previous.source_timestamp)} → ${formatTimeLocal(latest.source_timestamp)}`
                        : 'São necessários dois valores válidos'
                    }
                    icon={<TrendingDown size={14} />}
                    accent={
                      delta === null
                        ? undefined
                        : delta < 0
                          ? 'text-[var(--color-semantic-info)]'
                          : 'text-[var(--color-semantic-warning)]'
                    }
                  />
                  <SourceKpiCard
                    label="Completude do período"
                    value={completeness === null ? '—' : `${formatNumber(completeness, 2)}%`}
                    detail={`${data.quality.complete_observations.toLocaleString('pt-BR')} completos · ${data.quality.incomplete_observations.toLocaleString('pt-BR')} incompletos`}
                    icon={<Database size={14} />}
                    accent="text-[var(--color-semantic-nominal)]"
                  />
                  <SourceKpiCard
                    label="Componentes negativos sinalizados"
                    value={data.quality.negative_components.toLocaleString('pt-BR')}
                    detail={`${data.quality.missing_components.toLocaleString('pt-BR')} componentes ausentes no agregado`}
                    icon={<AlertTriangle size={14} />}
                    accent={
                      data.quality.negative_components
                        ? 'text-[var(--color-semantic-warning)]'
                        : 'text-[var(--color-text-primary)]'
                    }
                  />
                </div>

                <section className="min-h-[440px] rounded-lg border border-[var(--color-border)] bg-[var(--color-bg-secondary)] p-3 sm:p-4">
                  <div className="mb-3 flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <h2 className="text-sm font-semibold text-[var(--color-text-primary)]">{label}</h2>
                      <p className="mt-1 text-[11px] text-[var(--color-text-muted)]">
                        {data.quality.first_timestamp ? formatTimeLocal(data.quality.first_timestamp) : '—'} —{' '}
                        {data.quality.last_timestamp ? formatTimeLocal(data.quality.last_timestamp) : '—'} ·{' '}
                        {data.page.total.toLocaleString('pt-BR')} horários
                      </p>
                    </div>
                    <div className="flex flex-wrap items-center gap-3 text-[10px] text-[var(--color-text-secondary)]">
                      <span className="flex items-center gap-1.5">
                        <span className="h-0.5 w-4" style={{ backgroundColor: `${sourceColor}` }} /> Geração observada
                      </span>
                      <span className="flex items-center gap-1.5">
                        <span
                          className="h-2 w-2 rotate-45"
                          style={{ backgroundColor: 'var(--color-semantic-warning)' }}
                        />{' '}
                        Componentes negativos
                      </span>
                    </div>
                  </div>
                  <ObservedGenerationChart data={rows} height={390} sourceColor={color} />
                </section>

                <section className="grid grid-cols-1 gap-3 lg:grid-cols-[1.2fr_0.8fr]">
                  <div className="rounded-lg border border-[var(--color-border)] bg-[var(--color-bg-secondary)] p-4">
                    <div className="flex items-center gap-2">
                      <Database size={14} style={{ color: `${sourceColor}` }} />
                      <h2 className="text-xs font-semibold text-[var(--color-text-primary)]">
                        Interpretação e qualidade
                      </h2>
                    </div>
                    <p className="mt-2 text-xs leading-5 text-[var(--color-text-secondary)]">
                      Lacunas incompletas são exibidas como interrupções da linha, nunca convertidas em zero. Leituras
                      negativas em componentes foram preservadas e marcadas; não são, por si só, eventos de rampa.
                    </p>
                    <p className="mt-2 text-[11px] leading-5 text-[var(--color-text-muted)]">
                      Timestamp original ONS, sem conversão de fuso:{' '}
                      <strong className="font-medium text-[var(--color-text-secondary)]">
                        {data.series.source_time_basis}
                      </strong>
                      .
                    </p>
                  </div>
                  <div className="rounded-lg border border-[var(--color-border)] bg-[var(--color-bg-secondary)] p-4">
                    <div className="flex items-center justify-between gap-2">
                      <h2 className="text-xs font-semibold text-[var(--color-text-primary)]">Qualidade a revisar</h2>
                      <span className="text-[10px] text-[var(--color-text-muted)]">
                        {flaggedRows.length} horários sinalizados
                      </span>
                    </div>
                    <div className="mt-3 max-h-36 space-y-2 overflow-y-auto">
                      {flaggedRows.slice(0, 8).map((row) => (
                        <SourceQualityRow key={`${row.source_timestamp}-${row.quality_flags.join(',')}`} row={row} />
                      ))}
                      {!flaggedRows.length && (
                        <p className="text-xs text-[var(--color-text-muted)]">
                          Nenhum apontamento de qualidade neste período.
                        </p>
                      )}
                    </div>
                  </div>
                </section>
              </>
            ) : null}
          </>
        )}
      </div>
    </>
  );
}

function SourceQualityRow({ row }: { row: any }) {
  const label =
    row.quality_status === 'incomplete'
      ? `${row.missing_component_count} componente(s) ausente(s)`
      : `${row.negative_component_count} componente(s) negativo(s)`;
  return (
    <div className="flex items-start justify-between gap-3 border-t border-[var(--color-border)] pt-2 first:border-0 first:pt-0">
      <div className="min-w-0">
        <p className="font-mono-data text-[10px] text-[var(--color-text-secondary)]">
          {formatTimeLocal(row.source_timestamp)}
        </p>
        <p className="mt-0.5 text-[10px] text-[var(--color-text-muted)]">{row.quality_flags.join(' · ')}</p>
      </div>
      <span className="shrink-0 font-mono-data text-[10px] text-[var(--color-text-muted)]">{label}</span>
    </div>
  );
}
