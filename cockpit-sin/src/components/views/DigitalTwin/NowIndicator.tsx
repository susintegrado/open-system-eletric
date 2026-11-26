import type { MapAsset, MapTransmissionLine, MapRampAlert, Subsystem } from '../../../types';

function getLiveModeColor(live: boolean) {
  return live ? 'var(--color-semantic-nominal)' : 'var(--color-text-muted)';
}

function getLiveModeBgClass(live: boolean) {
  return live ? 'bg-[var(--color-semantic-nominal)] animate-pulse' : 'bg-[var(--color-text-muted)]';
}

function getLiveModeText(live: boolean) {
  return live ? 'TEMPO REAL' : 'PAUSADO';
}

export function NowIndicator({ liveMode, filteredAssets, transmissionLines, rampAlerts, activeSubsystem }: { liveMode: boolean; filteredAssets: MapAsset[]; transmissionLines: MapTransmissionLine[]; rampAlerts: MapRampAlert[]; activeSubsystem: Subsystem }) {
  return (
    <div className="absolute bottom-4 left-4 right-4 flex items-center justify-between text-[10px] text-[var(--color-text-muted)] pointer-events-none">
      <span>Assets: {filteredAssets.length} | Linhas: {transmissionLines.length} | Alertas: {rampAlerts.length}</span>
      <span className="flex items-center gap-1" style={{ color: getLiveModeColor(liveMode) }}>
        <span className={getLiveModeBgClass(liveMode)} />
        {getLiveModeText(liveMode)}
      </span>
      <span>Subsistema: {activeSubsystem}</span>
    </div>
  );
}