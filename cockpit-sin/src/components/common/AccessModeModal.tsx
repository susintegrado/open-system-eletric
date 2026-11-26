/**
 * AccessModeModal — Seletor de Modo de Dados (Online vs. Dados Simulados)
 * Cockpit ONS-SIN
 *
 * Exibido ao clicar em "Acessar" na página inicial (e acessível pelo cabeçalho do Cockpit):
 * - Pergunta se o usuário deseja carregar Dados Online (servidor local da máquina) ou Dados Simulados.
 * - Ao tentar Dados Online:
 *   • Se a máquina estiver ligada -> exibe "Conectado com sucesso" e entra com dados online.
 *   • Se a máquina estiver desligada -> exibe "Servidor offline" e permite carregar Dados Simulados.
 */

import { useEffect, useState, useCallback, useRef } from 'react';
import {
  Wifi,
  WifiOff,
  Database,
  Server,
  CheckCircle2,
  RefreshCw,
  ArrowRight,
  X,
  SlidersHorizontal,
} from 'lucide-react';
import {
  probeLocalServer,
  getSavedCustomServerUrl,
  saveCustomServerUrl,
  type DataMode,
  type ServerProbeResult,
} from '../../services/connection';

export type AccessModalPhase = 'choose' | 'checking' | 'online' | 'offline';

interface AccessModeModalProps {
  isOpen: boolean;
  onClose: () => void;
  onEnterOnline: (probe: ServerProbeResult) => void;
  onEnterSimulated: () => void;
  initialPhase?: 'choose' | 'checking';
  currentMode?: DataMode | null;
  inCockpit?: boolean;
}

export function AccessModeModal(props: AccessModeModalProps) {
  if (!props.isOpen) return null;
  return <AccessModeModalContent {...props} />;
}

