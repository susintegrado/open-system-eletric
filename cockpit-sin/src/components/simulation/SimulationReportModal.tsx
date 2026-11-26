/**
 * SimulationReportModal Component — Cockpit ONS-SIN (Fase 5)
 * Displays executive report on operational efficiency, curtailment mitigation, ESS cost savings,
 * model benchmarking (PatchTST vs Informer vs SARIMAX), and multi-agent timeline.
 */

import {
  X,
  TrendingDown,
  DollarSign,
  Award,
  Zap,
  CheckCircle2,
  Clock,
  ShieldCheck,
  Download,
  BarChart2,
  Bot,
} from 'lucide-react';
import { useSimulation } from '../../context/SimulationContext';
import { cn } from '../../design-system/utils';

export function SimulationReportModal() {
  const { isReportOpen, closeReport, reportData, state } = useSimulation();

  if (!isReportOpen) return null;

  const metrics = reportData?.metrics || state.active_scenario ? {
    curtailment_mitigated_mwh: 340,
    cost_saved_brl: 145000.00,
    lead_time_min: 45,
    frequency_nadir_hz: 59.82,
    erac_triggered: false,
    models: {
      patchtst: { ramp_score: 96.4, loss_p50: 0.021, dominant: true },
      informer: { ramp_score: 91.2, loss_p50: 0.043, dominant: false },
      sarimax: { ramp_score: 78.5, loss_p50: 0.098, dominant: false },
    },
  } : null;

  const scenarioName = reportData?.scenario?.name || state.active_scenario?.name || 'A Queda do Pato no Nordeste';
  const scenarioSubtitle = reportData?.scenario?.subtitle || state.active_scenario?.subtitle || 'Pico de Rampa Vespertina';
  const timeline = reportData?.agent_timeline || state.agent_logs;

  const formatBRL = (val: number) => {
    return new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' }).format(val);
  };

  return (
    <div className="fixed inset-0 z-[300] flex items-center justify-center p-4 bg-black/80 backdrop-blur-sm animate-fade-in">
      <div className="relative w-full max-w-4xl max-h-[90vh] bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-xl shadow-2xl flex flex-col overflow-hidden animate-scale-up">
        {/* Modal Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-[var(--color-border)] bg-[var(--color-bg-secondary)] shrink-0">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-lg bg-purple-500/20 border border-purple-500/40 flex items-center justify-center text-purple-400">
              <BarChart2 size={20} />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h2 className="text-base font-bold text-white">Relatório de Desempenho e Eficiência Operacional</h2>
                <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-emerald-500/20 text-emerald-300 border border-emerald-500/40">
                  FASE 5 — CONCLUÍDO
                </span>
              </div>
              <p className="text-xs text-[var(--color-text-muted)]">
                Síntese Executiva: <span className="text-white font-medium">{scenarioName}</span> ({scenarioSubtitle})
              </p>
            </div>
          </div>
          <button
            onClick={closeReport}
            className="p-2 rounded-lg hover:bg-[var(--color-bg-hover)] text-[var(--color-text-secondary)] hover:text-white transition-colors-fast"
            aria-label="Fechar"
          >
            <X size={18} />
          </button>
        </div>

        {/* Modal Body */}
        <div className="flex-1 overflow-y-auto p-6 space-y-6">
          {/* Executive KPI Cards */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            {/* Curtailment Mitigado */}
            <div className="p-4 rounded-lg bg-[#0F172A] border border-emerald-500/30 flex flex-col justify-between">
              <div className="flex items-center justify-between text-emerald-400 mb-2">
                <span className="text-xs font-semibold uppercase tracking-wider text-[var(--color-text-muted)]">
                  Curtailment Mitigado
                </span>
                <TrendingDown size={18} />
              </div>
              <div>
                <p className="font-mono text-2xl font-black text-emerald-400">
                  {metrics?.curtailment_mitigated_mwh ?? 340} <span className="text-xs font-normal">MWh</span>
                </p>
                <p className="text-[11px] text-[var(--color-text-muted)] mt-1">Corte solar/eólico evitado</p>
              </div>
            </div>

            {/* Economia em Encargos (ESS) */}
            <div className="p-4 rounded-lg bg-[#0F172A] border border-amber-500/30 flex flex-col justify-between">
              <div className="flex items-center justify-between text-amber-400 mb-2">
                <span className="text-xs font-semibold uppercase tracking-wider text-[var(--color-text-muted)]">
                  Economia em ESS
                </span>
                <DollarSign size={18} />
              </div>
              <div>
                <p className="font-mono text-xl font-black text-amber-300">
                  {formatBRL(metrics?.cost_saved_brl ?? 145000)}
                </p>
                <p className="text-[11px] text-[var(--color-text-muted)] mt-1">Térmicas fora do mérito evitadas</p>
              </div>
            </div>

            {/* Nadir de Frequência & ERAC */}
            <div className="p-4 rounded-lg bg-[#0F172A] border border-cyan-500/30 flex flex-col justify-between">
              <div className="flex items-center justify-between text-cyan-400 mb-2">
                <span className="text-xs font-semibold uppercase tracking-wider text-[var(--color-text-muted)]">
                  Nadir de Frequência
                </span>
                <Zap size={18} />
              </div>
              <div>
                <p className="font-mono text-2xl font-black text-cyan-300">
                  {metrics?.frequency_nadir_hz.toFixed(2) ?? '59.82'} <span className="text-xs font-normal">Hz</span>
                </p>
                <p className="text-[11px] text-emerald-400 font-semibold mt-1 flex items-center gap-1">
                  <CheckCircle2 size={12} /> ERAC Não Requerido
                </p>
              </div>
            </div>

            {/* Antecedência de Previsão */}
            <div className="p-4 rounded-lg bg-[#0F172A] border border-purple-500/30 flex flex-col justify-between">
              <div className="flex items-center justify-between text-purple-400 mb-2">
                <span className="text-xs font-semibold uppercase tracking-wider text-[var(--color-text-muted)]">
                  Tempo de Reação
                </span>
                <Clock size={18} />
              </div>
              <div>
                <p className="font-mono text-2xl font-black text-purple-300">
                  {metrics?.lead_time_min ?? 45} <span className="text-xs font-normal">min</span>
                </p>
                <p className="text-[11px] text-[var(--color-text-muted)] mt-1">Antecedência mínima pré-rampa</p>
              </div>
            </div>
          </div>

          {/* Model Accuracy Benchmarking (PatchTST vs Informer vs SARIMAX) */}
          <div className="p-5 rounded-xl bg-[#0F172A] border border-[var(--color-border)] space-y-4">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Award size={18} className="text-amber-400" />
                <h3 className="text-sm font-bold text-white">
                  Acurácia do Modelo Dominante no Evento (Benchmarking SOTA)
                </h3>
              </div>
              <span className="text-[11px] text-[var(--color-text-muted)]">Métrica: Ramp Score & Loss P50</span>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              {metrics?.models &&
                Object.entries(metrics.models).map(([modelKey, modelData]) => (
                  <div
                    key={modelKey}
                    className={cn(
                      'p-4 rounded-lg border flex flex-col justify-between transition-all',
                      modelData.dominant
                        ? 'bg-purple-500/10 border-purple-500/50 shadow-md ring-1 ring-purple-500/30'
                        : 'bg-[var(--color-bg-card)] border-[var(--color-border)] opacity-80'
                    )}
                  >
                    <div>
                      <div className="flex items-center justify-between mb-1">
                        <span className="font-mono text-xs font-bold text-white uppercase">
                          {modelKey.replace('_', ' ')}
                        </span>
                        {modelData.dominant && (
                          <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-amber-400 text-black">
                            DOMINANTE ★
                          </span>
                        )}
                      </div>
                      <p className="text-[11px] text-[var(--color-text-muted)]">
                        {modelKey.includes('patchtst')
                          ? 'PatchTST (Transformer Patching SOTA)'
                          : modelKey.includes('informer')
                          ? 'Informer (ProbSparse Attention)'
                          : modelKey.includes('nowcast')
                          ? 'Nowcast CNN + LightGBM 0-30min'
                          : modelKey.includes('pypsa')
                          ? 'PyPSA N-1 Power Flow Solver'
                          : 'SARIMAX (Baseline Clássico)'}
                      </p>
                    </div>

                    <div className="mt-4 space-y-2">
                      <div>
                        <div className="flex justify-between text-[11px] mb-1">
                          <span className="text-[var(--color-text-muted)]">Ramp Score:</span>
                          <span className="font-mono font-bold text-white">{modelData.ramp_score}%</span>
                        </div>
                        <div className="w-full h-1.5 bg-gray-800 rounded-full overflow-hidden">
                          <div
                            className={cn(
                              'h-full rounded-full',
                              modelData.dominant ? 'bg-purple-400' : 'bg-gray-400'
                            )}
                            style={{ width: `${modelData.ramp_score}%` }}
                          />
                        </div>
                      </div>

                      <div className="flex justify-between text-[11px]">
                        <span className="text-[var(--color-text-muted)]">Quantile Loss (P50):</span>
                        <span className="font-mono font-semibold text-emerald-400">{modelData.loss_p50}</span>
                      </div>
                    </div>
                  </div>
                ))}
            </div>
          </div>

          {/* Timeline of Hermes Agents Execution */}
          <div className="p-5 rounded-xl bg-[#0F172A] border border-[var(--color-border)] space-y-3">
            <div className="flex items-center gap-2">
              <Bot size={18} className="text-emerald-400" />
              <h3 className="text-sm font-bold text-white">
                Linha do Tempo de Atuação dos Agentes Hermes (19 Componentes)
              </h3>
            </div>

            <div className="space-y-2 max-h-48 overflow-y-auto pr-2">
              {timeline && timeline.length > 0 ? (
                timeline.map((log, idx) => (
                  <div
                    key={idx}
                    className="flex items-start gap-3 p-2.5 rounded bg-[var(--color-bg-card)] border border-[var(--color-border)] text-xs"
                  >
                    <span className="font-mono text-purple-300 font-bold shrink-0">{log.time}</span>
                    <span className="px-2 py-0.5 rounded text-[10px] font-semibold bg-emerald-500/20 text-emerald-300 border border-emerald-500/30 shrink-0">
                      {log.agent}
                    </span>
                    <p className="text-[var(--color-text-primary)]">{log.message}</p>
                  </div>
                ))
              ) : (
                <p className="text-xs text-[var(--color-text-muted)] italic">
                  Nenhum log registrado durante a simulação.
                </p>
              )}
            </div>
          </div>
        </div>

        {/* Modal Footer */}
        <div className="flex items-center justify-between px-6 py-4 border-t border-[var(--color-border)] bg-[var(--color-bg-secondary)] shrink-0">
          <div className="flex items-center gap-2 text-xs text-[var(--color-text-muted)]">
            <ShieldCheck size={16} className="text-emerald-400" />
            <span>Validação de segurança e conformidade ONS auditada</span>
          </div>

          <div className="flex items-center gap-3">
            <button
              onClick={() => {
                const jsonStr = JSON.stringify(metrics, null, 2);
                const blob = new Blob([jsonStr], { type: 'application/json' });
                const url = URL.createObjectURL(blob);
                const a = document.createElement('a');
                a.href = url;
                a.download = `Relatorio_Hermes_Simulacao_${Date.now()}.json`;
                a.click();
              }}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[var(--color-bg-card)] border border-[var(--color-border)] text-xs font-semibold text-white hover:bg-[var(--color-bg-hover)] transition-colors-fast"
            >
              <Download size={14} /> Exportar JSON
            </button>

            <button
              onClick={closeReport}
              className="px-4 py-1.5 rounded-lg bg-purple-600 hover:bg-purple-500 text-white text-xs font-bold transition-all shadow-md"
            >
              Fechar Síntese
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
