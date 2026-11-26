/**
 * AppLayout — Layout principal da aplicação
 * Cockpit ONS-SIN
 * Combina: Header fixo + Sidebar colapsável (quando no modo Operação SIN) + Main flex-1 + SlideInPortal
 */

import { createPortal } from 'react-dom';
import { useState, useEffect, type ReactNode } from 'react';
import { X } from 'lucide-react';
import { Header } from './Header';
import { Sidebar } from './Sidebar';
import { cn } from '../../design-system/utils';
import { SlideInProvider, useSlideIn } from '../../design-system/hooks';
import type { ViewMode, SidebarSection, Subsystem } from '../../types';
import type { DataMode } from '../../services/connection';
import { ChatPanel } from '../chat/ChatPanel';
import { ActionsPanel } from './ActionsPanel';
import { SimulationPlayer } from '../simulation/SimulationPlayer';
import { SimulationReportModal } from '../simulation/SimulationReportModal';
import { KPIBar } from '../kpi/KPIBar';

interface AppLayoutProps {
  children: ReactNode;
  activeView: ViewMode;
  onViewChange: (view: ViewMode) => void;
  activeSection: SidebarSection;
  onSidebarNavigate: (section: SidebarSection) => void;
  activeSubsystem: Subsystem;
  onSubsystemChange: (sub: Subsystem) => void;
  liveMode?: boolean;
  onLiveModeToggle?: () => void;
  onReturnToArticle?: () => void;
  dataMode?: DataMode;
  connectedEndpointLabel?: string | null;
  onOpenConnectionModal?: () => void;
}

// Internal component that uses the slide-in context
function AppLayoutInner({
  children,
  activeView,
  onViewChange,
  activeSection,
  onSidebarNavigate,
  activeSubsystem,
  onSubsystemChange,
  liveMode,
  onLiveModeToggle,
  onReturnToArticle,
  dataMode,
  connectedEndpointLabel,
  onOpenConnectionModal,
}: AppLayoutProps) {
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);

  const isMarketMode = activeView === 'MERCADO';
  const sidebarWidth = isMarketMode ? 0 : sidebarCollapsed ? 56 : 240;
  const mainMarginLeft = `${sidebarWidth}px`;

  return (
    <div className="flex h-screen w-screen overflow-hidden bg-[var(--color-bg-primary)]">
      {/* Header — fixed top, identity + seletor [Operação SIN | Mercado] */}
      <Header
        activeView={activeView}
        onViewChange={onViewChange}
        activeSubsystem={activeSubsystem}
        pageTitle={getPageTitle(activeView, activeSection)}
        liveMode={liveMode}
        onLiveModeToggle={onLiveModeToggle}
        onReturnToArticle={onReturnToArticle}
        dataMode={dataMode}
        connectedEndpointLabel={connectedEndpointLabel}
        onOpenConnectionModal={onOpenConnectionModal}
      />

      {/* Sidebar operacional — oculta quando activeView === 'MERCADO' (F1-T1) */}
      {!isMarketMode && (
        <Sidebar
          collapsed={sidebarCollapsed}
          onToggle={() => setSidebarCollapsed(!sidebarCollapsed)}
          activeSection={activeSection}
          onNavigate={onSidebarNavigate}
          activeSubsystem={activeSubsystem}
          onSubsystemChange={onSubsystemChange}
        />
      )}

      {/* Main Content Area */}
      <main
        className={cn(
          'flex-1 min-h-0 overflow-hidden',
          'flex flex-col',
          'transition-margin-normal'
        )}
        style={{ marginLeft: mainMarginLeft, marginTop: 'var(--header-height)' }}
        role="main"
      >
        {/* Real-time ONS Operational KPI Bar (apenas no modo Operação SIN) */}
        {!isMarketMode && <KPIBar />}

        {/* Simulation is hidden in the real-observation analytics view and in Market mode. */}
        {activeView !== 'ANALYTICAL' && !isMarketMode && <SimulationPlayer />}

        {children}
      </main>

      {/* Slide-In Panel Portal */}
      <SlideInPortal activeSubsystem={activeSubsystem} activeView={activeView} />

      {/* Simulation Executive Report Modal (Fase 5) */}
      <SimulationReportModal />
    </div>
  );
}

