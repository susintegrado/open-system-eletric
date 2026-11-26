import { AlertTriangle } from 'lucide-react';
import type { MapRampAlert, MapAsset, LayerId } from '../../../types';

function getAssetScreenPos(asset: MapAsset) {
  const x = ((asset.lon + 52) / 44) * 100;
  const y = ((asset.lat + 14) / 40) * 100;
  return {
    clampedX: Math.max(2, Math.min(98, x)),
    clampedY: Math.max(2, Math.min(98, y)),
  };
}

function getRampAlertColorStyle(severity: string) {
  if (severity === 'CRITICAL') return 'var(--color-semantic-critical)';
  if (severity === 'WARNING') return 'var(--color-semantic-warning)';
  return 'var(--color-semantic-nominal)';
}

export function RampAlertsLayer({ rampAlerts, assets, activeLayers }: { rampAlerts: MapRampAlert[]; assets: MapAsset[]; activeLayers: LayerId[] }) {
  if (!activeLayers.includes('ramp-alerts') || rampAlerts.length === 0) return null;

  return (
    <div className="absolute inset-0 pointer-events-none">
      {rampAlerts.map((alert) => {
        const asset = assets.find(a => a.id === alert.asset_id);
        if (!asset) return null;
        const color = getRampAlertColorStyle(alert.severity);
        const { clampedX, clampedY } = getAssetScreenPos(asset);
        return (
          <div key={alert.id} className="absolute flex flex-col items-center animate-pulse" style={{ left: clampedX + '%', top: clampedY + '%', transform: 'translate(-50%, -50%)' }}>
            <div className="w-6 h-6 rounded-full flex items-center justify-center border-2 animate-ring" style={{ backgroundColor: 'transparent', borderColor: color, boxShadow: '0 0 8px ' + color }}>
              <AlertTriangle size={10} style={{ color }} />
            </div>
            <span className="text-[7px] font-mono-data px-1 rounded mt-0.5 whitespace-nowrap" style={{ backgroundColor: color, color: 'white' }}>
              {alert.ramp_mw > 0 ? '▲' : '▼'} {Math.abs(Math.round(alert.ramp_mw))}MW
            </span>
          </div>
        );
      })}
    </div>
  );
}