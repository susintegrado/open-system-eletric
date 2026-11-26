/**
 * Main App Component — Cockpit ONS-SIN
 * Novo layout: AppLayout + Views + KPIBar + SlideIn + Opção Superior "Mercado"
 * + Seletor de Modo de Dados (Dados Online do Servidor Local vs. Dados Simulados)
 */

import { useState, useEffect, useCallback, lazy, Suspense } from 'react';
import { CheckCircle2, Database, X } from 'lucide-react';
import { AppLayout } from './components/layout/AppLayout';
import { SimulationProvider } from './context/SimulationContext';
import ErrorBoundary from './components/common/ErrorBoundary';
import { AccessModeModal } from './components/common/AccessModeModal';
import {
  getConnectionSnapshot,
  hasChosenAccessMode,
  setDataMode,
  subscribeConnectionState,
  type DataMode,
  type ServerProbeResult,
} from './services/connection';
import type { ViewMode, SidebarSection, Subsystem, TimeHorizon, SourceTab } from './types';

const DigitalTwinView = lazy(() =>
  import('./components/views/DigitalTwinView').then((m) => ({ default: m.DigitalTwinView })),
);
const MPCDashboard = lazy(() =>
  import('./components/views/MPCDashboard').then((m) => ({ default: m.MPCDashboard })),
);
const RealGenerationView = lazy(() =>
  import('./components/views/RealGenerationView').then((m) => ({ default: m.RealGenerationView })),
);
const HermesView = lazy(() =>
  import('./components/views/HermesView').then((m) => ({ default: m.HermesView })),
);
const DataSettingsView = lazy(() =>
  import('./components/views/OperationalViews').then((m) => ({ default: m.DataSettingsView })),
);
const UnifiedRampsAndAIView = lazy(() =>
  import('./components/views/UnifiedRampsAndAIView').then((m) => ({ default: m.UnifiedRampsAndAIView })),
);
const UnifiedContingenciesView = lazy(() =>
  import('./components/views/UnifiedContingenciesView').then((m) => ({ default: m.UnifiedContingenciesView })),
);
const ScientificValidationView = lazy(() =>
  import('./components/views/ScientificValidationView').then((m) => ({ default: m.ScientificValidationView })),
);
const MultiScalePlanningView = lazy(() =>
  import('./components/views/MultiScalePlanningView').then((m) => ({ default: m.MultiScalePlanningView })),
);
const SourcesView = lazy(() =>
  import('./components/views/SourcesView').then((m) => ({ default: m.SourcesView })),
);
const ArticleLandingView = lazy(() =>
  import('./components/views/ArticleLandingView').then((m) => ({ default: m.ArticleLandingView })),
);
import type { ArticleMode } from './components/views/ArticleLandingView';
const MarketMenuView = lazy(() =>
  import('./components/views/MarketMenuView').then((m) => ({ default: m.MarketMenuView })),
);

function ViewFallback() {
  return (
    <div className="flex items-center justify-center h-64 text-sm text-slate-400">
      Carregando módulo...
    </div>
  );
}

interface MainContentProps {
  onReturnToArticle?: () => void;
  dataMode: DataMode;
  connectedEndpointLabel: string | null;
  onOpenConnectionModal: () => void;
}

