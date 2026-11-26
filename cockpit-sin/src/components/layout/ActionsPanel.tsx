/**
 * ActionsPanel — Gaveta lateral com as 48 recomendações de despacho LP HiGHS
 * Cockpit ONS-SIN
 */
import { useEffect, useState } from 'react';
import { CheckCircle2, Clock, DollarSign, BatteryCharging, ArrowDownRight, RefreshCw } from 'lucide-react';
import { api } from '../../services/api';
import type { Recommendation } from '../../services/api';

export function ActionsPanel() {
  const [recommendations, setRecommendations] = useState<Recommendation[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [approvedIds, setApprovedIds] = useState<Set<string>>(new Set());

  const fetchRecommendations = async () => {
    try {
      setLoading(true);
      setError(null);
      const res = await api.recommendations.list({ limit: 48 });
      setRecommendations(res || []);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Falha ao carregar recomendações');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void fetchRecommendations();
  }, []);

  const handleApprove = (id: string) => {
    setApprovedIds((prev) => new Set(prev).add(id));
  };

  const formatCurrency = (val?: number) => {
    if (!val) return 'R$ 0';
    return new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL', maximumFractionDigits: 0 }).format(val);
  };

  return (
    <div className="flex flex-col h-full overflow-hidden p-4 gap-3">
      <div className="flex items-center justify-between">
        <div>
          <h3 className="text-sm font-semibold text-[var(--color-text-primary)]">
            Despachos Otimizados (LP HiGHS)
          </h3>
          <p className="text-[11px] text-[var(--color-text-muted)]">
            48 recomendações para mitigação de rampa e alívio de PLD
          </p>
        </div>
        <button
          onClick={fetchRecommendations}
          disabled={loading}
          className="p-1.5 rounded hover:bg-[var(--color-bg-hover)] text-[var(--color-text-muted)] hover:text-[var(--color-text-primary)] transition-colors"
          title="Atualizar"
        >
          <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
        </button>
      </div>

      {loading ? (
        <div className="flex items-center justify-center flex-1 text-xs text-[var(--color-text-muted)]">
          Consultando recomendações...
        </div>
      ) : error ? (
        <div className="p-3 rounded bg-[var(--color-semantic-critical)]/10 text-[var(--color-semantic-critical)] text-xs">
          {error}
        </div>
      ) : recommendations.length === 0 ? (
        <div className="flex items-center justify-center flex-1 text-xs text-[var(--color-text-muted)]">
          Nenhuma recomendação pendente.
        </div>
      ) : (
        <div className="flex-1 overflow-y-auto space-y-2 pr-1">
          {recommendations.map((rec) => {
            const isApproved = approvedIds.has(rec.id);
            const isBess = rec.asset_type === 'BESS' || rec.action.includes('CHARGE');
            return (
              <div
                key={rec.id}
                className="p-3 rounded-lg border border-[var(--color-border)] bg-[var(--color-bg-secondary)] flex flex-col gap-2 hover:border-[var(--color-border-strong)] transition-all"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="p-1.5 rounded-md bg-[var(--color-bg-card)] text-[var(--color-semantic-info)]">
                      {isBess ? <BatteryCharging size={16} /> : <ArrowDownRight size={16} />}
                    </span>
                    <div>
                      <p className="text-xs font-semibold text-[var(--color-text-primary)]">
                        {rec.asset_name || rec.asset_id}
                      </p>
                      <p className="text-[10px] text-[var(--color-text-muted)] font-mono">
                        {rec.action} · {rec.mw} MW
                      </p>
                    </div>
                  </div>
                  <span
                    className={`text-[9px] font-bold px-1.5 py-0.5 rounded uppercase ${
                      isApproved
                        ? 'bg-[var(--color-semantic-nominal)]/20 text-[var(--color-semantic-nominal)]'
                        : 'bg-[var(--color-semantic-warning)]/20 text-[var(--color-semantic-warning)]'
                    }`}
                  >
                    {isApproved ? 'Aprovado' : 'Pendente'}
                  </span>
                </div>

                <div className="grid grid-cols-2 gap-2 text-[10px] bg-[var(--color-bg-card)] p-2 rounded border border-[var(--color-border)]">
                  <div className="flex items-center gap-1.5 text-[var(--color-text-secondary)]">
                    <Clock size={12} className="text-[var(--color-text-muted)]" />
                    <span>Tempo: {rec.response_time_min} min</span>
                  </div>
                  <div className="flex items-center gap-1.5 text-[var(--color-text-secondary)]">
                    <DollarSign size={12} className="text-emerald-400" />
                    <span>Custo: {formatCurrency(rec.cost_estimate)}</span>
                  </div>
                </div>

                {!isApproved ? (
                  <button
                    onClick={() => handleApprove(rec.id)}
                    className="w-full mt-1 py-1.5 px-3 rounded bg-[var(--color-semantic-info)] hover:bg-[var(--color-semantic-info)]/90 text-white text-xs font-medium flex items-center justify-center gap-1.5 transition-colors"
                  >
                    <CheckCircle2 size={13} />
                    Aprovar Ação Operacional
                  </button>
                ) : (
                  <div className="w-full mt-1 py-1 px-3 rounded bg-[var(--color-semantic-nominal)]/10 text-[var(--color-semantic-nominal)] text-[10px] font-medium flex items-center justify-center gap-1">
                    <CheckCircle2 size={12} />
                    Despacho transmitido à sala de controle
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
