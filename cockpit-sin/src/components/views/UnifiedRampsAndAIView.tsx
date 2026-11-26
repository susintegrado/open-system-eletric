/**
 * UnifiedRampsAndAIView — Fusão de ObservedRampsView + AnalyticalView
 * Gráfico com Bandas Conformal P10/P50/P90 + Seletor de Modelo (Conformal, LightGBM, SARIMA)
 * + Marcadores de Rampa OpSDA (4.2k CRITICAL, 5.3k WARNING) + Histórico Observado ONS
 */
import { useState } from 'react';
import { Zap, Eye, Activity } from 'lucide-react';
import type { Subsystem } from '../../types';
import { AnalyticalView } from './AnalyticalView';
import { ObservedRampsView } from './OperationalViews';

type RampsSubTab = 'probabilistic' | 'deltas';

export function UnifiedRampsAndAIView({ subsystem }: { subsystem: Subsystem }) {
  const [activeTab, setActiveTab] = useState<RampsSubTab>('probabilistic');

  return (
    <div className="flex-1 flex flex-col overflow-hidden">
      {/* Top Controller */}
      <div className="flex items-center justify-between px-4 py-2 border-b border-[var(--color-border)] bg-[var(--color-bg-secondary)] shrink-0">
        <div className="flex items-center gap-2">
          <div className="p-1 rounded bg-[var(--color-semantic-warning)]/10 text-[var(--color-semantic-warning)]">
            <Zap size={16} />
          </div>
          <div>
            <h2 className="text-sm font-semibold text-[var(--color-text-primary)]">
              Rampas & IA · Horizonte Intradiário
            </h2>
            <p className="text-[10px] text-[var(--color-text-muted)]">
              Bandas Conformal P10/P50/P90, SARIMA Kalman, Eventos OpSDA e Série Histórica
            </p>
          </div>
        </div>

        <div className="flex items-center gap-1 bg-[var(--color-bg-card)] p-1 rounded-lg border border-[var(--color-border)]">
          <button
            onClick={() => setActiveTab('probabilistic')}
            className={`flex items-center gap-1.5 px-3 py-1 rounded text-xs font-medium transition-colors ${
              activeTab === 'probabilistic'
                ? 'bg-[var(--color-semantic-info)] text-white'
                : 'text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)]'
            }`}
          >
            <Eye size={13} />
            Previsões IA & Bandas Quantílicas
          </button>
          <button
            onClick={() => setActiveTab('deltas')}
            className={`flex items-center gap-1.5 px-3 py-1 rounded text-xs font-medium transition-colors ${
              activeTab === 'deltas'
                ? 'bg-[var(--color-semantic-info)] text-white'
                : 'text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)]'
            }`}
          >
            <Activity size={13} />
            Deltas Horários Observados
          </button>
        </div>
      </div>

      {/* Main Body */}
      <div className="flex-1 overflow-hidden flex flex-col">
        {activeTab === 'probabilistic' ? (
          <AnalyticalView activeSubsystem={subsystem} activeHorizon="1h" />
        ) : (
          <ObservedRampsView subsystem={subsystem} />
        )}
      </div>
    </div>
  );
}