function MainContent({
  onReturnToArticle,
  dataMode,
  connectedEndpointLabel,
  onOpenConnectionModal,
}: MainContentProps) {
  const [activeView, setActiveView] = useState<ViewMode>('ANALYTICAL');
  const [activeSection, setActiveSection] = useState<SidebarSection>('overview');
  const [activeSubsystem, setActiveSubsystem] = useState<Subsystem>('NE');
  const [activeSource, setActiveSource] = useState<SourceTab>('wind');
  const [activeHorizon, setActiveHorizon] = useState<TimeHorizon>('1h');
  const [liveMode, setLiveMode] = useState(true);

  const handleViewChange = (view: ViewMode) => {
    setActiveView(view);
    const sections: Record<ViewMode, SidebarSection> = {
      ANALYTICAL: 'overview',
      DIGITAL_TWIN: 'map',
      CONTINGENCIES: 'contingencies',
      HERMES: 'hermes',
      MPC: 'mpc',
      SCIENTIFIC: 'scientific',
      PLANNING: 'planning',
      MERCADO: 'mercado',
    };
    setActiveSection(sections[view]);
  };

  const handleSidebarNavigate = (section: SidebarSection) => {
    setActiveSection(section);
    if (section === 'overview' || section === 'ramps' || section === 'settings' || section === 'sources') {
      setActiveView('ANALYTICAL');
    } else if (section === 'map') {
      setActiveView('DIGITAL_TWIN');
    } else if (section === 'contingencies') {
      setActiveView('CONTINGENCIES');
    } else if (section === 'mpc') {
      setActiveView('MPC');
    } else if (section === 'scientific') {
      setActiveView('SCIENTIFIC');
    } else if (section === 'planning') {
      setActiveView('PLANNING');
    } else if (section === 'mercado') {
      setActiveView('MERCADO');
    } else {
      setActiveView('HERMES');
    }
  };

  const handleSourceChange = (source: SourceTab) => {
    setActiveSource(source);
    setActiveSection('sources');
    setActiveView('ANALYTICAL');
  };

  const openChatWithContext = (context: {
    subsystem: Subsystem;
    horizon: TimeHorizon;
    view: ViewMode;
    assetId?: string;
    assetName?: string;
  }) => {
    if (context.horizon) {
      setActiveHorizon(context.horizon);
    }
    const event = new CustomEvent('open-chat', { detail: context });
    window.dispatchEvent(event);
  };

  const horizonHoursMap: Record<TimeHorizon, number> = {
    '15m': 1,
    '1h': 1,
    '4h': 4,
    '24h': 24,
  };

  const renderView = () => {
    switch (activeView) {
      case 'ANALYTICAL':
        if (activeSection === 'ramps') return <UnifiedRampsAndAIView subsystem={activeSubsystem} />;
        if (activeSection === 'settings') return <DataSettingsView />;
        if (activeSection === 'sources')
          return (
            <SourcesView
              activeSource={activeSource}
              onSourceChange={handleSourceChange}
              activeSubsystem={activeSubsystem}
              onSubsystemChange={setActiveSubsystem}
            />
          );
        return (
          <RealGenerationView
            activeSubsystem={activeSubsystem}
            activeHorizon={activeHorizon}
            onSubsystemChange={setActiveSubsystem}
          />
        );
      case 'DIGITAL_TWIN':
        return (
          <DigitalTwinView
            activeSubsystem={activeSubsystem}
            activeHorizon={activeHorizon}
            onSubsystemChange={setActiveSubsystem}
            onOpenChatWithContext={openChatWithContext}
          />
        );
      case 'CONTINGENCIES':
        return <UnifiedContingenciesView />;
      case 'HERMES':
        return <HermesView />;
      case 'MPC':
        return <MPCDashboard subsystem={activeSubsystem} horizonHours={horizonHoursMap[activeHorizon] ?? 1} />;
      case 'SCIENTIFIC':
        return <ScientificValidationView />;
      case 'PLANNING':
        return <MultiScalePlanningView />;
      case 'MERCADO':
        return <MarketMenuView activeSubsystem={activeSubsystem} onSubsystemChange={setActiveSubsystem} />;
      default:
        return null;
    }
  };

  return (
    <AppLayout
      activeView={activeView}
      onViewChange={handleViewChange}
      activeSection={activeSection}
      onSidebarNavigate={handleSidebarNavigate}
      activeSubsystem={activeSubsystem}
      onSubsystemChange={setActiveSubsystem}
      liveMode={liveMode}
      onLiveModeToggle={() => setLiveMode(!liveMode)}
      onReturnToArticle={onReturnToArticle}
      dataMode={dataMode}
      connectedEndpointLabel={connectedEndpointLabel}
      onOpenConnectionModal={onOpenConnectionModal}
    >
      <Suspense fallback={<ViewFallback />}>
        {renderView()}
      </Suspense>
    </AppLayout>
  );
}

