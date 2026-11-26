import type { MapAsset, Subsystem } from '../../../types';

const ICONS: Record<string, string> = {
  HYDRO: '💧',
  SOLAR: '☀️',
  WIND: '💨',
  BATTERY_FTM: '🔋',
  BATTERY_BTM: '🔋',
} as const;

export function SelectedAssetPanel({ selectedAsset, onClose, onOpenChat, getSubsystemColor }: { selectedAsset: MapAsset; onClose: () => void; onOpenChat: (asset: MapAsset) => void; getSubsystemColor: (sub: Subsystem) => string }) {
  return (
    <div className="absolute top-0 right-0 bottom-0 w-[340px] bg-[var(--color-overlay-panel)] border-l border-[var(--color-border)] shadow-[var(--shadow-slidein)] animate-slide-in-right z-50 flex flex-col">
      <div className="flex items-center justify-between p-3 border-b border-[var(--color-border)]">
        <div className="flex items-center gap-2">
          <div className="w-8 h-8 rounded-full flex items-center justify-center" style={{ backgroundColor: getSubsystemColor(selectedAsset.subsystem) }}>
            <span>{ICONS[selectedAsset.type] || '⚡'}</span>
          </div>
          <div>
            <h3 className="text-sm font-semibold text-[var(--color-text-primary)]">{selectedAsset.name}</h3>
            <p className="text-[10px] text-[var(--color-text-muted)]">{selectedAsset.type} • {selectedAsset.subsystem}</p>
          </div>
        </div>
        <button onClick={onClose} className="p-1 rounded hover:bg-[var(--color-bg-hover)]" aria-label="Fechar">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
        </button>
      </div>
      <div className="flex-1 overflow-y-auto p-4 space-y-4">
        <div className="grid grid-cols-2 gap-3 text-[10px]">
          <div className="bg-[var(--color-bg-secondary)] rounded p-3">
            <p className="text-[var(--color-text-muted)]">Capacidade Instalada</p>
            <p className="font-mono-data text-lg text-[var(--color-text-primary)]">{selectedAsset.capacity_mw} MW</p>
          </div>
          <div className="bg-[var(--color-bg-secondary)] rounded p-3">
            <p className="text-[var(--color-text-muted)]">Geração Atual</p>
            <p className="font-mono-data text-lg text-[var(--color-text-primary)]">{selectedAsset.current_generation_mw} MW</p>
          </div>
          <div className="bg-[var(--color-bg-secondary)] rounded p-3">
            <p className="text-[var(--color-text-muted)]">P10 / P50 / P90</p>
            <p className="font-mono-data text-sm text-[var(--color-text-primary)]">{selectedAsset.p10_mw} / {selectedAsset.p50_mw} / {selectedAsset.p90_mw} MW</p>
          </div>
          <div className="bg-[var(--color-bg-secondary)] rounded p-3">
            <p className="text-[var(--color-text-muted)]">Risco de Rampa</p>
            <p className="font-mono-data text-sm" style={{ color: 'var(--color-semantic-' + selectedAsset.ramp_risk.toLowerCase() + ')' }}>{selectedAsset.ramp_risk}</p>
          </div>
          <div className="bg-[var(--color-bg-secondary)] rounded p-3">
            <p className="text-[var(--color-text-muted)]">Status</p>
            <p className="font-mono-data text-sm text-[var(--color-semantic-nominal)]">{selectedAsset.status}</p>
          </div>
          <div className="bg-[var(--color-bg-secondary)] rounded p-3">
            <p className="text-[var(--color-text-muted)]">Coordenadas</p>
            <p className="font-mono-data text-sm text-[var(--color-text-primary)]">{selectedAsset.lon.toFixed(3)}, {selectedAsset.lat.toFixed(3)}</p>
          </div>
        </div>

        <div className="flex gap-2 pt-2 border-t border-[var(--color-border)]">
          <button onClick={() => onOpenChat(selectedAsset)} className="flex-1 flex items-center justify-center gap-2 px-3 py-2 bg-[var(--color-semantic-info)]/10 text-[var(--color-semantic-info)] border border-[var(--color-semantic-info)]/30 rounded-lg text-sm font-medium hover:bg-[var(--color-semantic-info)]/20 hover:border-[var(--color-semantic-info)]/50 transition-colors-fast">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>
            Discutir com Hermes
          </button>
          <button className="flex-1 flex items-center justify-center gap-2 px-3 py-2 bg-[var(--color-bg-card)] text-[var(--color-text-secondary)] border border-[var(--color-border)] rounded-lg text-sm font-medium hover:bg-[var(--color-bg-hover)] transition-colors-fast">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><line x1="18" y1="20" x2="18" y2="10"/><line x1="12" y1="20" x2="12" y2="4"/><line x1="6" y1="20" x2="6" y2="16"/></svg>
            Análise Detalhada
          </button>
        </div>
      </div>
    </div>
  );
}