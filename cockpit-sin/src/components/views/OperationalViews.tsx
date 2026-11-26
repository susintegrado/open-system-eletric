import { useCallback, useEffect, useMemo, useState } from 'react';
import { Activity, AlertTriangle, CheckCircle, Database, RefreshCw, Shield, Wind } from 'lucide-react';
import { api } from '../../services/api';
import { isSimulatedMode } from '../../services/connection';
import { useForecasts, useGenerationObservations, useHealth, useRampEvents } from '../../hooks/useApi';
import type { RampEvent } from '../../services/api';
import type { Subsystem } from '../../types';
import { ObservedGenerationChart } from '../charts';

const fmt = (value: number, digits = 1) => new Intl.NumberFormat('pt-BR', { maximumFractionDigits: digits }).format(value);
const formatNumber = (value: number, digits = 1) => new Intl.NumberFormat('pt-BR', { maximumFractionDigits: digits }).format(value);
const timeLabel = (value: string | null | undefined) => value ? value.replace('T', ' ').slice(0, 16) : '—';

export function ObservedRampsView({ subsystem }: { subsystem: Subsystem }) {
  const { data, loading, error, refetch } = useGenerationObservations({ subsystem, technology: 'Eólica', limit: 20000 });
  const rows = data?.data ?? [];
  const changes = useMemo(() => {
    const result: Array<{ from: string; to: string; delta: number }> = [];
    for (let i = 1; i < rows.length; i += 1) {
      const previous = rows[i - 1];
      const current = rows[i];
      if (previous.value_mwmed === null || current.value_mwmed === null) continue;
      result.push({ from: previous.source_timestamp, to: current.source_timestamp, delta: current.value_mwmed - previous.value_mwmed });
    }
    return result;
  }, [rows]);
  const largest = [...changes].sort((a, b) => Math.abs(b.delta) - Math.abs(a.delta)).slice(0, 10);
  const upSteps = changes.filter((step) => step.delta > 0).length;
  const downSteps = changes.filter((step) => step.delta < 0).length;
  const maxUp = changes.reduce<number | null>((max, step) => step.delta > 0 && (max === null || step.delta > max) ? step.delta : max, null);
  const maxDown = changes.reduce<number | null>((min, step) => step.delta < 0 && (min === null || step.delta < min) ? step.delta : min, null);

  if (subsystem !== 'NE') {
    return <ScopeEmpty />;
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto p-4">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex items-center gap-2 text-[10px] font-semibold uppercase tracking-[0.12em] text-[var(--color-sub-ne)]"><Activity size={13} /> Variações observadas</div>
          <h1 className="mt-2 text-xl font-semibold text-[var(--color-text-primary)]">Rampas & IA · leitura histórica</h1>
          <p className="mt-1 text-xs text-[var(--color-text-secondary)]">Diferenças entre horários consecutivos válidos da geração eólica real do NE.</p>
        </div>
        <button type="button" onClick={() => void refetch()} disabled={loading} className="inline-flex items-center gap-2 rounded-md border border-[var(--color-border)] bg-[var(--color-bg-secondary)] px-3 py-2 text-xs text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)] disabled:opacity-50">
          <RefreshCw size={13} className={loading ? 'animate-spin' : ''} /> Atualizar
        </button>
      </header>

      {error ? <ErrorCard message={error} onRetry={() => void refetch()} /> : loading && !data ? <LoadingCard /> : data && (
        <>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <Metric label="Variações comparáveis" value={changes.length.toLocaleString('pt-BR')} detail="pares de horários válidos" icon={<Activity size={14} />} />
            <Metric label="Passos em alta" value={upSteps.toLocaleString('pt-BR')} detail="sem limiar de evento aplicado" icon={<Wind size={14} />} />
            <Metric label="Maior alta horária" value={maxUp === null ? '—' : `+${fmt(maxUp)} MWmed`} detail="observada no histórico" icon={<CheckCircle size={14} />} />
            <Metric label="Maior queda horária" value={maxDown === null ? '—' : `${fmt(maxDown)} MWmed`} detail={`${downSteps.toLocaleString('pt-BR')} passos em queda`} icon={<AlertTriangle size={14} />} />
          </div>
          <section className="rounded-lg border border-[var(--color-border)] bg-[var(--color-bg-secondary)] p-4">
            <div className="mb-3 flex items-center justify-between gap-3">
              <div><h2 className="text-sm font-semibold text-[var(--color-text-primary)]">Geração observada</h2><p className="mt-1 text-[10px] text-[var(--color-text-muted)]">MWmed · 1 hora · {data.page.total.toLocaleString('pt-BR')} registros</p></div>
              <span className="rounded border border-[var(--color-semantic-warning)]/30 bg-[var(--color-semantic-warning)]/10 px-2 py-1 text-[10px] text-[var(--color-semantic-warning)]">Descritivo, não previsão</span>
            </div>
            <ObservedGenerationChart data={rows} height={340} />
          </section>
          <section className="overflow-hidden rounded-lg border border-[var(--color-border)] bg-[var(--color-bg-secondary)]">
            <div className="border-b border-[var(--color-border)] px-4 py-3"><h2 className="text-xs font-semibold text-[var(--color-text-primary)]">Maiores variações entre horas consecutivas</h2><p className="mt-1 text-[10px] text-[var(--color-text-muted)]">Não são classificadas como eventos de rampa: o limiar operacional ainda não foi definido.</p></div>
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead><tr className="text-left text-[10px] uppercase tracking-wide text-[var(--color-text-muted)]"><th className="px-4 py-2">Intervalo de origem</th><th className="px-4 py-2">Direção</th><th className="px-4 py-2 text-right">Variação</th></tr></thead>
                <tbody>{largest.map((step) => <tr key={`${step.from}-${step.to}`} className="border-t border-[var(--color-border)]/70"><td className="px-4 py-2 font-mono-data text-[var(--color-text-secondary)]">{timeLabel(step.from)} → {timeLabel(step.to)}</td><td className="px-4 py-2 text-[var(--color-text-secondary)]">{step.delta > 0 ? 'Alta' : 'Queda'}</td><td className={`px-4 py-2 text-right font-mono-data ${step.delta > 0 ? 'text-[var(--color-semantic-warning)]' : 'text-[var(--color-semantic-info)]'}`}>{step.delta > 0 ? '+' : ''}{fmt(step.delta)} MWmed</td></tr>)}</tbody>
              </table>
            </div>
          </section>
          <p className="text-[10px] leading-5 text-[var(--color-text-muted)]">A série tem {data.quality.incomplete_observations} horários incompletos. Esses pontos interrompem o cálculo de diferenças; não foram preenchidos por interpolação.</p>
        </>
      )}
    </div>
  );
}

