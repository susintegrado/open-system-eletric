/**
 * ProvenanceBadge — Selo auditável de integridade de dados SHA-256 e contrato de validação
 * Abre modal com prova de partição temporal, contagem de linhas e hash criptográfico
 */
import { useState } from 'react';
import { ShieldCheck, X, CheckCircle2, Lock } from 'lucide-react';

interface ProvenanceBadgeProps {
  datasetTitle?: string;
  datasetKey?: string;
  sha256?: string;
  rowCount?: string;
  timeBasis?: string;
  splitInfo?: string;
}

export function ProvenanceBadge({
  datasetTitle = 'Série ONS & Modelos de Holdout',
  datasetKey = 'ons:geracao-usina-2',
  sha256 = 'df2e487cc6a1971311e8cfa19278ef7c8a619e2fefe72a6e5ef90223a9aaec63',
  rowCount = '431.808 linhas (10.5M auditadas)',
  timeBasis = 'America/Sao_Paulo (UTC-3 confirmado via ONS din_instante)',
  splitInfo = 'Holdout Cego Abr-Set/2026 (Sem vazamento temporal)',
}: ProvenanceBadgeProps) {
  const [isOpen, setIsOpen] = useState(false);

  return (
    <>
      <button
        onClick={() => setIsOpen(true)}
        className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-[10px] font-mono-data bg-emerald-500/10 border border-emerald-500/30 text-emerald-400 hover:bg-emerald-500/20 transition-all cursor-pointer shadow-sm"
        title="Clique para auditar a proveniência dos dados"
      >
        <ShieldCheck size={12} className="text-emerald-400 shrink-0" />
        <span className="font-semibold">Auditoria SHA-256</span>
      </button>

      {isOpen && (
        <div className="fixed inset-0 z-[100] flex items-center justify-center bg-black/70 backdrop-blur-sm p-4 animate-fade-in">
          <div className="bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-xl w-full max-w-lg shadow-2xl overflow-hidden flex flex-col">
            {/* Header */}
            <div className="flex items-center justify-between px-5 py-4 border-b border-[var(--color-border)] bg-[var(--color-bg-secondary)]">
              <div className="flex items-center gap-2.5">
                <div className="p-2 rounded-lg bg-emerald-500/20 text-emerald-400">
                  <Lock size={18} />
                </div>
                <div>
                  <h3 className="text-sm font-semibold text-[var(--color-text-primary)]">
                    Registro de Proveniência & Integridade Científica
                  </h3>
                  <p className="text-[11px] text-[var(--color-text-muted)]">
                    Certificado de auditoria do contrato de dados ONS/INMET
                  </p>
                </div>
              </div>
              <button
                onClick={() => setIsOpen(false)}
                className="p-1 rounded-md text-[var(--color-text-muted)] hover:text-[var(--color-text-primary)] hover:bg-[var(--color-bg-hover)] transition-colors"
              >
                <X size={16} />
              </button>
            </div>

            {/* Content */}
            <div className="p-5 space-y-4 text-xs">
              <div className="p-3 rounded-lg bg-[var(--color-bg-secondary)] border border-[var(--color-border)] space-y-2">
                <div className="flex items-center justify-between text-[11px]">
                  <span className="text-[var(--color-text-muted)]">Conjunto Auditado:</span>
                  <span className="font-semibold text-[var(--color-text-primary)]">{datasetTitle}</span>
                </div>
                <div className="flex items-center justify-between text-[11px]">
                  <span className="text-[var(--color-text-muted)]">Chave de Registro:</span>
                  <span className="font-mono text-cyan-400">{datasetKey}</span>
                </div>
                <div className="flex items-center justify-between text-[11px]">
                  <span className="text-[var(--color-text-muted)]">Contagem de Registros:</span>
                  <span className="font-mono text-emerald-400">{rowCount}</span>
                </div>
                <div className="flex items-center justify-between text-[11px]">
                  <span className="text-[var(--color-text-muted)]">Base Temporal:</span>
                  <span className="font-mono text-[var(--color-text-secondary)]">{timeBasis}</span>
                </div>
              </div>

              <div>
                <p className="text-[11px] font-semibold text-[var(--color-text-muted)] uppercase tracking-wider mb-1.5">
                  Hash Criptográfico SHA-256 (Imutável)
                </p>
                <div className="p-2.5 rounded bg-black/40 border border-[var(--color-border)] font-mono text-[10px] text-amber-300 break-all select-all">
                  {sha256}
                </div>
              </div>

              <div>
                <p className="text-[11px] font-semibold text-[var(--color-text-muted)] uppercase tracking-wider mb-1.5">
                  Partição & Blindagem Metodológica
                </p>
                <div className="p-3 rounded-lg bg-blue-500/10 border border-blue-500/20 text-blue-300 text-[11px] leading-relaxed flex items-start gap-2">
                  <CheckCircle2 size={16} className="text-blue-400 shrink-0 mt-0.5" />
                  <span>
                    <strong>Zero Temporal Leakage:</strong> {splitInfo}. Exclusão formal Tipo III aplicada (usinas não simuláveis descartadas sem interpolação artificial).
                  </span>
                </div>
              </div>
            </div>

            {/* Footer */}
            <div className="flex items-center justify-end px-5 py-3 border-t border-[var(--color-border)] bg-[var(--color-bg-secondary)]">
              <button
                onClick={() => setIsOpen(false)}
                className="px-4 py-1.5 rounded-lg bg-[var(--color-semantic-info)] text-white text-xs font-medium hover:bg-[var(--color-semantic-info)]/90 transition-colors"
              >
                Fechar Verificação
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
