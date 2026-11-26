/**
 * ContingenciesView — Painel de Contingências do SIN
 * Cockpit ONS-SIN
 * ERAC, SEP/ECE, CAG, RPO, Black Start
 */

import {
  Shield,
  AlertTriangle,
  RotateCcw,
  CheckCircle,
  RadioTower,
  Timer,
  Gauge,
  Activity,
} from 'lucide-react';

import { cn } from '../../design-system/utils';
import { useSimulation } from '../../context/SimulationContext';

const ERAC_STAGES = [
  { stage: 1, freq: 58.5, se_co: 5, ne: 5, s: 5, n: 5 },
  { stage: 2, freq: 58.2, se_co: 6, ne: 6, s: 6, n: 6 },
  { stage: 3, freq: 58.0, se_co: 7, ne: 7, s: 7, n: 7 },
  { stage: 4, freq: 57.7, se_co: 8, ne: 8, s: 8, n: 8 },
  { stage: 5, freq: 57.2, se_co: 9, ne: 9, s: 9, n: 9 },
];

const ECE_SCHEMES = [
  { id: 'ECE-BIPOLAR', area: 'Norte', trigger: 'Perda polo HVDC Xingu-Rio / Belo Monte', action: 'Redespacho + EDC SE/CO', status: 'ARMADO' },
  { id: 'ECE-TUCURUI', area: 'Norte', trigger: 'Sobrefrequência UHE Tucuruí', action: 'Desligamento GP automático', status: 'ARMADO' },
  { id: 'ECE-SE-500', area: 'Sudeste', trigger: 'Perda HVDC / linhas 500kV', action: 'Inserção reatores shunt + BESS', status: 'ARMADO' },
  { id: 'ECE-PARACATU', area: 'Sudeste', trigger: 'Sobrecarga 500/345kV', action: 'Desconexão UFVs + alívio carga', status: 'ARMADO' },
];

const CAG_DATA = {
  ace: -45.2,
  frequencyDeviation: -0.018,
  beta: 2500,
  secondaryReserve: 1640,
  tertiaryReserve: 850,
  primaryReserve: 1200,
};

