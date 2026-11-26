/**
 * Sidebar — ÚNICA navegação do app (agrupada semanticamente)
 * Cockpit ONS-SIN
 *
 * Redesign (auditoria F5):
 * - Grupos semânticos: Operação / Análise
 * - Sem duplicação com o Header (tabs de view removidas do Header)
 * - Seção "Fonte de Geração" removida: as tabs de fonte vivem na SourcesView
 * - "Tipo de Ativo" (filtros sem efeito) e "Horizonte" (sem efeito na série
 *   histórica) removidos — todo controle visível tem função real
 * - 'hermes' abre o slide-in de chat; não é mais rota de view
 * - 'settings' vira ação destacada no fim da navegação
 */

import {
  PanelLeftClose,
  PanelLeftOpen,
  Settings,
  BarChart2,
  Zap,
  Map,
  AlertTriangle,
  MessageSquare,
  Braces,
  Database,
  GraduationCap,
  Bot,
  Compass,
} from 'lucide-react';
import { useEffect, useState } from 'react';
import type { SidebarSection, Subsystem } from '../../types';
import { SUBSYSTEM_META } from '../../types';
import { cn, getSubsystemColor } from '../../design-system/utils';
import { useSlideIn } from '../../design-system/hooks';
import { api } from '../../services/api';

/**
 * Live count of WARNING/CRITICAL ramp events — badge never shows an invented number.
 */
function useCriticalRampCount(pollMs = 60000): { count: number | null; error: boolean } {
  const [count, setCount] = useState<number | null>(null);
  const [error, setError] = useState(false);

  useEffect(() => {
    let cancelled = false;
    const load = async () => {
      try {
        const events = await api.rampEvents.list({ limit: 200 });
        if (!cancelled) {
          const critical = (events as Array<{ severity?: string }>).filter(
            (e) => e.severity === 'WARNING' || e.severity === 'CRITICAL',
          ).length;
          setCount(critical);
          setError(false);
        }
      } catch {
        if (!cancelled) setError(true);
      }
    };
    void load();
    const interval = setInterval(load, pollMs);
    return () => {
      cancelled = true;
      clearInterval(interval);
    };
  }, [pollMs]);

  return { count, error };
}

interface SidebarProps {
  collapsed: boolean;
  onToggle: () => void;
  activeSection: SidebarSection;
  onNavigate: (section: SidebarSection) => void;
  activeSubsystem: Subsystem;
  onSubsystemChange: (sub: Subsystem) => void;
}

type NavItem = {
  id: SidebarSection;
  label: string;
  icon: typeof BarChart2;
};

const NAV_GROUPS: { title: string; items: NavItem[] }[] = [
  {
    title: 'Operação',
    items: [
      { id: 'overview', label: 'Painel Geral', icon: BarChart2 },
      { id: 'ramps', label: 'Rampas & IA', icon: Zap },
      { id: 'contingencies', label: 'Contingências', icon: AlertTriangle },
    ],
  },
  {
    title: 'Análise & Pesquisa',
    items: [
      { id: 'sources', label: 'Fontes de Geração', icon: Database },
      { id: 'map', label: 'Gêmeo Digital', icon: Map },
      { id: 'mpc', label: 'MPC Otimização', icon: Braces },
      { id: 'scientific', label: 'Rigor Científico & Banca', icon: GraduationCap },
      { id: 'planning', label: 'Planejamento & NZB', icon: Compass },
      { id: 'hermes', label: 'Orquestração HERMES', icon: Bot },
    ],
  },
];

