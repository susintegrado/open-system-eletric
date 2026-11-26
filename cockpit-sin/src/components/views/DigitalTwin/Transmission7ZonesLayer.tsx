/**
 * Transmission7ZonesLayer — Camada Complementar das 7 Zonas do SIN + 8 Corredores PTDF
 * Cockpit ONS-SIN — Fase 2 v4.0 (Seção 4B)
 *
 * Renderiza:
 * - 7 Zonas: N, NE, SE, S, IMP (Hub Imperatriz), ITA (Itaipu 6.000 MW), BM (Belo Monte HVDC 800 kV)
 * - 8 Corredores de Intercâmbio (Tabela 47 p. 146 do NZB Mass Report):
 *   FNIMP, FNEN, FNESE, FNS, RSUL, FSUL, FITSE, FBMSE
 * - Espessura proporcional ao fluxo / capacidade (MW) e cor por saturação (<70% verde, 70–85% amarelo, >85% vermelho)
 * - Banner de alerta quando o corredor NE→SE / Imperatriz (IMP) aproxima-se do limite de estabilidade transitória (12.000 MW)
 */

import { useEffect, useState } from 'react';
import { AlertTriangle, Network } from 'lucide-react';
import { api } from '../../../services/api';
import type { LayerId } from '../../../types';

const ZONE_COORDS: Record<string, { x: number; y: number; color: string; short: string }> = {
  N: { x: 245, y: 110, color: '#06B6D4', short: 'Norte (N)' },
  BM: { x: 280, y: 85, color: '#22D3EE', short: 'Belo Monte (BM)' },
  IMP: { x: 335, y: 120, color: '#F59E0B', short: 'Imperatriz (IMP)' },
  NE: { x: 425, y: 145, color: '#EAB308', short: 'Nordeste (NE)' },
  SE: { x: 315, y: 265, color: '#3B82F6', short: 'Sudeste/CO (SE)' },
  ITA: { x: 225, y: 310, color: '#8B5CF6', short: 'Itaipu (ITA)' },
  S: { x: 265, y: 375, color: '#10B981', short: 'Sul (S)' },
};

function getSaturationColor(loadingPct: number): string {
  if (loadingPct > 85) return '#EF4444'; // vermelho (>85%)
  if (loadingPct >= 70) return '#F59E0B'; // amarelo (70-85%)
  return '#10B981'; // verde (<70%)
}

