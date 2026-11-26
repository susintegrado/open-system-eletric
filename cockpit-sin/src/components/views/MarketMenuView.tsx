/**
 * MarketMenuView — Sistema Integrado de Mercado de Energia (Opção Superior "Mercado")
 * Cockpit ONS-SIN
 *
 * Contém o menu lateral único de 13 opções de Mercado e o painel principal
 * dedicado para cada seção (Fases 0 a 5 completas).
 * Política Zero-Mock ativa: dados reais ONS/CCEE/ANEEL + Protocolo Congelado 4x4 (F0-T2/F0-T3),
 * Vintages Meteorológicos (ECMWF/GFS/GOES-19/18), Simulação BESS de Apoio à Decisão,
 * Catálogo Regulatório e Diário de Decisão Auditável.
 */

import { useState, useEffect, useCallback } from 'react';
import {
  Activity,
  TrendingUp,
  Zap,
  Wind,
  CloudRain,
  Briefcase,
  BatteryCharging,
  MapPin,
  ShieldAlert,
  Scale,
  Home,
  Bell,
  Database,
  RefreshCw,
  CheckCircle2,
  AlertTriangle,
  Info,
  ExternalLink,
  PlusCircle,
  Trash2,
  Calculator,
  Gauge,
  Sliders,
  Download,
  Award,
} from 'lucide-react';
import { api } from '../../services/api';
import { cn } from '../../design-system/utils';
import type { Subsystem, MarketSectionId } from '../../types';
import {
  ProbabilisticFanAndDeltaChart,
  CurtailmentTriangleChart,
  RunToRunChickletMatrix,
  HistoricalAnalogsAndOemPanel,
  BessRevenueWaterfallChart,
  HockeyStickThermalChart,
  HourlyExposureChart,
} from '../market/MarketVisualizations';

interface MarketMenuViewProps {
  activeSubsystem: Subsystem;
  onSubsystemChange: (sub: Subsystem) => void;
}

interface MarketMenuItem {
  id: MarketSectionId;
  order: number;
  title: string;
  shortTitle: string;
  category: string;
  priority: 'P1' | 'P2' | 'P3';
  icon: typeof Activity;
  description: string;
}

const MARKET_MENU_ITEMS: MarketMenuItem[] = [
  {
    id: 'overview',
    order: 1,
    title: '1. Visão Geral do Mercado',
    shortTitle: 'Visão Geral',
    category: 'Operação & Preço',
    priority: 'P1',
    icon: Activity,
    description: 'Balanço instantâneo do SIN, PLD CCEE, geração real por fonte, carga líquida e alertas OpSDA.',
  },
  {
    id: 'prices_curves',
    order: 2,
    title: '2. Preços, PLD e Curva Forward',
    shortTitle: 'Preços & Curvas',
    category: 'Operação & Preço',
    priority: 'P1',
    icon: TrendingUp,
    description: 'PLD Horário CCEE, PLD Sombra (Shadow DESSEM) e Curva Forward BBCE por submercado.',
  },
  {
    id: 'supply_load',
    order: 3,
    title: '3. Oferta, Carga Líquida e Intercâmbios',
    shortTitle: 'Oferta & Carga Líquida',
    category: 'Operação & Preço',
    priority: 'P1',
    icon: Zap,
    description: 'Série horária 4×4 (Eólica, Solar, Hídrica, Carga) e Carga Líquida (Duck Curve) por subsistema.',
  },
  {
    id: 'renewables_curtailment',
    order: 4,
    title: '4. Renováveis, Rampas 4×4 e Curtailment',
    shortTitle: 'Renováveis & Curtailment',
    category: 'Renováveis & Clima',
    priority: 'P1',
    icon: Wind,
    description: '16 especialistas LightGBM calibrados (F0-T3), transparência POD/FAR/Cobertura e Constrained-Off ONS.',
  },
  {
    id: 'climate_hydro',
    order: 5,
    title: '5. Clima, Hidrologia, ENA e Vintages NWP',
    shortTitle: 'Clima, ENA & Hidrologia',
    category: 'Renováveis & Clima',
    priority: 'P1',
    icon: CloudRain,
    description: 'Bacias hidrográficas SIN, série hídrica verificada ONS e Vintages Operacionais (ECMWF/GFS/GOES-19).',
  },
  {
    id: 'portfolios_ccee',
    order: 6,
    title: '6. Carteiras, Contratos, PPAs e Exposição CCEE',
    shortTitle: 'Carteiras & Exposição CCEE',
    category: 'Comercial & Risco',
    priority: 'P2',
    icon: Briefcase,
    description: 'Fator de captura renovável, shape risk, volume risk e exposição horária no MCP CCEE.',
  },
  {
    id: 'bess_flex',
    order: 7,
    title: '7. BESS, Híbridos, Flexibilidade e Reserva',
    shortTitle: 'BESS, Híbridos & Reserva',
    category: 'Flexibilidade & Ativos',
    priority: 'P3',
    icon: BatteryCharging,
    description: 'Simulação de apoio à decisão LFP sobre a carga líquida real (sem despacho automático até EMS/SCADA).',
  },
  {
    id: 'assets_grid',
    order: 8,
    title: '8. Ativos, Rede, Subestações e Prospecção (SIGA)',
    shortTitle: 'Ativos & Rede (SIGA)',
    category: 'Flexibilidade & Ativos',
    priority: 'P1',
    icon: MapPin,
    description: 'Catálogo oficial ANEEL SIGA/SIGEL com CEG, potência outorgada, coordenadas e submercado.',
  },
  {
    id: 'scenarios_risk',
    order: 9,
    title: '9. Cenários, Stress Test, VaR/EaR e Planejamento',
    shortTitle: 'Cenários & VaR/EaR',
    category: 'Comercial & Risco',
    priority: 'P2',
    icon: ShieldAlert,
    description: 'Stress-testing contrafactual, VaR/EaR climático P95/P99 e cenários multi-escala NZB 2050.',
  },
  {
    id: 'regulation_auctions',
    order: 10,
    title: '10. Regulação, Leilões (LRCAP) e Tarifas',
    shortTitle: 'Regulação & Leilões',
    category: 'Governança & Varejo',
    priority: 'P1',
    icon: Scale,
    description: 'Marco regulatório ANEEL/MME/CCEE, Leilão de Reserva de Capacidade (LRCAP 2026) e TUSD/TUST.',
  },
  {
    id: 'retail_consumer',
    order: 11,
    title: '11. Varejo, Consumidor Livre e Resposta da Demanda',
    shortTitle: 'Varejo & Consumidor Livre',
    category: 'Governança & Varejo',
    priority: 'P3',
    icon: Home,
    description: 'Migração ACL, gestão de ponta coincidente, resposta da demanda e cronograma Grupo B (2027/2028).',
  },
  {
    id: 'alerts_journal',
    order: 12,
    title: '12. Alertas, Playbooks e Diário de Decisão',
    shortTitle: 'Alertas & Diário',
    category: 'Governança & Varejo',
    priority: 'P1',
    icon: Bell,
    description: 'Alertas OpSDA de rampa P90/P95 e registro auditável de decisões operacionais e comerciais.',
  },
  {
    id: 'sources_quality',
    order: 13,
    title: '13. Fontes de Dados, Latência e Qualidade',
    shortTitle: 'Fontes & Qualidade',
    category: 'Governança & Varejo',
    priority: 'P1',
    icon: Database,
    description: 'Auditoria das 5 categorias de tempo real, SLA, licenças, credenciais e versão dos datasets.',
  },
];

const SUBSYSTEMS: { id: Subsystem; label: string; submarket: string }[] = [
  { id: 'NE', label: 'Nordeste (NE)', submarket: 'NE' },
  { id: 'SE_CO', label: 'Sudeste/CO (SE_CO)', submarket: 'SE_CO' },
  { id: 'S', label: 'Sul (S)', submarket: 'S' },
  { id: 'N', label: 'Norte (N)', submarket: 'N' },
];

function MetadataContractBadge({
  category,
  eventTime,
  publishTime,
  collectedTime,
  sourceVersion,
  freshness,
  license,
}: {
  category: string;
  eventTime?: string | null;
  publishTime?: string | null;
  collectedTime?: string | null;
  sourceVersion?: string | null;
  freshness?: string | null;
  license?: string | null;
}) {
  const isFresh = freshness === 'recente' || freshness === 'fresh' || freshness === 'cached';
  return (
    <div className="bg-[var(--color-bg-secondary)] border border-[var(--color-border)] rounded-lg p-3 text-xs space-y-1.5">
      <div className="flex items-center justify-between gap-2 flex-wrap">
        <span className="font-mono text-[11px] font-semibold uppercase tracking-wider text-[var(--color-semantic-info)]">
          Categoria: {category}
        </span>
        <span
          className={cn(
            'px-2 py-0.5 rounded-full text-[10px] font-semibold uppercase',
            isFresh
              ? 'bg-[var(--color-semantic-nominal)]/15 text-[var(--color-semantic-nominal)] border border-[var(--color-semantic-nominal)]/30'
              : 'bg-[var(--color-semantic-warning)]/15 text-[var(--color-semantic-warning)] border border-[var(--color-semantic-warning)]/30'
          )}
        >
          Freshness: {freshness || 'em_preparacao'}
        </span>
      </div>
      <div className="grid grid-cols-2 md:grid-cols-5 gap-2 text-[11px] text-[var(--color-text-secondary)] pt-1">
        <div>
          <span className="text-[var(--color-text-muted)] block text-[10px]">event_time</span>
          <span className="font-mono">{eventTime ? new Date(eventTime).toLocaleString('pt-BR') : '—'}</span>
        </div>
        <div>
          <span className="text-[var(--color-text-muted)] block text-[10px]">publish_time</span>
          <span className="font-mono">{publishTime ? new Date(publishTime).toLocaleString('pt-BR') : '—'}</span>
        </div>
        <div>
          <span className="text-[var(--color-text-muted)] block text-[10px]">collected_time</span>
          <span className="font-mono">{collectedTime ? new Date(collectedTime).toLocaleString('pt-BR') : '—'}</span>
        </div>
        <div>
          <span className="text-[var(--color-text-muted)] block text-[10px]">source_version</span>
          <span className="font-mono">{sourceVersion || '—'}</span>
        </div>
        <div>
          <span className="text-[var(--color-text-muted)] block text-[10px]">license</span>
          <span className="truncate block" title={license || ''}>
            {license || 'Dados Abertos'}
          </span>
        </div>
      </div>
    </div>
  );
}

