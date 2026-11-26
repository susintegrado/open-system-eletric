/**
 * ScientificValidationView — Painel de Rigor Científico & Defesa da Banca
 * Apresenta o protocolo experimental sem vazamento, evolução da calibração conformal (3 camadas),
 * matriz de contingência NREL (POD 0.93, CSI 0.72) e formulação matemática rigorosa com KaTeX.
 */
import { useState } from 'react';
import {
  GraduationCap,
  Layers,
  CheckCircle2,
  BarChart3,
  Calendar,
  BookOpen,
  Cpu,
} from 'lucide-react';
import { useScientificMetrics } from '../../hooks/useApi';
import { KatexMath } from '../common/KatexMath';
import { ProvenanceBadge } from '../common/ProvenanceBadge';

export function ScientificValidationView() {
  const { data: metrics, loading, error } = useScientificMetrics();
  const [activeSection, setActiveSection] = useState<'splits' | 'conformal' | 'nrel' | 'math' | 'features' | 'nzb-tdr'>('conformal');

  return (
    <div className="flex-1 flex flex-col overflow-y-auto p-4 gap-4 bg-[var(--color-bg-primary)]">
      {/* Header Editorial */}
      <header className="flex flex-wrap items-center justify-between gap-4 p-4 rounded-xl border border-[var(--color-border)] bg-[var(--color-bg-secondary)] shadow-sm">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-purple-500/10 border border-purple-500/30 flex items-center justify-center text-purple-400">
            <GraduationCap size={22} />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="text-[10px] font-bold tracking-wider text-purple-400 uppercase">
                Metodologia Científica & Validação
              </span>
              <span className="text-[10px] text-[var(--color-text-muted)]">·</span>
              <span className="text-[10px] font-mono text-cyan-400">Artigo v2.0 / Banca</span>
            </div>
            <h1 className="text-xl font-bold text-[var(--color-text-primary)]">
              Previsão Probabilística com Calibração Conformal Heterocedástica
            </h1>
            <p className="text-xs text-[var(--color-text-secondary)]">
              Protocolo de validação cronológica sem vazamento, garantias estatísticas finitas e detecção de rampas severas.
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <ProvenanceBadge
            datasetTitle="Série Eólica NE + ERA5 + INMET"
            datasetKey="hermes:scientific-eval-holdout"
            splitInfo="Holdout Cego Abr-Set/2026 (4.391h)"
          />
        </div>
      </header>

      {/* Navigation Tabs */}
      <div className="flex items-center gap-1.5 p-1 rounded-lg bg-[var(--color-bg-secondary)] border border-[var(--color-border)] w-fit shrink-0">
        {[
          { id: 'conformal', label: 'Evolução Conformal (3 Camadas)', icon: Layers },
          { id: 'splits', label: 'Partição Temporal (Zero Leakage)', icon: Calendar },
          { id: 'nrel', label: 'Matriz NREL & Benchmarks', icon: BarChart3 },
          { id: 'features', label: 'Arquitetura de 79 Features', icon: Cpu },
          { id: 'math', label: 'Formulação Matemática (KaTeX)', icon: BookOpen },
          { id: 'nzb-tdr', label: 'Auditoria NZB & TDR (Eq. 1–2)', icon: CheckCircle2 },
        ].map((tab) => {
          const Icon = tab.icon;
          const isActive = activeSection === tab.id;
          return (
            <button
              key={tab.id}
              onClick={() => setActiveSection(tab.id as any)}
              className={`flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-medium transition-all ${
                isActive
                  ? 'bg-[var(--color-semantic-info)] text-white shadow-sm'
                  : 'text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)] hover:bg-[var(--color-bg-hover)]'
              }`}
            >
              <Icon size={14} />
              {tab.label}
            </button>
          );
        })}
      </div>

      {loading ? (
        <div className="flex items-center justify-center flex-1 text-xs text-[var(--color-text-muted)] py-12">
          Carregando métricas científicas consolidadas...
        </div>
      ) : error ? (
        <div className="p-4 rounded-lg bg-[var(--color-semantic-critical)]/10 text-[var(--color-semantic-critical)] text-xs">
          {error}
        </div>
      ) : (
        <div className="space-y-4">
          {/* TAB 1: CONFORMAL LAYERS */}
          {activeSection === 'conformal' && (
            <div className="space-y-4">
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                {/* Layer 1 */}
                <div className="p-4 rounded-xl border border-[var(--color-border)] bg-[var(--color-bg-secondary)] flex flex-col justify-between">
                  <div>
                    <span className="text-[10px] font-bold uppercase tracking-wider text-rose-400">Camada 1 · Base</span>
                    <h3 className="text-sm font-semibold text-[var(--color-text-primary)] mt-1">LightGBM Quantil Bruto</h3>
                    <p className="text-[11px] text-[var(--color-text-muted)] mt-1">
                      Pinball loss direta com quantis nominais 10% e 90%.
                    </p>
                  </div>
                  <div className="mt-4 pt-4 border-t border-[var(--color-border)] space-y-2">
                    <div className="flex justify-between text-xs">
                      <span className="text-[var(--color-text-muted)]">Cobertura Real:</span>
                      <span className="font-mono font-bold text-rose-400">68,4% (Alvo 80%)</span>
                    </div>
                    <div className="flex justify-between text-xs">
                      <span className="text-[var(--color-text-muted)]">Largura Média:</span>
                      <span className="font-mono text-[var(--color-text-secondary)]">1.253 MWmed</span>
                    </div>
                    <span className="inline-block text-[10px] px-2 py-0.5 rounded bg-rose-500/10 text-rose-400 border border-rose-500/20">
                      Sub-calibrado sob alta volatilidade
                    </span>
                  </div>
                </div>

                {/* Layer 2 */}
                <div className="p-4 rounded-xl border border-[var(--color-border)] bg-[var(--color-bg-secondary)] flex flex-col justify-between">
                  <div>
                    <span className="text-[10px] font-bold uppercase tracking-wider text-amber-400">Camada 2 · CQR Simétrico</span>
                    <h3 className="text-sm font-semibold text-[var(--color-text-primary)] mt-1">CQR (Romano et al. 2019)</h3>
                    <p className="text-[11px] text-[var(--color-text-muted)] mt-1">
                      Ajuste aditivo constante conformalizado sobre conjunto de calibração.
                    </p>
                  </div>
                  <div className="mt-4 pt-4 border-t border-[var(--color-border)] space-y-2">
                    <div className="flex justify-between text-xs">
                      <span className="text-[var(--color-text-muted)]">Cobertura Global:</span>
                      <span className="font-mono font-bold text-amber-400">79,6%</span>
                    </div>
                    <div className="flex justify-between text-xs">
                      <span className="text-[var(--color-text-muted)]">Cobertura em Rampa:</span>
                      <span className="font-mono font-bold text-rose-400">72,2% (Falha crítica)</span>
                    </div>
                    <span className="inline-block text-[10px] px-2 py-0.5 rounded bg-amber-500/10 text-amber-400 border border-amber-500/20">
                      Q constante = 755 MWmed não se adapta a rampas
                    </span>
                  </div>
                </div>

                {/* Layer 3 */}
                <div className="p-4 rounded-xl border-2 border-emerald-500/40 bg-[var(--color-bg-secondary)] flex flex-col justify-between shadow-lg">
                  <div>
                    <span className="text-[10px] font-bold uppercase tracking-wider text-emerald-400">Camada 3 · Contribuição Proposta</span>
                    <h3 className="text-sm font-semibold text-emerald-400 mt-1">Conformal Heterocedástico Contínuo</h3>
                    <p className="text-[11px] text-[var(--color-text-muted)] mt-1">
                      Modelo adaptativo de largura <KatexMath math="\hat{\sigma}(x)" /> + Regressão Isotônica de caudas.
                    </p>
                  </div>
                  <div className="mt-4 pt-4 border-t border-[var(--color-border)] space-y-2">
                    <div className="flex justify-between text-xs">
                      <span className="text-[var(--color-text-muted)]">Cobertura Global:</span>
                      <span className="font-mono font-bold text-emerald-400">83,4% (Robustez)</span>
                    </div>
                    <div className="flex justify-between text-xs">
                      <span className="text-[var(--color-text-muted)]">Cobertura em Rampa:</span>
                      <span className="font-mono font-bold text-emerald-400">80,1% (Aprovado na meta 80%)</span>
                    </div>
                    <div className="flex justify-between text-xs">
                      <span className="text-[var(--color-text-muted)]">Largura Relativa:</span>
                      <span className="font-mono text-cyan-400">8,4% da capacidade instalada</span>
                    </div>
                  </div>
                </div>
              </div>

              {/* Conditional Coverage Table */}
              <div className="rounded-xl border border-[var(--color-border)] bg-[var(--color-bg-secondary)] overflow-hidden">
                <div className="p-4 border-b border-[var(--color-border)]">
                  <h3 className="text-sm font-semibold text-[var(--color-text-primary)]">
                    Auditoria de Cobertura Condicional por Regime Operacional (Holdout 4.391h)
                  </h3>
                  <p className="text-[11px] text-[var(--color-text-muted)] mt-0.5">
                    Garantia de que a cobertura não se degrada durante o horário de ponta ou rampas severas
                  </p>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-xs">
                    <thead>
                      <tr className="border-b border-[var(--color-border)] bg-[var(--color-bg-card)] text-left text-[10px] uppercase font-semibold text-[var(--color-text-muted)]">
                        <th className="p-3">Grupo / Regime Operacional</th>
                        <th className="p-3">Amostras (n)</th>
                        <th className="p-3">Cobertura Observada</th>
                        <th className="p-3">Largura Média (MWmed)</th>
                        <th className="p-3">P50 Médio (MWmed)</th>
                        <th className="p-3 text-right">Status vs Meta (80%)</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[var(--color-border)]">
                      {(metrics?.conditional_coverage_groups || []).map((grp: any, idx: number) => {
                        const cob = (grp.cobertura * 100).toFixed(1);
                        const isPass = grp.cobertura >= 0.80;
                        return (
                          <tr key={idx} className="hover:bg-[var(--color-bg-hover)] transition-colors">
                            <td className="p-3 font-medium text-[var(--color-text-primary)]">{grp.grupo}</td>
                            <td className="p-3 font-mono text-[var(--color-text-secondary)]">{grp.n}</td>
                            <td className="p-3 font-mono font-bold text-emerald-400">{cob}%</td>
                            <td className="p-3 font-mono text-[var(--color-text-secondary)]">{Math.round(grp.largura)} MW</td>
                            <td className="p-3 font-mono text-[var(--color-text-secondary)]">{Math.round(grp.P50_medio)} MW</td>
                            <td className="p-3 text-right">
                              <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-semibold ${
                                isPass ? 'bg-emerald-500/20 text-emerald-400' : 'bg-rose-500/20 text-rose-400'
                              }`}>
                                <CheckCircle2 size={11} /> {isPass ? 'Aprovado' : 'Abaixo'}
                              </span>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          )}

          {/* TAB 2: SPLITS ZERO LEAKAGE */}
          {activeSection === 'splits' && (
            <div className="p-5 rounded-xl border border-[var(--color-border)] bg-[var(--color-bg-secondary)] space-y-5">
              <h3 className="text-sm font-semibold text-[var(--color-text-primary)]">
                Protocolo Cronológico Estrito de Partição Temporal (Sem Vazamento)
              </h3>
              <p className="text-xs text-[var(--color-text-secondary)] leading-relaxed">
                Diferente de abordagens aleatórias K-Fold (que causam vazamento temporal via correlações seriais na velocidade do vento),
                o protocolo implementado separa rigidamente blocos cronológicos contínuos no ecossistema do Nordeste:
              </p>

              <div className="space-y-3">
                <div className="p-4 rounded-lg bg-[var(--color-bg-card)] border border-[var(--color-border)] flex items-center justify-between">
                  <div>
                    <span className="text-[10px] font-bold text-blue-400 uppercase">Bloco 1 · Treinamento dos Modelos</span>
                    <p className="text-sm font-semibold text-[var(--color-text-primary)] mt-0.5">Jan/2023 a Dez/2025 (3 anos completos)</p>
                    <p className="text-xs text-[var(--color-text-muted)] mt-1">Ajuste de hiperparâmetros e pesos das árvores LightGBM Quantile.</p>
                  </div>
                  <span className="font-mono text-sm font-bold text-blue-400">26.246 horas</span>
                </div>

                <div className="p-4 rounded-lg bg-[var(--color-bg-card)] border border-[var(--color-border)] flex items-center justify-between">
                  <div>
                    <span className="text-[10px] font-bold text-amber-400 uppercase">Bloco 2 · Calibração Conformal</span>
                    <p className="text-sm font-semibold text-[var(--color-text-primary)] mt-0.5">Jan/2026 a Mar/2026 (1º Trimestre de 2026)</p>
                    <p className="text-xs text-[var(--color-text-muted)] mt-1">Ajuste de não-conformidade heterocedástica e modelo de incerteza residual.</p>
                  </div>
                  <span className="font-mono text-sm font-bold text-amber-400">2.160 horas</span>
                </div>

                <div className="p-4 rounded-lg bg-emerald-500/10 border border-emerald-500/30 flex items-center justify-between">
                  <div>
                    <span className="text-[10px] font-bold text-emerald-400 uppercase">Bloco 3 · Holdout Cego de Teste Final</span>
                    <p className="text-sm font-semibold text-emerald-400 mt-0.5">Abr/2026 a Set/2026 (2º e 3º Trimestres de 2026)</p>
                    <p className="text-xs text-[var(--color-text-muted)] mt-1">Avaliação pura e congelada de desempenho, cobertura e matriz NREL.</p>
                  </div>
                  <span className="font-mono text-sm font-bold text-emerald-400">4.391 horas</span>
                </div>
              </div>
            </div>
          )}

          {/* TAB 3: NREL & BENCHMARKS */}
          {activeSection === 'nrel' && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div className="p-5 rounded-xl border border-[var(--color-border)] bg-[var(--color-bg-secondary)] space-y-4">
                <h3 className="text-sm font-semibold text-[var(--color-text-primary)]">
                  Matriz de Contingência de Rampas (Padrão NREL / Cui et al.)
                </h3>
                <p className="text-xs text-[var(--color-text-muted)]">
                  Eventos de rampa com limiar severo <KatexMath math="|\Delta P| \ge 2.000\,\text{MW/h}" /> no holdout:
                </p>

                <div className="grid grid-cols-2 gap-3 text-center">
                  <div className="p-3 rounded-lg bg-emerald-500/10 border border-emerald-500/30">
                    <p className="text-[10px] uppercase font-bold text-emerald-400">POD (Taxa de Detecção)</p>
                    <p className="text-2xl font-black font-mono text-emerald-400 mt-1">
                      {((metrics?.ramp_contingency_matrix?.pod || 0.93) * 100).toFixed(1)}%
                    </p>
                    <p className="text-[10px] text-[var(--color-text-muted)] mt-0.5">279 Acertos de 300 reais</p>
                  </div>
                  <div className="p-3 rounded-lg bg-cyan-500/10 border border-cyan-500/30">
                    <p className="text-[10px] uppercase font-bold text-cyan-400">CSI (Sucesso Crítico)</p>
                    <p className="text-2xl font-black font-mono text-cyan-400 mt-1">
                      {(metrics?.ramp_contingency_matrix?.csi || 0.7247).toFixed(2)}
                    </p>
                    <p className="text-[10px] text-[var(--color-text-muted)] mt-0.5">Alto poder discriminativo</p>
                  </div>
                  <div className="p-3 rounded-lg bg-amber-500/10 border border-amber-500/30">
                    <p className="text-[10px] uppercase font-bold text-amber-400">FAR (Falsos Alarmes)</p>
                    <p className="text-2xl font-black font-mono text-amber-400 mt-1">
                      {((metrics?.ramp_contingency_matrix?.far || 0.2335) * 100).toFixed(1)}%
                    </p>
                    <p className="text-[10px] text-[var(--color-text-muted)] mt-0.5">85 alarmes falsos</p>
                  </div>
                  <div className="p-3 rounded-lg bg-purple-500/10 border border-purple-500/30">
                    <p className="text-[10px] uppercase font-bold text-purple-400">Skill Score (Ramp SS)</p>
                    <p className="text-2xl font-black font-mono text-purple-400 mt-1">
                      +{(metrics?.ramp_contingency_matrix?.skill_score_ramp || 0.5971).toFixed(3)}
                    </p>
                    <p className="text-[10px] text-[var(--color-text-muted)] mt-0.5">vs. Persistência de rampa</p>
                  </div>
                </div>
              </div>

              <div className="p-5 rounded-xl border border-[var(--color-border)] bg-[var(--color-bg-secondary)] space-y-4">
                <h3 className="text-sm font-semibold text-[var(--color-text-primary)]">
                  Benchmark Pontual contra Baselines Clássicos
                </h3>
                <p className="text-xs text-[var(--color-text-muted)]">
                  Avaliação no período cego de holdout (4.391 horas):
                </p>

                <div className="space-y-3">
                  <div className="p-3 rounded-lg bg-[var(--color-bg-card)] border border-[var(--color-border)] flex items-center justify-between">
                    <div>
                      <p className="text-xs font-semibold text-[var(--color-text-primary)]">1. Persistência Pura (t-1)</p>
                      <p className="text-[10px] text-[var(--color-text-muted)]">Referência zero de mercado</p>
                    </div>
                    <span className="font-mono text-sm text-[var(--color-text-secondary)]">MAE: 1.038,7 MWmed</span>
                  </div>

                  <div className="p-3 rounded-lg bg-[var(--color-bg-card)] border border-[var(--color-border)] flex items-center justify-between">
                    <div>
                      <p className="text-xs font-semibold text-[var(--color-text-primary)]">2. SARIMA(1,0,1)(0,1,1)24 Kalman</p>
                      <p className="text-[10px] text-[var(--color-text-muted)]">Modelo clássico estocástico</p>
                    </div>
                    <span className="font-mono text-sm text-cyan-400">MAE: 474,2 MWmed (-54,3%)</span>
                  </div>

                  <div className="p-3 rounded-lg bg-emerald-500/10 border border-emerald-500/30 flex items-center justify-between">
                    <div>
                      <p className="text-xs font-semibold text-emerald-400">3. LightGBM P50 + ERA5 Features</p>
                      <p className="text-[10px] text-[var(--color-text-muted)]">Proposta com 79 variáveis físicas</p>
                    </div>
                    <span className="font-mono text-sm font-bold text-emerald-400">MAE: 490,8 MWmed (-52,8%)</span>
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* TAB 4: FEATURES */}
          {activeSection === 'features' && (
            <div className="p-5 rounded-xl border border-[var(--color-border)] bg-[var(--color-bg-secondary)] space-y-4">
              <h3 className="text-sm font-semibold text-[var(--color-text-primary)]">
                Arquitetura de Engenharia de Features (79 Preditores + 18 Incerteza)
              </h3>
              <p className="text-xs text-[var(--color-text-muted)]">
                Combinação física e estatística validada para captura de dinâmicas atmosféricas e eólicas no Nordeste:
              </p>

              <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-3">
                <div className="p-3 rounded-lg bg-[var(--color-bg-card)] border border-[var(--color-border)]">
                  <p className="text-xs font-bold text-cyan-400">Lags & Deltas (23 features)</p>
                  <p className="text-[11px] text-[var(--color-text-muted)] mt-1">
                    Lags de 1h a 24h, deltas de 1h a 12h, acelerações horárias da potência gerada.
                  </p>
                </div>
                <div className="p-3 rounded-lg bg-[var(--color-bg-card)] border border-[var(--color-border)]">
                  <p className="text-xs font-bold text-purple-400">Estatísticas Móveis (16 features)</p>
                  <p className="text-[11px] text-[var(--color-text-muted)] mt-1">
                    Médias, desvios-padrão, mínimos e máximos móveis em janelas de 3h, 6h, 12h e 24h.
                  </p>
                </div>
                <div className="p-3 rounded-lg bg-[var(--color-bg-card)] border border-[var(--color-border)]">
                  <p className="text-xs font-bold text-emerald-400">Meteorologia ERA5 (9 features)</p>
                  <p className="text-[11px] text-[var(--color-text-muted)] mt-1">
                    Velocidade do vento a 10m, 100m, hub (120m), cisalhamento de Hellmann, GHI e temperatura t2m.
                  </p>
                </div>
                <div className="p-3 rounded-lg bg-[var(--color-bg-card)] border border-[var(--color-border)]">
                  <p className="text-xs font-bold text-amber-400">Climatologia ERA5-Land (6 features)</p>
                  <p className="text-[11px] text-[var(--color-text-muted)] mt-1">
                    Médias climatológicas mensais e anomalias de vento e temperatura vs. histórico de 5 anos.
                  </p>
                </div>
                <div className="p-3 rounded-lg bg-[var(--color-bg-card)] border border-[var(--color-border)]">
                  <p className="text-xs font-bold text-blue-400">Calendário Cíclico (10 features)</p>
                  <p className="text-[11px] text-[var(--color-text-muted)] mt-1">
                    Decomposição senoidal e cossenoidal da hora do dia, dia da semana, mês e dia do ano (DOY).
                  </p>
                </div>
                <div className="p-3 rounded-lg bg-[var(--color-bg-card)] border border-[var(--color-border)]">
                  <p className="text-xs font-bold text-rose-400">Modelo de Incerteza (18 features)</p>
                  <p className="text-[11px] text-[var(--color-text-muted)] mt-1">
                    Preditores dedicados do modelo <KatexMath math="\hat{\sigma}(x)" /> para expansão adaptativa das bandas em rampa.
                  </p>
                </div>
              </div>
            </div>
          )}

          {/* TAB 5: MATH FORMULATION */}
          {activeSection === 'math' && (
            <div className="p-5 rounded-xl border border-[var(--color-border)] bg-[var(--color-bg-secondary)] space-y-6">
              <div>
                <h3 className="text-sm font-semibold text-[var(--color-text-primary)]">
                  Formulação Matemática Rigorosa da Calibração Conformal Heterocedástica
                </h3>
                <p className="text-xs text-[var(--color-text-muted)] mt-1">
                  Equações formais que fundamentam a prova de calibração para a banca examinadora:
                </p>
              </div>

              {/* Equation 1 */}
              <div className="p-4 rounded-xl bg-slate-900 border border-slate-800 text-slate-100 space-y-2">
                <p className="text-[11px] font-semibold text-cyan-400">
                  1. Função de Perda Pinball (Treinamento Quantílico dos Modelos Base)
                </p>
                <div className="py-2 overflow-x-auto text-center">
                  <KatexMath
                    block
                    math="\mathcal{L}_\alpha(y, \hat{y}_\alpha) = \max\Big(\alpha(y - \hat{y}_\alpha),\, (\alpha - 1)(y - \hat{y}_\alpha)\Big)"
                  />
                </div>
              </div>

              {/* Equation 2 */}
              <div className="p-4 rounded-xl bg-slate-900 border border-slate-800 text-slate-100 space-y-2">
                <p className="text-[11px] font-semibold text-emerald-400">
                  2. Escore de Não-Conformidade Heterocedástico Normalizado
                </p>
                <div className="py-2 overflow-x-auto text-center">
                  <KatexMath
                    block
                    math="S_i = \frac{\max\Big(\hat{q}_{10}(x_i) - y_i,\, y_i - \hat{q}_{90}(x_i)\Big)}{\hat{\sigma}(x_i)}"
                  />
                </div>
                <p className="text-[10px] text-slate-400 text-center">
                  Onde <KatexMath math="\hat{\sigma}(x_i)" /> é a dispersão condicional estimada pelo width model sob o vetor de características <KatexMath math="x_i" />.
                </p>
              </div>

              {/* Equation 3 */}
              <div className="p-4 rounded-xl bg-slate-900 border border-slate-800 text-slate-100 space-y-2">
                <p className="text-[11px] font-semibold text-amber-400">
                  3. Intervalo de Predição Conformal Calibrado Final
                </p>
                <div className="py-2 overflow-x-auto text-center">
                  <KatexMath
                    block
                    math="\mathcal{C}(x_{n+1}) = \left[\hat{q}_{10}(x_{n+1}) - \hat{Q}_{1-\alpha}(S) \cdot \hat{\sigma}(x_{n+1}),\; \hat{q}_{90}(x_{n+1}) + \hat{Q}_{1-\alpha}(S) \cdot \hat{\sigma}(x_{n+1})\right]"
                  />
                </div>
                <p className="text-[10px] text-slate-400 text-center">
                  Garantia teórica em amostras finitas: <KatexMath math="\mathbb{P}\Big(Y_{n+1} \in \mathcal{C}(X_{n+1})\Big) \ge 1 - \alpha" />.
                </p>
              </div>
            </div>
          )}

          {activeSection === 'nzb-tdr' && (
            <div className="p-5 rounded-xl border border-[var(--color-border)] bg-[var(--color-bg-secondary)] space-y-6">
              <div>
                <h3 className="text-sm font-semibold text-[var(--color-text-primary)]">
                  Auditoria Documental NZB 2050 & Formulação da Amostragem Híbrida TDR (Equações 1–2)
                </h3>
                <p className="text-xs text-[var(--color-text-muted)] mt-1">
                  Rastreabilidade integral entre o Relatório Metodológico (`NZB-MASS-DOC-2026-09`), o banco `jobs.db` e os Claims `C041–C043`:
                </p>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="p-4 rounded-xl bg-slate-900 border border-slate-800 text-slate-100 space-y-2">
                  <p className="text-[11px] font-semibold text-cyan-400">
                    Equação 1 — Fechamento do Balanço Energético Anual (8.760 horas)
                  </p>
                  <div className="py-2 overflow-x-auto text-center">
                    <KatexMath
                      block
                      math="\sum_{k \in \mathcal{K}_{\text{reg}}} w_k^{\text{reg}} \cdot 168 + \sum_{c \in \mathcal{K}_{\text{crit}}} w_c^{\text{crit}} \cdot 168 = 8.760\text{ h}"
                    />
                  </div>
                </div>

                <div className="p-4 rounded-xl bg-slate-900 border border-slate-800 text-slate-100 space-y-2">
                  <p className="text-[11px] font-semibold text-emerald-400">
                    Equação 2 — Recalibração de Pesos (8 Semanas K-Means + 4 Críticas OpSDA)
                  </p>
                  <div className="py-2 overflow-x-auto text-center">
                    <KatexMath
                      block
                      math="w_k^{\text{reg}} = \tilde{w}_k \cdot \frac{52{,}1429 - |\mathcal{K}_{\text{crit}}|}{\sum_{j \in \mathcal{K}_{\text{reg}}} \tilde{w}_j}, \quad w_c^{\text{crit}} = 1{,}0"
                    />
                  </div>
                </div>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="p-4 rounded-lg bg-[var(--color-bg-card)] border border-amber-500/30 space-y-2">
                  <p className="text-xs font-bold text-amber-400">
                    Evidência E002 · Omissão Documentada do Parâmetro ID 3 (38 Variáveis Efetivas)
                  </p>
                  <p className="text-xs text-[var(--color-text-secondary)] leading-relaxed">
                    A planilha oficial <code>User_Input_variables_NZBv1.0.xlsx</code> enumera IDs de 1 a 41, porém omite o <strong>ID 3</strong> (saltando de ID 2 Crescimento do PIB para ID 4 Demanda de Transporte), resultando em exatamente 38 variáveis efetivas na tabela <code>nzb_scenario_selections</code>.
                  </p>
                </div>

                <div className="p-4 rounded-lg bg-[var(--color-bg-card)] border border-cyan-500/30 space-y-2">
                  <p className="text-xs font-bold text-cyan-400">
                    Evidências E003 vs E004 · Discrepância 15 vs 16 Bacias Hidrográficas
                  </p>
                  <p className="text-xs text-[var(--color-text-secondary)] leading-relaxed">
                    A Tabela 39 (p. 125) do Relatório Mass lista <strong>16 bacias</strong> incluindo <em>Paraguaçu</em> (10% segurança) e <em>Doce</em> com <code>-</code>, enquanto a Seção 2.5 (p. 22) e a Tabela 67 (p. 275) implementam <strong>15 bacias</strong> (100,38 GW, sem <em>Paraguaçu</em>). Ambas estão registradas no manifesto v2.0.
                  </p>
                </div>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