interface ConnectionToast {
  tone: 'online' | 'simulated';
  title: string;
  detail: string;
}

export default function App() {
  const getInitialRoute = () => {
    if (typeof window !== 'undefined') {
      const hash = window.location.hash.toLowerCase();
      const wantsCockpit = hash === '#cockpit' || window.location.search.includes('view=cockpit');
      const isPresentation =
        hash === '#apresentacao' || hash === '#apresentação' || hash === '#slides' || hash === '#pitch';
      const isExtended = hash === '#estendida' || hash === '#completo' || hash === '#artigo-completo';
      const alreadyChosen = hasChosenAccessMode();
      return {
        showCockpit: wantsCockpit && alreadyChosen,
        openModalOnStart: wantsCockpit && !alreadyChosen,
        articleMode: (isPresentation ? 'presentation' : isExtended ? 'extended' : 'reading') as ArticleMode,
      };
    }
    return { showCockpit: false, openModalOnStart: false, articleMode: 'reading' as ArticleMode };
  };

  const initialRoute = getInitialRoute();
  const [showCockpit, setShowCockpit] = useState<boolean>(initialRoute.showCockpit);
  const [articleMode, setArticleMode] = useState<ArticleMode>(initialRoute.articleMode);
  const [accessModalOpen, setAccessModalOpen] = useState<boolean>(initialRoute.openModalOnStart);
  const [connectionSnap, setConnectionSnap] = useState(getConnectionSnapshot);
  const [modeVersion, setModeVersion] = useState<number>(0);
  const [toast, setToast] = useState<ConnectionToast | null>(null);

  useEffect(() => {
    return subscribeConnectionState(() => {
      setConnectionSnap(getConnectionSnapshot());
    });
  }, []);

  useEffect(() => {
    if (!toast) return;
    const timer = setTimeout(() => setToast(null), 5000);
    return () => clearTimeout(timer);
  }, [toast]);

  const restoreArticleHash = useCallback((mode: ArticleMode) => {
    if (typeof window === 'undefined') return;
    if (mode === 'presentation') {
      window.location.hash = 'apresentacao';
    } else {
      window.location.hash = mode === 'extended' ? 'estendida' : 'leitura';
    }
  }, []);

  useEffect(() => {
    const handleHashChange = () => {
      const hash = window.location.hash.toLowerCase();
      if (hash === '#cockpit') {
        if (hasChosenAccessMode()) {
          setShowCockpit(true);
        } else {
          setAccessModalOpen(true);
        }
      } else if (hash === '#apresentacao' || hash === '#apresentação' || hash === '#slides' || hash === '#pitch') {
        setShowCockpit(false);
        setArticleMode('presentation');
      } else if (hash === '#estendida' || hash === '#completo' || hash === '#artigo-completo') {
        setShowCockpit(false);
        setArticleMode('extended');
      } else if (hash === '#leitura' || hash === '#artigo-leitura') {
        setShowCockpit(false);
        setArticleMode('reading');
      } else if (!hash || hash === '#') {
        setShowCockpit(false);
        setArticleMode('reading');
      }
    };
    window.addEventListener('hashchange', handleHashChange);
    return () => window.removeEventListener('hashchange', handleHashChange);
  }, []);

  const handleAccessCockpit = useCallback(() => {
    setAccessModalOpen(true);
  }, []);

  const handleCloseAccessModal = useCallback(() => {
    setAccessModalOpen(false);
    if (!showCockpit && typeof window !== 'undefined' && window.location.hash.toLowerCase() === '#cockpit') {
      restoreArticleHash(articleMode);
    }
  }, [articleMode, restoreArticleHash, showCockpit]);

  const handleEnterOnline = useCallback((probe: ServerProbeResult) => {
    setDataMode('online', {
      apiBaseUrl: probe.endpoint ?? '',
      endpointLabel: probe.label ?? 'Servidor local',
    });
    setAccessModalOpen(false);
    setModeVersion((v) => v + 1);
    setShowCockpit(true);
    if (typeof window !== 'undefined') {
      window.location.hash = 'cockpit';
    }
    setToast({
      tone: 'online',
      title: 'Conectado com sucesso',
      detail: `Servidor local online (${probe.label || 'origem atual'}). Carregando dados em tempo real.`,
    });
  }, []);

  const handleEnterSimulated = useCallback(() => {
    setDataMode('simulated', {
      endpointLabel: 'Dados Simulados (Offline)',
    });
    setAccessModalOpen(false);
    setModeVersion((v) => v + 1);
    setShowCockpit(true);
    if (typeof window !== 'undefined') {
      window.location.hash = 'cockpit';
    }
    setToast({
      tone: 'simulated',
      title: 'Dados simulados carregados',
      detail: 'Modo offline ativo. Clique em "Dados Simulados" no topo para testar ou conectar ao servidor local.',
    });
  }, []);

  const handleReturnToArticle = useCallback(() => {
    restoreArticleHash(articleMode);
    setShowCockpit(false);
  }, [articleMode, restoreArticleHash]);

  const handleArticleModeChange = useCallback(
    (mode: ArticleMode) => {
      setArticleMode(mode);
      restoreArticleHash(mode);
    },
    [restoreArticleHash],
  );

  const modalNode = (
    <AccessModeModal
      isOpen={accessModalOpen}
      onClose={handleCloseAccessModal}
      onEnterOnline={handleEnterOnline}
      onEnterSimulated={handleEnterSimulated}
      currentMode={connectionSnap.hasChosenMode ? connectionSnap.dataMode : null}
      inCockpit={showCockpit}
    />
  );

  const toastNode = toast ? (
    <div
      role="status"
      aria-live="polite"
      className={`fixed bottom-4 right-4 z-[260] max-w-sm rounded-xl border px-4 py-3 shadow-2xl backdrop-blur-md flex items-start gap-3 font-sans ${
        toast.tone === 'online'
          ? 'bg-emerald-950/95 border-emerald-500/50 text-emerald-100'
          : 'bg-amber-950/95 border-amber-500/50 text-amber-100'
      }`}
    >
      {toast.tone === 'online' ? (
        <CheckCircle2 size={18} className="text-emerald-400 shrink-0 mt-0.5" />
      ) : (
        <Database size={18} className="text-amber-400 shrink-0 mt-0.5" />
      )}
      <div className="min-w-0 flex-1">
        <p className="text-xs font-bold">{toast.title}</p>
        <p className="text-[11px] opacity-90 mt-0.5 leading-snug">{toast.detail}</p>
      </div>
      <button
        type="button"
        onClick={() => setToast(null)}
        className="opacity-70 hover:opacity-100 p-0.5 cursor-pointer"
        aria-label="Fechar aviso"
      >
        <X size={14} />
      </button>
    </div>
  ) : null;

  if (!showCockpit) {
    return (
      <ErrorBoundary>
        <Suspense fallback={<ViewFallback />}>
          <ArticleLandingView
            activeMode={articleMode}
            onModeChange={handleArticleModeChange}
            onAccess={handleAccessCockpit}
          />
        </Suspense>
        {modalNode}
      </ErrorBoundary>
    );
  }

  return (
    <ErrorBoundary>
      <SimulationProvider key={`sim-${connectionSnap.dataMode}-${modeVersion}`}>
        <MainContent
          key={`main-${connectionSnap.dataMode}-${modeVersion}`}
          onReturnToArticle={handleReturnToArticle}
          dataMode={connectionSnap.dataMode}
          connectedEndpointLabel={connectionSnap.connectedEndpointLabel}
          onOpenConnectionModal={() => setAccessModalOpen(true)}
        />
      </SimulationProvider>
      {modalNode}
      {toastNode}
    </ErrorBoundary>
  );
}