function AccessModeModalContent({
  onClose,
  onEnterOnline,
  onEnterSimulated,
  initialPhase = 'choose',
  currentMode = null,
  inCockpit = false,
}: AccessModeModalProps) {
  const [phase, setPhase] = useState<AccessModalPhase>(initialPhase);
  const [probeResult, setProbeResult] = useState<ServerProbeResult | null>(null);
  const [showCustomUrl, setShowCustomUrl] = useState(false);
  const [customUrl, setCustomUrl] = useState<string>(() => getSavedCustomServerUrl());
  const activeRunIdRef = useRef(0);
  const autoEnterTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const clearAutoEnterTimer = useCallback(() => {
    if (autoEnterTimerRef.current !== null) {
      clearTimeout(autoEnterTimerRef.current);
      autoEnterTimerRef.current = null;
    }
  }, []);

  const runOnlineProbe = useCallback(
    async (overrideUrl?: string) => {
      clearAutoEnterTimer();
      const runId = ++activeRunIdRef.current;
      const targetUrl = (overrideUrl ?? customUrl).trim();
      saveCustomServerUrl(targetUrl);

      setPhase('checking');
      setProbeResult(null);

      const result = await probeLocalServer(targetUrl || undefined, 3000);
      if (activeRunIdRef.current !== runId) return;

      setProbeResult(result);
      if (result.online) {
        setPhase('online');
        autoEnterTimerRef.current = setTimeout(() => {
          if (activeRunIdRef.current === runId) {
            onEnterOnline(result);
          }
        }, 1600);
      } else {
        setPhase('offline');
      }
    },
    [clearAutoEnterTimer, customUrl, onEnterOnline],
  );

  // Dispara verificação automática apenas se aberto diretamente na fase 'checking' e limpa timers ao desmontar
  useEffect(() => {
    if (initialPhase === 'checking') {
      const runId = ++activeRunIdRef.current;
      void probeLocalServer(customUrl.trim() || undefined, 3000).then((result) => {
        if (activeRunIdRef.current !== runId) return;
        setProbeResult(result);
        if (result.online) {
          setPhase('online');
          autoEnterTimerRef.current = setTimeout(() => {
            if (activeRunIdRef.current === runId) {
              onEnterOnline(result);
            }
          }, 1600);
        } else {
          setPhase('offline');
        }
      });
    }

    return () => {
      activeRunIdRef.current += 1;
      clearAutoEnterTimer();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Fechar com ESC
  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        onClose();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [onClose]);

  const handleConfirmOnlineNow = () => {
    clearAutoEnterTimer();
    if (probeResult && probeResult.online) {
      onEnterOnline(probeResult);
    }
  };

  const handleChooseSimulated = () => {
    activeRunIdRef.current += 1;
    clearAutoEnterTimer();
    onEnterSimulated();
  };

  return (
    <div
      className="fixed inset-0 z-[250] bg-black/65 backdrop-blur-xs flex items-center justify-center p-4 font-sans"
      role="dialog"
      aria-modal="true"
      aria-labelledby="access-mode-modal-title"
      onClick={onClose}
    >
      <div
        className="bg-white text-neutral-900 border border-neutral-300 rounded-xl shadow-2xl max-w-xl w-full overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Top Bar */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-neutral-200 bg-neutral-50">
          <div className="flex items-center gap-2.5 min-w-0">
            <span className="inline-flex items-center justify-center w-8 h-8 rounded-lg bg-black text-white shrink-0">
              <Server size={16} />
            </span>
            <div className="min-w-0">
              <h2
                id="access-mode-modal-title"
                className="text-base font-bold text-neutral-900 truncate"
              >
                {inCockpit ? 'Conexão & Fonte de Dados do Cockpit' : 'Acessar Cockpit ONS-SIN'}
              </h2>
              <p className="text-xs text-neutral-600 truncate">
                Escolha entre dados online do servidor local ou dados simulados
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-md text-neutral-500 hover:text-black hover:bg-neutral-200/70 transition-colors cursor-pointer"
            aria-label="Fechar janela de acesso"
          >
            <X size={16} />
          </button>
        </div>

        {/* Body */}
        <div className="p-6">
          {/* FASE 1: ESCOLHA ENTRE ONLINE E SIMULADO */}
          {phase === 'choose' && (
            <div className="space-y-4">
              <p className="text-sm text-neutral-700 leading-relaxed">
                Como você deseja carregar o <strong>Cockpit ONS-SIN</strong>? Você pode conectar aos{' '}
                <strong>dados online</strong> do servidor desta máquina ou iniciar imediatamente com{' '}
                <strong>dados simulados</strong>.
              </p>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                {/* Opção 1: Dados Online (Servidor Local da Máquina) */}
                <div className="flex flex-col justify-between rounded-xl border border-neutral-300 bg-white p-4 hover:border-neutral-900 transition-colors">
                  <div>
                    <div className="flex items-center justify-between gap-2 mb-2.5">
                      <span className="inline-flex items-center justify-center w-9 h-9 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-700">
                        <Wifi size={18} />
                      </span>
                      <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded bg-emerald-50 text-emerald-700 border border-emerald-200">
                        Servidor Local
                      </span>
                    </div>
                    <h3 className="text-sm font-bold text-neutral-900">
                      Carregar Dados Online
                    </h3>
                    <p className="text-xs text-neutral-600 mt-1.5 leading-relaxed">
                      Conecta ao servidor local da máquina (Hermes Orchestrator &amp; Banco ONS-SIN). Se a máquina estiver ligada, confirma <strong>Conectado com sucesso</strong>; se estiver desligada, informa <strong>Servidor offline</strong>.
                    </p>
                    {inCockpit && currentMode === 'online' && (
                      <p className="mt-2 text-[11px] font-semibold text-emerald-700">
                        ● Modo atualmente ativo
                      </p>
                    )}
                  </div>

                  <button
                    type="button"
                    onClick={() => void runOnlineProbe()}
                    className="mt-4 w-full inline-flex items-center justify-center gap-2 px-3.5 py-2.5 text-xs font-bold bg-black text-white rounded-lg hover:bg-neutral-800 transition-colors cursor-pointer"
                  >
                    <Wifi size={14} />
                    <span>Carregar Dados Online</span>
                  </button>
                </div>

                {/* Opção 2: Dados Simulados (Modo Offline) */}
                <div className="flex flex-col justify-between rounded-xl border border-neutral-300 bg-neutral-50/70 p-4 hover:border-neutral-900 transition-colors">
                  <div>
                    <div className="flex items-center justify-between gap-2 mb-2.5">
                      <span className="inline-flex items-center justify-center w-9 h-9 rounded-lg bg-amber-50 border border-amber-200 text-amber-700">
                        <Database size={18} />
                      </span>
                      <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded bg-amber-50 text-amber-800 border border-amber-200">
                        Modo Offline
                      </span>
                    </div>
                    <h3 className="text-sm font-bold text-neutral-900">
                      Carregar Dados Simulados
                    </h3>
                    <p className="text-xs text-neutral-600 mt-1.5 leading-relaxed">
                      Abre o Cockpit imediatamente com dados simulados realistas (séries ONS, previsões P10/P50/P90, mapa SIN 7 zonas, MPC, NZB 2050 e Mercado), sem depender do servidor ligado.
                    </p>
                    {inCockpit && currentMode === 'simulated' && (
                      <p className="mt-2 text-[11px] font-semibold text-amber-700">
                        ● Modo atualmente ativo
                      </p>
                    )}
                  </div>

                  <button
                    type="button"
                    onClick={handleChooseSimulated}
                    className="mt-4 w-full inline-flex items-center justify-center gap-2 px-3.5 py-2.5 text-xs font-bold bg-white text-neutral-900 border border-neutral-900 rounded-lg hover:bg-neutral-100 transition-colors cursor-pointer"
                  >
                    <Database size={14} />
                    <span>Carregar Dados Simulados</span>
                  </button>
                </div>
              </div>

              {/* Configuração opcional de endereço personalizado do servidor */}
              <div className="pt-2 border-t border-neutral-200">
                <button
                  type="button"
                  onClick={() => setShowCustomUrl((prev) => !prev)}
                  className="inline-flex items-center gap-1.5 text-xs text-neutral-600 hover:text-black cursor-pointer"
                >
                  <SlidersHorizontal size={12} />
                  <span>
                    {showCustomUrl
                      ? 'Ocultar endereço personalizado do servidor'
                      : 'Informar endereço personalizado do servidor local (opcional)'}
                  </span>
                </button>

                {showCustomUrl && (
                  <div className="mt-2.5 flex flex-col sm:flex-row gap-2">
                    <input
                      type="url"
                      value={customUrl}
                      onChange={(e) => setCustomUrl(e.target.value)}
                      placeholder="Ex.: http://localhost:8000 ou https://seu-tunel.trycloudflare.com"
                      className="flex-1 px-3 py-2 text-xs rounded-lg border border-neutral-300 bg-white text-neutral-900 placeholder:text-neutral-400 focus:outline-none focus:border-black"
                      aria-label="Endereço do servidor local"
                    />
                    <button
                      type="button"
                      onClick={() => void runOnlineProbe(customUrl)}
                      className="px-3.5 py-2 text-xs font-semibold bg-neutral-900 text-white rounded-lg hover:bg-neutral-800 cursor-pointer shrink-0"
                    >
                      Testar Endereço
                    </button>
                  </div>
                )}
              </div>
            </div>
          )}

          {/* FASE 2: VERIFICANDO SERVIDOR LOCAL */}
          {phase === 'checking' && (
            <div className="py-5 text-center space-y-4">
              <div className="w-10 h-10 border-2 border-black border-t-transparent rounded-full animate-spin mx-auto" />
              <div>
                <h3 className="text-base font-bold text-neutral-900">
                  Verificando servidor local da máquina...
                </h3>
                <p className="text-xs text-neutral-600 mt-1 max-w-md mx-auto">
                  Testando disponibilidade do Hermes Orchestrator e Cockpit ONS-SIN na máquina local.
                </p>
              </div>
              <div className="flex flex-wrap items-center justify-center gap-2 pt-2">
                <button
                  type="button"
                  onClick={handleChooseSimulated}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-semibold border border-neutral-300 text-neutral-800 rounded-lg hover:bg-neutral-100 cursor-pointer"
                >
                  <Database size={13} />
                  <span>Carregar Dados Simulados</span>
                </button>
                <button
                  type="button"
                  onClick={() => {
                    activeRunIdRef.current += 1;
                    setPhase('choose');
                  }}
                  className="px-3.5 py-2 text-xs text-neutral-600 hover:text-black cursor-pointer"
                >
                  Voltar
                </button>
              </div>
            </div>
          )}

          {/* FASE 3: SERVIDOR ONLINE -> CONECTADO COM SUCESSO */}
          {phase === 'online' && probeResult && (
            <div className="space-y-4">
              <div className="flex items-center gap-2">
                <span className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-emerald-800 bg-emerald-50 border border-emerald-200 px-3 py-1 rounded-full">
                  <CheckCircle2 size={14} className="text-emerald-600" />
                  Conectado com sucesso
                </span>
                {probeResult.latencyMs !== undefined && (
                  <span className="text-[11px] font-mono text-neutral-500">
                    {probeResult.latencyMs} ms
                  </span>
                )}
              </div>

              <div>
                <h3 className="text-base font-bold text-neutral-900">
                  Conectado com sucesso ao servidor local!
                </h3>
                <p className="text-sm text-neutral-700 mt-1 leading-relaxed">
                  A máquina local está ligada e respondendo normalmente em{' '}
                  <strong className="font-mono text-xs bg-neutral-100 px-1.5 py-0.5 rounded border border-neutral-200">
                    {probeResult.label || probeResult.endpoint || 'origem local'}
                  </strong>
                  . Entrando no Cockpit ONS-SIN com dados online...
                </p>
              </div>

              <div className="flex flex-wrap items-center justify-end gap-2 pt-2 border-t border-neutral-200">
                <button
                  type="button"
                  onClick={handleChooseSimulated}
                  className="px-3.5 py-2 text-xs font-medium text-neutral-700 border border-neutral-300 rounded-lg hover:bg-neutral-100 cursor-pointer"
                >
                  Usar Dados Simulados
                </button>
                <button
                  type="button"
                  onClick={handleConfirmOnlineNow}
                  className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-bold bg-emerald-700 text-white rounded-lg hover:bg-emerald-800 cursor-pointer"
                >
                  <span>Entrar no Cockpit (Dados Online)</span>
                  <ArrowRight size={14} />
                </button>
              </div>
            </div>
          )}

          {/* FASE 4: SERVIDOR OFFLINE */}
          {phase === 'offline' && (
            <div className="space-y-4">
              <div className="flex items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-red-700 bg-red-50 border border-red-200 px-3 py-1 rounded-full">
                  <WifiOff size={14} />
                  Servidor offline
                </span>
              </div>

              <div>
                <h3 className="text-base font-bold text-neutral-900">
                  Servidor offline
                </h3>
                <p className="text-sm text-neutral-700 mt-1 leading-relaxed">
                  A máquina local está desligada ou o serviço do <strong>Cockpit ONS-SIN</strong> (Hermes Orchestrator) não está acessível no momento.
                </p>
              </div>

              <div className="rounded-lg bg-amber-50 border border-amber-200 p-3.5 text-xs text-amber-950 leading-relaxed">
                <strong>Deseja carregar dados simulados?</strong> Você pode entrar no Cockpit agora mesmo no modo offline para visualizar gráficos, previsões P10/P50/P90, mapa SIN 7 zonas, MPC, cenários NZB 2050 e Mercado.
              </div>

              {showCustomUrl && (
                <div className="flex flex-col sm:flex-row gap-2">
                  <input
                    type="url"
                    value={customUrl}
                    onChange={(e) => setCustomUrl(e.target.value)}
                    placeholder="Ex.: http://localhost:8000 ou https://seu-tunel.trycloudflare.com"
                    className="flex-1 px-3 py-2 text-xs rounded-lg border border-neutral-300 bg-white text-neutral-900 placeholder:text-neutral-400 focus:outline-none focus:border-black"
                    aria-label="Endereço do servidor local"
                  />
                  <button
                    type="button"
                    onClick={() => void runOnlineProbe(customUrl)}
                    className="px-3.5 py-2 text-xs font-semibold bg-neutral-900 text-white rounded-lg hover:bg-neutral-800 cursor-pointer shrink-0"
                  >
                    Testar
                  </button>
                </div>
              )}

              <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-neutral-200">
                <button
                  type="button"
                  onClick={() => setShowCustomUrl((prev) => !prev)}
                  className="inline-flex items-center gap-1 text-xs text-neutral-600 hover:text-black cursor-pointer"
                >
                  <SlidersHorizontal size={12} />
                  <span>{showCustomUrl ? 'Ocultar endereço' : 'Alterar endereço'}</span>
                </button>

                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() => void runOnlineProbe()}
                    className="inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-semibold border border-neutral-300 text-neutral-800 rounded-lg hover:bg-neutral-100 cursor-pointer"
                  >
                    <RefreshCw size={13} />
                    <span>Tentar novamente</span>
                  </button>
                  <button
                    type="button"
                    onClick={handleChooseSimulated}
                    className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-bold bg-black text-white rounded-lg hover:bg-neutral-800 cursor-pointer"
                  >
                    <Database size={14} />
                    <span>Carregar Dados Simulados</span>
                    <ArrowRight size={14} />
                  </button>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
