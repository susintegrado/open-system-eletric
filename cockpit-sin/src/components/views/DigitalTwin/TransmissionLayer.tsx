import type { MapTransmissionLine, LayerId } from '../../../types';

function getTransmissionLineStyle(line: MapTransmissionLine) {
  const substationPos: Record<string, [number, number]> = {
    'SE_FURNAS': [200, 180],
    'SE_RIBEIRAO_PRETO': [260, 200],
    'SE_ITAIPU': [160, 200],
    'SE_JUPIA': [240, 170],
    'SE_ARARAQUARA': [280, 190],
    'SE_XINGO': [300, 120],
    'SE_PETROLINA': [340, 140],
    'SE_SOBRADINHO': [320, 100],
    'SE_SALTO_SANTIAGO': [220, 340],
    'SE_IGUACU': [260, 360],
    'SE_TELES_PIRES': [380, 100],
    'SE_TUCURUI': [420, 120],
  };
  const fromPos = substationPos[line.from] || [300, 250];
  const toPos = substationPos[line.to] || [300, 250];
  const loadingColor = line.loading_pct > 90 ? '#EF4444' : line.loading_pct > 80 ? '#F59E0B' : '#10B981';
  return { fromPos, toPos, loadingColor };
}

export function TransmissionLayer({ transmissionLines, activeLayers }: { transmissionLines: MapTransmissionLine[]; activeLayers: LayerId[] }) {
  if (!activeLayers.includes('transmission') || transmissionLines.length === 0) return null;

  return (
    <svg width="100%" height="100%" viewBox="0 0 600 500" preserveAspectRatio="xMidYMid meet" className="absolute inset-0 pointer-events-none">
      {transmissionLines.map((line) => {
        const { fromPos, toPos, loadingColor } = getTransmissionLineStyle(line);
        return (
          <g key={line.id} stroke={loadingColor} strokeWidth={line.voltage_kv >= 500 ? 3 : 2} opacity={0.8}>
            <line
              x1={fromPos[0]}
              y1={fromPos[1]}
              x2={toPos[0]}
              y2={toPos[1]}
              strokeLinecap="round"
            />
            <text
              x={(fromPos[0] + toPos[0]) / 2}
              y={(fromPos[1] + toPos[1]) / 2}
              textAnchor="middle"
              fontSize="8"
              fill={loadingColor}
              fontWeight="bold"
            >
              {line.loading_pct}%
            </text>
          </g>
        );
      })}
    </svg>
  );
}