function getPageTitle(view: ViewMode, section: SidebarSection): string {
  if (view === 'MERCADO') return 'Mercado de Energia & Inteligência Comercial';
  if (view === 'ANALYTICAL') {
    switch (section) {
      case 'overview':
        return 'Visão Geral da Geração';
      case 'ramps':
        return 'Rampas & IA';
      case 'sources':
        return 'Fontes de Geração';
      case 'settings':
        return 'Configurações de Dados';
      default:
        return 'Análise Operacional';
    }
  }
  if (view === 'DIGITAL_TWIN') return 'Gêmeo Digital do SIN';
  if (view === 'CONTINGENCIES') return 'Contingências & Segurança';
  if (view === 'MPC') return 'Otimização de Despacho (MPC)';
  if (view === 'SCIENTIFIC') return 'Rigor Científico & Banca';
  if (view === 'PLANNING') return 'Planejamento Multi-Escala & NZB 2050';
  if (view === 'HERMES') return 'Assistente Hermes';
  return 'Cockpit ONS-SIN';
}

function SlideInPortal({ activeSubsystem, activeView }: { activeSubsystem: Subsystem; activeView: ViewMode }) {
  const { openPanel, close, open } = useSlideIn();

  // Listen for custom event to open chat with context
  useEffect(() => {
    const handleOpenChat = (event: CustomEvent) => {
      const context = event.detail;
      if (context) {
        open('chat');
      }
    };

    window.addEventListener('open-chat', handleOpenChat as EventListener);
    return () => window.removeEventListener('open-chat', handleOpenChat as EventListener);
  }, [open]);

  if (!openPanel) return null;

  const context = {
    subsystem: activeSubsystem,
    view: activeView,
  };

  const panelContent =
    openPanel === 'chat' ? (
      <ChatPanel context={context} embedded onClose={close} />
    ) : (
      getPanelContent(openPanel)
    );

  return createPortal(
    <div
      className="fixed inset-0 z-[200] pointer-events-none"
      role="dialog"
      aria-modal="true"
      aria-labelledby="slidein-title"
    >
      {/* Backdrop */}
      <div
        className="absolute inset-0 bg-[var(--color-overlay-backdrop)] animate-fade-in pointer-events-auto"
        onClick={close}
        aria-hidden="true"
      />
      {/* Panel */}
      <div
        className={cn(
          'absolute right-0 bottom-0 z-[201] pointer-events-auto',
          'w-[var(--slidein-width)] max-w-[90vw]',
          'bg-[var(--color-overlay-panel)] border-l border-[var(--color-border)]',
          'flex flex-col animate-slide-in-right',
          'shadow-[var(--shadow-slidein)]'
        )}
        style={{ height: 'calc(100vh - var(--header-height))', top: 'var(--header-height)' }}
      >
        {/* Panel Header — somente para painéis que não trazem header próprio (ex.: Actions/Alerts) */}
        {openPanel !== 'chat' && (
          <div className="flex items-center justify-between px-4 py-3 border-b border-[var(--color-border)] bg-[var(--color-bg-secondary)] shrink-0 z-10">
            <h2 id="slidein-title" className="text-sm font-semibold text-[var(--color-text-primary)]">
              {getPanelTitle(openPanel)}
            </h2>
            <button
              onClick={close}
              className="p-1.5 rounded hover:bg-[var(--color-bg-hover)] text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)] transition-colors-fast"
              aria-label="Fechar painel"
            >
              <X size={16} />
            </button>
          </div>
        )}

        {/* Panel Content */}
        <div
          className={cn(
            'flex-1 min-h-0',
            openPanel === 'chat' ? 'overflow-hidden flex flex-col' : 'overflow-y-auto p-4'
          )}
        >
          {panelContent}
        </div>
      </div>
    </div>,
    document.body
  );
}

function getPanelTitle(panel: string): string {
  switch (panel) {
    case 'alerts':
      return 'Alertas Operacionais';
    case 'actions':
      return 'Ações Sugeridas';
    case 'asset-detail':
      return 'Detalhe da Usina';
    case 'chat':
      return 'Chat com Hermes';
    default:
      return 'Painel';
  }
}

function getPanelContent(panel: string) {
  if (panel === 'actions') {
    return <ActionsPanel />;
  }
  return (
    <div className="flex items-center justify-center h-full text-[var(--color-text-muted)]">
      <p className="text-sm">Painel: {getPanelTitle(panel)}</p>
    </div>
  );
}

export function AppLayout(props: AppLayoutProps) {
  return (
    <SlideInProvider>
      <AppLayoutInner {...props} />
    </SlideInProvider>
  );
}