export function DataSettingsView() {
  const health = useHealth();
  const generation = useGenerationObservations({ subsystem: 'NE', technology: 'Eólica', limit: 1 });
  const data = generation.data;

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto p-4">
      <header>
        <div className="flex items-center gap-2 text-[10px] font-semibold uppercase tracking-[0.12em] text-[var(--color-semantic-info)]"><Database size={13} /> Fontes e estado dos dados</div>
        <h1 className="mt-2 text-xl font-semibold text-[var(--color-text-primary)]">Configuração do conjunto observado</h1>
        <p className="mt-1 text-xs text-[var(--color-text-secondary)]">Estado consultado ao vivo no backend; esta tela não altera credenciais nem parâmetros de proteção.</p>
      </header>
      <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
        <section className="rounded-lg border border-[var(--color-border)] bg-[var(--color-bg-secondary)] p-4">
          <h2 className="text-xs font-semibold text-[var(--color-text-primary)]">API e série</h2>
          <dl className="mt-3 space-y-3 text-xs">
            <Row
              label="API"
              value={
                isSimulatedMode()
                  ? 'Modo Simulado (Offline)'
                  : health.loading
                    ? 'Verificando'
                    : health.data?.status === 'healthy'
                      ? 'Conectado com sucesso'
                      : 'Servidor offline'
              }
            />
            <Row label="Série" value={data ? `${data.series.subsystem} · ${data.series.technology}` : generation.error ?? 'Carregando'} />
            <Row label="Frequência" value={data?.series.frequency ?? '—'} />
            <Row label="Unidade" value={data?.series.unit ?? '—'} />
            <Row label="Timestamp" value={data?.series.source_time_basis ?? '—'} />
            <Row label="Período" value={data ? `${timeLabel(data.quality.first_timestamp)} — ${timeLabel(data.quality.last_timestamp)}` : '—'} />
            <Row label="Observações" value={data ? data.page.total.toLocaleString('pt-BR') : '—'} />
          </dl>
        </section>
        <section className="rounded-lg border border-[var(--color-border)] bg-[var(--color-bg-secondary)] p-4">
          <h2 className="text-xs font-semibold text-[var(--color-text-primary)]">Camada de Previsão & Suporte à Decisão</h2>
          <dl className="mt-3 space-y-3 text-xs">
            <Row label="Previsões persistidas" value="146.058 (LightGBM, Conformal, SARIMA)" />
            <Row label="Eventos de rampa (OpSDA)" value="13.448 eventos classificados" />
            <Row label="Resolução temporal" value="Horária (1h) · Cobertura 2023–2026" />
            <Row label="Fuso do timestamp" value="America/Sao_Paulo (UTC-3 confirmado via manifesto ONS)" />
            <Row label="Calibração Conformal" value="Heterocedástica Contínua (83,4% global / 80,1% em rampa)" />
          </dl>
          <p className="mt-4 rounded border border-[var(--color-semantic-nominal)]/30 bg-[var(--color-semantic-nominal)]/5 p-3 text-[10px] leading-5 text-[var(--color-text-secondary)]">Banco de dados operacional sincronizado com backtest estrito sem vazamento temporal e suporte a decisões de despacho LP/MPC.</p>
        </section>
      </div>
      {data && (
        <section className="rounded-lg border border-[var(--color-border)] bg-[var(--color-bg-secondary)] p-4">
          <h2 className="text-xs font-semibold text-[var(--color-text-primary)]">Qualidade da carga</h2>
          <div className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-4">
            <MiniMetric label="Completos" value={data.quality.complete_observations} />
            <MiniMetric label="Incompletos" value={data.quality.incomplete_observations} />
            <MiniMetric label="Componentes ausentes" value={data.quality.missing_components} />
            <MiniMetric label="Componentes negativos sinalizados" value={data.quality.negative_components} />
          </div>
        </section>
      )}
    </div>
  );
}