export function Sidebar({
  collapsed,
  onToggle,
  activeSection,
  onNavigate,
  activeSubsystem,
  onSubsystemChange,
}: SidebarProps) {
  const { open } = useSlideIn();
  const { count: criticalCount, error: rampCountError } = useCriticalRampCount();

  const openChat = () => {
    open('chat');
  };

  return (
    <aside
      className={cn(
        'fixed left-0 bottom-0 z-[80]',
        'bg-[var(--color-bg-secondary)] border-r border-[var(--color-border)]',
        'flex flex-col transition-transform-normal',
        collapsed ? 'w-[var(--sidebar-collapsed)]' : 'w-[var(--sidebar-expanded)]'
      )}
      style={{ top: 'var(--header-height)', height: 'calc(100vh - var(--header-height))' }}
      aria-label="Navegação principal"
    >
      {/* Toggle Button */}
      <div className="flex items-center justify-end p-2 border-b border-[var(--color-border)] shrink-0">
        <button
          onClick={onToggle}
          className={cn(
            'p-1.5 rounded transition-colors-fast',
            'hover:bg-[var(--color-bg-hover)]',
            'text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)]'
          )}
          aria-label={collapsed ? 'Expandir menu' : 'Recolher menu'}
          aria-expanded={!collapsed}
        >
          {collapsed ? <PanelLeftOpen size={16} /> : <PanelLeftClose size={16} />}
        </button>
      </div>

      {!collapsed && (
        <div className="flex-1 overflow-y-auto p-3 space-y-5">
          {/* Navigation groups */}
          {NAV_GROUPS.map((group) => (
            <nav key={group.title} className="space-y-1" aria-label={group.title}>
              <h3 className="text-label px-1 mb-1">{group.title}</h3>
              {group.items.map((item) => (
                <button
                  key={item.id}
                  onClick={() => onNavigate(item.id)}
                  aria-current={activeSection === item.id ? 'page' : undefined}
                  className={cn(
                    'w-full flex items-center gap-3 px-2.5 py-2 rounded',
                    'text-sm font-medium transition-colors-fast',
                    activeSection === item.id
                      ? 'bg-[var(--color-bg-card)] text-[var(--color-text-primary)] border border-[var(--color-border)]'
                      : 'text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)] hover:bg-[var(--color-bg-hover)]'
                  )}
                >
                  <span className="w-5 h-5 flex items-center justify-center shrink-0">
                    <item.icon size={16} />
                  </span>
                  <span className="truncate">{item.label}</span>
                  {item.id === 'contingencies' && criticalCount !== null && criticalCount > 0 && (
                    <span className="ml-auto px-1.5 py-0.5 text-[10px] font-bold rounded-full bg-[var(--color-semantic-warning)]/20 text-[var(--color-semantic-warning)]">
                      {criticalCount > 99 ? '99+' : criticalCount}
                    </span>
                  )}
                  {item.id === 'contingencies' && rampCountError && (
                    <span className="ml-auto text-[10px] text-[var(--color-text-muted)]" title="Falha ao consultar o banco">
                      !
                    </span>
                  )}
                </button>
              ))}
            </nav>
          ))}

          {/* Hermes — slide-in assistant (not a view route) */}
          <button
            onClick={openChat}
            className={cn(
              'w-full flex items-center gap-3 px-2.5 py-2 rounded',
              'text-sm font-medium transition-colors-fast',
              'text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)] hover:bg-[var(--color-bg-hover)]'
            )}
            aria-label="Abrir chat com Hermes"
          >
            <span className="w-5 h-5 flex items-center justify-center shrink-0">
              <MessageSquare size={16} />
            </span>
            <span className="truncate">Chat com Hermes</span>
          </button>

          <div className="h-px bg-[var(--color-border)]" aria-hidden="true" />

          {/* Settings */}
          <button
            onClick={() => onNavigate('settings')}
            aria-current={activeSection === 'settings' ? 'page' : undefined}
            className={cn(
              'w-full flex items-center gap-3 px-2.5 py-2 rounded',
              'text-sm font-medium transition-colors-fast',
              activeSection === 'settings'
                ? 'bg-[var(--color-bg-card)] text-[var(--color-text-primary)] border border-[var(--color-border)]'
                : 'text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)] hover:bg-[var(--color-bg-hover)]'
            )}
          >
            <span className="w-5 h-5 flex items-center justify-center shrink-0">
              <Settings size={16} />
            </span>
            <span className="truncate">Configurações</span>
          </button>

          <div className="h-px bg-[var(--color-border)]" aria-hidden="true" />

          {/* Subsystem Filter */}
          <section>
            <h3 className="text-label mb-2">Subsistema</h3>
            <div className="space-y-1">
              {(Object.keys(SUBSYSTEM_META) as Subsystem[]).map((sub) => {
                const meta = SUBSYSTEM_META[sub];
                const isActive = activeSubsystem === sub;
                return (
                  <button
                    key={sub}
                    onClick={() => onSubsystemChange(sub)}
                    className={cn(
                      'w-full flex items-center gap-2 px-2.5 py-1.5 rounded text-xs',
                      'transition-all',
                      isActive
                        ? 'bg-[var(--color-bg-card)] text-[var(--color-text-primary)] font-medium'
                        : 'text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)] hover:bg-[var(--color-bg-hover)]'
                    )}
                  >
                    <div
                      className="w-2.5 h-2.5 rounded-full shrink-0"
                      style={{
                        backgroundColor: isActive ? getSubsystemColor(sub) : 'transparent',
                        border: isActive ? 'none' : `1.5px solid ${getSubsystemColor(sub)}`,
                      }}
                      aria-hidden="true"
                    />
                    <span>{meta.shortLabel}</span>
                    {isActive && (
                      <span className="ml-auto text-[10px] font-bold" style={{ color: getSubsystemColor(sub) }}>
                        ATIVO
                      </span>
                    )}
                  </button>
                );
              })}
            </div>
          </section>
        </div>
      )}

      {/* Collapsed Icons Only Mode */}
      {collapsed && (
        <div className="flex-1 flex flex-col pt-3 px-2 overflow-y-auto">
          <nav className="flex-1 flex flex-col items-center gap-1" aria-label="Navegação">
            {NAV_GROUPS.flatMap((g) => g.items).map((item) => (
              <button
                key={item.id}
                title={item.label}
                aria-label={item.label}
                onClick={() => onNavigate(item.id)}
                aria-current={activeSection === item.id ? 'page' : undefined}
                className={cn(
                  'w-10 h-10 rounded flex items-center justify-center',
                  'transition-colors-fast',
                  activeSection === item.id
                    ? 'bg-[var(--color-bg-card)] text-[var(--color-text-primary)] border border-[var(--color-border)]'
                    : 'text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)] hover:bg-[var(--color-bg-hover)]'
                )}
              >
                <item.icon size={18} />
              </button>
            ))}
            {/* Hermes slide-in button (also when collapsed) */}
            <button
              onClick={openChat}
              title="Chat com Hermes"
              aria-label="Chat com Hermes"
              className={cn(
                'w-10 h-10 rounded flex items-center justify-center',
                'transition-colors-fast',
                'bg-[var(--color-semantic-info)]/10 text-[var(--color-semantic-info)] border border-[var(--color-semantic-info)]/30',
                'hover:bg-[var(--color-semantic-info)]/20 hover:border-[var(--color-semantic-info)]/50'
              )}
            >
              <MessageSquare size={18} />
            </button>
            {/* Settings (collapsed) */}
            <button
              onClick={() => onNavigate('settings')}
              title="Configurações"
              aria-label="Configurações"
              className={cn(
                'w-10 h-10 rounded flex items-center justify-center',
                'transition-colors-fast',
                activeSection === 'settings'
                  ? 'bg-[var(--color-bg-card)] text-[var(--color-text-primary)] border border-[var(--color-border)]'
                  : 'text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)] hover:bg-[var(--color-bg-hover)]'
              )}
            >
              <Settings size={18} />
            </button>
          </nav>

          <div className="h-px bg-[var(--color-border)] mx-2" aria-hidden="true" />

          {/* Subsystem Dots */}
          <div className="flex flex-col items-center gap-1.5 px-2 py-3">
            {(Object.keys(SUBSYSTEM_META) as Subsystem[]).map((sub) => {
              const meta = SUBSYSTEM_META[sub];
              const isActive = activeSubsystem === sub;
              return (
                <button
                  key={sub}
                  onClick={() => onSubsystemChange(sub)}
                  title={meta.label}
                  aria-label={meta.label}
                  className={cn(
                    'w-8 h-8 rounded flex items-center justify-center',
                    'transition-all',
                    isActive
                      ? 'bg-[var(--color-bg-card)] border border-[var(--color-border)]'
                      : 'hover:bg-[var(--color-bg-hover)]/50'
                  )}
                >
                  <div
                    className="w-3 h-3 rounded-full"
                    style={{ backgroundColor: getSubsystemColor(sub) }}
                  />
                </button>
              );
            })}
          </div>
        </div>
      )}
    </aside>
  );
}
