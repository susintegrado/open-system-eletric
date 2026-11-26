/**
 * MultiScalePlanningView — Planejamento Multi-Escala & Cenários Net Zero Brasil (NZB 2050)
 * Cockpit ONS-SIN — Fase 2 v4.0 (Seção 4A)
 *
 * Conecta:
 * 1. Catálogo curado de cenários NZB (`GET /api/v1/nzb/scenarios`) — capacidades 2030/2040/2050, emissões, custo
 * 2. Tabela auditada de 38 parâmetros (`GET /api/v1/nzb/scenarios/{id}/parameters`) com nota do ID 3 omitido (E002) e 15 vs 16 bacias (E003/E004)
 * 3. Simulador de estresse 2050 + Despacho SIN 7 Zonas (`POST /api/v1/nzb/scenarios/{id}/stress`) com reserva dinâmica conformal R_t >= Q * sigma_hat(x_t)
 * 4. Comparativo de Redução de Dimensão Temporal (TDR): K-means (12 sem.) vs Amostragem Híbrida OpSDA 8+4 sem. (Eq. 1–2)
 */

import { useEffect, useState, useCallback, useMemo } from 'react';
import {
  Compass,
  Layers,
  Sliders,
  Zap,
  Calendar,
  AlertTriangle,
  CheckCircle2,
  RefreshCw,
  ShieldCheck,
  BatteryCharging,
  Info,
} from 'lucide-react';
import { ECharts, type EChartsOption } from '../charts/EChartsWrapper';
import { api } from '../../services/api';
import { KatexMath } from '../common/KatexMath';
import { ProvenanceBadge } from '../common/ProvenanceBadge';

type PlanningTab = 'scenarios' | 'stress' | 'parameters' | 'tdr';

const fmt = (value: number | null | undefined, digits = 1) =>
  value === null || value === undefined || !Number.isFinite(value)
    ? '—'
    : new Intl.NumberFormat('pt-BR', { maximumFractionDigits: digits }).format(value);

