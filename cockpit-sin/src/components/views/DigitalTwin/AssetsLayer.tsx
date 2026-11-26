import type { MapAsset, LayerId, Subsystem } from '../../../types';

const ASSET_ICONS: Record<string, string> = {
  HYDRO: '💧',
  SOLAR: '☀️',
  WIND: '💨',
  BATTERY_FTM: '🔋',
  BATTERY_BTM: '🔋',
} as const;

interface AssetsLayerProps {
  assets: MapAsset[];
  filteredAssets: MapAsset[];
  selectedAsset: MapAsset | null;
  onSelectAsset: (asset: MapAsset) => void;
  activeLayers: LayerId[];
  getSubsystemColor: (sub: Subsystem) => string;
}

function getAssetScreenPos(asset: MapAsset) {
  const x = ((asset.lon + 52) / 44) * 100;
  const y = ((asset.lat + 14) / 40) * 100;
  return {
    clampedX: Math.max(2, Math.min(98, x)),
    clampedY: Math.max(2, Math.min(98, y)),
  };
}

function getAssetBg(asset: MapAsset, getSubsystemColor: (sub: Subsystem) => string) {
  return asset.status === 'OPERATIONAL' ? getSubsystemColor(asset.subsystem) : 'var(--color-text-muted)';
}

function getAssetShadow(asset: MapAsset) {
  if (asset.ramp_risk === 'CRITICAL') return '0 0 12px var(--color-semantic-critical)';
  if (asset.ramp_risk === 'WARNING') return '0 0 12px var(--color-semantic-warning)';
  return 'none';
}

export function AssetsLayer({ filteredAssets, selectedAsset, onSelectAsset, activeLayers, getSubsystemColor }: AssetsLayerProps) {
  if (!activeLayers.includes('assets') || filteredAssets.length === 0) return null;

  return (
    <div className="absolute inset-0 pointer-events-none">
      {filteredAssets.map((asset) => {
        const Icon = ASSET_ICONS[asset.type];
        const color = getSubsystemColor(asset.subsystem);
        const { clampedX, clampedY } = getAssetScreenPos(asset);
        const isSelected = selectedAsset?.id === asset.id;
        return (
          <div
            key={asset.id}
            className={'absolute flex flex-col items-center transition-all ' + (isSelected ? 'scale-125 z-10' : '')}
            style={{ left: clampedX + '%', top: clampedY + '%', transform: 'translate(-50%, -50%)' }}
            onClick={() => onSelectAsset(asset)}
          >
            <div
              className={'w-7 h-7 rounded-full flex items-center justify-center border-2 shadow-lg cursor-pointer ' + (isSelected ? 'ring-2 ring-[var(--color-semantic-info)]' : '')}
              style={{
                backgroundColor: getAssetBg(asset, getSubsystemColor),
                borderColor: color,
                boxShadow: getAssetShadow(asset),
              }}
            >
              <span style={{ fontSize: 11 }}>{Icon}</span>
            </div>
            <span className="text-[8px] font-mono-data text-[var(--color-text-primary)] bg-[var(--color-bg-primary)]/90 px-1 rounded mt-0.5 whitespace-nowrap shadow-sm">
              {asset.name}
            </span>
          </div>
        );
      })}
    </div>
  );
}