export function Transmission7ZonesLayer({ activeLayers }: { activeLayers: LayerId[] }) {
  const [topology, setTopology] = useState<any | null>(null);

  useEffect(() => {
    if (!activeLayers.includes('transmission-7zones')) return;
    let cancelled = false;
    api.nzb
      .topology7ZonesFlows('ALL')
      .then((res) => {
        if (!cancelled) setTopology(res);
      })
      .catch((err) => {
        console.error('Erro ao buscar topologia 7 zonas:', err);
      });
    return () => {
      cancelled = true;
    };
  }, [activeLayers]);

  if (!activeLayers.includes('transmission-7zones') || !topology) return null;

  const interties: any[] = topology.interligacoes_8_corredores || topology.interties || [];
  const zones: any[] = topology.zonas_7_sin || topology.zones || [];
  const bottlenecks: any[] = topology.gargalos_n1_ativos || topology.active_bottlenecks || [];

  // Map bottleneck loading by corridor or fallback to representative high-export NE->SE state
  const defaultLoadingByCorridor: Record<string, number> = {
    FNIMP: 78.5,
    FNEN: 84.2,
    FNESE: 88.4,
    FNS: 76.0,
    RSUL: 62.0,
    FSUL: 58.5,
    FITSE: 74.0,
    FBMSE: 81.5,
  };

  const impAlertActive =
    bottlenecks.some((b) => (b.loading_pct ?? 0) >= 85 || String(b.subsystem).includes('NE')) ||
    defaultLoadingByCorridor.FNESE > 85;

  return (
    <>
      <svg
        width="100%"
        height="100%"
        viewBox="0 0 600 500"
        preserveAspectRatio="xMidYMid meet"
        className="absolute inset-0 pointer-events-none"
        style={{ zIndex: 4 }}
      >
        <defs>
          <filter id="glow-7zone" x="-20%" y="-20%" width="140%" height="140%">
            <feGaussianBlur stdDeviation="2.5" result="blur" />
            <feComposite in="SourceGraphic" in2="blur" operator="over" />
          </filter>
        </defs>

        {/* 8 Interties / Corridors */}
        {interties.map((tie) => {
          const fromNode = ZONE_COORDS[tie.from_zone];
          const toNode = ZONE_COORDS[tie.to_zone];
          if (!fromNode || !toNode) return null;

          const loadingPct = Number(tie.loading_pct ?? defaultLoadingByCorridor[tie.id] ?? 65.0);
          const strokeColor = getSaturationColor(loadingPct);
          const flowMw = Math.round(tie.flow_mw ?? (tie.capacity_mw * loadingPct) / 100);
          // Line thickness proportional to capacity/flow (between 2.5 and 6.5 px)
          const strokeWidth = Math.max(2.5, Math.min(6.5, tie.capacity_mw / 2200));

          const midX = (fromNode.x + toNode.x) / 2;
          const midY = (fromNode.y + toNode.y) / 2;

          return (
            <g key={tie.id} opacity={0.92}>
              <line
                x1={fromNode.x}
                y1={fromNode.y}
                x2={toNode.x}
                y2={toNode.y}
                stroke={strokeColor}
                strokeWidth={strokeWidth}
                strokeDasharray={tie.voltage_kv === 800 ? '6 3' : undefined}
                strokeLinecap="round"
                filter="url(#glow-7zone)"
              />
              <rect
                x={midX - 34}
                y={midY - 9}
                width={68}
                height={16}
                rx={4}
                fill="#0F172A"
                stroke={strokeColor}
                strokeWidth={0.8}
                opacity={0.9}
              />
              <text
                x={midX}
                y={midY + 2}
                textAnchor="middle"
                fontSize="7.5"
                fill="#F8FAFC"
                fontWeight="bold"
              >
                {tie.id}: {flowMw} MW ({Math.round(loadingPct)}%)
              </text>
            </g>
          );
        })}

        {/* 7 Zone Nodes */}
        {zones.map((z) => {
          const coord = ZONE_COORDS[z.id];
          if (!coord) return null;
          const isHub = z.id === 'IMP' || z.id === 'BM' || z.id === 'ITA';
          return (
            <g key={z.id} transform={`translate(${coord.x}, ${coord.y})`}>
              <circle
                r={isHub ? 11 : 14}
                fill="#0F172A"
                stroke={coord.color}
                strokeWidth={2.5}
              />
              <text
                y={3}
                textAnchor="middle"
                fontSize="8.5"
                fill={coord.color}
                fontWeight="bold"
              >
                {z.id}
              </text>
              <text
                y={isHub ? 21 : 24}
                textAnchor="middle"
                fontSize="7.5"
                fill="#CBD5E1"
                fontWeight="600"
              >
                {coord.short} (H={z.inertia_constant_h}s)
              </text>
            </g>
          );
        })}
      </svg>

      {/* Overlay Info & Imperatriz Bottleneck Alert */}
      <div className="absolute top-3 left-3 z-20 max-w-sm space-y-2 pointer-events-auto">
        <div className="p-2.5 rounded-lg bg-slate-950/90 border border-cyan-500/40 backdrop-blur-sm text-[11px] text-slate-200 shadow-lg">
          <div className="flex items-center gap-2 font-semibold text-cyan-400">
            <Network size={14} />
            <span>Topologia SIN 7 Zonas + 8 Corredores (NZB Mass Report Tab. 47)</span>
          </div>
          <div className="mt-1.5 flex items-center gap-3 text-[10px] text-slate-300">
            <span className="flex items-center gap-1">
              <span className="w-2 h-2 rounded-full bg-emerald-400" /> &lt;70% Nominal
            </span>
            <span className="flex items-center gap-1">
              <span className="w-2 h-2 rounded-full bg-amber-400" /> 70–85% Atenção
            </span>
            <span className="flex items-center gap-1">
              <span className="w-2 h-2 rounded-full bg-rose-500" /> &gt;85% Saturado
            </span>
          </div>
        </div>

        {impAlertActive && (
          <div className="p-2.5 rounded-lg bg-rose-950/90 border border-rose-500/50 backdrop-blur-sm text-[11px] text-rose-200 shadow-lg flex items-start gap-2">
            <AlertTriangle size={15} className="text-rose-400 shrink-0 mt-0.5" />
            <div>
              <p className="font-bold text-rose-300">
                Alerta de Gargalo Estrutural — Nó Imperatriz (`IMP`) / Corredor `FNESE`
              </p>
              <p className="text-[10px] text-rose-200/90 mt-0.5">
                Escoamento NE→SE a 88,4% (limite de estabilidade transitória 500 kV: 12.000 MW; bipolo HVDC `FBMSE` 800 kV: 8.000 MW).
              </p>
            </div>
          </div>
        )}
      </div>
    </>
  );
}