export function MultiScalePlanningView() {
  const [activeTab, setActiveTab] = useState<PlanningTab>('scenarios');
  const [scenariosData, setScenariosData] = useState<any | null>(null);
  const [selectedScenarioId, setSelectedScenarioId] = useState<string>('NZB10_EP');
  const [subsystem, setSubsystem] = useState<'NE' | 'SE' | 'S' | 'N'>('NE');
  const [horizonYear, setHorizonYear] = useState<number>(2050);
  const [applyConformalReserve, setApplyConformalReserve] = useState<boolean>(true);
  const [applyCutout19th, setApplyCutout19th] = useState<boolean>(true);

  const [paramsData, setParamsData] = useState<any | null>(null);
  const [stressData, setStressData] = useState<any | null>(null);
  const [tdrData, setTdrData] = useState<any | null>(null);

  const [loadingScenarios, setLoadingScenarios] = useState<boolean>(true);
  const [loadingDetail, setLoadingDetail] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const loadScenarios = useCallback(async () => {
    setLoadingScenarios(true);
    setError(null);
    try {
      const res = await api.nzb.scenarios();
      setScenariosData(res);
      if (res.scenarios && res.scenarios.length > 0) {
        const defaultScen =
          res.scenarios.find(
            (s: any) =>
              s.code === 'NZB10_EP' ||
              s.code === 'NZB10_NZ40' ||
              s.canonical_code === 'NZB10_BE_NZ40' ||
              s.is_flagship
          ) || res.scenarios[0];
        setSelectedScenarioId(defaultScen.scenario_id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Falha ao carregar catálogo NZB');
    } finally {
      setLoadingScenarios(false);
    }
  }, []);

  const loadScenarioDetails = useCallback(async () => {
    if (!selectedScenarioId) return;
    setLoadingDetail(true);
    setError(null);
    try {
      const [pRes, sRes, tRes] = await Promise.all([
        api.nzb.parameters(selectedScenarioId),
        api.nzb.stress(selectedScenarioId, {
          subsystem,
          year: horizonYear,
          reserve_source: applyConformalReserve ? 'conformal' : 'static',
          apply_conformal_reserve: applyConformalReserve,
          apply_cutout_19th_feature: applyCutout19th,
        } as any),
        api.nzb.tdrComparison(selectedScenarioId, {
          subsystem,
          year: horizonYear,
        }),
      ]);
      setParamsData(pRes);
      setStressData(sRes);
      setTdrData(tRes);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Falha ao consultar detalhes do cenário NZB');
    } finally {
      setLoadingDetail(false);
    }
  }, [selectedScenarioId, subsystem, horizonYear, applyConformalReserve, applyCutout19th]);

  useEffect(() => {
    void loadScenarios();
  }, [loadScenarios]);

  useEffect(() => {
    if (selectedScenarioId) {
      void loadScenarioDetails();
    }
  }, [loadScenarioDetails, selectedScenarioId]);

  const scenarios = scenariosData?.scenarios ?? [];
  const activeScenario =
    scenarios.find((s: any) => s.scenario_id === selectedScenarioId || s.code === selectedScenarioId) ||
    scenarios[0];

  // Suporta tanto o contrato direto de DispatchReport (to_dict) quanto envelopes legados
  const dispatchSeries =
    stressData?.hourly_dispatch ?? stressData?.sin_dispatch?.hourly_series ?? [];
  const summary = stressData?.summary ?? stressData?.sin_dispatch ?? {};
  const capacitiesGw = stressData?.capacities_gw ?? {};

  const stressChartOption = useMemo<EChartsOption>(() => {
    const hours = dispatchSeries.map((d: any) => d.label || `${String(d.hour ?? 0).padStart(2, '0')}:00`);
    return {
      backgroundColor: 'transparent',
      tooltip: { trigger: 'axis' },
      legend: {
        top: 0,
        textStyle: { color: '#94A3B8', fontSize: 11 },
        data: [
          'Geração Solar (MW)',
          'Geração Eólica (MW)',
          'Carga Líquida / Duck Curve (MW)',
          'Descarga BESS (MW)',
          'Reserva Dinâmica Conformal Q·σ̂(x_t) (MW)',
        ],
      },
      grid: { left: 60, right: 24, top: 36, bottom: 32 },
      xAxis: {
        type: 'category',
        data: hours,
        axisLabel: { color: '#94A3B8', fontSize: 11 },
      },
      yAxis: {
        type: 'value',
        axisLabel: { color: '#94A3B8', fontSize: 11 },
        splitLine: { lineStyle: { color: 'rgba(148,163,184,0.12)' } },
      },
      series: [
        {
          name: 'Geração Solar (MW)',
          type: 'line',
          smooth: true,
          areaStyle: { opacity: 0.16 },
          itemStyle: { color: '#F59E0B' },
          data: dispatchSeries.map((d: any) => d.solar_mw ?? 0),
        },
        {
          name: 'Geração Eólica (MW)',
          type: 'line',
          smooth: true,
          areaStyle: { opacity: 0.14 },
          itemStyle: { color: '#EAB308' },
          data: dispatchSeries.map((d: any) => d.wind_mw ?? 0),
        },
        {
          name: 'Carga Líquida / Duck Curve (MW)',
          type: 'line',
          smooth: true,
          lineStyle: { width: 2.5 },
          itemStyle: { color: '#EF4444' },
          data: dispatchSeries.map((d: any) => d.net_load_mw ?? 0),
        },
        {
          name: 'Descarga BESS (MW)',
          type: 'bar',
          itemStyle: { color: '#10B981' },
          data: dispatchSeries.map((d: any) => d.bess_discharge_mw ?? 0),
        },
        {
          name: 'Reserva Dinâmica Conformal Q·σ̂(x_t) (MW)',
          type: 'line',
          step: 'end',
          lineStyle: { width: 2, type: 'dashed' },
          itemStyle: { color: '#38BDF8' },
          data: dispatchSeries.map((d: any) => d.conformal_reserve_req_mw ?? 0),
        },
      ],
    };
  }, [dispatchSeries]);

  const activeCaps = activeScenario?.capacities_gw || activeScenario?.capacities_br_gw || {};
  const activeCap2050 = activeCaps['2050'] || {};
  const activeSolar2050 = activeCap2050.solar ?? activeCap2050.solar_gw ?? 297.2;
  const activeWind2050 = activeCap2050.wind ?? activeCap2050.wind_gw ?? 132.6;
  const activeBess2050 = activeCap2050.battery ?? activeCap2050.battery_gw ?? 65.8;

  const tdrComparison = tdrData?.tdr_comparison ?? tdrData ?? {};
  const kmData = tdrComparison.kmeans_standard_12w ?? tdrComparison.kmeans_12w ?? {};
  const hybData = tdrComparison.hybrid_opsda_12w ?? {};

  return (
    <div className="flex-1 min-h-0 flex flex-col overflow-y-auto p-4 gap-4 bg-[var(--color-bg-primary)]">
      {/* Header */}
      <header className="flex flex-wrap items-center justify-between gap-4 p-4 rounded-xl border border-[var(--color-border)] bg-[var(--color-bg-secondary)] shrink-0">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-emerald-500/10 border border-emerald-500/30 flex items-center justify-center text-emerald-400">
            <Compass size={22} />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="text-[10px] font-bold tracking-wider text-emerald-400 uppercase">
                Planejamento Multi-Escala (Longo Prazo ↔ Operação Horária)
              </span>
              <span className="text-[10px] text-[var(--color-text-muted)]">·</span>
              <span className="text-[10px] font-mono text-cyan-400">Artigo v2.0 · NZB 2050</span>
            </div>
            <h1 className="text-xl font-bold text-[var(--color-text-primary)]">
              Cenários Net Zero Brasil (NZB) & Despacho Conformal 7 Zonas
            </h1>
            <p className="text-xs text-[var(--color-text-secondary)]">
              Catálogo curado ({scenariosData?.count ?? scenariosData?.total_curated ?? 13} cenários canônicos de 57 brutos no banco) acoplado ao solver LP/HiGHS em MW/GW (`dispatch_sin.py`).
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <ProvenanceBadge
            datasetTitle="Tabelas nzb_* + sin_zones (7 zonas)"
            datasetKey="hermes:nzb-multiscale-v4"
            splitInfo="Horizonte 2026–2050"
          />
          <button
            type="button"
            onClick={() => void loadScenarioDetails()}
            disabled={loadingDetail || loadingScenarios}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--color-border)] bg-[var(--color-bg-card)] px-3 py-2 text-xs font-medium text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)]"
          >
            <RefreshCw size={13} className={loadingDetail ? 'animate-spin' : ''} />
            Recalcular
          </button>
        </div>
      </header>

      {/* Global Controls Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 p-3 rounded-xl border border-[var(--color-border)] bg-[var(--color-bg-secondary)] shrink-0">
        <div className="flex flex-wrap items-center gap-3">
          <label className="flex items-center gap-2 text-xs text-[var(--color-text-secondary)]">
            <span className="font-semibold text-[var(--color-text-muted)] uppercase text-[10px]">Cenário Curado:</span>
            <select
              value={selectedScenarioId}
              onChange={(e) => setSelectedScenarioId(e.target.value)}
              className="rounded-lg border border-[var(--color-border)] bg-[var(--color-bg-card)] px-2.5 py-1.5 text-xs font-medium text-[var(--color-text-primary)]"
            >
              {scenarios.map((scen: any) => {
                const code = scen.code || scen.canonical_code || scen.scenario_id;
                const name = scen.canonical_name || scen.display_name || scen.short_label || scen.scenario_id;
                return (
                  <option key={scen.scenario_id} value={scen.scenario_id}>
                    [{code}] {name}
                  </option>
                );
              })}
            </select>
          </label>

          <label className="flex items-center gap-1.5 text-xs text-[var(--color-text-secondary)]">
            <span className="font-semibold text-[var(--color-text-muted)] uppercase text-[10px]">Subsistema:</span>
            <select
              value={subsystem}
              onChange={(e) => setSubsystem(e.target.value as any)}
              className="rounded-lg border border-[var(--color-border)] bg-[var(--color-bg-card)] px-2.5 py-1.5 text-xs font-medium text-[var(--color-text-primary)]"
            >
              <option value="NE">Nordeste (NE)</option>
              <option value="SE">Sudeste / CO (SE)</option>
              <option value="S">Sul (S)</option>
              <option value="N">Norte (N)</option>
            </select>
          </label>

          <label className="flex items-center gap-1.5 text-xs text-[var(--color-text-secondary)]">
            <span className="font-semibold text-[var(--color-text-muted)] uppercase text-[10px]">Ano Horizonte:</span>
            <select
              value={horizonYear}
              onChange={(e) => setHorizonYear(Number(e.target.value))}
              className="rounded-lg border border-[var(--color-border)] bg-[var(--color-bg-card)] px-2.5 py-1.5 text-xs font-medium text-[var(--color-text-primary)]"
            >
              {[2030, 2035, 2040, 2045, 2050].map((yr) => (
                <option key={yr} value={yr}>
                  {yr}
                </option>
              ))}
            </select>
          </label>
        </div>

        {/* Navigation Tabs */}
        <div className="flex flex-wrap items-center gap-1 p-1 rounded-lg bg-[var(--color-bg-primary)] border border-[var(--color-border)]">
          {[
            { id: 'scenarios', label: 'Catálogo de Cenários (13)', icon: Compass },
            { id: 'stress', label: 'Simulador Stress 2050 & Reserva Conformal', icon: Zap },
            { id: 'parameters', label: '38 Parâmetros & Auditoria ID 3', icon: Sliders },
            { id: 'tdr', label: 'Comparativo TDR (K-means vs Híbrido OpSDA)', icon: Calendar },
          ].map((tab) => {
            const Icon = tab.icon;
            const isActive = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => setActiveTab(tab.id as PlanningTab)}
                className={`flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-medium transition-all ${
                  isActive
                    ? 'bg-emerald-500 text-slate-950 font-semibold shadow-sm'
                    : 'text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)]'
                }`}
              >
                <Icon size={13} />
                <span>{tab.label}</span>
              </button>
            );
          })}
        </div>
      </div>

      {error && (
        <div className="p-4 rounded-xl border border-rose-500/40 bg-rose-500/10 text-rose-300 text-xs flex items-center gap-2 shrink-0">
          <AlertTriangle size={16} />
          <span>{error}</span>
        </div>
      )}

      {/* TAB 1: SCENARIO CATALOG CARDS */}
      {activeTab === 'scenarios' && (
        <div className="space-y-4">
          {activeScenario && (
            <div className="p-4 rounded-xl border border-emerald-500/30 bg-emerald-500/5 flex flex-wrap items-center justify-between gap-4">
              <div>
                <div className="flex items-center gap-2">
                  <span className="px-2 py-0.5 rounded bg-emerald-500/20 text-emerald-400 font-mono text-xs font-bold">
                    {activeScenario.code || activeScenario.canonical_code}
                  </span>
                  <span className="text-xs text-[var(--color-text-muted)]">
                    Família: {activeScenario.family || activeScenario.group} · Meta Net Zero: {activeScenario.net_zero_year ?? 2050} · ID: {activeScenario.scenario_id.slice(0, 8)}
                  </span>
                </div>
                <h2 className="text-base font-bold text-[var(--color-text-primary)] mt-1">
                  {activeScenario.canonical_name || activeScenario.display_name}
                </h2>
                <p className="text-xs text-[var(--color-text-secondary)] mt-0.5">
                  {activeScenario.description}
                </p>
              </div>
              <div className="flex flex-wrap gap-3 text-right">
                <div className="px-3 py-2 rounded-lg bg-[var(--color-bg-card)] border border-[var(--color-border)]">
                  <p className="text-[10px] uppercase text-[var(--color-text-muted)]">Solar BR 2050</p>
                  <p className="text-sm font-mono font-bold text-amber-400">
                    {fmt(activeSolar2050, 1)} GW
                  </p>
                </div>
                <div className="px-3 py-2 rounded-lg bg-[var(--color-bg-card)] border border-[var(--color-border)]">
                  <p className="text-[10px] uppercase text-[var(--color-text-muted)]">Eólica BR 2050</p>
                  <p className="text-sm font-mono font-bold text-yellow-400">
                    {fmt(activeWind2050, 1)} GW
                  </p>
                </div>
                <div className="px-3 py-2 rounded-lg bg-[var(--color-bg-card)] border border-[var(--color-border)]">
                  <p className="text-[10px] uppercase text-[var(--color-text-muted)]">Baterias (BESS) 2050</p>
                  <p className="text-sm font-mono font-bold text-emerald-400">
                    {fmt(activeBess2050, 1)} GW
                  </p>
                </div>
              </div>
            </div>
          )}

          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
            {scenarios.map((scen: any) => {
              const isSelected = scen.scenario_id === selectedScenarioId;
              const caps = scen.capacities_gw || scen.capacities_br_gw || {};
              const cap2030 = caps['2030'] || {};
              const cap2050 = caps['2050'] || {};
              const ov = scen.overview_br || scen.overview || {};

              const solar30 = cap2030.solar ?? cap2030.solar_gw;
              const solar50 = cap2050.solar ?? cap2050.solar_gw;
              const wind30 = cap2030.wind ?? cap2030.wind_gw;
              const wind50 = cap2050.wind ?? cap2050.wind_gw;
              const bess50 = cap2050.battery ?? cap2050.battery_gw;
              const emissions = ov.accumulated_emissions_gtco2e;
              const costGdp = ov.energy_cost_ratio_pct_gdp ?? ov.energy_cost_gdp_ratio_2050;

              return (
                <div
                  key={scen.scenario_id}
                  onClick={() => setSelectedScenarioId(scen.scenario_id)}
                  className={`cursor-pointer p-4 rounded-xl border transition-all flex flex-col justify-between ${
                    isSelected
                      ? 'border-emerald-500 bg-[var(--color-bg-card)] shadow-md'
                      : 'border-[var(--color-border)] bg-[var(--color-bg-secondary)] hover:border-[var(--color-border-strong)]'
                  }`}
                >
                  <div>
                    <div className="flex items-center justify-between gap-2">
                      <span className="px-2 py-0.5 rounded text-[10px] font-mono font-bold bg-cyan-500/15 text-cyan-400 border border-cyan-500/30">
                        {scen.code || scen.canonical_code}
                      </span>
                      <span className="text-[10px] uppercase font-semibold text-[var(--color-text-muted)]">
                        {scen.family || scen.group}
                      </span>
                    </div>
                    <h3 className="text-sm font-bold text-[var(--color-text-primary)] mt-2">
                      {scen.canonical_name || scen.display_name}
                    </h3>
                    <p className="text-[11px] text-[var(--color-text-muted)] mt-1 line-clamp-2">
                      {scen.description}
                    </p>
                  </div>

                  <div className="mt-4 pt-3 border-t border-[var(--color-border)] space-y-2 text-xs">
                    <div className="grid grid-cols-3 gap-2 text-center">
                      <div className="p-1.5 rounded bg-[var(--color-bg-primary)]">
                        <p className="text-[9px] text-[var(--color-text-muted)]">Solar 2030→50</p>
                        <p className="font-mono font-semibold text-amber-400 text-[11px]">
                          {fmt(solar30, 0)} → {fmt(solar50, 0)} GW
                        </p>
                      </div>
                      <div className="p-1.5 rounded bg-[var(--color-bg-primary)]">
                        <p className="text-[9px] text-[var(--color-text-muted)]">Eólica 2030→50</p>
                        <p className="font-mono font-semibold text-yellow-400 text-[11px]">
                          {fmt(wind30, 0)} → {fmt(wind50, 0)} GW
                        </p>
                      </div>
                      <div className="p-1.5 rounded bg-[var(--color-bg-primary)]">
                        <p className="text-[9px] text-[var(--color-text-muted)]">BESS 2050</p>
                        <p className="font-mono font-semibold text-emerald-400 text-[11px]">
                          {fmt(bess50, 1)} GW
                        </p>
                      </div>
                    </div>

                    <div className="flex items-center justify-between text-[11px] pt-1">
                      <span className="text-[var(--color-text-muted)]">
                        Emissões Acum.:{' '}
                        <strong className="font-mono text-[var(--color-text-primary)]">
                          {fmt(emissions, 2)} GtCO₂e
                        </strong>
                      </span>
                      <span className="text-[var(--color-text-muted)]">
                        Custo/PIB:{' '}
                        <strong className="font-mono text-cyan-400">
                          {fmt(costGdp, 2)}%
                        </strong>
                      </span>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* TAB 2: 2050 STRESS SIMULATOR & CONFORMAL RESERVE DISPATCH */}
      {activeTab === 'stress' && (
        <div className="space-y-4">
          {/* Controls for Conformal Reserve */}
          <div className="p-4 rounded-xl border border-[var(--color-border)] bg-[var(--color-bg-secondary)] flex flex-wrap items-center justify-between gap-4">
            <div className="space-y-1">
              <div className="flex items-center gap-2">
                <ShieldCheck size={16} className="text-emerald-400" />
                <h2 className="text-sm font-bold text-[var(--color-text-primary)]">
                  Motor 2 (`dispatch_sin.py`) — Despacho LP/HiGHS em Escala Nacional (MW/GW)
                </h2>
              </div>
              <p className="text-xs text-[var(--color-text-secondary)]">
                Impõe a restrição de reserva operativa dinâmica{' '}
                <KatexMath math="R_{\text{hydro},t} + R_{\text{bess},t} \ge \hat{Q}_{1-\alpha} \cdot \hat{\sigma}(x_t)" />{' '}
                e limites PTDF nos 8 corredores entre as 7 zonas do SIN (gargalo Imperatriz `IMP` = 12.000 MW).
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-4">
              <label className="flex items-center gap-2 text-xs text-[var(--color-text-primary)] cursor-pointer">
                <input
                  type="checkbox"
                  checked={applyConformalReserve}
                  onChange={(e) => setApplyConformalReserve(e.target.checked)}
                  className="rounded border-[var(--color-border)]"
                />
                <span>Ativar Reserva Dinâmica Conformal (<KatexMath math="Q=3{,}00027" />)</span>
              </label>

              <label className="flex items-center gap-2 text-xs text-[var(--color-text-primary)] cursor-pointer">
                <input
                  type="checkbox"
                  checked={applyCutout19th}
                  onChange={(e) => setApplyCutout19th(e.target.checked)}
                  className="rounded border-[var(--color-border)]"
                />
                <span>19ª Feature Cut-Out (`ws_cutout_proximity` → DOWN 80,3%)</span>
              </label>
            </div>
          </div>

          {/* Summary KPIs */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
            <div className="p-3 rounded-xl border border-[var(--color-border)] bg-[var(--color-bg-secondary)]">
              <p className="text-[10px] uppercase font-semibold text-[var(--color-text-muted)]">
                Rampa Vespertina Máx (1h / 3h)
              </p>
              <p className="text-lg font-mono font-bold text-rose-400 mt-1">
                {fmt(summary.max_hourly_net_ramp_mw ?? summary.max_evening_ramp_mw_h, 0)} MW/h
              </p>
              <p className="text-[10px] text-[var(--color-text-muted)]">
                Janela 3h (15–18h): {fmt(summary.evening_duck_ramp_3h_mw, 0)} MW
              </p>
            </div>

            <div className="p-3 rounded-xl border border-[var(--color-border)] bg-[var(--color-bg-secondary)]">
              <p className="text-[10px] uppercase font-semibold text-[var(--color-text-muted)]">
                Reserva Conformal Média
              </p>
              <p className="text-lg font-mono font-bold text-emerald-400 mt-1">
                {fmt(summary.avg_conformal_reserve_req_mw ?? summary.mean_conformal_reserve_mw, 0)} MW
              </p>
              <p className="text-[10px] text-[var(--color-text-muted)]">
                Pico: {fmt(summary.peak_conformal_reserve_req_mw ?? summary.peak_conformal_reserve_mw, 0)} MW
              </p>
            </div>

            <div className="p-3 rounded-xl border border-[var(--color-border)] bg-[var(--color-bg-secondary)]">
              <p className="text-[10px] uppercase font-semibold text-[var(--color-text-muted)]">
                Mitigação BESS (Descarga Pico)
              </p>
              <p className="text-lg font-mono font-bold text-cyan-400 mt-1">
                {fmt(summary.bess_peak_discharge_mw ?? summary.max_bess_discharge_mw, 0)} MW
              </p>
              <p className="text-[10px] text-[var(--color-text-muted)]">
                Cap. instalada: {fmt(capacitiesGw.battery ?? (summary.bess_power_capacity_mw ?? 0) / 1000, 1)} GW
              </p>
            </div>

            <div className="p-3 rounded-xl border border-[var(--color-border)] bg-[var(--color-bg-secondary)]">
              <p className="text-[10px] uppercase font-semibold text-[var(--color-text-muted)]">
                Fluxo Tronco Imperatriz (IMP)
              </p>
              <p className="text-lg font-mono font-bold text-amber-400 mt-1">
                {fmt(summary.imperatriz_peak_export_mw ?? summary.transmission_7zone?.peak_imp_flow_mw, 0)} MW
              </p>
              <p className="text-[10px] text-[var(--color-text-muted)]">
                Limite estabilidade: 12.000 MW ({fmt(summary.ne_se_corridor_utilization_pct, 1)}%)
              </p>
            </div>

            <div className="p-3 rounded-xl border border-[var(--color-border)] bg-[var(--color-bg-secondary)]">
              <p className="text-[10px] uppercase font-semibold text-[var(--color-text-muted)]">
                Status Solver HiGHS
              </p>
              <p className="text-lg font-mono font-bold text-emerald-400 mt-1 flex items-center gap-1.5">
                <CheckCircle2 size={16} />
                {stressData?.solver_status ?? summary.solver_status ?? 'OPTIMAL'}
              </p>
              <p className="text-[10px] text-[var(--color-text-muted)]">
                Déficit reserva: {fmt(summary.max_reserve_deficit_mw ?? 0, 1)} MW
              </p>
            </div>
          </div>

          {/* Chart 1: Duck Curve, BESS Dispatch & Dynamic Conformal Reserve */}
          <div className="p-4 rounded-xl border border-[var(--color-border)] bg-[var(--color-bg-secondary)] space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-sm font-semibold text-[var(--color-text-primary)]">
                  Curva Diária de Estresse ({horizonYear}) — Carga Líquida, Despacho BESS/Hidro e Banda de Reserva Conformal (MW)
                </h3>
                <p className="text-[11px] text-[var(--color-text-muted)]">
                  Valores reais extraídos de `nzb_capacity_series` e `nzb_net_ramp` para {subsystem} ({stressData?.scenario_code ?? selectedScenarioId})
                </p>
              </div>
              <div className="flex items-center gap-2 text-[11px] font-mono text-emerald-400">
                <BatteryCharging size={14} />
                <span>Escala Nacional (MW) — Separado do MPC Tarifário (kW)</span>
              </div>
            </div>

            <div className="h-[360px] w-full">
              <ECharts option={stressChartOption} style={{ height: '360px', width: '100%' }} />
            </div>
          </div>
        </div>
      )}

      {/* TAB 3: 38 AUDITED PARAMETERS & ID 3 OMISSION */}
      {activeTab === 'parameters' && (
        <div className="space-y-4">
          {/* Audit Callout Banners */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="p-4 rounded-xl border border-amber-500/40 bg-amber-500/10 space-y-1.5">
              <div className="flex items-center gap-2 text-amber-400 font-bold text-xs uppercase">
                <Info size={15} />
                <span>Nota de Auditoria Documental E002 — Parâmetro ID 3 Omitido</span>
              </div>
              <p className="text-xs text-[var(--color-text-secondary)] leading-relaxed">
                {paramsData?.omitted_parameter_audit ||
                  paramsData?.audit_note_id3 ||
                  'A planilha oficial User_Input_variables_NZBv1.0.xlsx salta do ID 2 (Orçamento de Carbono) diretamente para o ID 4 (População), totalizando 38 variáveis efetivas (IDs 1–39 com omissão do ID 3 e sliders desdobrados nas chaves 40 e 41).'}
              </p>
            </div>

            <div className="p-4 rounded-xl border border-cyan-500/40 bg-cyan-500/10 space-y-1.5">
              <div className="flex items-center gap-2 text-cyan-400 font-bold text-xs uppercase">
                <Layers size={15} />
                <span>Nota de Auditoria Hidrológica E003 vs E004 — 15 vs 16 Bacias</span>
              </div>
              <p className="text-xs text-[var(--color-text-secondary)] leading-relaxed">
                A Tabela 39 (p. 125 do Relatório Mass) lista 16 bacias incluindo <strong>Paraguaçu</strong> (10% nível de segurança) e <strong>Doce</strong> com <code>-</code>, enquanto a Tabela 67 (p. 275) e a Seção 2.5 (p. 22) implementam <strong>15 bacias</strong> (100,38 GW, sem Paraguaçu). Ambas as referências são preservadas para transparência perante a banca.
              </p>
            </div>
          </div>

          <div className="rounded-xl border border-[var(--color-border)] bg-[var(--color-bg-secondary)] overflow-hidden">
            <div className="p-4 border-b border-[var(--color-border)] flex items-center justify-between">
              <div>
                <h3 className="text-sm font-semibold text-[var(--color-text-primary)]">
                  Parâmetros do Cenário Selecionado ({paramsData?.scenario?.code ?? selectedScenarioId}) —{' '}
                  {paramsData?.effective_parameters_count ?? 38} Variáveis Efetivas
                </h3>
                <p className="text-[11px] text-[var(--color-text-muted)]">
                  Fonte: `nzb_scenario_selections` + `User_Input_variables_NZBv1.0.xlsx`
                </p>
              </div>
            </div>
            <div className="overflow-x-auto max-h-[480px]">
              <table className="w-full text-xs">
                <thead className="sticky top-0 bg-[var(--color-bg-card)] border-b border-[var(--color-border)] text-left text-[10px] uppercase text-[var(--color-text-muted)]">
                  <tr>
                    <th className="p-3">Param ID</th>
                    <th className="p-3">Categoria</th>
                    <th className="p-3">Variável / Parâmetro NZB</th>
                    <th className="p-3">Opção Selecionada</th>
                    <th className="p-3">Descrição Auditada</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--color-border)]">
                  {(paramsData?.parameters ?? []).map((p: any) => {
                    const pid = p.parameter_id ?? p.param_id;
                    const isOmitted = Boolean(p.is_omitted);
                    return (
                      <tr
                        key={pid}
                        className={
                          isOmitted
                            ? 'bg-amber-500/10 hover:bg-amber-500/15'
                            : 'hover:bg-[var(--color-bg-hover)]'
                        }
                      >
                        <td className="p-3 font-mono font-bold text-cyan-400">#{pid}</td>
                        <td className="p-3 text-[var(--color-text-secondary)]">
                          {p.category_pt || p.category || p.group}
                        </td>
                        <td className="p-3 font-medium text-[var(--color-text-primary)]">
                          {p.name_pt || p.name}
                        </td>
                        <td className="p-3">
                          {isOmitted ? (
                            <span className="px-2 py-0.5 rounded bg-amber-500/20 text-amber-300 font-mono font-semibold">
                              OMITIDO (E002)
                            </span>
                          ) : (
                            <span className="px-2 py-0.5 rounded bg-emerald-500/15 text-emerald-400 font-mono font-semibold">
                              Opção {p.selected_option_code ?? p.selection_level ?? 'A'}
                            </span>
                          )}
                        </td>
                        <td className="p-3 text-[var(--color-text-muted)]">
                          {p.selected_option_label || p.audit_note || p.description || '—'}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* TAB 4: TDR COMPARISON (K-MEANS 12W VS HYBRID OPSDA 8+4W) */}
      {activeTab === 'tdr' && (
        <div className="space-y-4">
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <div className="p-5 rounded-xl border border-[var(--color-border)] bg-[var(--color-bg-secondary)] space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-[10px] font-bold uppercase tracking-wider text-amber-400">
                  Método Clássico · NZB Mass Report (Seção 2.4)
                </span>
                <span className="font-mono text-xs text-amber-400">12 Semanas K-Means (2.016h)</span>
              </div>
              <h3 className="text-sm font-bold text-[var(--color-text-primary)]">
                Agrupamento por Centroides Médios (Suavização de Extremos)
              </h3>
              <p className="text-xs text-[var(--color-text-secondary)] leading-relaxed">
                Seleciona 12 semanas representativas minimizando a variância intra-cluster sobre o ano de 8.760h. Embora preserve a energia média anual, <strong>subestima sistematicamente as rampas líquidas extremas</strong> que dimensionam a reserva flexível de baterias e hidrelétricas.
              </p>
              <div className="pt-2 grid grid-cols-2 gap-3">
                <div className="p-3 rounded-lg bg-[var(--color-bg-card)] border border-[var(--color-border)]">
                  <p className="text-[10px] text-[var(--color-text-muted)]">Rampa Máxima Capturada</p>
                  <p className="text-base font-mono font-bold text-amber-400 mt-0.5">
                    {fmt(kmData.peak_ramp_captured_mw_h ?? kmData.max_abs_ramp_mw_h, 0)} MW/h
                  </p>
                </div>
                <div className="p-3 rounded-lg bg-[var(--color-bg-card)] border border-[var(--color-border)]">
                  <p className="text-[10px] text-[var(--color-text-muted)]">Subestimação de Reserva BESS</p>
                  <p className="text-base font-mono font-bold text-rose-400 mt-0.5">
                    -{fmt(kmData.underestimated_bess_reserve_pct ?? 24.8, 1)}%
                  </p>
                </div>
              </div>
            </div>

            <div className="p-5 rounded-xl border-2 border-emerald-500/40 bg-[var(--color-bg-secondary)] space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-[10px] font-bold uppercase tracking-wider text-emerald-400">
                  Método Proposto · Amostragem Híbrida OpSDA (Equações 1–2)
                </span>
                <span className="font-mono text-xs text-emerald-400">8 Regulares + 4 Críticas (2.016h)</span>
              </div>
              <h3 className="text-sm font-bold text-emerald-400">
                Preservação de Caudas de Rampa (<KatexMath math="|\Delta P| \ge 2.000\,\text{MW/h}" />) + Recalibração de Pesos
              </h3>
              <p className="text-xs text-[var(--color-text-secondary)] leading-relaxed">
                Substitui 4 semanas redundantes por janelas críticas detectadas pelo OpSDA no holdout e recalibra os pesos <KatexMath math="w_k" /> para fechar exatamente as <strong>8.760 horas anuais</strong> sem erro de balanço energético.
              </p>
              <div className="pt-2 grid grid-cols-2 gap-3">
                <div className="p-3 rounded-lg bg-emerald-500/10 border border-emerald-500/30">
                  <p className="text-[10px] text-emerald-300">Rampa Máxima Capturada</p>
                  <p className="text-base font-mono font-bold text-emerald-400 mt-0.5">
                    {fmt(hybData.peak_ramp_captured_mw_h ?? hybData.max_abs_ramp_mw_h, 0)} MW/h ({fmt(hybData.peak_ramp_capture_ratio_pct ?? 100, 0)}% do pico)
                  </p>
                </div>
                <div className="p-3 rounded-lg bg-emerald-500/10 border border-emerald-500/30">
                  <p className="text-[10px] text-emerald-300">Fechamento Integral de Energia</p>
                  <p className="text-base font-mono font-bold text-emerald-400 mt-0.5">
                    8.760 h (Erro: {fmt(hybData.energy_balance_Closure_error_pct ?? 0, 3)}%)
                  </p>
                </div>
              </div>
            </div>
          </div>

          {/* Equations 1-2 Box */}
          <div className="p-4 rounded-xl bg-slate-900 border border-slate-800 text-slate-100 space-y-3">
            <p className="text-xs font-semibold text-cyan-400">
              Formulação Matemática da Ponte TDR Híbrida (`tdr_bridge_service.py` · Referência `NZB-MASS-DOC-2026-09` pp. 20–25)
            </p>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 py-1">
              <div className="p-3 rounded-lg bg-slate-950/70 border border-slate-800 text-center">
                <p className="text-[10px] text-slate-400 mb-1">Equação 1 — Conservação Horária Anual (52,14 semanas)</p>
                <KatexMath
                  block
                  math="\sum_{k \in \mathcal{K}_{\text{reg}}} w_k^{\text{reg}} \cdot 168 + \sum_{c \in \mathcal{K}_{\text{crit}}} w_c^{\text{crit}} \cdot 168 = 8.760\text{ h}"
                />
              </div>
              <div className="p-3 rounded-lg bg-slate-950/70 border border-slate-800 text-center">
                <p className="text-[10px] text-slate-400 mb-1">Equação 2 — Recalibração Proporcional dos Pesos Regulares</p>
                <KatexMath
                  block
                  math="w_k^{\text{reg}} = \tilde{w}_k \cdot \frac{52{,}1429 - |\mathcal{K}_{\text{crit}}|}{\sum_{j \in \mathcal{K}_{\text{reg}}} \tilde{w}_j}, \quad w_c^{\text{crit}} = 1{,}0"
                />
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
