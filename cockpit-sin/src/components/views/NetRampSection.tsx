/**
 * NetRampSection — Cruzamentos de sistema para a banca (Etapa C)
 * Cockpit ONS-SIN
 *
 * Mostra a rampa líquida (eólica+solar+hídrica − carga) com as 4 séries
 * sobrepostas + marcadores OpSDA dos eventos de rampa persistidos.
 * Tudo consulta real; sem dado inventado.
 */
import { useMemo } from 'react';
import { Activity, AlertTriangle, Database, TrendingUp, TrendingDown } from 'lucide-react';
import type { Subsystem } from '../../types';
import { useNetRamp, useRampEvents } from '../../hooks/useApi';
import type { RampEvent } from '../../services/api';
import { NetRampChart, type RampEventMarker } from '../charts/NetRampChart';

interface NetRampSectionProps {
  subsystem: Subsystem;
}

const fmt = (value: number | null | undefined, digits = 1) =>
  value === null || value === undefined ? '—' : new Intl.NumberFormat('pt-BR', { maximumFractionDigits: digits }).format(value);

export function NetRampSection({ subsystem }: NetRampSectionProps) {
  const net = useNetRamp({ subsystem, limit: 20000 });
  const ramps = useRampEvents({ subsystem, limit: 100 });

  const rampEventRows = ramps.data as RampEvent[];
  const markers: RampEventMarker[] = useMemo(
    () =>
      rampEventRows
        .filter((e) => e.start_time_utc && e.end_time_utc)
        .map((e) => ({
          start: e.start_time_utc,
          end: e.end_time_utc,
          severity: (['CRITICAL', 'WARNING'].includes(e.severity) ? e.severity : 'NOMINAL') as RampEventMarker['severity'],
          eventType: e.event_type,
          deltaPowerMW: e.delta_power_mw,
        })),
    [rampEventRows],
  );

  const points = net.data?.data ?? [];
  const last = points[points.length - 1];
  const netValue = last?.net_mwmed ?? null;
  const loadValue = last?.load_mwmed ?? null;
  const hoursWithLoad = net.data?.quality.hours_with_load ?? 0;

  return (
    <section className="rounded-lg border border-[var(--color-border)] bg-[var(--color-bg-secondary)]">
      <div className="flex flex-wrap items-start justify-between gap-3 p-4">
        <div>
          <div className="flex items-center gap-2 text-[10px] font-semibold uppercase tracking-[0.12em] text-[var(--color-semantic-info)]">
            <Activity size={13} /> Rampa líquida do sistema
          </div>
          <h2 className="mt-1 text-sm font-semibold text-[var(--color-text-primary)]">
            Geração total − Carga · {subsystem === 'ALL' ? 'Todos' : subsystem}
          </h2>
          <p className="mt-1 max-w-3xl text-[11px] leading-5 text-[var(--color-text-secondary)]">
            Cruzamento real do banco: Líquida = (Eólica + Solar + Hídrica) − Carga. As áreas vermelhas são os eventos
            OpSDA persistidos — é o <em>porquê</em> que a banca precisa cruzar com a série.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-[10px]">
          {net.loading ? <span className="text-[var(--color-text-muted)]">Consultando…</span> : (
            <>
              <span className="flex items-center gap-1.5 rounded border border-[var(--color-border)] px-2 py-1">
                <TrendingUp size={11} className={netValue !== null && netValue >= 0 ? 'text-[var(--color-semantic-nominal)]' : 'text-[var(--color-semantic-critical)]'} />
                Líquida: <strong className="font-mono-data">{fmt(netValue)} MWmed</strong>
              </span>
              <span className="flex items-center gap-1.5 rounded border border-[var(--color-border)] px-2 py-1">
                <TrendingDown size={11} className="text-[var(--color-semantic-critical)]" />
                Carga: <strong className="font-mono-data">{fmt(loadValue)} MWmed</strong>
              </span>
            </>
          )}
        </div>
      </div>

      {net.error ? (
        <div role="alert" className="mx-4 mb-4 rounded-lg border border-[var(--color-semantic-critical)]/40 bg-[var(--color-semantic-critical)]/5 p-4 text-xs text-[var(--color-text-secondary)]">
          <div className="flex items-start gap-2">
            <AlertTriangle size={14} className="mt-0.5 text-[var(--color-semantic-critical)]" />
            <div>
              <p>Não foi possível carregar o cruzamento do banco.</p>
              <p className="mt-1 break-all text-[var(--color-text-muted)]">{net.error}</p>
              <button type="button" onClick={() => void net.refetch()} className="mt-2 rounded border border-[var(--color-border)] px-2 py-1 text-xs hover:bg-[var(--color-bg-hover)]">
                Tentar novamente
              </button>
            </div>
          </div>
        </div>
      ) : net.loading || !net.data ? (
        <div className="flex min-h-[320px] items-center justify-center px-4 pb-4 text-sm text-[var(--color-text-secondary)]">
          Cruzando geração e carga do banco…
        </div>
      ) : points.length === 0 ? (
        <div className="flex min-h-[320px] items-center justify-center px-4 pb-4">
          <p className="text-sm text-[var(--color-text-muted)]">Nenhuma hora com cruzamento disponível para {subsystem}.</p>
        </div>
      ) : (
        <div className="px-3 pb-3 sm:px-4">
          <NetRampChart data={points} rampEvents={markers} height={360} />
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--color-border)] px-4 py-2 text-[10px] text-[var(--color-text-muted)]">
        <span className="flex items-center gap-1.5">
          <span className="h-1.5 w-1.5 rounded-full bg-[var(--color-semantic-nominal)]" />
          Consulta real · {subsystem} · {net.data?.quality.hours_returned ?? 0} horas retornadas · limites sem imputação
        </span>
        <span className="flex items-center gap-1.5">
          <Database size={10} />
          {hoursWithLoad} horas com carga · fórmula: {net.data?.series.net_formula}
        </span>
      </div>
    </section>
  );
}