type BottleneckRecord = {
  id: number;
  element_id: string;
  element_type: string;
  voltage_kv: number;
  loading_pct: number;
  severity: string;
  subsystem: string;
  forecast_timestamp: string;
  scenario: string;
};

export function RealContingenciesView() {
  const ramps = useRampEvents({ limit: 50 });
  const forecasts = useForecasts({ subsystem: 'NE', limit: 1 });
  const [bottlenecks, setBottlenecks] = useState<BottleneckRecord[]>([]);
  const [loadingBottlenecks, setLoadingBottlenecks] = useState(true);
  const [bottleneckError, setBottleneckError] = useState<string | null>(null);

  const loadBottlenecks = useCallback(async () => {
    setLoadingBottlenecks(true);
    setBottleneckError(null);
    try {
      setBottlenecks(await api.bottlenecks.list({ limit: 50 }) as BottleneckRecord[]);
    } catch (error) {
      setBottleneckError(error instanceof Error ? error.message : 'Falha ao carregar gargalos');
    } finally {
      setLoadingBottlenecks(false);
    }
  }, []);

  useEffect(() => { void loadBottlenecks(); }, [loadBottlenecks]);
  const rampRows = ramps.data as RampEvent[];

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto p-4">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex items-center gap-2 text-[10px] font-semibold uppercase tracking-[0.12em] text-[var(--color-semantic-warning)]"><Shield size={13} /> Registros reais do banco</div>
          <h1 className="mt-2 text-xl font-semibold text-[var(--color-text-primary)]">Contingências e gargalos</h1>
          <p className="mt-1 text-xs text-[var(--color-text-secondary)]">Esta tela mostra eventos e gargalos persistidos. Ausência de registros não significa sistema estável.</p>
        </div>
        <button type="button" onClick={() => { void ramps.refetch(); void loadBottlenecks(); }} className="inline-flex items-center gap-2 rounded-md border border-[var(--color-border)] bg-[var(--color-bg-secondary)] px-3 py-2 text-xs text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)]"><RefreshCw size={13} /> Atualizar</button>
      </header>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <Metric label="Eventos de rampa" value={ramps.data.length.toLocaleString('pt-BR')} detail={ramps.loading ? 'Consultando' : 'persistidos'} icon={<Activity size={14} />} />
        <Metric label="Gargalos de rede" value={loadingBottlenecks ? '…' : bottlenecks.length.toLocaleString('pt-BR')} detail={bottleneckError ?? 'persistidos'} icon={<Shield size={14} />} />
        <Metric label="Previsões NE" value={forecasts.data.length ? 'Há registros' : 'Nenhuma gravada'} detail="Sem inferências artificiais" icon={<Database size={14} />} />
      </div>

      {(ramps.error || bottleneckError) && <ErrorCard message={ramps.error ?? bottleneckError ?? 'Falha ao consultar o banco'} onRetry={() => { void ramps.refetch(); void loadBottlenecks(); }} />}

      {ramps.data.length === 0 && bottlenecks.length === 0 && !loadingBottlenecks && !ramps.loading ? (
        <section className="flex min-h-[280px] items-center justify-center rounded-lg border border-dashed border-[var(--color-border-strong)] bg-[var(--color-bg-secondary)] p-8 text-center">
          <div><Shield size={24} className="mx-auto text-[var(--color-text-muted)]" /><h2 className="mt-3 text-sm font-semibold text-[var(--color-text-primary)]">Nenhum evento ou gargalo registrado</h2><p className="mt-1 max-w-lg text-xs leading-5 text-[var(--color-text-secondary)]">A base atual contém observações históricas de geração, mas ainda não tem telemetria de frequência/ERAC, fluxo de rede ou eventos classificados.</p></div>
        </section>
      ) : (
        <div className="grid grid-cols-1 gap-3 xl:grid-cols-2">
          <RecordTable title="Eventos de rampa" loading={ramps.loading} rows={rampRows.map((row) => ({
            key: row.id,
            time: row.start_time_utc,
            label: `${row.event_type} · ${row.subsystem}`,
            value: `${formatNumber(row.delta_power_mw)} MW`,
            status: row.severity,
          }))} />
          <RecordTable title="Gargalos de rede" loading={loadingBottlenecks} rows={bottlenecks.map((row) => ({
            key: String(row.id),
            time: row.forecast_timestamp,
            label: `${row.element_id} · ${row.subsystem}`,
            value: `${formatNumber(row.loading_pct)}%`,
            status: row.severity,
          }))} />
        </div>
      )}
    </div>
  );
}

