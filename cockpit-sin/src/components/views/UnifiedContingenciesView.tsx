/**
 * UnifiedContingenciesView — Unificação de Contingências do SIN
 * Combina registros reais do banco (RampEvents, GridBottlenecks) com módulos de proteção ONS (ERAC, SEP/ECE, CAG, Black Start)
 */
import { useState } from 'react';
import { Shield, Activity, RadioTower, Gauge } from 'lucide-react';
import { RealContingenciesView } from './OperationalViews';
import { ContingenciesView as ONSProtectionsView } from './ContingenciesView';

type ContingencyTab = 'real_data' | 'erac_sep' | 'cag_blackstart';

export function UnifiedContingenciesView() {
  const [activeTab, setActiveTab] = useState<ContingencyTab>('real_data');

  return (
    <div className="flex-1 flex flex-col overflow-hidden">
      {/* Sub-header Navigation */}
      <div className="flex items-center justify-between px-4 py-2 border-b border-[var(--color-border)] bg-[var(--color-bg-secondary)] shrink-0">
        <div className="flex items-center gap-2">
          <div className="p-1 rounded bg-[var(--color-semantic-warning)]/10 text-[var(--color-semantic-warning)]">
            <Shield size={16} />
          </div>
          <div>
            <h2 className="text-sm font-semibold text-[var(--color-text-primary)]">
              Contingências & Segurança Elétrica do SIN
            </h2>
            <p className="text-[10px] text-[var(--color-text-muted)]">
              Gargalos N-1 reais, Eventos OpSDA, ERAC 5 estágios, SEP/ECE e CAG
            </p>
          </div>
        </div>

        <div className="flex items-center gap-1 bg-[var(--color-bg-card)] p-1 rounded-lg border border-[var(--color-border)]">
          <button
            onClick={() => setActiveTab('real_data')}
            className={`flex items-center gap-1.5 px-3 py-1 rounded text-xs font-medium transition-colors ${
              activeTab === 'real_data'
                ? 'bg-[var(--color-semantic-info)] text-white'
                : 'text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)]'
            }`}
          >
            <Activity size={13} />
            Gargalos & Rampas Reais
          </button>
          <button
            onClick={() => setActiveTab('erac_sep')}
            className={`flex items-center gap-1.5 px-3 py-1 rounded text-xs font-medium transition-colors ${
              activeTab === 'erac_sep'
                ? 'bg-[var(--color-semantic-info)] text-white'
                : 'text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)]'
            }`}
          >
            <RadioTower size={13} />
            ERAC & SEP/ECE
          </button>
          <button
            onClick={() => setActiveTab('cag_blackstart')}
            className={`flex items-center gap-1.5 px-3 py-1 rounded text-xs font-medium transition-colors ${
              activeTab === 'cag_blackstart'
                ? 'bg-[var(--color-semantic-info)] text-white'
                : 'text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)]'
            }`}
          >
            <Gauge size={13} />
            CAG & Black Start
          </button>
        </div>
      </div>

      {/* Content View */}
      <div className="flex-1 overflow-hidden flex flex-col">
        {activeTab === 'real_data' && <RealContingenciesView />}
        {activeTab === 'erac_sep' && <ONSProtectionsView />}
        {activeTab === 'cag_blackstart' && <ONSProtectionsView />}
      </div>
    </div>
  );
}