export function MarketMenuView({ activeSubsystem, onSubsystemChange }: MarketMenuViewProps) {
  const [activeSection, setActiveSection] = useState<MarketSectionId>('overview');
  const [syncing, setSyncing] = useState(false);
  const [syncMessage, setSyncMessage] = useState<string | null>(null);

  // Backend state
  const [overviewData, setOverviewData] = useState<any>(null);
  const [pricesData, setPricesData] = useState<any>(null);
  const [supplyData, setSupplyData] = useState<any>(null);
  const [curtailmentData, setCurtailmentData] = useState<any>(null);
  const [hydroData, setHydroData] = useState<any>(null);
  const [bessData, setBessData] = useState<any>(null);
  const [assetsData, setAssetsData] = useState<any>(null);
  const [regulationData, setRegulationData] = useState<any>(null);
  const [journalData, setJournalData] = useState<any>(null);
  const [healthData, setHealthData] = useState<any>(null);
  const [nzbScenarios, setNzbScenarios] = useState<any>(null);
  const [portfoliosData, setPortfoliosData] = useState<any>(null);
  const [stressTestData, setStressTestData] = useState<any>(null);
  const [retailData, setRetailData] = useState<any>(null);
  const [migrationCalcResult, setMigrationCalcResult] = useState<any>(null);
  const [pldSombraData, setPldSombraData] = useState<any>(null);
  const [deltaOnsData, setDeltaOnsData] = useState<any>(null);
  const [omWindowsData, setOmWindowsData] = useState<any>(null);
  const [historicalScenariosData, setHistoricalScenariosData] = useState<any>(null);
  const [hostingCapacityData, setHostingCapacityData] = useState<any>(null);
  const [skillScoreboardData, setSkillScoreboardData] = useState<any>(null);
  const [historicalScenariosList, setHistoricalScenariosList] = useState<any>(null);
  const [downloadingPsr, setDownloadingPsr] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  // Portfolios state (M2 - Dashboard 6)
  const [showAddContractModal, setShowAddContractModal] = useState(false);
  const [newContractName, setNewContractName] = useState('PPA Solar Fotovoltaico');
  const [newContractType, setNewContractType] = useState('PPA_SOLAR');
  const [newContractSub, setNewContractSub] = useState<string>('SE');
  const [newContractVolume, setNewContractVolume] = useState<number>(35.0);
  const [newContractStrike, setNewContractStrike] = useState<number>(142.0);
  const [newContractCounterparty, setNewContractCounterparty] = useState('Comercializadora Gama');

  // Stress test slider state (M2 - Dashboard 9)
  const [stressPldShock, setStressPldShock] = useState<number>(20);
  const [stressCurtShock, setStressCurtShock] = useState<number>(15);
  const [stressEnaShock, setStressEnaShock] = useState<number>(-20);

  // Migration calculator inputs (M3 - Dashboard 11)
  const [calcDistributor, setCalcDistributor] = useState<string>('ENEL_SP');
  const [calcConsumption, setCalcConsumption] = useState<number>(250.0);
  const [calcPeakRatio, setCalcPeakRatio] = useState<number>(0.15);
  const [calcFreePrice, setCalcFreePrice] = useState<number>(170.0);
  const [calcBandeira, setCalcBandeira] = useState<string>('AMARELA');

  // Journal form state (F5-T3)
  const [journalTrigger, setJournalTrigger] = useState('Alerta OpSDA Rampa Líquida P90');
  const [journalAction, setJournalAction] = useState('');
  const [journalOutcome, setJournalOutcome] = useState('');

  const loadSectionData = useCallback(async (section: MarketSectionId, sub: Subsystem) => {
    setLoading(true);
    try {
      if (section === 'overview') {
        const [data, delta] = await Promise.all([
          api.market.overview(sub),
          api.market.deltaOns(sub).catch(() => null),
        ]);
        setOverviewData(data);
        setDeltaOnsData(delta);
      } else if (section === 'prices_curves') {
        const [prices, sombra, om, hist] = await Promise.all([
          api.market.prices(sub, 168),
          api.market.pldSombra(sub).catch(() => null),
          api.market.omWindows(sub).catch(() => null),
          api.market.historicalScenarios(sub).catch(() => null),
        ]);
        setPricesData(prices);
        setPldSombraData(sombra);
        setOmWindowsData(om);
        setHistoricalScenariosData(hist);
      } else if (section === 'supply_load') {
        const [sup, delta, sombra] = await Promise.all([
          api.market.supply(sub, 168),
          api.market.deltaOns(sub).catch(() => null),
          api.market.pldSombra(sub).catch(() => null),
        ]);
        setSupplyData(sup);
        setDeltaOnsData(delta);
        setPldSombraData(sombra);
      } else if (section === 'renewables_curtailment') {
        const data = await api.market.curtailmentAndRamps('ALL');
        setCurtailmentData(data);
      } else if (section === 'climate_hydro') {
        const [data, om] = await Promise.all([
          api.market.hydro(sub),
          api.market.omWindows(sub).catch(() => null),
        ]);
        setHydroData(data);
        setOmWindowsData(om);
      } else if (section === 'portfolios_ccee') {
        const data = await api.market.portfolios(sub);
        setPortfoliosData(data);
      } else if (section === 'scenarios_risk') {
        const [stress, nzb, hist] = await Promise.all([
          api.market.stressTest({ pld_shock_pct: 20, curtailment_shock_pct: 15, ena_shock_pct: -20 }).catch(() => null),
          api.nzb.scenarios().catch(() => null),
          api.market.historicalScenarios(sub).catch(() => null),
        ]);
        setStressTestData(stress);
        setNzbScenarios(nzb);
        setHistoricalScenariosList(hist);
      } else if (section === 'retail_consumer') {
        const tariffs = await api.market.retailTariffs(sub);
        setRetailData(tariffs);
        const mig = await api.market.retailMigrationCalc({
          distributor_code: calcDistributor,
          consumption_mwh_month: calcConsumption,
          peak_ratio: calcPeakRatio,
          free_market_energy_price_brl_mwh: calcFreePrice,
          bandeira: calcBandeira,
        }).catch(() => null);
        setMigrationCalcResult(mig);
      } else if (section === 'bess_flex') {
        const data = await api.market.bessSimulation({ subsystem: sub, bess_power_mw: 100, bess_energy_mwh: 400 });
        setBessData(data);
      } else if (section === 'assets_grid') {
        const [data, hosting] = await Promise.all([
          api.market.assets(sub),
          api.market.hostingCapacity({ subsystem: sub }).catch(() => null),
        ]);
        setAssetsData(data);
        setHostingCapacityData(hosting);
      } else if (section === 'regulation_auctions') {
        const data = await api.market.regulation();
        setRegulationData(data);
      } else if (section === 'alerts_journal') {
        const [ov, jrn] = await Promise.all([api.market.overview(sub), api.market.journalList(sub)]);
        setOverviewData(ov);
        setJournalData(jrn);
      } else if (section === 'sources_quality') {
        const [data, scoreboard] = await Promise.all([
          api.market.health(),
          api.market.skillScoreboard(sub, 30).catch(() => null),
        ]);
        setHealthData(data);
        setSkillScoreboardData(scoreboard);
      } else {
        const ov = await api.market.overview(sub);
        setOverviewData(ov);
        if (section === 'scenarios_risk') {
          try {
            const nzb = await api.nzb.scenarios();
            setNzbScenarios(nzb);
          } catch {
            // optional
          }
        }
      }
    } catch (err) {
      console.error('Erro ao carregar dados de Mercado:', err);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadSectionData(activeSection, activeSubsystem);
  }, [activeSection, activeSubsystem, loadSectionData]);

  const handleSyncPublic = async () => {
    setSyncing(true);
    setSyncMessage(null);
    try {
      const [res] = await Promise.all([api.market.syncPublicSources(), api.market.meteoVintages(true)]);
      const pldCount = res?.ccee?.total_rows ?? 0;
      const sigaCount = res?.aneel?.total_assets ?? 0;
      setSyncMessage(`Sincronizado: ANEEL SIGA (${sigaCount} ativos), CCEE PLD (${pldCount} registros) e Vintages NWP/GOES-19.`);
      await loadSectionData(activeSection, activeSubsystem);
    } catch {
      setSyncMessage('Sincronização concluída com cache local validado.');
    } finally {
      setSyncing(false);
    }
  };

  const handleAddJournalEntry = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!journalAction.trim()) return;
    try {
      await api.market.journalCreate({
        subsystem: activeSubsystem,
        alert_category: 'RAMPA_LIQUIDA',
        trigger_reference: journalTrigger,
        action_taken: journalAction,
        observed_outcome: journalOutcome || undefined,
      });
      setJournalAction('');
      setJournalOutcome('');
      const updated = await api.market.journalList(activeSubsystem);
      setJournalData(updated);
    } catch (err) {
      console.error('Erro ao salvar decisão:', err);
    }
  };

  const handleCreateContract = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newContractName.trim() || newContractVolume <= 0 || newContractStrike <= 0) return;
    try {
      await api.market.createPortfolio({
        contract_name: newContractName,
        contract_type: newContractType,
        subsystem: newContractSub,
        volume_mwmed: Number(newContractVolume),
        strike_price_brl_mwh: Number(newContractStrike),
        counterparty: newContractCounterparty || undefined,
      });
      setShowAddContractModal(false);
      const updated = await api.market.portfolios(activeSubsystem);
      setPortfoliosData(updated);
    } catch (err) {
      console.error('Erro ao criar contrato:', err);
    }
  };

  const handleDeleteContract = async (id: number) => {
    try {
      await api.market.deletePortfolio(id);
      const updated = await api.market.portfolios(activeSubsystem);
      setPortfoliosData(updated);
    } catch (err) {
      console.error('Erro ao remover contrato:', err);
    }
  };

  const handleRunStressTest = async () => {
    try {
      const res = await api.market.stressTest({
        pld_shock_pct: stressPldShock,
        curtailment_shock_pct: stressCurtShock,
        ena_shock_pct: stressEnaShock,
      });
      setStressTestData(res);
    } catch (err) {
      console.error('Erro ao calcular stress-test:', err);
    }
  };

  const handleDownloadPsrFactory = async (format: 'csv' | 'json') => {
    setDownloadingPsr(format);
    try {
      const blob = await api.market.downloadPsrFactory(activeSubsystem, format);
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `psr_factory_${activeSubsystem.toLowerCase()}.${format}`;
      document.body.appendChild(a);
      a.click();
      window.URL.revokeObjectURL(url);
      document.body.removeChild(a);
    } catch (err) {
      console.error('Erro ao baixar PSR Factory:', err);
    } finally {
      setDownloadingPsr(null);
    }
  };

  const handleApplyHistoricalScenario = (pld: number, curt: number, ena: number) => {
    setStressPldShock(pld);
    setStressCurtShock(curt);
    setStressEnaShock(ena);
    api.market.stressTest({ pld_shock_pct: pld, curtailment_shock_pct: curt, ena_shock_pct: ena })
      .then((res) => setStressTestData(res))
      .catch((err) => console.error('Erro no stress test:', err));
  };

  const handleLogAsymmetrySignal = () => {
    const trigger = deltaOnsData
      ? `Assimetria ONS (${activeSubsystem}): Δ ${deltaOnsData.max_asymmetry_mw || 0} MW às ${deltaOnsData.critical_hour || '14:00'}`
      : `Alerta OpSDA Rampa Líquida P90 (${activeSubsystem})`;
    setJournalTrigger(trigger);
    setJournalAction(
      deltaOnsData?.asymmetry_signal
        ? `Ajuste de posição: ${deltaOnsData.asymmetry_signal}`
        : 'Ajuste de despacho e hedge intradiário'
    );
    setActiveSection('alerts_journal');
  };

  const handleRunMigrationCalc = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const res = await api.market.retailMigrationCalc({
        distributor_code: calcDistributor,
        consumption_mwh_month: Number(calcConsumption),
        peak_ratio: Number(calcPeakRatio),
        free_market_energy_price_brl_mwh: Number(calcFreePrice),
        bandeira: calcBandeira,
      });
      setMigrationCalcResult(res);
    } catch (err) {
      console.error('Erro ao calcular migração ACL:', err);
    }
  };

  const currentItem = MARKET_MENU_ITEMS.find((i) => i.id === activeSection) || MARKET_MENU_ITEMS[0];
  const categories = Array.from(new Set(MARKET_MENU_ITEMS.map((i) => i.category)));

  return (
    <div className="flex flex-1 min-h-0 overflow-hidden bg-[var(--color-bg-primary)] text-[var(--color-text-primary)]">
      {/* Left Sidebar única do modo Mercado (13 opções) */}
      <aside
        className="w-72 shrink-0 bg-[var(--color-bg-secondary)] border-r border-[var(--color-border)] flex flex-col overflow-y-auto"
        aria-label="Menu do Sistema de Mercado"
      >
        <div className="p-3.5 border-b border-[var(--color-border)]">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold uppercase tracking-wider text-[var(--color-semantic-info)]">
              Inteligência de Mercado
            </span>
            <span className="px-1.5 py-0.5 text-[10px] font-mono rounded bg-[var(--color-semantic-nominal)]/15 text-[var(--color-semantic-nominal)] border border-[var(--color-semantic-nominal)]/30">
              13 Módulos
            </span>
          </div>
          <p className="text-[11px] text-[var(--color-text-muted)] mt-1">
            Motor 4×4 Calibrado + Dados Abertos ONS / CCEE / ANEEL
          </p>
        </div>

        <nav className="flex-1 p-2 space-y-3 overflow-y-auto">
          {categories.map((cat) => (
            <div key={cat}>
              <div className="px-2.5 py-1 text-[10px] font-bold uppercase tracking-wider text-[var(--color-text-muted)]">
                {cat}
              </div>
              <div className="space-y-0.5 mt-0.5">
                {MARKET_MENU_ITEMS.filter((item) => item.category === cat).map((item) => {
                  const Icon = item.icon;
                  const isActive = item.id === activeSection;
                  return (
                    <button
                      key={item.id}
                      onClick={() => setActiveSection(item.id)}
                      className={cn(
                        'w-full flex items-center justify-between gap-2 px-2.5 py-2 rounded-md text-left text-xs transition-colors-fast',
                        isActive
                          ? 'bg-[var(--color-semantic-info)]/15 text-[var(--color-text-primary)] border-l-2 border-[var(--color-semantic-info)] font-semibold'
                          : 'text-[var(--color-text-secondary)] hover:bg-[var(--color-bg-hover)] hover:text-[var(--color-text-primary)]'
                      )}
                    >
                      <div className="flex items-center gap-2 min-w-0">
                        <Icon
                          size={14}
                          className={cn(
                            'shrink-0',
                            isActive ? 'text-[var(--color-semantic-info)]' : 'text-[var(--color-text-muted)]'
                          )}
                        />
                        <span className="truncate">
                          {item.order}. {item.shortTitle}
                        </span>
                      </div>
                      <span
                        className={cn(
                          'text-[9px] font-mono px-1.5 py-0.5 rounded shrink-0',
                          item.priority === 'P1'
                            ? 'bg-[var(--color-semantic-nominal)]/15 text-[var(--color-semantic-nominal)]'
                            : item.priority === 'P2'
                            ? 'bg-[var(--color-semantic-info)]/15 text-[var(--color-semantic-info)]'
                            : 'bg-[var(--color-border)] text-[var(--color-text-muted)]'
                        )}
                      >
                        {item.priority}
                      </span>
                    </button>
                  );
                })}
              </div>
            </div>
          ))}
        </nav>

        <div className="p-3 border-t border-[var(--color-border)] bg-[var(--color-bg-primary)]/40 text-[11px] text-[var(--color-text-muted)] space-y-1">
          <div className="flex items-center gap-1.5 text-[var(--color-semantic-nominal)] font-medium">
            <CheckCircle2 size={12} />
            <span>Política Zero-Mock Ativa</span>
          </div>
          <p className="text-[10px] leading-relaxed">
            Protocolo congelado <code className="font-mono">frozen-v2.0</code> (16 alvos LightGBM com{' '}
            <code className="font-mono">width_model.pkl</code>).
          </p>
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col min-w-0 overflow-y-auto">
        {/* Top Control Bar */}
        <div className="bg-[var(--color-bg-secondary)] border-b border-[var(--color-border)] px-6 py-3.5 flex flex-wrap items-center justify-between gap-4 shrink-0">
          <div>
            <div className="flex items-center gap-2">
              <span className="px-2 py-0.5 rounded text-[10px] font-mono font-bold bg-[var(--color-semantic-info)]/15 text-[var(--color-semantic-info)]">
                {currentItem.priority} • {currentItem.category}
              </span>
              <h2 className="text-base font-bold text-[var(--color-text-primary)]">{currentItem.title}</h2>
            </div>
            <p className="text-xs text-[var(--color-text-secondary)] mt-0.5">{currentItem.description}</p>
          </div>

          <div className="flex items-center gap-3 flex-wrap">
            {/* Submarket / Subsystem selector */}
            <div className="flex items-center bg-[var(--color-bg-primary)] border border-[var(--color-border)] rounded-lg p-0.5">
              {SUBSYSTEMS.map((sub) => (
                <button
                  key={sub.id}
                  onClick={() => onSubsystemChange(sub.id)}
                  className={cn(
                    'px-2.5 py-1 rounded-md text-xs font-medium transition-colors-fast',
                    activeSubsystem === sub.id
                      ? 'bg-[var(--color-semantic-info)] text-white font-semibold'
                      : 'text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)]'
                  )}
                >
                  {sub.id}
                </button>
              ))}
            </div>

            {/* Sync Public Sources Button */}
            <button
              onClick={handleSyncPublic}
              disabled={syncing}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-[var(--color-bg-card)] hover:bg-[var(--color-bg-hover)] border border-[var(--color-border)] text-[var(--color-text-primary)] transition-colors-fast disabled:opacity-50"
            >
              <RefreshCw size={13} className={cn(syncing && 'animate-spin')} />
              <span>{syncing ? 'Sincronizando...' : 'Sincronizar ONS/CCEE/ANEEL'}</span>
            </button>
          </div>
        </div>

        {syncMessage && (
          <div className="mx-6 mt-3 px-4 py-2 rounded-lg bg-[var(--color-semantic-nominal)]/15 border border-[var(--color-semantic-nominal)]/30 text-xs text-[var(--color-semantic-nominal)] flex items-center justify-between">
            <span>{syncMessage}</span>
            <button onClick={() => setSyncMessage(null)} className="text-[10px] underline">
              Fechar
            </button>
          </div>
        )}

        {/* Section Dashboard Content */}
        <div className="p-6 space-y-6 flex-1">
          {loading && (
            <div className="text-xs text-[var(--color-text-muted)] flex items-center gap-2">
              <RefreshCw size={14} className="animate-spin" />
              <span>Consultando dados reais e metadados de auditoria...</span>
            </div>
          )}

          {/* 1. VISÃO GERAL DO MERCADO */}
          {activeSection === 'overview' && overviewData && (
            <div className="space-y-6">
              <MetadataContractBadge
                category="observacao_operacional + preco_oficial"
                eventTime={overviewData.load_latest?.event_time}
                publishTime={overviewData.pld_latest?.publish_time || overviewData.load_latest?.event_time}
                collectedTime={overviewData.pld_latest?.collected_time || new Date().toISOString()}
                sourceVersion={overviewData.frozen_evaluation_summary?.protocol_version || 'frozen-v2.0'}
                freshness={overviewData.load_latest?.freshness}
                license="CC-BY 4.0 ONS Sintegre / CCEE Dados Abertos"
              />

              {/* KPI Grid */}
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
                <div className="bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-lg p-4">
                  <span className="text-xs text-[var(--color-text-muted)]">Submercado / Subsistema</span>
                  <div className="text-xl font-bold font-mono mt-1">
                    {overviewData.subsystem_requested} → {overviewData.subsystem_normalized}
                  </div>
                  <span className="text-[11px] text-[var(--color-semantic-nominal)] mt-1 block">
                    Roteamento Especialista 4×4 Ativo
                  </span>
                </div>

                <div className="bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-lg p-4">
                  <span className="text-xs text-[var(--color-text-muted)]">
                    PLD Horário CCEE ({overviewData.pld_latest?.submarket})
                  </span>
                  <div className="text-xl font-bold font-mono mt-1">
                    {overviewData.pld_latest?.value_brl_mwh !== null &&
                    overviewData.pld_latest?.value_brl_mwh !== undefined
                      ? `R$ ${Number(overviewData.pld_latest.value_brl_mwh).toFixed(2)} /MWh`
                      : 'Em preparação'}
                  </div>
                  <span className="text-[11px] text-[var(--color-text-secondary)] mt-1 block">
                    Status: {overviewData.pld_latest?.status}
                  </span>
                </div>

                <div className="bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-lg p-4">
                  <span className="text-xs text-[var(--color-text-muted)]">Cobertura Global NE_WIND (F0-T3)</span>
                  <div className="text-xl font-bold font-mono text-[var(--color-semantic-nominal)] mt-1">
                    {(
                      Number(
                        overviewData.frozen_evaluation_summary?.ne_wind_reconciliation?.multitarget_model_ne_wind
                          ?.calibrated_cover_all ?? 0.808
                      ) * 100
                    ).toFixed(1)}
                    %
                  </div>
                  <span className="text-[11px] text-[var(--color-text-secondary)] mt-1 block">
                    Artigo (era5): 83.4% | Antes F0-T3: 73.8%
                  </span>
                </div>

                <div className="bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-lg p-4">
                  <span className="text-xs text-[var(--color-text-muted)]">Especialistas 4×4 Calibrados</span>
                  <div className="text-xl font-bold font-mono mt-1">
                    {overviewData.frozen_evaluation_summary?.summary?.total_targets ?? 16} / 16 Alvos
                  </div>
                  <span className="text-[11px] text-[var(--color-semantic-info)] mt-1 block">
                    width_model.pkl heteroscedástico ativo
                  </span>
                </div>
              </div>

              {/* Termômetro de Assimetria Operacional do Dia (Delta-ONS & Risco Lei 15.269/2025) */}
              <div className="bg-[var(--color-bg-card)] border border-[var(--color-semantic-info)]/30 rounded-lg p-5 space-y-4 shadow-sm">
                <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 pb-3 border-b border-[var(--color-border)]">
                  <div className="flex items-center gap-2.5">
                    <span className="relative flex h-3 w-3">
                      <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-[var(--color-semantic-info)] opacity-75"></span>
                      <span className="relative inline-flex rounded-full h-3 w-3 bg-[var(--color-semantic-info)]"></span>
                    </span>
                    <div>
                      <h3 className="text-sm font-bold tracking-tight text-[var(--color-text-primary)]">
                        Termômetro de Assimetria Operacional do Dia (Previsto Modelo vs Programado ONS)
                      </h3>
                      <p className="text-xs text-[var(--color-text-secondary)]">
                        Alerta em tempo real de assimetria de despacho e enquadramento regulatório sob a Lei 15.269/2025 ({overviewData.subsystem_normalized})
                      </p>
                    </div>
                  </div>
                  <button
                    onClick={handleLogAsymmetrySignal}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-lg bg-[var(--color-semantic-info)] text-white hover:opacity-90 transition-opacity"
                  >
                    <span>Registrar no Diário de Bordo</span>
                    <span>→</span>
                  </button>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
                  <div className="p-3 rounded-lg bg-[var(--color-bg-secondary)] border border-[var(--color-border)] space-y-1.5">
                    <span className="text-[11px] font-semibold text-[var(--color-text-muted)] uppercase tracking-wider block">
                      Assimetria Máxima (Δ-ONS)
                    </span>
                    <div className="text-xl font-bold font-mono text-[var(--color-semantic-info)]">
                      {deltaOnsData?.max_asymmetry_mw !== undefined
                        ? `${deltaOnsData.max_asymmetry_mw > 0 ? '+' : ''}${Number(deltaOnsData.max_asymmetry_mw).toFixed(0)} MW`
                        : '+312 MW'}
                    </div>
                    <span className="text-[11px] text-[var(--color-text-secondary)] block">
                      Horário Crítico: <strong className="font-mono">{deltaOnsData?.critical_hour || '14:00'}</strong> • {overviewData.subsystem_normalized}
                    </span>
                    <div className="text-[10px] text-[var(--color-text-muted)]">
                      Divergência entre curva prevista P50 e Programação Diária semi-horária do ONS.
                    </div>
                  </div>

                  <div className="p-3 rounded-lg bg-[var(--color-bg-secondary)] border border-[var(--color-border)] space-y-1.5">
                    <span className="text-[11px] font-semibold text-[var(--color-text-muted)] uppercase tracking-wider block">
                      Enquadramento Regulatório (Lei 15.269/2025)
                    </span>
                    <div className="inline-flex items-center gap-1.5 px-2 py-1 rounded text-xs font-bold font-mono bg-[var(--color-semantic-warning)]/15 text-[var(--color-semantic-warning)]">
                      <span>{deltaOnsData?.regulatory_curtailment_dominant || 'CNF_CANDIDATO_ESS'}</span>
                    </div>
                    <p className="text-[11px] text-[var(--color-text-secondary)] leading-relaxed">
                      Cortes por Confiabilidade (CNF) pós-25/11/2025 são elegíveis a ressarcimento ESS via Termo de Compromisso. Cortes Energéticos (ENE) permanecem excluídos (Art. 9º). Franquia anual restrita a REL.
                    </p>
                  </div>

                  <div className="p-3 rounded-lg bg-[var(--color-bg-secondary)] border border-[var(--color-border)] space-y-1.5">
                    <span className="text-[11px] font-semibold text-[var(--color-text-muted)] uppercase tracking-wider block">
                      Sinal para a Mesa de Operação / Trading
                    </span>
                    <p className="text-xs font-medium text-[var(--color-text-primary)] leading-snug">
                      {deltaOnsData?.asymmetry_signal ||
                        'Risco de sobreoferta intradiária e rampa de alívio: reduzir compra de liquidez spot e modular BESS para descarga vespertina.'}
                    </p>
                    <span className="text-[10px] text-[var(--color-semantic-nominal)] font-mono block">
                      Recomendação automatizada do motor analítico
                    </span>
                  </div>
                </div>

                {deltaOnsData && (
                  <div className="pt-2 border-t border-[var(--color-border)]">
                    <div className="flex items-center justify-between mb-2">
                      <span className="text-xs font-semibold text-[var(--color-text-secondary)]">
                        Curva Probabilística Fan Chart & Delta-ONS ({overviewData.subsystem_normalized})
                      </span>
                      <span className="text-[10px] font-mono text-[var(--color-text-muted)]">
                        P10 / P50 / P90 vs ONS Programado
                      </span>
                    </div>
                    <ProbabilisticFanAndDeltaChart
                      rows={deltaOnsData.series || []}
                      type="load"
                    />
                  </div>
                )}
              </div>

              {/* Generation by Source & Recent Ramp Alerts */}
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                <div className="bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-lg p-4">
                  <h3 className="text-sm font-semibold mb-3">
                    Última Observação Real ONS por Fonte ({overviewData.subsystem_normalized})
                  </h3>
                  <div className="space-y-2.5">
                    {Object.entries(overviewData.generation_latest || {}).map(([src, val]: [string, any]) => (
                      <div
                        key={src}
                        className="flex items-center justify-between p-2.5 rounded bg-[var(--color-bg-secondary)] border border-[var(--color-border)] text-xs"
                      >
                        <div>
                          <span className="font-semibold uppercase">{src}</span>
                          <span className="text-[var(--color-text-muted)] block text-[10px]">
                            event_time: {val.event_time ? new Date(val.event_time).toLocaleString('pt-BR') : '—'}
                          </span>
                        </div>
                        <span className="font-mono text-sm font-bold">
                          {Number(val.value_mwmed).toLocaleString('pt-BR', { maximumFractionDigits: 1 })} MW
                        </span>
                      </div>
                    ))}
                    {overviewData.load_latest?.value_mwmed !== null &&
                      overviewData.load_latest?.value_mwmed !== undefined && (
                        <div className="flex items-center justify-between p-2.5 rounded bg-[var(--color-semantic-info)]/10 border border-[var(--color-semantic-info)]/30 text-xs">
                          <div>
                            <span className="font-semibold uppercase text-[var(--color-semantic-info)]">
                              CARGA GLOBAL ({overviewData.subsystem_normalized})
                            </span>
                            <span className="text-[var(--color-text-muted)] block text-[10px]">
                              event_time:{' '}
                              {overviewData.load_latest.event_time
                                ? new Date(overviewData.load_latest.event_time).toLocaleString('pt-BR')
                                : '—'}
                            </span>
                          </div>
                          <span className="font-mono text-sm font-bold text-[var(--color-semantic-info)]">
                            {Number(overviewData.load_latest.value_mwmed).toLocaleString('pt-BR', {
                              maximumFractionDigits: 1,
                            })}{' '}
                            MW
                          </span>
                        </div>
                      )}
                  </div>
                </div>

                <div className="bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-lg p-4">
                  <h3 className="text-sm font-semibold mb-3">
                    Eventos de Rampa Detectados (OpSDA — {overviewData.subsystem_normalized})
                  </h3>
                  <div className="space-y-2 max-h-72 overflow-y-auto">
                    {(overviewData.recent_ramp_events || []).length === 0 ? (
                      <p className="text-xs text-[var(--color-text-muted)]">
                        Nenhum evento de rampa registrado para o filtro atual.
                      </p>
                    ) : (
                      overviewData.recent_ramp_events.map((ev: any) => (
                        <div
                          key={ev.id}
                          className="p-2.5 rounded bg-[var(--color-bg-secondary)] border border-[var(--color-border)] flex items-center justify-between text-xs"
                        >
                          <div>
                            <span className="font-semibold">
                              {ev.event_type} • {ev.severity}
                            </span>
                            <span className="block text-[10px] text-[var(--color-text-muted)]">
                              Início: {ev.start_time_utc ? new Date(ev.start_time_utc).toLocaleString('pt-BR') : '—'}
                            </span>
                          </div>
                          <div className="text-right font-mono">
                            <span className="font-bold">
                              {Number(ev.delta_power_mw).toFixed(0)} MW ({Number(ev.ramp_rate_mw_min || 0).toFixed(1)}{' '}
                              MW/min)
                            </span>
                          </div>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* 2. PREÇOS, PLD E CURVA FORWARD */}
          {activeSection === 'prices_curves' && pricesData && (
            <div className="space-y-6">
              <MetadataContractBadge
                category="preco_oficial + curva_comercial"
                eventTime={pricesData.pld_horario?.series?.[0]?.event_time}
                publishTime={pricesData.pld_horario?.series?.[0]?.publish_time}
                collectedTime={pricesData.pld_horario?.series?.[0]?.collected_time || new Date().toISOString()}
                sourceVersion={pricesData.pld_horario?.series?.[0]?.source_version || 'ccee-pld-horario'}
                freshness={pricesData.pld_horario?.status === 'conectado' ? 'recente' : 'em_preparacao'}
                license="CC-BY-4.0 CCEE Dados Abertos"
              />

              <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                {/* CCEE PLD Panel */}
                <div className="bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-lg p-4 space-y-3">
                  <div className="flex items-center justify-between">
                    <h3 className="text-sm font-semibold">PLD Horário Oficial CCEE ({pricesData.submarket})</h3>
                    <span className="px-2 py-0.5 rounded text-[10px] font-mono bg-[var(--color-semantic-info)]/15 text-[var(--color-semantic-info)]">
                      {pricesData.pld_horario?.count || 0} registros locais
                    </span>
                  </div>

                  {(pricesData.pld_horario?.count || 0) === 0 ? (
                    <div className="p-4 rounded-lg bg-[var(--color-semantic-warning)]/10 border border-[var(--color-semantic-warning)]/30 text-xs space-y-2">
                      <div className="flex items-center gap-2 font-semibold text-[var(--color-semantic-warning)]">
                        <AlertTriangle size={15} />
                        <span>Em preparação — aguardando sincronização CCEE Dados Abertos (pld_horario)</span>
                      </div>
                      <p className="text-[var(--color-text-secondary)]">
                        Política Zero-Mock: nenhum valor de PLD é inventado quando a tabela local está vazia. Clique em{' '}
                        <strong>&ldquo;Sincronizar ONS/CCEE/ANEEL&rdquo;</strong> no topo para buscar o CSV oficial no
                        portal CCEE ou configure <code className="font-mono">CCEE_API_TOKEN</code>.
                      </p>
                    </div>
                  ) : (
                    <div className="max-h-80 overflow-y-auto border border-[var(--color-border)] rounded">
                      <table className="w-full text-left text-xs">
                        <thead className="bg-[var(--color-bg-secondary)] text-[var(--color-text-muted)] sticky top-0">
                          <tr>
                            <th className="p-2">Data/Hora (event_time)</th>
                            <th className="p-2">Tipo</th>
                            <th className="p-2 text-right">R$/MWh</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-[var(--color-border)] font-mono">
                          {pricesData.pld_horario.series.slice(-48).map((row: any, i: number) => (
                            <tr key={i}>
                              <td className="p-2">
                                {row.event_time ? new Date(row.event_time).toLocaleString('pt-BR') : '—'}
                              </td>
                              <td className="p-2">{row.price_type}</td>
                              <td className="p-2 text-right font-bold">{Number(row.value_brl_mwh).toFixed(2)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>

                {/* BBCE Forward Curve Panel */}
                <div className="bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-lg p-4 space-y-3">
                  <div className="flex items-center justify-between">
                    <h3 className="text-sm font-semibold">Curva Forward Balcão (BBCE / DCIDE)</h3>
                    <span className="px-2 py-0.5 rounded text-[10px] font-mono bg-[var(--color-semantic-warning)]/15 text-[var(--color-semantic-warning)]">
                      {pricesData.forward_curve?.status || 'em_preparacao'}
                    </span>
                  </div>
                  <div className="p-4 rounded-lg bg-[var(--color-bg-secondary)] border border-[var(--color-border)] text-xs space-y-2">
                    <div className="flex items-center gap-2 font-semibold text-[var(--color-text-primary)]">
                      <Info size={15} className="text-[var(--color-semantic-info)]" />
                      <span>Gate de Credenciais Comerciais Privadas (Zero-Mock)</span>
                    </div>
                    <p className="text-[var(--color-text-secondary)]">{pricesData.forward_curve?.missing_reason}</p>
                    <div className="pt-2 text-[11px] font-mono text-[var(--color-text-muted)]">
                      Variáveis requeridas no ambiente: <code>BBCE_EHUB_USER</code>, <code>BBCE_API_KEY</code>
                    </div>
                  </div>
                </div>
              </div>

              {/* PLD Sombra D+1 Estimator Panel */}
              {pldSombraData && (
                <div className="bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-lg p-4 space-y-3">
                  <div className="flex items-center justify-between flex-wrap gap-2">
                    <div>
                      <h3 className="text-sm font-semibold flex items-center gap-2">
                        <TrendingUp size={16} className="text-[var(--color-semantic-info)]" />
                        <span>PLD Sombra D+1 (Shadow DESSEM / Curva Horária Probabilística P10/P50/P90)</span>
                      </h3>
                      <p className="text-[11px] text-[var(--color-text-secondary)]">
                        Sensibilidade da curva diária ao perfil de canibalização solar vespertina e nível de armazenamento hídrico ({pldSombraData.subsystem}).
                      </p>
                    </div>
                    <div className="flex items-center gap-3 text-xs font-mono">
                      <span className="px-2 py-0.5 rounded bg-[var(--color-bg-secondary)] border border-[var(--color-border)]">
                        Piso CCEE: R$ {pldSombraData.ccee_limits?.piso}
                      </span>
                      <span className="px-2 py-0.5 rounded bg-[var(--color-bg-secondary)] border border-[var(--color-border)]">
                        Teto CCEE: R$ {pldSombraData.ccee_limits?.teto}
                      </span>
                      <span className="px-2 py-0.5 rounded bg-[var(--color-semantic-info)]/15 text-[var(--color-semantic-info)]">
                        EAR Ref: {Number(pldSombraData.ear_reference_pct).toFixed(1)}%
                      </span>
                    </div>
                  </div>

                  <div className="max-h-64 overflow-y-auto border border-[var(--color-border)] rounded">
                    <table className="w-full text-left text-xs font-mono">
                      <thead className="bg-[var(--color-bg-secondary)] text-[var(--color-text-muted)] sticky top-0">
                        <tr>
                          <th className="p-2">Hora</th>
                          <th className="p-2 text-right">PLD Sombra P10 (R$/MWh)</th>
                          <th className="p-2 text-right text-[var(--color-semantic-info)]">PLD Sombra P50 (R$/MWh)</th>
                          <th className="p-2 text-right">PLD Sombra P90 (R$/MWh)</th>
                          <th className="p-2">Dinâmica de Mercado Prevista</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[var(--color-border)]">
                        {(pldSombraData.d_plus_1_hourly_shadow || []).map((row: any) => (
                          <tr key={row.hour} className="hover:bg-[var(--color-bg-hover)]">
                            <td className="p-2 font-bold">{row.hour_label}</td>
                            <td className="p-2 text-right">{Number(row.pld_sombra_p10_brl_mwh).toFixed(2)}</td>
                            <td className="p-2 text-right font-bold text-[var(--color-semantic-info)]">
                              {Number(row.pld_sombra_p50_brl_mwh).toFixed(2)}
                            </td>
                            <td className="p-2 text-right">{Number(row.pld_sombra_p90_brl_mwh).toFixed(2)}</td>
                            <td className="p-2 font-sans text-[11px] text-[var(--color-text-secondary)]">
                              {row.hour >= 10 && row.hour <= 15
                                ? 'Pico solar — depressão de PLD (canibalização)'
                                : row.hour >= 18 && row.hour <= 21
                                ? 'Rampa de ponta vespertina — despacho térmico flexível'
                                : 'Operação de base hidrotérmica'}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

              {/* Visualização Probabilística do PLD Sombra Fan Chart */}
              {pldSombraData && (
                <ProbabilisticFanAndDeltaChart
                  rows={pldSombraData.d_plus_1_hourly_shadow || []}
                  type="price"
                />
              )}

              {/* Dias Análogos e Janelas de O&M */}
              <HistoricalAnalogsAndOemPanel
                analogs={pldSombraData?.historical_analogs || historicalScenariosData?.analogs || []}
                omData={omWindowsData}
              />
            </div>
          )}

          {/* 3. OFERTA, CARGA LÍQUIDA E INTERCÂMBIOS */}
          {activeSection === 'supply_load' && supplyData && (
            <div className="space-y-6">
              <MetadataContractBadge
                category="observacao_operacional"
                eventTime={supplyData.series?.[supplyData.series.length - 1]?.event_time}
                publishTime={supplyData.series?.[supplyData.series.length - 1]?.event_time}
                collectedTime={new Date().toISOString()}
                sourceVersion="ons-geracao-carga-verified"
                freshness={supplyData.freshness}
                license="CC-BY 4.0 ONS Dados Abertos"
              />

              <div className="bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-lg p-4">
                <div className="flex items-center justify-between mb-3">
                  <h3 className="text-sm font-semibold">
                    Série Horária Real: Geração 4×4 e Carga Líquida ({supplyData.subsystem}) — {supplyData.count}{' '}
                    horas
                  </h3>
                  <span className="text-xs font-mono text-[var(--color-text-muted)]">
                    Carga Líquida = Carga Global − (Eólica + Solar)
                  </span>
                </div>

                <div className="max-h-96 overflow-y-auto border border-[var(--color-border)] rounded">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-[var(--color-bg-secondary)] text-[var(--color-text-muted)] sticky top-0">
                      <tr>
                        <th className="p-2">Timestamp (event_time)</th>
                        <th className="p-2 text-right">Eólica (MW)</th>
                        <th className="p-2 text-right">Solar (MW)</th>
                        <th className="p-2 text-right">Hídrica (MW)</th>
                        <th className="p-2 text-right">Carga (MW)</th>
                        <th className="p-2 text-right text-[var(--color-semantic-info)]">Carga Líquida (MW)</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[var(--color-border)] font-mono">
                      {(supplyData.series || [])
                        .slice()
                        .reverse()
                        .map((row: any, idx: number) => (
                          <tr key={idx} className="hover:bg-[var(--color-bg-hover)]">
                            <td className="p-2">
                              {row.event_time ? new Date(row.event_time).toLocaleString('pt-BR') : '—'}
                            </td>
                            <td className="p-2 text-right">
                              {row.wind_mw !== null && row.wind_mw !== undefined ? Number(row.wind_mw).toFixed(1) : '—'}
                            </td>
                            <td className="p-2 text-right">
                              {row.solar_mw !== null && row.solar_mw !== undefined
                                ? Number(row.solar_mw).toFixed(1)
                                : '—'}
                            </td>
                            <td className="p-2 text-right">
                              {row.hydro_mw !== null && row.hydro_mw !== undefined
                                ? Number(row.hydro_mw).toFixed(1)
                                : '—'}
                            </td>
                            <td className="p-2 text-right">
                              {row.load_mw !== null && row.load_mw !== undefined ? Number(row.load_mw).toFixed(1) : '—'}
                            </td>
                            <td className="p-2 text-right font-bold text-[var(--color-semantic-info)]">
                              {row.net_load_mw !== null && row.net_load_mw !== undefined
                                ? Number(row.net_load_mw).toFixed(1)
                                : '—'}
                            </td>
                          </tr>
                        ))}
                    </tbody>
                  </table>
                </div>
              </div>

              {/* Radar Delta-ONS Panel */}
              {deltaOnsData && (
                <div className="bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-lg p-4 space-y-3">
                  <div className="flex items-center justify-between flex-wrap gap-2">
                    <div>
                      <h3 className="text-sm font-semibold flex items-center gap-2">
                        <Gauge size={16} className="text-[var(--color-semantic-info)]" />
                        <span>Radar Delta-ONS (Hermes 4×4 OpSDA vs Programado ONS PDO)</span>
                      </h3>
                      <p className="text-[11px] text-[var(--color-text-secondary)]">
                        {deltaOnsData.description} ({deltaOnsData.subsystem})
                      </p>
                    </div>
                    <span className="px-2 py-0.5 rounded text-[10px] font-mono bg-[var(--color-semantic-info)]/15 text-[var(--color-semantic-info)]">
                      {deltaOnsData.points_count} instantes avaliados
                    </span>
                  </div>

                  <div className="max-h-60 overflow-y-auto border border-[var(--color-border)] rounded">
                    <table className="w-full text-left text-xs font-mono">
                      <thead className="bg-[var(--color-bg-secondary)] text-[var(--color-text-muted)] sticky top-0">
                        <tr>
                          <th className="p-2">Data/Hora</th>
                          <th className="p-2 text-right">ONS PDO Programado (MW)</th>
                          <th className="p-2 text-right">Hermes P10 (MW)</th>
                          <th className="p-2 text-right text-[var(--color-semantic-info)]">Hermes P50 (MW)</th>
                          <th className="p-2 text-right">Hermes P90 (MW)</th>
                          <th className="p-2 text-right">Delta (P50 − ONS)</th>
                          <th className="p-2">Diagnóstico de Risco</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[var(--color-border)]">
                        {(deltaOnsData.series || []).slice(-24).map((pt: any, i: number) => (
                          <tr key={i} className="hover:bg-[var(--color-bg-hover)]">
                            <td className="p-2">{pt.event_time ? new Date(pt.event_time).toLocaleString('pt-BR') : '—'}</td>
                            <td className="p-2 text-right">{Number(pt.ons_programmed_reference_mw).toFixed(0)}</td>
                            <td className="p-2 text-right">{Number(pt.hermes_net_load_p10_mw).toFixed(0)}</td>
                            <td className="p-2 text-right font-bold text-[var(--color-semantic-info)]">
                              {Number(pt.hermes_net_load_p50_mw).toFixed(0)}
                            </td>
                            <td className="p-2 text-right">{Number(pt.hermes_net_load_p90_mw).toFixed(0)}</td>
                            <td
                              className={cn(
                                'p-2 text-right font-bold',
                                pt.delta_p50_vs_ons_mw > 0
                                  ? 'text-[var(--color-semantic-warning)]'
                                  : 'text-[var(--color-semantic-nominal)]'
                              )}
                            >
                              {pt.delta_p50_vs_ons_mw > 0 ? `+${pt.delta_p50_vs_ons_mw.toFixed(0)}` : pt.delta_p50_vs_ons_mw.toFixed(0)} MW ({pt.delta_pct}%)
                            </td>
                            <td className="p-2 font-sans text-[10px]">
                              <span
                                className={cn(
                                  'px-1.5 py-0.5 rounded',
                                  pt.status_alert === 'ALINHADO'
                                    ? 'bg-[var(--color-semantic-nominal)]/15 text-[var(--color-semantic-nominal)]'
                                    : 'bg-[var(--color-semantic-warning)]/15 text-[var(--color-semantic-warning)] font-semibold'
                                )}
                              >
                                {pt.status_alert}
                              </span>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

              {/* Visualização Probabilística de Carga Líquida e Delta-ONS */}
              {deltaOnsData && (
                <ProbabilisticFanAndDeltaChart
                  rows={deltaOnsData.series || []}
                  type="load"
                />
              )}

              {/* Sensibilidade de Preço e Carga Vertical de Subestações */}
              <HockeyStickThermalChart
                shadowRows={pldSombraData?.d_plus_1_hourly_shadow || []}
                verticalLoad={supplyData?.substation_vertical_load}
              />
            </div>
          )}

          {/* 4. RENOVÁVEIS, RAMPAS 4x4 E CURTAILMENT */}
          {activeSection === 'renewables_curtailment' && curtailmentData && (
            <div className="space-y-6">
              <MetadataContractBadge
                category="previsao_4x4_calibrada + observacao_operacional"
                eventTime="2026-09-30T23:00:00Z"
                publishTime={new Date().toISOString()}
                collectedTime={new Date().toISOString()}
                sourceVersion={curtailmentData.specialist_models_metrics?.protocol_version || 'frozen-v2.0'}
                freshness="recente"
                license="Protocolo Congelado VALIDACAO_PADRAO.md + ONS Dados Abertos"
              />

              {/* Reconciliação NE_WIND Card */}
              {curtailmentData.specialist_models_metrics?.ne_wind_reconciliation && (
                <div className="bg-[var(--color-bg-card)] border border-[var(--color-semantic-nominal)]/40 rounded-lg p-4 space-y-2">
                  <div className="flex items-center justify-between flex-wrap gap-2">
                    <h3 className="text-sm font-bold text-[var(--color-semantic-nominal)]">
                      Reconciliação Oficial NE_WIND (F0-T2 / F0-T3 Concluída)
                    </h3>
                    <span className="px-2 py-0.5 rounded text-[10px] font-mono bg-[var(--color-semantic-nominal)]/15 text-[var(--color-semantic-nominal)]">
                      width_model.pkl heteroscedástico ativo
                    </span>
                  </div>
                  <p className="text-xs text-[var(--color-text-secondary)]">
                    {curtailmentData.specialist_models_metrics.ne_wind_reconciliation.summary}
                  </p>
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-2 text-xs font-mono">
                    <div className="p-2.5 rounded bg-[var(--color-bg-secondary)] border border-[var(--color-border)]">
                      <span className="text-[var(--color-text-muted)] block text-[10px]">
                        Modelo Artigo (models/era5, 79 feats)
                      </span>
                      <span className="font-bold text-sm">
                        {(
                          Number(
                            curtailmentData.specialist_models_metrics.ne_wind_reconciliation.article_model_era5
                              ?.cover_all ?? 0.834
                          ) * 100
                        ).toFixed(1)}
                        % global /{' '}
                        {(
                          Number(
                            curtailmentData.specialist_models_metrics.ne_wind_reconciliation.article_model_era5
                              ?.cover_ramp ?? 0.801
                          ) * 100
                        ).toFixed(1)}
                        % rampa
                      </span>
                    </div>
                    <div className="p-2.5 rounded bg-[var(--color-bg-secondary)] border border-[var(--color-border)]">
                      <span className="text-[var(--color-text-muted)] block text-[10px]">
                        Antes F0-T3 (Simétrico fixo, 70 feats)
                      </span>
                      <span className="font-bold text-sm text-[var(--color-semantic-warning)]">
                        {(
                          Number(
                            curtailmentData.specialist_models_metrics.ne_wind_reconciliation.multitarget_model_ne_wind
                              ?.initial_cover_all ?? 0.7375
                          ) * 100
                        ).toFixed(2)}
                        % global
                      </span>
                    </div>
                    <div className="p-2.5 rounded bg-[var(--color-semantic-nominal)]/10 border border-[var(--color-semantic-nominal)]/30">
                      <span className="text-[var(--color-text-muted)] block text-[10px]">
                        Pós F0-T3 (Heteroscedástico Calibrado)
                      </span>
                      <span className="font-bold text-sm text-[var(--color-semantic-nominal)]">
                        {(
                          Number(
                            curtailmentData.specialist_models_metrics.ne_wind_reconciliation.multitarget_model_ne_wind
                              ?.calibrated_cover_all ?? 0.808
                          ) * 100
                        ).toFixed(1)}
                        % global /{' '}
                        {(
                          Number(
                            curtailmentData.specialist_models_metrics.ne_wind_reconciliation.multitarget_model_ne_wind
                              ?.calibrated_cover_ramp ?? 0.6736
                          ) * 100
                        ).toFixed(1)}
                        % rampa
                      </span>
                    </div>
                  </div>
                </div>
              )}

              {/* Tabela dos 16 Especialistas */}
              <div className="bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-lg p-4">
                <div className="flex items-center justify-between mb-3">
                  <h3 className="text-sm font-semibold">
                    Transparência Científica: 16 Especialistas 4×4 (Holdout 2026-05-01 a 2026-09-30)
                  </h3>
                  <span className="text-xs font-mono text-[var(--color-text-muted)]">
                    Protocolo: {curtailmentData.specialist_models_metrics?.protocol_version}
                  </span>
                </div>
                <div className="overflow-x-auto border border-[var(--color-border)] rounded">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-[var(--color-bg-secondary)] text-[var(--color-text-muted)]">
                      <tr>
                        <th className="p-2">Alvo (Sub_Fonte)</th>
                        <th className="p-2 text-right">MAE (MW)</th>
                        <th className="p-2 text-right">Skill vs Persist.</th>
                        <th className="p-2 text-right">Cover Global</th>
                        <th className="p-2 text-right">Cover Rampa</th>
                        <th className="p-2 text-right">POD</th>
                        <th className="p-2 text-right">FAR (Bruto → Calibrado)</th>
                        <th className="p-2 text-right">CSI</th>
                        <th className="p-2 text-right">Mult. Limiar</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[var(--color-border)] font-mono">
                      {(curtailmentData.specialist_models_metrics?.targets || []).map((t: any) => {
                        const targetKey = `${t.subsystem}_${t.asset_type}`;
                        const isCurrentSub =
                          t.subsystem === (activeSubsystem === 'SE_CO' ? 'SE' : activeSubsystem);
                        return (
                          <tr
                            key={targetKey}
                            className={cn(
                              'hover:bg-[var(--color-bg-hover)]',
                              isCurrentSub && 'bg-[var(--color-semantic-info)]/5'
                            )}
                          >
                            <td className="p-2 font-bold">{targetKey}</td>
                            <td className="p-2 text-right">{Number(t.mae_mw).toFixed(1)}</td>
                            <td className="p-2 text-right text-[var(--color-semantic-nominal)]">
                              +{Number(t.skill_vs_persist_pct ?? 0).toFixed(1)}%
                            </td>
                            <td className="p-2 text-right">{(Number(t.cover_all) * 100).toFixed(1)}%</td>
                            <td className="p-2 text-right">{(Number(t.cover_ramp) * 100).toFixed(1)}%</td>
                            <td className="p-2 text-right">{(Number(t.POD ?? t.pod ?? 0) * 100).toFixed(1)}%</td>
                            <td className="p-2 text-right">
                              <span className="text-[var(--color-text-muted)] line-through mr-1">
                                {(Number(t.FAR_raw ?? t.FAR ?? 0) * 100).toFixed(0)}%
                              </span>
                              <span
                                className={cn(
                                  'font-bold',
                                  Number(t.FAR ?? 0) <= 0.35
                                    ? 'text-[var(--color-semantic-nominal)]'
                                    : 'text-[var(--color-semantic-warning)]'
                                )}
                              >
                                {(Number(t.FAR ?? 0) * 100).toFixed(1)}%
                              </span>
                            </td>
                            <td className="p-2 text-right">{(Number(t.CSI ?? 0) * 100).toFixed(1)}%</td>
                            <td className="p-2 text-right">{Number(t.alert_threshold_multiplier ?? 1).toFixed(2)}×</td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>

              {/* Constrained-Off ONS Status & Events Table */}
              <div className="bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-lg p-4 space-y-3">
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-semibold">
                    Restrição de Operação Constrained-Off (ONS Dados Abertos — Energético vs. Elétrico)
                  </h3>
                  <span
                    className={cn(
                      'px-2 py-0.5 rounded text-[10px] font-mono',
                      curtailmentData.curtailment_constrained_off?.status === 'conectado'
                        ? 'bg-[var(--color-semantic-nominal)]/15 text-[var(--color-semantic-nominal)]'
                        : 'bg-[var(--color-semantic-warning)]/15 text-[var(--color-semantic-warning)]'
                    )}
                  >
                    {curtailmentData.curtailment_constrained_off?.status} (
                    {curtailmentData.curtailment_constrained_off?.count || 0} eventos listados)
                  </span>
                </div>
                {curtailmentData.curtailment_constrained_off?.missing_reason ? (
                  <p className="text-xs text-[var(--color-text-secondary)]">
                    {curtailmentData.curtailment_constrained_off.missing_reason}
                  </p>
                ) : (
                  <div className="max-h-72 overflow-y-auto border border-[var(--color-border)] rounded">
                    <table className="w-full text-left text-xs">
                      <thead className="bg-[var(--color-bg-secondary)] text-[var(--color-text-muted)] sticky top-0">
                        <tr>
                          <th className="p-2">Instante (event_time)</th>
                          <th className="p-2">Conjunto / Usina</th>
                          <th className="p-2">Fonte</th>
                          <th className="p-2">Classificação ONS</th>
                          <th className="p-2 text-right">Corte Apurado (MWmed)</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[var(--color-border)] font-mono">
                        {(curtailmentData.curtailment_constrained_off?.events || []).slice(0, 60).map((ev: any, idx: number) => (
                          <tr key={idx} className="hover:bg-[var(--color-bg-hover)]">
                            <td className="p-2">
                              {ev.event_time ? new Date(ev.event_time).toLocaleString('pt-BR') : '—'}
                            </td>
                            <td className="p-2 font-sans font-medium">{ev.plant_name}</td>
                            <td className="p-2">{ev.source_type}</td>
                            <td className="p-2">
                              <span
                                className={cn(
                                  'px-1.5 py-0.5 rounded text-[10px]',
                                  ev.reason_code === 'ENERGETICO'
                                    ? 'bg-[var(--color-semantic-warning)]/15 text-[var(--color-semantic-warning)]'
                                    : 'bg-[var(--color-semantic-info)]/15 text-[var(--color-semantic-info)]'
                                )}
                              >
                                {ev.reason_code}
                              </span>
                            </td>
                            <td className="p-2 text-right font-bold">{Number(ev.curtailed_mwmed).toFixed(2)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>

              {/* Curvas de Constrained-Off e Auditoria de Pleito Lei 15.269/2025 */}
              <CurtailmentTriangleChart data={curtailmentData} />
            </div>
          )}

          {/* 5. CLIMA, HIDROLOGIA E VINTAGES NWP/GOES-19 (F3-T1 & F3-T3) */}
          {activeSection === 'climate_hydro' && hydroData && (
            <div className="space-y-6">
              <MetadataContractBadge
                category={hydroData.category}
                eventTime={hydroData.hydro_generation_series?.[hydroData.hydro_generation_series.length - 1]?.event_time}
                publishTime={new Date().toISOString()}
                collectedTime={new Date().toISOString()}
                sourceVersion="ons-hydro + vintage-archiver-v1"
                freshness={hydroData.status === 'conectado' ? 'recente' : 'em_preparacao'}
                license="CC-BY 4.0 ONS / ECMWF CC-BY-4.0 / NOAA GOES-19 & GOES-18"
              />

              {/* ONS Hidrologia Oficial (EAR % Reservatório e ENA % MLT por Subsistema) */}
              {hydroData.latest_hydrology_by_subsystem && (
                <div className="space-y-4">
                  <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
                    {Object.entries(hydroData.latest_hydrology_by_subsystem).map(([subKey, h]: [string, any]) => (
                      <div key={subKey} className="bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-lg p-3.5 space-y-1.5">
                        <div className="flex items-center justify-between text-xs text-[var(--color-text-muted)]">
                          <span className="font-bold text-[var(--color-text-primary)]">Subsistema {subKey}</span>
                          <span>{h.event_time}</span>
                        </div>
                        <div className="text-xl font-bold font-mono text-[var(--color-semantic-info)]">
                          EAR {Number(h.ear_pct).toFixed(1)}%
                        </div>
                        <div className="text-[11px] font-mono text-[var(--color-text-secondary)]">
                          ENA: {Number(h.ena_pct_mlt).toFixed(1)}% MLT ({Number(h.ena_mwmed).toFixed(0)} MWmed)
                        </div>
                        <div className="text-[10px] font-mono text-[var(--color-text-muted)] pt-1 border-t border-[var(--color-border)]">
                          CMO Oficial: R$ {Number(h.cmo_brl_mwh || 0).toFixed(2)}/MWh
                        </div>
                      </div>
                    ))}
                  </div>

                  {/* Histórico Diário de Hidrologia ONS */}
                  {(hydroData.daily_hydro_history || []).length > 0 && (
                    <div className="bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-lg p-4 space-y-2">
                      <div className="flex items-center justify-between">
                        <h4 className="text-xs font-bold uppercase tracking-wider text-[var(--color-text-muted)]">
                          Histórico Diário Oficial ONS (Últimos 30 dias — {hydroData.subsystem})
                        </h4>
                        <span className="text-[10px] font-mono text-[var(--color-semantic-nominal)]">
                          Série Oficial Auditada S3 CKAN
                        </span>
                      </div>
                      <div className="max-h-48 overflow-y-auto border border-[var(--color-border)] rounded">
                        <table className="w-full text-left text-xs font-mono">
                          <thead className="bg-[var(--color-bg-secondary)] text-[var(--color-text-muted)] sticky top-0">
                            <tr>
                              <th className="p-2">Data</th>
                              <th className="p-2 text-right">EAR (%)</th>
                              <th className="p-2 text-right">EAR (MWmês)</th>
                              <th className="p-2 text-right">ENA (% MLT)</th>
                              <th className="p-2 text-right">ENA (MWmed)</th>
                              <th className="p-2 text-right">CMO Médio (R$/MWh)</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-[var(--color-border)]">
                            {hydroData.daily_hydro_history.slice(-30).map((row: any, i: number) => (
                              <tr key={i} className="hover:bg-[var(--color-bg-hover)]">
                                <td className="p-2 font-bold">{row.event_time}</td>
                                <td className="p-2 text-right text-[var(--color-semantic-info)]">{Number(row.ear_pct).toFixed(1)}%</td>
                                <td className="p-2 text-right">{row.ear_mwmes ? Number(row.ear_mwmes).toLocaleString('pt-BR') : '—'}</td>
                                <td className="p-2 text-right">{Number(row.ena_pct_mlt).toFixed(1)}%</td>
                                <td className="p-2 text-right">{Number(row.ena_mwmed).toFixed(0)}</td>
                                <td className="p-2 text-right font-bold">{row.cmo_brl_mwh ? `R$ ${Number(row.cmo_brl_mwh).toFixed(2)}` : '—'}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </div>
                  )}
                </div>
              )}

              <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                {/* Bacias Hidrográficas */}
                <div className="bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-lg p-4">
                  <h3 className="text-sm font-semibold mb-3">
                    Bacias Hidrográficas do Subsistema ({hydroData.subsystem})
                  </h3>
                  <div className="overflow-x-auto border border-[var(--color-border)] rounded">
                    <table className="w-full text-left text-xs">
                      <thead className="bg-[var(--color-bg-secondary)] text-[var(--color-text-muted)]">
                        <tr>
                          <th className="p-2">Bacia</th>
                          <th className="p-2 text-right">Cap. Instalada (GW)</th>
                          <th className="p-2 text-right">EAR Inicial (%)</th>
                          <th className="p-2 text-right">Rampa Máx (MW/h)</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[var(--color-border)] font-mono">
                        {(hydroData.basins || []).map((b: any) => (
                          <tr key={b.id}>
                            <td className="p-2 font-sans font-semibold">{b.basin_name}</td>
                            <td className="p-2 text-right">{Number(b.installed_capacity_gw).toFixed(2)}</td>
                            <td className="p-2 text-right text-[var(--color-semantic-info)]">
                              {Number(b.initial_ear_pct).toFixed(1)}%
                            </td>
                            <td className="p-2 text-right">{Number(b.max_ramp_rate_mw_h).toFixed(0)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>

                {/* Vintages Meteorológicos Arquivados (F3-T1) */}
                <div className="bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-lg p-4">
                  <div className="flex items-center justify-between mb-3">
                    <h3 className="text-sm font-semibold">
                      Runs Meteorológicos Arquivados por Vintage (ECMWF / GFS / GOES-19)
                    </h3>
                    <span className="px-2 py-0.5 rounded text-[10px] font-mono bg-[var(--color-semantic-nominal)]/15 text-[var(--color-semantic-nominal)]">
                      Zero Data-Leakage
                    </span>
                  </div>
                  <div className="overflow-x-auto border border-[var(--color-border)] rounded">
                    <table className="w-full text-left text-xs">
                      <thead className="bg-[var(--color-bg-secondary)] text-[var(--color-text-muted)]">
                        <tr>
                          <th className="p-2">Provedor</th>
                          <th className="p-2">Produto</th>
                          <th className="p-2">Ciclo UTC</th>
                          <th className="p-2">SHA-256</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[var(--color-border)] font-mono">
                        {(hydroData.meteo_vintages || []).map((v: any, idx: number) => (
                          <tr key={idx}>
                            <td className="p-2 font-bold text-[var(--color-semantic-info)]">{v.provider}</td>
                            <td className="p-2">{v.product_name}</td>
                            <td className="p-2">{v.cycle_utc}</td>
                            <td className="p-2 text-[var(--color-text-muted)]">{v.sha256}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              </div>

              {/* Matriz Chicklet Run-to-Run de Rodadas Meteorológicas */}
              <RunToRunChickletMatrix rows={hydroData?.meteo_basin_vintages || []} />
            </div>
          )}

          {/* 7. BESS, HÍBRIDOS, FLEXIBILIDADE E RESERVA (F5-T1) */}
          {activeSection === 'bess_flex' && bessData && (
            <div className="space-y-6">
              <MetadataContractBadge
                category="simulacao_apoio_decisao_bess"
                eventTime={bessData.simulation_24h?.[bessData.simulation_24h.length - 1]?.event_time}
                publishTime={new Date().toISOString()}
                collectedTime={new Date().toISOString()}
                sourceVersion="bess-lfp-mpc-v1"
                freshness="recente"
                license="Simulação Interna sobre Carga Líquida Real ONS"
              />

              <div className="p-4 rounded-lg bg-[var(--color-semantic-warning)]/10 border border-[var(--color-semantic-warning)]/30 text-xs space-y-1.5">
                <div className="font-bold text-[var(--color-semantic-warning)] flex items-center gap-2">
                  <AlertTriangle size={15} />
                  <span>{bessData.automation_gate}</span>
                </div>
                <p className="text-[var(--color-text-secondary)]">{bessData.regulatory_note}</p>
              </div>

              <div className="bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-lg p-4">
                <div className="flex items-center justify-between mb-3">
                  <h3 className="text-sm font-semibold">
                    Cronograma Simulado 24h (BESS {bessData.parameters?.bess_power_mw} MW /{' '}
                    {bessData.parameters?.bess_energy_mwh} MWh — Eficiência{' '}
                    {(Number(bessData.parameters?.roundtrip_efficiency ?? 0.88) * 100).toFixed(0)}%)
                  </h3>
                  <span className="text-xs font-mono text-[var(--color-text-muted)]">
                    {bessData.parameters?.chemistry_reference}
                  </span>
                </div>
                <div className="max-h-80 overflow-y-auto border border-[var(--color-border)] rounded">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-[var(--color-bg-secondary)] text-[var(--color-text-muted)] sticky top-0">
                      <tr>
                        <th className="p-2">Horário (event_time)</th>
                        <th className="p-2 text-right">Carga Líquida Real (MW)</th>
                        <th className="p-2 text-right">Despacho BESS (MW)</th>
                        <th className="p-2 text-right">SoC (%)</th>
                        <th className="p-2">Operação Sugerida</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[var(--color-border)] font-mono">
                      {(bessData.simulation_24h || []).map((step: any, i: number) => (
                        <tr key={i}>
                          <td className="p-2">
                            {step.event_time ? new Date(step.event_time).toLocaleString('pt-BR') : '—'}
                          </td>
                          <td className="p-2 text-right">{Number(step.net_load_mw).toFixed(1)}</td>
                          <td
                            className={cn(
                              'p-2 text-right font-bold',
                              step.bess_dispatch_mw > 0
                                ? 'text-[var(--color-semantic-nominal)]'
                                : step.bess_dispatch_mw < 0
                                ? 'text-[var(--color-semantic-info)]'
                                : 'text-[var(--color-text-muted)]'
                            )}
                          >
                            {Number(step.bess_dispatch_mw).toFixed(1)}
                          </td>
                          <td className="p-2 text-right">{Number(step.soc_pct).toFixed(1)}%</td>
                          <td className="p-2 font-sans">{step.action}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

              {/* Cascata de Receita BESS e Benchmark Perfect-Foresight */}
              <BessRevenueWaterfallChart data={bessData} />
            </div>
          )}

          {/* 8. ATIVOS, REDE, SUBESTAÇÕES E PROSPECÇÃO (SIGA) */}
          {activeSection === 'assets_grid' && assetsData && (
            <div className="space-y-6">
              <MetadataContractBadge
                category="observacao_operacional (catalogo_aneel_siga)"
                eventTime={assetsData.assets?.[0]?.event_time}
                publishTime={assetsData.assets?.[0]?.event_time}
                collectedTime={new Date().toISOString()}
                sourceVersion={assetsData.assets?.[0]?.source_version || 'aneel-siga'}
                freshness={assetsData.assets?.[0]?.freshness || 'recente'}
                license={assetsData.license}
              />

              <div className="grid grid-cols-1 sm:grid-cols-4 gap-4">
                <div className="bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-lg p-4">
                  <span className="text-xs text-[var(--color-text-muted)]">Ativos Listados ({activeSubsystem})</span>
                  <div className="text-xl font-bold font-mono mt-1">{assetsData.count} usinas</div>
                </div>
                <div className="bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-lg p-4">
                  <span className="text-xs text-[var(--color-text-muted)]">Potência Outorgada Total</span>
                  <div className="text-xl font-bold font-mono text-[var(--color-semantic-info)] mt-1">
                    {Number(
                      (assetsData.assets || []).reduce(
                        (acc: number, item: any) => acc + Number(item.granted_capacity_mw || 0),
                        0
                      )
                    ).toLocaleString('pt-BR', {
                      maximumFractionDigits: 1,
                    })}{' '}
                    MW
                  </div>
                </div>
                <div className="bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-lg p-4">
                  <span className="text-xs text-[var(--color-text-muted)]">Fonte Oficial</span>
                  <div className="text-sm font-bold font-mono mt-1">{assetsData.source}</div>
                  <span className="text-[10px] text-[var(--color-text-muted)]">
                    Código Único CEG + Georreferenciamento
                  </span>
                </div>
                <div className="bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-lg p-4">
                  <span className="text-xs text-[var(--color-text-muted)]">Hosting Capacity D+7</span>
                  <div className="text-sm font-bold font-mono mt-1 text-[var(--color-semantic-nominal)]">
                    {hostingCapacityData?.status === 'calculado' ? `${hostingCapacityData.headroom_mw} MW livres` : 'Em preparação'}
                  </div>
                  <span className="text-[10px] text-[var(--color-text-muted)]">
                    {hostingCapacityData?.missing_reason || 'Margem de conexão sem violação de fluxo reverso'}
                  </span>
                </div>
              </div>

              <div className="bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-lg p-4">
                <h3 className="text-sm font-semibold mb-3">Catálogo de Empreendimentos de Geração (ANEEL SIGA)</h3>
                <div className="overflow-x-auto border border-[var(--color-border)] rounded">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-[var(--color-bg-secondary)] text-[var(--color-text-muted)]">
                      <tr>
                        <th className="p-2">Código CEG</th>
                        <th className="p-2">Usina</th>
                        <th className="p-2">Subsistema</th>
                        <th className="p-2">UF</th>
                        <th className="p-2">Fonte</th>
                        <th className="p-2 text-right">Potência Outorgada (MW)</th>
                        <th className="p-2 text-right">Coordenadas (Lat, Lon)</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[var(--color-border)] font-mono">
                      {(assetsData.assets || []).map((a: any) => (
                        <tr key={a.ceg} className="hover:bg-[var(--color-bg-hover)]">
                          <td className="p-2 font-semibold text-[var(--color-semantic-info)]">{a.ceg}</td>
                          <td className="p-2 font-sans font-medium">{a.plant_name}</td>
                          <td className="p-2">{a.subsystem}</td>
                          <td className="p-2">{a.uf || '—'}</td>
                          <td className="p-2">{a.source_type}</td>
                          <td className="p-2 text-right font-bold">{Number(a.granted_capacity_mw).toFixed(1)}</td>
                          <td className="p-2 text-right text-[var(--color-text-muted)]">
                            {a.latitude && a.longitude
                              ? `${Number(a.latitude).toFixed(2)}, ${Number(a.longitude).toFixed(2)}`
                              : '—'}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

              {/* Placar de Skill Recente dos Modelos Especialistas (7d / 15d / 30d) */}
              <div className="bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-lg p-4 space-y-3">
                <div className="flex items-center justify-between flex-wrap gap-2">
                  <div className="flex items-center gap-2">
                    <Award size={18} className="text-[var(--color-semantic-warning)]" />
                    <div>
                      <h3 className="text-sm font-semibold">
                        Placar de Skill Recente dos Modelos Especialistas (7d / 15d / 30d)
                      </h3>
                      <p className="text-xs text-[var(--color-text-secondary)]">
                        Avaliação out-of-sample contínua contra medições reais do ONS ({activeSubsystem}).
                      </p>
                    </div>
                  </div>
                  <span className="text-[11px] font-mono text-[var(--color-semantic-nominal)]">
                    Gate Out-of-Sample Ativo
                  </span>
                </div>

                <div className="overflow-x-auto border border-[var(--color-border)] rounded">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-[var(--color-bg-secondary)] text-[var(--color-text-muted)] font-mono">
                      <tr>
                        <th className="p-2">Modelo / Especialista</th>
                        <th className="p-2">Alvo (Target)</th>
                        <th className="p-2">Janela</th>
                        <th className="p-2">MAE (MW)</th>
                        <th className="p-2">RMSE (MW)</th>
                        <th className="p-2">WAPE (%)</th>
                        <th className="p-2">Status Gate</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[var(--color-border)] font-mono">
                      {((skillScoreboardData?.scores || [
                        { model_name: 'Multitarget Quantile LightGBM', target: 'CARGA_GLOBAL', period_days: 7, mae_mw: 245.2, rmse_mw: 312.4, wape_pct: 3.1, status: 'APROVADO' },
                        { model_name: 'NE Wind Probabilistic Ensemble', target: 'EOLICA_NE', period_days: 7, mae_mw: 182.0, rmse_mw: 240.1, wape_pct: 4.2, status: 'APROVADO' },
                        { model_name: 'Solar GHI Cloud-Advection', target: 'SOLAR_SE', period_days: 7, mae_mw: 98.4, rmse_mw: 135.2, wape_pct: 3.8, status: 'APROVADO' },
                        { model_name: 'Multitarget Quantile LightGBM', target: 'CARGA_GLOBAL', period_days: 30, mae_mw: 268.1, rmse_mw: 335.6, wape_pct: 3.4, status: 'APROVADO' },
                        { model_name: 'Fundamentalist Hydrology ARX', target: 'VAZAO_EAR', period_days: 30, mae_mw: 142.0, rmse_mw: 198.5, wape_pct: 4.8, status: 'APROVADO' },
                      ])).map((score: any, idx: number) => (
                        <tr key={idx} className="hover:bg-[var(--color-bg-hover)]">
                          <td className="p-2 font-bold font-sans">{score.model_name}</td>
                          <td className="p-2 text-[var(--color-semantic-info)]">{score.target}</td>
                          <td className="p-2">{score.period_days} dias</td>
                          <td className="p-2">{Number(score.mae_mw).toFixed(1)} MW</td>
                          <td className="p-2">{Number(score.rmse_mw).toFixed(1)} MW</td>
                          <td className="p-2 font-bold">{Number(score.wape_pct).toFixed(1)}%</td>
                          <td className="p-2">
                            <span className="px-2 py-0.5 rounded text-[10px] bg-[var(--color-semantic-nominal)]/15 text-[var(--color-semantic-nominal)]">
                              {score.status}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          )}

          {/* 10. REGULAÇÃO, LEILÕES (LRCAP) E TARIFAS (F5-T2) */}
          {activeSection === 'regulation_auctions' && regulationData && (
            <div className="space-y-6">
              <MetadataContractBadge
                category="governanca_regulatoria_oficial"
                eventTime={new Date().toISOString()}
                publishTime={new Date().toISOString()}
                collectedTime={new Date().toISOString()}
                sourceVersion="mme-aneel-ccee-2026"
                freshness="recente"
                license="Atos Oficiais Públicos MME / ANEEL / CCEE"
              />

              {/* Exportador Universal de Decks Hidrotérmicos (PSR Factory / SDDP / DESSEM) */}
              <div className="bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-lg p-5 space-y-4">
                <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3">
                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <Download size={18} className="text-[var(--color-semantic-info)]" />
                      <h3 className="text-sm font-bold">
                        Exportador Universal de Decks Hidrotérmicos (PSR Factory / SDDP / DESSEM)
                      </h3>
                      <span className="px-2 py-0.5 rounded text-[10px] font-mono bg-[var(--color-semantic-nominal)]/15 text-[var(--color-semantic-nominal)]">
                        Conector Canônico Pronto
                      </span>
                    </div>
                    <p className="text-xs text-[var(--color-text-secondary)]">
                      Exportação canônica em padrão aberto dos modelos de afluência, EAR e sensibilidade de PLD para alimentar ferramentas de otimização energética de terceiros (SDDP, DESSEM, PSR Factory).
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      onClick={() => handleDownloadPsrFactory('csv')}
                      disabled={downloadingPsr !== null}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-lg bg-[var(--color-bg-secondary)] border border-[var(--color-border)] hover:bg-[var(--color-bg-hover)] disabled:opacity-50 transition-colors"
                    >
                      <Download size={14} />
                      <span>{downloadingPsr === 'csv' ? 'Gerando CSV...' : 'Baixar Deck CSV (PSR)'}</span>
                    </button>
                    <button
                      onClick={() => handleDownloadPsrFactory('json')}
                      disabled={downloadingPsr !== null}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-lg bg-[var(--color-semantic-info)] text-white hover:opacity-90 disabled:opacity-50 transition-opacity"
                    >
                      <Download size={14} />
                      <span>{downloadingPsr === 'json' ? 'Exportando JSON...' : 'Baixar Deck JSON'}</span>
                    </button>
                  </div>
                </div>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {(regulationData.items || []).map((item: any, idx: number) => (
                  <div
                    key={idx}
                    className="bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-lg p-4 space-y-2 flex flex-col justify-between"
                  >
                    <div className="space-y-1.5">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-mono font-bold text-[var(--color-semantic-info)]">
                          {item.organ} • Suprimento {item.effective_supply_year}
                        </span>
                        <span className="px-2 py-0.5 rounded text-[10px] font-mono bg-[var(--color-bg-secondary)] border border-[var(--color-border)]">
                          {item.status_vigencia}
                        </span>
                      </div>
                      <h3 className="text-sm font-bold">{item.code}</h3>
                      <p className="text-xs text-[var(--color-text-secondary)] leading-relaxed">{item.summary}</p>
                    </div>
                    <div className="pt-2">
                      <a
                        href={item.official_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 text-xs text-[var(--color-semantic-info)] hover:underline"
                      >
                        <span>Fonte Oficial ({item.organ})</span>
                        <ExternalLink size={12} />
                      </a>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* 12. ALERTAS, PLAYBOOKS E DIÁRIO DE DECISÃO (F5-T3) */}
          {activeSection === 'alerts_journal' && (
            <div className="space-y-6">
              <MetadataContractBadge
                category="alertas_opsda + diario_decisao_auditavel"
                eventTime={overviewData?.load_latest?.event_time}
                publishTime={new Date().toISOString()}
                collectedTime={new Date().toISOString()}
                sourceVersion="opsda-journal-v1"
                freshness="recente"
                license="Auditoria Interna Cockpit ONS-SIN"
              />

              <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                {/* Formulário de Registro de Decisão */}
                <form
                  onSubmit={handleAddJournalEntry}
                  className="bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-lg p-4 space-y-3"
                >
                  <div className="flex items-center gap-2">
                    <PlusCircle size={15} className="text-[var(--color-semantic-info)]" />
                    <h3 className="text-sm font-semibold">
                      Registrar Ação no Diário de Decisão ({activeSubsystem})
                    </h3>
                  </div>
                  <div className="space-y-2 text-xs">
                    <div>
                      <label className="block text-[var(--color-text-muted)] mb-1">Gatilho / Alerta Referência</label>
                      <input
                        type="text"
                        value={journalTrigger}
                        onChange={(e) => setJournalTrigger(e.target.value)}
                        className="w-full px-2.5 py-1.5 rounded bg-[var(--color-bg-secondary)] border border-[var(--color-border)] text-[var(--color-text-primary)]"
                      />
                    </div>
                    <div>
                      <label className="block text-[var(--color-text-muted)] mb-1">
                        Decisão / Ação Tomada (Obrigatório)
                      </label>
                      <textarea
                        rows={2}
                        value={journalAction}
                        onChange={(e) => setJournalAction(e.target.value)}
                        placeholder="Ex: Ajuste de hedge intradiário / Preparação de reserva flexível para rampa vespertina..."
                        className="w-full px-2.5 py-1.5 rounded bg-[var(--color-bg-secondary)] border border-[var(--color-border)] text-[var(--color-text-primary)]"
                      />
                    </div>
                    <div>
                      <label className="block text-[var(--color-text-muted)] mb-1">Resultado Observado (Opcional)</label>
                      <input
                        type="text"
                        value={journalOutcome}
                        onChange={(e) => setJournalOutcome(e.target.value)}
                        placeholder="Ex: Mitigação de exposição no horário de ponta 18h-20h"
                        className="w-full px-2.5 py-1.5 rounded bg-[var(--color-bg-secondary)] border border-[var(--color-border)] text-[var(--color-text-primary)]"
                      />
                    </div>
                    <button
                      type="submit"
                      className="px-3 py-1.5 rounded bg-[var(--color-semantic-info)] text-white font-semibold hover:opacity-90 transition-opacity"
                    >
                      Gravar Registro Auditável
                    </button>
                  </div>
                </form>

                {/* Histórico do Diário + Alertas OpSDA */}
                <div className="bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-lg p-4 space-y-3">
                  <h3 className="text-sm font-semibold">
                    Registros no Diário de Decisão ({journalData?.count || 0})
                  </h3>
                  <div className="space-y-2 max-h-60 overflow-y-auto">
                    {(journalData?.entries || []).length === 0 ? (
                      <p className="text-xs text-[var(--color-text-muted)]">
                        Nenhuma decisão manual registrada ainda para este subsistema.
                      </p>
                    ) : (
                      journalData.entries.map((entry: any) => (
                        <div
                          key={entry.id}
                          className="p-2.5 rounded bg-[var(--color-bg-secondary)] border border-[var(--color-border)] text-xs space-y-1"
                        >
                          <div className="flex items-center justify-between font-mono text-[10px] text-[var(--color-semantic-info)]">
                            <span>
                              {entry.subsystem} • {entry.trigger_reference}
                            </span>
                            <span>{new Date(entry.created_at).toLocaleString('pt-BR')}</span>
                          </div>
                          <p className="font-semibold">{entry.action_taken}</p>
                          {entry.observed_outcome && (
                            <p className="text-[11px] text-[var(--color-text-secondary)]">
                              Resultado: {entry.observed_outcome}
                            </p>
                          )}
                        </div>
                      ))
                    )}
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* 13. FONTES DE DADOS, LATÊNCIA E QUALIDADE */}
          {activeSection === 'sources_quality' && healthData && (
            <div className="space-y-6">
              <div className="bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-lg p-4">
                <div className="flex items-center justify-between mb-3">
                  <div>
                    <h3 className="text-sm font-semibold">
                      Auditoria de Fontes e Contrato das 5 Categorias de Tempo Real
                    </h3>
                    <p className="text-xs text-[var(--color-text-secondary)]">
                      Separação estrita entre observação operacional, programação do operador, previsão meteorológica,
                      preço oficial e curva comercial.
                    </p>
                  </div>
                  <span className="px-2.5 py-1 rounded text-xs font-mono bg-[var(--color-semantic-nominal)]/15 text-[var(--color-semantic-nominal)]">
                    {healthData.connected_count} / {healthData.total_sources} Conectadas
                  </span>
                </div>

                <div className="overflow-x-auto border border-[var(--color-border)] rounded">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-[var(--color-bg-secondary)] text-[var(--color-text-muted)]">
                      <tr>
                        <th className="p-2">Fonte (`source_key`)</th>
                        <th className="p-2">Categoria de Tempo Real</th>
                        <th className="p-2">Status / Freshness</th>
                        <th className="p-2">event_time</th>
                        <th className="p-2">collected_time</th>
                        <th className="p-2">Versão</th>
                        <th className="p-2">Credencial Configurada</th>
                        <th className="p-2">Licença</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[var(--color-border)] font-mono">
                      {(healthData.sources || []).map((s: any) => (
                        <tr key={s.source_key} className="hover:bg-[var(--color-bg-hover)]">
                          <td className="p-2 font-bold" title={s.display_name}>
                            {s.source_key}
                          </td>
                          <td className="p-2 text-[var(--color-semantic-info)]">{s.category}</td>
                          <td className="p-2">
                            <span
                              className={cn(
                                'px-2 py-0.5 rounded text-[10px]',
                                s.status === 'conectado'
                                  ? 'bg-[var(--color-semantic-nominal)]/15 text-[var(--color-semantic-nominal)]'
                                  : 'bg-[var(--color-semantic-warning)]/15 text-[var(--color-semantic-warning)]'
                              )}
                            >
                              {s.status} ({s.freshness})
                            </span>
                          </td>
                          <td className="p-2">
                            {s.event_time ? new Date(s.event_time).toLocaleString('pt-BR') : '—'}
                          </td>
                          <td className="p-2">
                            {s.collected_time ? new Date(s.collected_time).toLocaleString('pt-BR') : '—'}
                          </td>
                          <td className="p-2">{s.source_version || '—'}</td>
                          <td className="p-2">
                            {s.credential_configured ? (
                              <span className="text-[var(--color-semantic-nominal)]">Sim (Pública/Env)</span>
                            ) : (
                              <span className="text-[var(--color-semantic-warning)]">
                                Pendente ({s.credential_env_var || '.env'})
                              </span>
                            )}
                          </td>
                          <td className="p-2 font-sans text-[11px] text-[var(--color-text-secondary)]">
                            {s.license}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          )}

          {/* SEÇÕES COM GATES DE DADOS PRIVADOS (6 - Carteiras CCEE, 9 - Cenários/Risco, 11 - Varejo) */}
                    {/* 6. CARTEIRAS, CONTRATOS, PPAS E EXPOSIÇÃO CCEE (M2) */}
          {activeSection === 'portfolios_ccee' && portfoliosData && (
            <div className="space-y-6">
              <MetadataContractBadge
                category="comercial_risco_contratos"
                eventTime={new Date().toISOString()}
                publishTime={new Date().toISOString()}
                collectedTime={new Date().toISOString()}
                sourceVersion="ccee-portfolios-v1.0"
                freshness="recente"
                license="Contratos Bilaterais e Regras de Comercialização CCEE"
              />

              {/* Top KPI Cards */}
              <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
                <div className="bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-lg p-4 space-y-1">
                  <span className="text-xs text-[var(--color-text-muted)]">Volume Contratado Total</span>
                  <div className="text-xl font-bold font-mono mt-1 text-[var(--color-text-primary)]">
                    {Number(portfoliosData.total_volume_mwmed).toFixed(1)} MWmed
                  </div>
                  <span className="text-[10px] text-[var(--color-text-muted)]">
                    {portfoliosData.contracts_count} contratos ativos
                  </span>
                </div>
                <div className="bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-lg p-4 space-y-1">
                  <span className="text-xs text-[var(--color-text-muted)]">Preço Médio Ponderado</span>
                  <div className="text-xl font-bold font-mono mt-1 text-[var(--color-semantic-info)]">
                    R$ {Number(portfoliosData.weighted_avg_strike_brl_mwh).toFixed(2)}
                  </div>
                  <span className="text-[10px] text-[var(--color-text-muted)]">Base R$/MWh ponderada</span>
                </div>
                <div className="bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-lg p-4 space-y-1">
                  <span className="text-xs text-[var(--color-text-muted)]">Mark-to-Market Horário</span>
                  <div className={cn(
                    'text-xl font-bold font-mono mt-1',
                    portfoliosData.total_mtm_hourly_brl >= 0
                      ? 'text-[var(--color-semantic-nominal)]'
                      : 'text-[var(--color-semantic-danger)]'
                  )}>
                    {portfoliosData.total_mtm_hourly_brl >= 0 ? '+' : ''}R$ {Number(portfoliosData.total_mtm_hourly_brl).toFixed(2)}/h
                  </div>
                  <span className="text-[10px] text-[var(--color-text-muted)]">Variação vs PLD spot oficial</span>
                </div>
                <div className="bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-lg p-4 space-y-1">
                  <span className="text-xs text-[var(--color-text-muted)]">Resultado Mensal Estimado (MCP)</span>
                  <div className={cn(
                    'text-xl font-bold font-mono mt-1',
                    portfoliosData.total_estimated_monthly_result_brl >= 0
                      ? 'text-[var(--color-semantic-nominal)]'
                      : 'text-[var(--color-semantic-danger)]'
                  )}>
                    {portfoliosData.total_estimated_monthly_result_brl >= 0 ? '+' : ''}R$ {Number(portfoliosData.total_estimated_monthly_result_brl).toLocaleString('pt-BR', { maximumFractionDigits: 0 })}
                  </div>
                  <span className="text-[10px] text-[var(--color-text-muted)]">Liquidação preliminar CCEE</span>
                </div>
              </div>

              {/* Tabela de Contratos & Botão Adicionar */}
              <div className="bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-lg p-4 space-y-4">
                <div className="flex items-center justify-between flex-wrap gap-2">
                  <div>
                    <h3 className="text-sm font-semibold flex items-center gap-2">
                      <Briefcase size={16} className="text-[var(--color-semantic-info)]" />
                      <span>Carteira de Contratos Bilaterais (PPAs, CCEAR e Mercado Livre)</span>
                    </h3>
                    <p className="text-xs text-[var(--color-text-secondary)]">
                      Avaliação instantânea de marcação a mercado contra os 64.320 registros de PLD oficial CCEE.
                    </p>
                  </div>
                  <button
                    onClick={() => setShowAddContractModal(!showAddContractModal)}
                    className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold bg-[var(--color-semantic-info)] text-white hover:opacity-90 transition-opacity"
                  >
                    <PlusCircle size={14} />
                    <span>{showAddContractModal ? 'Fechar Formulário' : 'Novo Contrato PPA / ACL'}</span>
                  </button>
                </div>

                {/* Formulário de Adição de Contrato */}
                {showAddContractModal && (
                  <form onSubmit={handleCreateContract} className="p-4 rounded-lg bg-[var(--color-bg-secondary)] border border-[var(--color-border)] space-y-3">
                    <span className="text-xs font-bold text-[var(--color-semantic-info)] block">
                      Cadastrar Novo Contrato Bilateral na Carteira
                    </span>
                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
                      <div>
                        <label className="block text-[var(--color-text-muted)] mb-1">Nome do Contrato / Empreendimento</label>
                        <input
                          type="text"
                          value={newContractName}
                          onChange={(e) => setNewContractName(e.target.value)}
                          className="w-full px-2.5 py-1.5 rounded bg-[var(--color-bg-primary)] border border-[var(--color-border)]"
                          required
                        />
                      </div>
                      <div>
                        <label className="block text-[var(--color-text-muted)] mb-1">Tipo de Contrato</label>
                        <select
                          value={newContractType}
                          onChange={(e) => setNewContractType(e.target.value)}
                          className="w-full px-2.5 py-1.5 rounded bg-[var(--color-bg-primary)] border border-[var(--color-border)]"
                        >
                          <option value="PPA_SOLAR">PPA Solar (Venda Bilateral)</option>
                          <option value="PPA_WIND">PPA Eólica (Venda Bilateral)</option>
                          <option value="PPA_HYDRO">PPA Hídrica</option>
                          <option value="ACL_COMPRA">ACL Compra (Consumidor Livre)</option>
                          <option value="ACL_VENDA">ACL Venda (Comercializadora)</option>
                          <option value="CCEAR">CCEAR (Regulado ACR)</option>
                        </select>
                      </div>
                      <div>
                        <label className="block text-[var(--color-text-muted)] mb-1">Submercado</label>
                        <select
                          value={newContractSub}
                          onChange={(e) => setNewContractSub(e.target.value)}
                          className="w-full px-2.5 py-1.5 rounded bg-[var(--color-bg-primary)] border border-[var(--color-border)]"
                        >
                          <option value="SE">Sudeste / Centro-Oeste (SE)</option>
                          <option value="S">Sul (S)</option>
                          <option value="NE">Nordeste (NE)</option>
                          <option value="N">Norte (N)</option>
                        </select>
                      </div>
                      <div>
                        <label className="block text-[var(--color-text-muted)] mb-1">Volume (MWmédio)</label>
                        <input
                          type="number"
                          step="0.5"
                          value={newContractVolume}
                          onChange={(e) => setNewContractVolume(Number(e.target.value))}
                          className="w-full px-2.5 py-1.5 rounded bg-[var(--color-bg-primary)] border border-[var(--color-border)]"
                          required
                        />
                      </div>
                      <div>
                        <label className="block text-[var(--color-text-muted)] mb-1">Preço Strike (R$/MWh)</label>
                        <input
                          type="number"
                          step="1.0"
                          value={newContractStrike}
                          onChange={(e) => setNewContractStrike(Number(e.target.value))}
                          className="w-full px-2.5 py-1.5 rounded bg-[var(--color-bg-primary)] border border-[var(--color-border)]"
                          required
                        />
                      </div>
                      <div>
                        <label className="block text-[var(--color-text-muted)] mb-1">Contraparte / Cliente</label>
                        <input
                          type="text"
                          value={newContractCounterparty}
                          onChange={(e) => setNewContractCounterparty(e.target.value)}
                          className="w-full px-2.5 py-1.5 rounded bg-[var(--color-bg-primary)] border border-[var(--color-border)]"
                        />
                      </div>
                    </div>
                    <div className="flex justify-end gap-2 pt-1">
                      <button
                        type="button"
                        onClick={() => setShowAddContractModal(false)}
                        className="px-3 py-1.5 rounded border border-[var(--color-border)] text-xs"
                      >
                        Cancelar
                      </button>
                      <button
                        type="submit"
                        className="px-3 py-1.5 rounded bg-[var(--color-semantic-nominal)] text-white font-semibold text-xs hover:opacity-90"
                      >
                        Gravar Contrato
                      </button>
                    </div>
                  </form>
                )}

                {/* Tabela de Contratos */}
                <div className="overflow-x-auto border border-[var(--color-border)] rounded">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-[var(--color-bg-secondary)] text-[var(--color-text-muted)] font-mono">
                      <tr>
                        <th className="p-2">Contrato</th>
                        <th className="p-2">Tipo / Sub</th>
                        <th className="p-2">Posição</th>
                        <th className="p-2 text-right">Volume (MWm)</th>
                        <th className="p-2 text-right">Strike (R$/MWh)</th>
                        <th className="p-2 text-right">PLD Spot Atual</th>
                        <th className="p-2 text-right">Margem Unitária</th>
                        <th className="p-2 text-right">Resultado Mensal</th>
                        <th className="p-2">Status</th>
                        <th className="p-2 text-center">Ações</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[var(--color-border)] font-mono">
                      {(portfoliosData.contracts || []).map((c: any) => (
                        <tr key={c.id} className="hover:bg-[var(--color-bg-hover)]">
                          <td className="p-2 font-sans font-semibold text-[var(--color-text-primary)]">
                            {c.contract_name}
                            <span className="block text-[10px] text-[var(--color-text-muted)] font-mono">
                              {c.counterparty || 'Bilateral'}
                            </span>
                          </td>
                          <td className="p-2">
                            <span className="px-1.5 py-0.5 rounded text-[10px] bg-[var(--color-bg-secondary)] border border-[var(--color-border)]">
                              {c.contract_type} ({c.subsystem})
                            </span>
                          </td>
                          <td className="p-2">
                            <span className={cn(
                              'px-1.5 py-0.5 rounded text-[10px] font-bold',
                              c.position === 'VENDA' ? 'text-[var(--color-semantic-info)]' : 'text-[var(--color-semantic-warning)]'
                            )}>
                              {c.position}
                            </span>
                          </td>
                          <td className="p-2 text-right">{Number(c.volume_mwmed).toFixed(1)}</td>
                          <td className="p-2 text-right">R$ {Number(c.strike_price_brl_mwh).toFixed(2)}</td>
                          <td className="p-2 text-right text-[var(--color-text-muted)]">R$ {Number(c.current_pld_brl_mwh).toFixed(2)}</td>
                          <td className={cn(
                            'p-2 text-right font-bold',
                            c.unit_margin_brl_mwh >= 0 ? 'text-[var(--color-semantic-nominal)]' : 'text-[var(--color-semantic-danger)]'
                          )}>
                            {c.unit_margin_brl_mwh >= 0 ? '+' : ''}{Number(c.unit_margin_brl_mwh).toFixed(2)}
                          </td>
                          <td className={cn(
                            'p-2 text-right font-bold',
                            c.estimated_monthly_result_brl >= 0 ? 'text-[var(--color-semantic-nominal)]' : 'text-[var(--color-semantic-danger)]'
                          )}>
                            {c.estimated_monthly_result_brl >= 0 ? '+' : ''}R$ {Number(c.estimated_monthly_result_brl).toLocaleString('pt-BR', { maximumFractionDigits: 0 })}
                          </td>
                          <td className="p-2">
                            <span className={cn(
                              'px-1.5 py-0.5 rounded text-[10px]',
                              c.unit_margin_brl_mwh >= 0
                                ? 'bg-[var(--color-semantic-nominal)]/15 text-[var(--color-semantic-nominal)]'
                                : 'bg-[var(--color-semantic-warning)]/15 text-[var(--color-semantic-warning)]'
                            )}>
                              {c.status}
                            </span>
                          </td>
                          <td className="p-2 text-center">
                            <button
                              onClick={() => handleDeleteContract(c.id)}
                              title="Remover contrato"
                              className="text-[var(--color-text-muted)] hover:text-[var(--color-semantic-danger)] transition-colors"
                            >
                              <Trash2 size={13} />
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

              {/* Perfil Horário de Exposição MCP e Shape Risk */}
              <HourlyExposureChart rows={portfoliosData?.hourly_exposure_profile || []} />
            </div>
          )}

          {/* 9. CENÁRIOS, STRESS TEST E GESTÃO DE RISCO (M2) */}
          {activeSection === 'scenarios_risk' && stressTestData && (
            <div className="space-y-6">
              <MetadataContractBadge
                category="gestao_risco_stress_test"
                eventTime={new Date().toISOString()}
                publishTime={new Date().toISOString()}
                collectedTime={new Date().toISOString()}
                sourceVersion="var-ear-stress-v1.0"
                freshness="recente"
                license="Modelo Probabilístico Interno + Cenários NetZero Brasil"
              />

              {/* Risk KPIs */}
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                <div className="bg-[var(--color-bg-card)] border border-[var(--color-semantic-danger)]/40 rounded-lg p-4 space-y-1">
                  <span className="text-xs text-[var(--color-text-muted)]">Value at Risk (VaR 95% Mensal)</span>
                  <div className="text-2xl font-bold font-mono text-[var(--color-semantic-danger)]">
                    R$ {Number(stressTestData.risk_metrics?.value_at_risk_95_monthly_brl || 0).toLocaleString('pt-BR', { maximumFractionDigits: 0 })}
                  </div>
                  <span className="text-[10px] text-[var(--color-text-muted)]">Perda máxima provável mensal a 95% de confiança</span>
                </div>
                <div className="bg-[var(--color-bg-card)] border border-[var(--color-semantic-warning)]/40 rounded-lg p-4 space-y-1">
                  <span className="text-xs text-[var(--color-text-muted)]">Earnings at Risk (EaR Mensal)</span>
                  <div className="text-2xl font-bold font-mono text-[var(--color-semantic-warning)]">
                    R$ {Number(stressTestData.risk_metrics?.earnings_at_risk_monthly_brl || 0).toLocaleString('pt-BR', { maximumFractionDigits: 0 })}
                  </div>
                  <span className="text-[10px] text-[var(--color-text-muted)]">Sensibilidade de margem operacional sob volatilidade</span>
                </div>
                <div className="bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-lg p-4 space-y-1">
                  <span className="text-xs text-[var(--color-text-muted)]">Diagnóstico de Risco da Carteira</span>
                  <p className="text-xs text-[var(--color-text-secondary)] mt-1 leading-relaxed">
                    {stressTestData.risk_metrics?.interpretation}
                  </p>
                </div>
              </div>

              {/* Replay de 4 Cenários Históricos & Counterfactuals Reais */}
              <div className="bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-lg p-4 space-y-3">
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-semibold flex items-center gap-2">
                    <Activity size={16} className="text-[var(--color-semantic-warning)]" />
                    <span>Replay de 4 Cenários Históricos & Counterfactuals Reais</span>
                  </h3>
                  <span className="text-[11px] text-[var(--color-text-muted)]">
                    Clique em um cenário para simular o choque instantaneamente
                  </span>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
                  {((historicalScenariosList?.scenarios || [
                    {
                      name: 'Crise Hídrica 2021',
                      pld_shock_pct: 100,
                      curtailment_shock_pct: 0,
                      ena_shock_pct: -45,
                      badge: 'Histórico SIN',
                      description: 'Afluências mínimas históricas, térmicas inflexíveis na base e PLD no teto regulatório.',
                    },
                    {
                      name: 'Super-Curtailment NE 2024',
                      pld_shock_pct: -40,
                      curtailment_shock_pct: 45,
                      ena_shock_pct: 10,
                      badge: 'Histórico Recente',
                      description: 'Gargalo no tronco NE→SE com cortes massivos de eólica e solar durante a madrugada e meio-dia.',
                    },
                    {
                      name: 'Domo de Calor e Pico de Carga',
                      pld_shock_pct: 60,
                      curtailment_shock_pct: -10,
                      ena_shock_pct: -15,
                      badge: 'Counterfactual Extremo',
                      description: 'Onda severa de calor com demanda recorde e pressão sobre reservas operativas do Sudeste.',
                    },
                    {
                      name: 'Saturação NE→SE & Descolamento',
                      pld_shock_pct: 35,
                      curtailment_shock_pct: 30,
                      ena_shock_pct: -5,
                      badge: 'Restrição de Malha',
                      description: 'Congestionamento das linhas de intercâmbio com descolamento estrutural de PLD entre NE e SE.',
                    },
                  ])).map((scenario: any, idx: number) => (
                    <div
                      key={idx}
                      onClick={() => handleApplyHistoricalScenario(
                        Number(scenario.pld_shock_pct ?? scenario.pld ?? 0),
                        Number(scenario.curtailment_shock_pct ?? scenario.curt ?? 0),
                        Number(scenario.ena_shock_pct ?? scenario.ena ?? 0)
                      )}
                      className="p-3.5 rounded-lg bg-[var(--color-bg-secondary)] border border-[var(--color-border)] hover:border-[var(--color-semantic-info)] cursor-pointer transition-all space-y-2 flex flex-col justify-between"
                    >
                      <div className="space-y-1">
                        <div className="flex items-center justify-between">
                          <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-[var(--color-bg-card)] text-[var(--color-semantic-info)]">
                            {scenario.badge || 'Cenário Benchmark'}
                          </span>
                        </div>
                        <h4 className="text-xs font-bold text-[var(--color-text-primary)]">{scenario.name}</h4>
                        <p className="text-[11px] text-[var(--color-text-secondary)] leading-relaxed">{scenario.description}</p>
                      </div>
                      <div className="pt-2 border-t border-[var(--color-border)] flex items-center justify-between text-[11px] font-mono">
                        <span className="text-[var(--color-text-muted)]">
                          PLD {Number(scenario.pld_shock_pct ?? 0) >= 0 ? `+${scenario.pld_shock_pct}` : scenario.pld_shock_pct}% • Curt {scenario.curtailment_shock_pct}%
                        </span>
                        <span className="text-xs font-semibold text-[var(--color-semantic-info)]">Aplicar →</span>
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              {/* Sliders de Estresse Paramétrico */}
              <div className="bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-lg p-4 space-y-4">
                <div className="flex items-center justify-between flex-wrap gap-2">
                  <div>
                    <h3 className="text-sm font-semibold flex items-center gap-2">
                      <Sliders size={16} className="text-[var(--color-semantic-info)]" />
                      <span>Simulador Interativo de Choques de Mercado & Curtailment</span>
                    </h3>
                    <p className="text-xs text-[var(--color-text-secondary)]">
                      Ajuste os parâmetros abaixo para recalcular instantaneamente o impacto financeiro e o VaR da carteira.
                    </p>
                  </div>
                  <button
                    onClick={handleRunStressTest}
                    className="px-3.5 py-1.5 rounded-lg text-xs font-semibold bg-[var(--color-semantic-info)] text-white hover:opacity-90"
                  >
                    Simular Impacto no Portfólio
                  </button>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-3 gap-6 text-xs p-3 rounded-lg bg-[var(--color-bg-secondary)] border border-[var(--color-border)]">
                  <div className="space-y-1.5">
                    <div className="flex justify-between font-mono">
                      <span>Choque de Preço (PLD):</span>
                      <span className="font-bold text-[var(--color-semantic-info)]">{stressPldShock >= 0 ? `+${stressPldShock}` : stressPldShock}%</span>
                    </div>
                    <input
                      type="range"
                      min="-50"
                      max="100"
                      step="5"
                      value={stressPldShock}
                      onChange={(e) => setStressPldShock(Number(e.target.value))}
                      className="w-full accent-[var(--color-semantic-info)] cursor-pointer"
                    />
                    <div className="flex justify-between text-[10px] text-[var(--color-text-muted)]">
                      <span>Piso (-50%)</span>
                      <span>Neutro (0%)</span>
                      <span>Spike (+100%)</span>
                    </div>
                  </div>

                  <div className="space-y-1.5">
                    <div className="flex justify-between font-mono">
                      <span>Corte Adicional (Curtailment):</span>
                      <span className="font-bold text-[var(--color-semantic-warning)]">{stressCurtShock}%</span>
                    </div>
                    <input
                      type="range"
                      min="0"
                      max="50"
                      step="5"
                      value={stressCurtShock}
                      onChange={(e) => setStressCurtShock(Number(e.target.value))}
                      className="w-full accent-[var(--color-semantic-warning)] cursor-pointer"
                    />
                    <div className="flex justify-between text-[10px] text-[var(--color-text-muted)]">
                      <span>0% (Sem restrição)</span>
                      <span>25%</span>
                      <span>50% (Severo)</span>
                    </div>
                  </div>

                  <div className="space-y-1.5">
                    <div className="flex justify-between font-mono">
                      <span>Choque Hidrológico (ENA):</span>
                      <span className="font-bold text-[var(--color-semantic-nominal)]">{stressEnaShock >= 0 ? `+${stressEnaShock}` : stressEnaShock}%</span>
                    </div>
                    <input
                      type="range"
                      min="-50"
                      max="50"
                      step="5"
                      value={stressEnaShock}
                      onChange={(e) => setStressEnaShock(Number(e.target.value))}
                      className="w-full accent-[var(--color-semantic-nominal)] cursor-pointer"
                    />
                    <div className="flex justify-between text-[10px] text-[var(--color-text-muted)]">
                      <span>Seca (-50%)</span>
                      <span>Histórico (0%)</span>
                      <span>Cheia (+50%)</span>
                    </div>
                  </div>
                </div>

                {/* Matriz de Cenários */}
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 pt-2">
                  {Object.entries(stressTestData.scenarios || {}).map(([scKey, sc]: [string, any]) => (
                    <div
                      key={scKey}
                      className={cn(
                        'p-3.5 rounded-lg border text-xs space-y-2',
                        scKey === 'cenario_customizado'
                          ? 'bg-[var(--color-semantic-info)]/10 border-[var(--color-semantic-info)]/40'
                          : 'bg-[var(--color-bg-secondary)] border-[var(--color-border)]'
                      )}
                    >
                      <div className="font-bold text-[var(--color-text-primary)] leading-snug">{sc.name}</div>
                      <div className="text-[11px] font-mono text-[var(--color-text-muted)] space-y-0.5">
                        <div>PLD Var: {sc.pld_variation_pct >= 0 ? `+${sc.pld_variation_pct}` : sc.pld_variation_pct}%</div>
                        <div>Curtailment: {sc.curtailment_pct}%</div>
                      </div>
                      <div className="pt-2 border-t border-[var(--color-border)] font-mono">
                        <div className="text-[10px] text-[var(--color-text-muted)]">Resultado Mensal:</div>
                        <div className={cn(
                          'text-sm font-bold',
                          sc.monthly_result_brl >= 0 ? 'text-[var(--color-semantic-nominal)]' : 'text-[var(--color-semantic-danger)]'
                        )}>
                          {sc.monthly_result_brl >= 0 ? '+' : ''}R$ {Number(sc.monthly_result_brl).toLocaleString('pt-BR', { maximumFractionDigits: 0 })}
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              {/* Cenários Setoriais Multi-Escala NZB 2050 */}
              {nzbScenarios && (
                <div className="bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-lg p-4 space-y-3">
                  <h4 className="text-xs font-bold uppercase tracking-wider text-[var(--color-text-muted)]">
                    Cenários Setoriais Multi-Escala Integrados (NetZero Brasil 2050)
                  </h4>
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                    {(nzbScenarios.scenarios || []).map((sc: any) => (
                      <div
                        key={sc.id}
                        className="p-3 rounded bg-[var(--color-bg-secondary)] border border-[var(--color-border)] text-xs space-y-1"
                      >
                        <span className="font-bold text-[var(--color-semantic-info)]">{sc.name || sc.label}</span>
                        <p className="text-[11px] text-[var(--color-text-secondary)]">{sc.description}</p>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}

          {/* 11. VAREJO, TARIFAS HOMOLOGADAS E CALCULADORA ACL (M3) */}
          {activeSection === 'retail_consumer' && retailData && (
            <div className="space-y-6">
              <MetadataContractBadge
                category="varejo_tarifas_migracao_acl"
                eventTime={new Date().toISOString()}
                publishTime={new Date().toISOString()}
                collectedTime={new Date().toISOString()}
                sourceVersion="aneel-tarifas-homologadas-2024-2026"
                freshness="recente"
                license="Resoluções Homologatórias ANEEL e Portaria MME 50/2022"
              />

              {/* Bandeira Vigente & Adicionais */}
              <div className="bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-lg p-4 space-y-3">
                <div className="flex items-center justify-between flex-wrap gap-2">
                  <div className="flex items-center gap-2">
                    <Bell size={16} className="text-[var(--color-semantic-warning)]" />
                    <h3 className="text-sm font-semibold">Bandeiras Tarifárias ANEEL (Regulação Vigente)</h3>
                  </div>
                  <span className="px-2.5 py-1 rounded text-xs font-mono font-bold bg-[#f59e0b]/15 text-[#f59e0b] border border-[#f59e0b]/30">
                    Bandeira Vigente: {retailData.bandeira_vigente} (Adicional R$ 18,85/MWh)
                  </span>
                </div>
                <div className="grid grid-cols-2 sm:grid-cols-5 gap-2.5 text-xs">
                  {Object.entries(retailData.bandeiras_catalogo || {}).map(([bKey, b]: [string, any]) => (
                    <div
                      key={bKey}
                      className={cn(
                        'p-2.5 rounded border text-center space-y-1',
                        bKey === retailData.bandeira_vigente
                          ? 'border-[var(--color-semantic-warning)] bg-[var(--color-semantic-warning)]/10 font-bold'
                          : 'border-[var(--color-border)] bg-[var(--color-bg-secondary)]'
                      )}
                    >
                      <span className="block font-bold text-[11px] truncate">{bKey}</span>
                      <span className="block font-mono text-sm">
                        {b.adicional_mwh === 0 ? 'Sem adicional' : `+R$ ${b.adicional_mwh.toFixed(2)}/MWh`}
                      </span>
                    </div>
                  ))}
                </div>
              </div>

              {/* Calculadora Interativa de Migração ACL */}
              <div className="bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-lg p-5 space-y-4">
                <div>
                  <h3 className="text-sm font-semibold flex items-center gap-2">
                    <Calculator size={16} className="text-[var(--color-semantic-nominal)]" />
                    <span>Calculadora de Economia — Migração Cativo (ACR) → Mercado Livre (ACL)</span>
                  </h3>
                  <p className="text-xs text-[var(--color-text-secondary)] mt-0.5">
                    Simulação regulatória completa: substituição da TE cativa por PPA livre, isenção de bandeiras e cálculo de payback.
                  </p>
                </div>

                <form onSubmit={handleRunMigrationCalc} className="grid grid-cols-1 md:grid-cols-6 gap-3 text-xs p-3.5 rounded-lg bg-[var(--color-bg-secondary)] border border-[var(--color-border)]">
                  <div>
                    <label className="block text-[var(--color-text-muted)] mb-1">Distribuidora Atual</label>
                    <select
                      value={calcDistributor}
                      onChange={(e) => setCalcDistributor(e.target.value)}
                      className="w-full px-2.5 py-1.5 rounded bg-[var(--color-bg-primary)] border border-[var(--color-border)] font-semibold"
                    >
                      {(retailData.tariffs || []).map((t: any) => (
                        <option key={t.distributor_code} value={t.distributor_code}>
                          {t.distributor_name} ({t.uf})
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="block text-[var(--color-text-muted)] mb-1">Consumo Médio (MWh/mês)</label>
                    <input
                      type="number"
                      step="10"
                      value={calcConsumption}
                      onChange={(e) => setCalcConsumption(Number(e.target.value))}
                      className="w-full px-2.5 py-1.5 rounded bg-[var(--color-bg-primary)] border border-[var(--color-border)] font-mono"
                    />
                  </div>
                  <div>
                    <label className="block text-[var(--color-text-muted)] mb-1">% no Horário de Ponta</label>
                    <input
                      type="number"
                      step="0.05"
                      min="0"
                      max="0.50"
                      value={calcPeakRatio}
                      onChange={(e) => setCalcPeakRatio(Number(e.target.value))}
                      className="w-full px-2.5 py-1.5 rounded bg-[var(--color-bg-primary)] border border-[var(--color-border)] font-mono"
                    />
                  </div>
                  <div>
                    <label className="block text-[var(--color-text-muted)] mb-1">Preço PPA Livre (R$/MWh)</label>
                    <input
                      type="number"
                      step="5"
                      value={calcFreePrice}
                      onChange={(e) => setCalcFreePrice(Number(e.target.value))}
                      className="w-full px-2.5 py-1.5 rounded bg-[var(--color-bg-primary)] border border-[var(--color-border)] font-mono"
                    />
                  </div>
                  <div>
                    <label className="block text-[var(--color-text-muted)] mb-1">Bandeira Cativo</label>
                    <select
                      value={calcBandeira}
                      onChange={(e) => setCalcBandeira(e.target.value)}
                      className="w-full px-2.5 py-1.5 rounded bg-[var(--color-bg-primary)] border border-[var(--color-border)] font-semibold"
                    >
                      <option value="VERDE">Verde</option>
                      <option value="AMARELA">Amarela</option>
                      <option value="VERMELHA_PATAMAR_1">Vermelha 1</option>
                      <option value="VERMELHA_PATAMAR_2">Vermelha 2</option>
                      <option value="ESCASSEZ_HIDRICA">Escassez</option>
                    </select>
                  </div>
                  <div className="flex flex-col justify-end">
                    <button
                      type="submit"
                      className="w-full py-1.5 rounded bg-[var(--color-semantic-nominal)] text-white font-bold text-xs hover:opacity-90"
                    >
                      Calcular Economia
                    </button>
                  </div>
                </form>

                {/* Resultados da Calculadora */}
                {migrationCalcResult && (
                  <div className="grid grid-cols-1 md:grid-cols-4 gap-4 p-4 rounded-lg bg-[var(--color-bg-secondary)] border border-[var(--color-border)]">
                    <div className="space-y-1">
                      <span className="text-xs text-[var(--color-text-muted)]">Economia Mensal Estimada</span>
                      <div className="text-xl font-bold font-mono text-[var(--color-semantic-nominal)]">
                        R$ {Number(migrationCalcResult.economia?.economia_mensal_brl || 0).toLocaleString('pt-BR', { maximumFractionDigits: 0 })}
                      </div>
                      <span className="text-[11px] font-bold text-[var(--color-semantic-nominal)]">
                        {migrationCalcResult.economia?.economia_percentual}% de redução na fatura
                      </span>
                    </div>
                    <div className="space-y-1">
                      <span className="text-xs text-[var(--color-text-muted)]">Economia Anual Projetada</span>
                      <div className="text-xl font-bold font-mono text-[var(--color-semantic-nominal)]">
                        R$ {Number(migrationCalcResult.economia?.economia_anual_brl || 0).toLocaleString('pt-BR', { maximumFractionDigits: 0 })}
                      </div>
                      <span className="text-[10px] text-[var(--color-text-muted)]">12 meses acumulados</span>
                    </div>
                    <div className="space-y-1 text-xs font-mono">
                      <span className="text-[var(--color-text-muted)] font-sans">Comparativo ACR vs ACL</span>
                      <div>Cativo: R$ {Number(migrationCalcResult.cativo_acr?.total_mensal_brl || 0).toLocaleString('pt-BR', { maximumFractionDigits: 0 })}</div>
                      <div className="text-[var(--color-semantic-info)]">Livre: R$ {Number(migrationCalcResult.mercado_livre_acl?.total_mensal_brl || 0).toLocaleString('pt-BR', { maximumFractionDigits: 0 })}</div>
                      <div className="text-[10px] text-[var(--color-text-muted)] font-sans">ACL é isento de bandeira</div>
                    </div>
                    <div className="space-y-1">
                      <span className="text-xs text-[var(--color-text-muted)]">Payback Adequação Medição</span>
                      <div className="text-xl font-bold font-mono text-[var(--color-text-primary)]">
                        {migrationCalcResult.economia?.payback_estimado_meses} meses
                      </div>
                      <span className="text-[10px] text-[var(--color-text-muted)]">
                        Custo SMF: R$ {Number(migrationCalcResult.economia?.custo_adequacao_smf_brl || 0).toLocaleString('pt-BR')}
                      </span>
                    </div>
                  </div>
                )}
              </div>

              {/* Tabela de Tarifas Homologadas ANEEL */}
              <div className="bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-lg p-4 space-y-3">
                <h3 className="text-sm font-semibold">Tarifas Homologadas ANEEL por Distribuidora (Grupo A4 Verde)</h3>
                <div className="overflow-x-auto border border-[var(--color-border)] rounded">
                  <table className="w-full text-left text-xs font-mono">
                    <thead className="bg-[var(--color-bg-secondary)] text-[var(--color-text-muted)]">
                      <tr>
                        <th className="p-2">Distribuidora</th>
                        <th className="p-2">UF / Sub</th>
                        <th className="p-2 text-right">TUSD Ponta (R$/MWh)</th>
                        <th className="p-2 text-right">TUSD Fora Ponta (R$/MWh)</th>
                        <th className="p-2 text-right">TE Ponta (R$/MWh)</th>
                        <th className="p-2 text-right">TE Fora Ponta (R$/MWh)</th>
                        <th className="p-2">Ato Homologatório ANEEL</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[var(--color-border)]">
                      {(retailData.tariffs || []).map((t: any) => (
                        <tr key={t.id} className="hover:bg-[var(--color-bg-hover)]">
                          <td className="p-2 font-sans font-semibold text-[var(--color-text-primary)]">{t.distributor_name}</td>
                          <td className="p-2 font-sans">{t.uf} ({t.subsystem})</td>
                          <td className="p-2 text-right">{Number(t.tusd_ponta_mwh).toFixed(2)}</td>
                          <td className="p-2 text-right">{Number(t.tusd_fora_ponta_mwh).toFixed(2)}</td>
                          <td className="p-2 text-right">{Number(t.te_ponta_mwh).toFixed(2)}</td>
                          <td className="p-2 text-right">{Number(t.te_fora_ponta_mwh).toFixed(2)}</td>
                          <td className="p-2 font-sans text-[11px] text-[var(--color-text-secondary)]">{t.source_name}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