export function ContingenciesView() {
  const { state: simState } = useSimulation();

  const isSimulating = simState.status !== 'IDLE';
  const currentFreq = isSimulating ? simState.frequency_hz : 60.02;
  const isFreqLow = currentFreq < 59.5;

  return (
    <div className="flex-1 flex flex-col overflow-hidden p-4 gap-4">
      {/* Header */}
      <div className="flex items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-[var(--color-semantic-warning)]/10 border border-[var(--color-semantic-warning)]/30 flex items-center justify-center">
            <Shield size={20} className="text-[var(--color-semantic-warning)]" />
          </div>
          <div>
            <h2 className="text-lg font-semibold text-[var(--color-text-primary)]">Painel de Contingências</h2>
            <p className="text-sm text-[var(--color-text-secondary)]">ERAC, SEP/ECE, CAG, RPO, Black Start — Monitoramento de Estabilidade</p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          {isSimulating ? (
            <span className="px-2.5 py-1 text-xs font-bold bg-amber-500/20 text-amber-300 rounded border border-amber-500/40 animate-pulse">
              SIMULAÇÃO ATIVA: {simState.active_scenario?.name}
            </span>
          ) : (
            <span className="px-2.5 py-1 text-xs font-bold bg-[var(--color-semantic-nominal)]/20 text-[var(--color-semantic-nominal)] rounded border border-[var(--color-semantic-nominal)]/30">
              SISTEMA ESTÁVEL (60.00 Hz)
            </span>
          )}
        </div>
      </div>

      {/* Barômetro de Frequência em Tempo Real (Fase 5) */}
      <div className="p-4 rounded-xl bg-[#0F172A] border border-[var(--color-border)] flex items-center justify-between gap-4">
        <div className="flex items-center gap-4">
          <div className="p-3 rounded-lg bg-gray-800 text-cyan-400">
            <Gauge size={28} />
          </div>
          <div>
            <p className="text-xs text-[var(--color-text-muted)] font-semibold uppercase tracking-wider">
              Barômetro de Frequência do SIN
            </p>
            <div className="flex items-baseline gap-2">
              <span className={cn('font-mono text-3xl font-black', isFreqLow ? 'text-rose-400 animate-pulse' : 'text-emerald-400')}>
                {currentFreq.toFixed(2)} Hz
              </span>
              <span className="text-xs text-gray-400">(Nominal: 60.00 Hz)</span>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-6">
          <div className="text-right">
            <p className="text-[10px] text-[var(--color-text-muted)] font-semibold uppercase">Margem de Disparo ERAC</p>
            <p className={cn('font-mono text-lg font-bold', simState.erac_margin_hz < 0.3 ? 'text-amber-400' : 'text-emerald-400')}>
              +{simState.erac_margin_hz.toFixed(2)} Hz
            </p>
          </div>
          <div className="h-8 w-px bg-gray-800" />
          <div className="text-right">
            <p className="text-[10px] text-[var(--color-text-muted)] font-semibold uppercase">Atuação ECE / SEP</p>
            <p className="font-mono text-sm font-bold text-cyan-300">
              {simState.active_scenario?.id === 'SCENARIO_C' ? '48ms (DISPARADO OK)' : 'PRONTO (STANDBY)'}
            </p>
          </div>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto space-y-4">
        {/* ERAC Section */}
        <section className="bg-[var(--color-bg-card)] rounded-lg border border-[var(--color-border)] overflow-hidden">
          <div className="px-4 py-3 border-b border-[var(--color-border)] flex items-center justify-between">
            <div className="flex items-center gap-2">
              <AlertTriangle size={16} className="text-[var(--color-semantic-warning)]" />
              <h3 className="text-sm font-semibold text-[var(--color-text-primary)]">ERAC — Esquema Regional de Alívio de Carga</h3>
            </div>
            <span className="text-label text-[var(--color-semantic-nominal)]">5 ESTÁGIOS • FREQ ABSOLUTA</span>
          </div>

          <div className="p-4">
            <div className="overflow-x-auto">
              <table className="w-full text-sm" role="table">
                <thead>
                  <tr className="text-left text-[10px] text-[var(--color-text-muted)] border-b border-[var(--color-border)]">
                    <th className="pb-2 px-2 font-semibold">Estágio</th>
                    <th className="pb-2 px-2 font-semibold">Freq (Hz)</th>
                    <th className="pb-2 px-2 font-semibold">SE/CO (%)</th>
                    <th className="pb-2 px-2 font-semibold">NE (%)</th>
                    <th className="pb-2 px-2 font-semibold">S (%)</th>
                    <th className="pb-2 px-2 font-semibold">N (%)</th>
                    <th className="pb-2 px-2 font-semibold">Status</th>
                  </tr>
                </thead>
                <tbody>
                  {ERAC_STAGES.map((stage) => (
                    <tr key={stage.stage} className="border-b border-[var(--color-border)]/50">
                      <td className="py-2 px-2 font-mono-data font-semibold">E{stage.stage}</td>
                      <td className="py-2 px-2 font-mono-data text-[var(--color-semantic-warning)]">{stage.freq.toFixed(1)}</td>
                      <td className="py-2 px-2 font-mono-data">{stage.se_co}%</td>
                      <td className="py-2 px-2 font-mono-data">{stage.ne}%</td>
                      <td className="py-2 px-2 font-mono-data">{stage.s}%</td>
                      <td className="py-2 px-2 font-mono-data">{stage.n}%</td>
                      <td className="py-2 px-2">
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 text-[10px] font-medium rounded-full bg-[var(--color-semantic-nominal)]/20 text-[var(--color-semantic-nominal)]">
                          <span className="w-1.5 h-1.5 rounded-full bg-[var(--color-semantic-nominal)]" />
                          ARMADO
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <p className="text-[10px] text-[var(--color-text-muted)] mt-3">
              Pós-revisão ago/2023: relés df/dt removidos (N/NE), montantes equalizados, lógica prioriza frequência absoluta.
            </p>
          </div>
        </section>

        {/* SEP/ECE Section */}
        <section className="bg-[var(--color-bg-card)] rounded-lg border border-[var(--color-border)] overflow-hidden">
          <div className="px-4 py-3 border-b border-[var(--color-border)] flex items-center justify-between">
            <div className="flex items-center gap-2">
              <RadioTower size={16} className="text-[var(--color-semantic-info)]" />
              <h3 className="text-sm font-semibold text-[var(--color-text-primary)]">SEP / ECE — Esquemas Especiais de Proteção</h3>
            </div>
            <span className="text-label">4 ESQUEMAS ATIVOS</span>
          </div>

          <div className="p-4 space-y-3">
            {ECE_SCHEMES.map((ece) => (
              <div key={ece.id} className="bg-[var(--color-bg-secondary)] rounded-lg border border-[var(--color-border)] p-3">
                <div className="flex items-start justify-between gap-4">
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2 mb-1">
                      <span className="text-label text-[var(--color-semantic-info)]">{ece.id}</span>
                      <span className="px-2 py-0.5 text-[10px] font-medium rounded-full bg-[var(--color-semantic-nominal)]/20 text-[var(--color-semantic-nominal)]">
                        {ece.status}
                      </span>
                      <span className="px-2 py-0.5 text-[10px] font-medium rounded-full bg-[var(--color-sub-ne)]/20 text-[var(--color-sub-ne)]">
                        {ece.area}
                      </span>
                    </div>
                    <p className="text-[10px] text-[var(--color-text-secondary)]">Gatilho: {ece.trigger}</p>
                    <p className="text-[10px] text-[var(--color-text-primary)] font-mono-data mt-1">Ação: {ece.action}</p>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    <CheckCircle size={16} className="text-[var(--color-semantic-nominal)]" />
                    <Timer size={16} className="text-[var(--color-text-muted)]" />
                    <span className="text-[10px] text-[var(--color-text-muted)]">~80ms</span>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </section>

        {/* CAG / RPO Section */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {/* CAG */}
          <section className="bg-[var(--color-bg-card)] rounded-lg border border-[var(--color-border)] overflow-hidden">
            <div className="px-4 py-3 border-b border-[var(--color-border)] flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Gauge size={16} className="text-[var(--color-semantic-info)]" />
                <h3 className="text-sm font-semibold text-[var(--color-text-primary)]">CAG — Controle Automático de Geração</h3>
              </div>
              <span className="px-2 py-1 text-[10px] font-bold rounded-full bg-[var(--color-semantic-nominal)]/20 text-[var(--color-semantic-nominal)] border border-[var(--color-semantic-nominal)]/30">
                ATIVO
              </span>
            </div>

            <div className="p-4 space-y-3">
              <div className="grid grid-cols-3 gap-3">
                <div className="bg-[var(--color-bg-secondary)] rounded p-3 text-center">
                  <p className="text-label">ACE (MW)</p>
                  <p className="text-value font-mono-data" style={{ color: CAG_DATA.ace < 0 ? 'var(--color-semantic-warning)' : 'var(--color-semantic-nominal)' }}>
                    {CAG_DATA.ace > 0 ? '+' : ''}{CAG_DATA.ace.toFixed(1)}
                  </p>
                </div>
                <div className="bg-[var(--color-bg-secondary)] rounded p-3 text-center">
                  <p className="text-label">Δf (Hz)</p>
                  <p className="text-value font-mono-data" style={{ color: CAG_DATA.frequencyDeviation < 0 ? 'var(--color-semantic-warning)' : 'var(--color-semantic-nominal)' }}>
                    {CAG_DATA.frequencyDeviation > 0 ? '+' : ''}{CAG_DATA.frequencyDeviation.toFixed(3)}
                  </p>
                </div>
                <div className="bg-[var(--color-bg-secondary)] rounded p-3 text-center">
                  <p className="text-label">β (MW/Hz)</p>
                  <p className="text-value font-mono-data">{CAG_DATA.beta.toLocaleString('pt-BR')}</p>
                </div>
              </div>

              <div className="pt-2 border-t border-[var(--color-border)]">
                <p className="text-label mb-2">Reservas Operativas (MW)</p>
                <div className="space-y-2">
                  {[
                    { label: 'Primária (Droop)', value: CAG_DATA.primaryReserve, color: 'var(--color-semantic-nominal)' },
                    { label: 'Secundária (CAG)', value: CAG_DATA.secondaryReserve, color: 'var(--color-semantic-info)' },
                    { label: 'Terciária (Pronta)', value: CAG_DATA.tertiaryReserve, color: 'var(--color-semantic-warning)' },
                  ].map((r) => (
                    <div key={r.label} className="flex items-center justify-between">
                      <span className="text-sm text-[var(--color-text-secondary)]">{r.label}</span>
                      <div className="flex items-center gap-2">
                        <span className="font-mono-data text-lg" style={{ color: r.color }}>{r.value.toLocaleString('pt-BR')} MW</span>
                        <div className="w-24 h-2 bg-[var(--color-bg-secondary)] rounded-full overflow-hidden">
                          <div className="h-full rounded-full" style={{ backgroundColor: r.color, width: `${(r.value / 4000) * 100}%` }} />
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </section>

          {/* Black Start */}
          <section className="bg-[var(--color-bg-card)] rounded-lg border border-[var(--color-border)] overflow-hidden">
            <div className="px-4 py-3 border-b border-[var(--color-border)] flex items-center justify-between">
              <div className="flex items-center gap-2">
                <RotateCcw size={16} className="text-[var(--color-semantic-warning)]" />
                <h3 className="text-sm font-semibold text-[var(--color-text-primary)]">Black Start / Autorrestabelecimento</h3>
              </div>
              <span className="text-label">PRONTO</span>
            </div>

            <div className="p-4 space-y-3">
              <div className="grid grid-cols-2 gap-3">
                {[
                  { name: 'UHE Xingó', type: 'Integral', status: 'PRONTO', color: 'var(--color-semantic-nominal)' },
                  { name: 'UHE Itaipu', type: 'Integral', status: 'PRONTO', color: 'var(--color-semantic-nominal)' },
                  { name: 'UHE Tucuruí', type: 'Integral', status: 'PRONTO', color: 'var(--color-semantic-nominal)' },
                  { name: 'UHE Sobradinho', type: 'Parcial', status: 'PRONTO', color: 'var(--color-semantic-nominal)' },
                  { name: 'UHE Paulo Afonso', type: 'Parcial', status: 'MANUTENÇÃO', color: 'var(--color-semantic-warning)' },
                  { name: 'Termelétricas', type: 'Apoio', status: 'RESERVA', color: 'var(--color-semantic-info)' },
                ].map((bs) => (
                  <div key={bs.name} className="bg-[var(--color-bg-secondary)] rounded p-3">
                    <div className="flex items-center justify-between mb-1">
                      <span className="text-sm font-medium text-[var(--color-text-primary)]">{bs.name}</span>
                      <span className="px-1.5 py-0.5 text-[10px] font-medium rounded bg-[var(--color-bg-primary)] text-[var(--color-text-muted)]">{bs.type}</span>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="px-2 py-0.5 text-[10px] font-medium rounded-full" style={{
                        backgroundColor: `${bs.color}20`,
                        color: bs.color,
                      }}>{bs.status}</span>
                    </div>
                  </div>
                ))}
              </div>

              <div className="pt-3 border-t border-[var(--color-border)]">
                <h4 className="text-label mb-2">Fases de Recomposição</h4>
                <div className="flex items-center gap-2 text-sm">
                  <div className="flex items-center gap-1.5 px-3 py-2 rounded bg-[var(--color-semantic-warning)]/20 text-[var(--color-semantic-warning)] border border-[var(--color-semantic-warning)]/30">
                    <Activity size={12} />
                    <span>Fase Fluente (58-62Hz)</span>
                  </div>
                  <span className="text-[var(--color-text-muted)]">→</span>
                  <div className="flex items-center gap-1.5 px-3 py-2 rounded bg-[var(--color-semantic-info)]/20 text-[var(--color-semantic-info)] border border-[var(--color-semantic-info)]/30">
                    <Shield size={12} />
                    <span>Fase Coordenada (59-61Hz)</span>
                  </div>
                </div>
                <p className="text-[10px] text-[var(--color-text-muted)] mt-2">
                  Ferranti mitigation: reatores shunt + geradores subexcitados na energização de corredores longos.
                </p>
              </div>
            </div>
          </section>
        </div>
      </div>
    </div>
  );
}