import { Activity, Bot, Database, Radio, TriangleAlert } from 'lucide-react';
import { useForecasts, useGenerationObservations, useHealth, useRampEvents } from '../../hooks/useApi';
import type { Subsystem, TimeHorizon } from '../../types';
import { ChatPanel } from '../chat/ChatPanel';

interface HermesChatViewProps {
  activeSubsystem: Subsystem;
  activeHorizon: TimeHorizon;
}

export function HermesChatView({ activeSubsystem, activeHorizon }: HermesChatViewProps) {
  const health = useHealth();
  const generation = useGenerationObservations({ subsystem: 'NE', technology: 'Eólica', limit: 1 });
  const forecasts = useForecasts({ subsystem: 'NE', limit: 1 });
  const ramps = useRampEvents({ subsystem: 'NE', limit: 1 });

  const series = generation.data;
  const apiOnline = health.data?.status === 'healthy';
  const forecastState = forecasts.data.length ? 'Há registros' : 'Nenhuma previsão gravada';
  const rampState = ramps.data.length ? 'Há eventos registrados' : 'Nenhum evento classificado';

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto p-4 lg:flex-row">
      <section className="flex min-h-[560px] min-w-0 flex-[1.7] flex-col overflow-hidden rounded-lg border border-[var(--color-border)] bg-[var(--color-bg-primary)]">
        <div className="flex items-center justify-between gap-3 border-b border-[var(--color-border)] bg-[var(--color-bg-secondary)] px-4 py-3">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-md border border-[var(--color-semantic-info)]/30 bg-[var(--color-semantic-info)]/10 text-[var(--color-semantic-info)]">
              <Bot size={18} />
            </div>
            <div>
              <h1 className="text-sm font-semibold text-[var(--color-text-primary)]">Chat com Hermes</h1>
              <p className="text-[10px] text-[var(--color-text-muted)]">Assistente contextual · responde apenas sobre dados disponíveis</p>
            </div>
          </div>
          <span className="rounded border border-[var(--color-border)] px-2 py-1 text-[10px] text-[var(--color-text-secondary)]">
            {activeSubsystem} · {activeHorizon}
          </span>
        </div>
        <div className="min-h-0 flex-1">
          <ChatPanel embedded context={{ subsystem: activeSubsystem, horizon: activeHorizon, view: 'HERMES' }} />
        </div>
      </section>

      <aside className="flex w-full shrink-0 flex-col gap-3 lg:w-[310px]">
        <section className="rounded-lg border border-[var(--color-border)] bg-[var(--color-bg-secondary)] p-4">
          <div className="flex items-center gap-2">
            <Database size={15} className="text-[var(--color-sub-ne)]" />
            <h2 className="text-xs font-semibold text-[var(--color-text-primary)]">Contexto real do agente</h2>
          </div>
          <p className="mt-2 text-[11px] leading-5 text-[var(--color-text-secondary)]">
            A conversa recebe o estado atual do banco. Se uma previsão ou evento não estiver armazenado, Hermes informa que não existe em vez de inventar um resultado.
          </p>
        </section>

        <section className="space-y-3 rounded-lg border border-[var(--color-border)] bg-[var(--color-bg-secondary)] p-4">
          <h2 className="text-xs font-semibold text-[var(--color-text-primary)]">Estado dos dados</h2>
          <StatusRow
            icon={<Radio size={13} />}
            label="API"
            value={health.loading ? 'Verificando…' : apiOnline ? 'Conectada' : 'Offline'}
            tone={health.loading ? 'muted' : apiOnline ? 'good' : 'bad'}
          />
          <StatusRow
            icon={<Activity size={13} />}
            label="Série real"
            value={generation.loading ? 'Consultando…' : series ? `${series.page.total.toLocaleString('pt-BR')} horários · NE eólica` : 'Indisponível'}
            tone={series ? 'good' : 'muted'}
          />
          <StatusRow
            icon={<TriangleAlert size={13} />}
            label="Previsões / rampas"
            value={`${forecastState} · ${rampState}`}
            tone={forecasts.data.length || ramps.data.length ? 'warning' : 'muted'}
          />
          {series && (
            <div className="border-t border-[var(--color-border)] pt-3 text-[10px] leading-5 text-[var(--color-text-muted)]">
              <p>Período: {series.quality.first_timestamp?.slice(0, 10)} — {series.quality.last_timestamp?.slice(0, 10)}</p>
              <p>Fuso da origem: {series.series.source_time_basis}</p>
              <p>Incompletos: {series.quality.incomplete_observations.toLocaleString('pt-BR')} · Componentes negativos: {series.quality.negative_components.toLocaleString('pt-BR')}</p>
            </div>
          )}
        </section>

        <section className="rounded-lg border border-[var(--color-border)] bg-[var(--color-bg-secondary)] p-4">
          <h2 className="text-xs font-semibold text-[var(--color-text-primary)]">Perguntas úteis</h2>
          <ul className="mt-2 space-y-2 text-[11px] text-[var(--color-text-secondary)]">
            <li>“Qual foi a última geração observada no NE?”</li>
            <li>“Quantas horas estão incompletas?”</li>
            <li>“Já existem previsões de modelo gravadas?”</li>
            <li>“Há eventos de rampa classificados?”</li>
          </ul>
        </section>
      </aside>
    </div>
  );
}

function StatusRow({
  icon,
  label,
  value,
  tone,
}: {
  icon: React.ReactNode;
  label: string;
  value: string;
  tone: 'good' | 'warning' | 'bad' | 'muted';
}) {
  const color = {
    good: 'text-[var(--color-semantic-nominal)]',
    warning: 'text-[var(--color-semantic-warning)]',
    bad: 'text-[var(--color-semantic-critical)]',
    muted: 'text-[var(--color-text-muted)]',
  }[tone];
  return (
    <div className="flex items-start justify-between gap-3 border-t border-[var(--color-border)] pt-3 first:border-0 first:pt-0">
      <span className="flex items-center gap-2 text-[11px] text-[var(--color-text-muted)]">{icon}{label}</span>
      <span className={`max-w-[190px] text-right text-[10px] ${color}`}>{value}</span>
    </div>
  );
}