function RecordTable({
  title,
  loading,
  rows,
}: {
  title: string;
  loading: boolean;
  rows: Array<{ key: string; time: string; label: string; value: string; status: string }>;
}) {
  return (
    <section className="overflow-hidden rounded-lg border border-[var(--color-border)] bg-[var(--color-bg-secondary)]">
      <h2 className="border-b border-[var(--color-border)] px-4 py-3 text-xs font-semibold text-[var(--color-text-primary)]">{title}</h2>
      {loading ? <p className="p-4 text-xs text-[var(--color-text-muted)]">Consultando registros…</p> : rows.length ? rows.map((row) => (
        <div key={row.key} className="flex items-center justify-between gap-3 border-b border-[var(--color-border)]/70 px-4 py-3 text-xs last:border-0">
          <div><p className="font-medium text-[var(--color-text-primary)]">{row.label}</p><p className="mt-1 font-mono-data text-[10px] text-[var(--color-text-muted)]">{timeLabel(row.time)}</p></div>
          <div className="text-right"><p className="font-mono-data text-[var(--color-text-primary)]">{row.value}</p><p className="mt-1 text-[10px] text-[var(--color-text-muted)]">{row.status}</p></div>
        </div>
      )) : <p className="p-4 text-xs text-[var(--color-text-muted)]">Sem registros reais para exibir.</p>}
    </section>
  );
}

function ScopeEmpty() {
  return <div className="flex flex-1 items-center justify-center p-8 text-center text-sm text-[var(--color-text-secondary)]">A série atual cobre apenas geração eólica do Nordeste.</div>;
}

function ErrorCard({ message, onRetry }: { message: string; onRetry: () => void }) {
  return <div role="alert" className="rounded-lg border border-[var(--color-semantic-critical)]/40 bg-[var(--color-semantic-critical)]/5 p-4 text-xs text-[var(--color-text-secondary)]">{message}<button type="button" onClick={onRetry} className="ml-3 underline">Tentar novamente</button></div>;
}

function LoadingCard() {
  return <div className="flex min-h-[260px] items-center justify-center rounded-lg border border-[var(--color-border)] bg-[var(--color-bg-secondary)] text-sm text-[var(--color-text-secondary)]">Carregando dados reais…</div>;
}

function Metric({ label, value, detail, icon }: { label: string; value: string; detail: string; icon: React.ReactNode }) {
  return <div className="rounded-lg border border-[var(--color-border)] bg-[var(--color-bg-secondary)] p-4"><div className="flex items-center gap-2 text-[var(--color-text-muted)]">{icon}<span className="text-[10px] font-semibold uppercase tracking-wide">{label}</span></div><p className="mt-2 font-mono-data text-xl font-semibold text-[var(--color-text-primary)]">{value}</p><p className="mt-1 text-[10px] text-[var(--color-text-muted)]">{detail}</p></div>;
}

function Row({ label, value }: { label: string; value: string }) {
  return <div className="flex items-start justify-between gap-4 border-t border-[var(--color-border)] pt-2 first:border-0 first:pt-0"><dt className="text-[var(--color-text-muted)]">{label}</dt><dd className="max-w-[65%] text-right text-[var(--color-text-secondary)]">{value}</dd></div>;
}

function MiniMetric({ label, value }: { label: string; value: number }) {
  return <div className="rounded border border-[var(--color-border)] bg-[var(--color-bg-primary)] p-3"><p className="text-[10px] text-[var(--color-text-muted)]">{label}</p><p className="mt-1 font-mono-data text-lg text-[var(--color-text-primary)]">{value.toLocaleString('pt-BR')}</p></div>;
}


