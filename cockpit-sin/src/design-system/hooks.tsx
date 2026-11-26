/**
 * Hooks — Design System
 * Cockpit ONS-SIN
 */

import { createContext, useContext, useState, useCallback, useMemo, useEffect, type ReactNode } from 'react';

type SlideInType = 'alerts' | 'actions' | 'asset-detail' | 'chat' | null;

interface SlideInContextValue {
  openPanel: SlideInType;
  open: (panel: SlideInType) => void;
  close: () => void;
  toggle: (panel: SlideInType) => void;
}

const SlideInContext = createContext<SlideInContextValue | null>(null);

interface SlideInProviderProps {
  children: ReactNode;
}

export function SlideInProvider({ children }: SlideInProviderProps) {
  const [openPanel, setOpenPanel] = useState<SlideInType>(null);

  const open = useCallback((panel: SlideInType) => {
    setOpenPanel(panel);
  }, []);

  const close = useCallback(() => {
    setOpenPanel(null);
  }, []);

  const toggle = useCallback((panel: SlideInType) => {
    setOpenPanel((current) => (current === panel ? null : panel));
  }, []);

  const value = useMemo(
    () => ({ openPanel, open, close, toggle }),
    [openPanel, open, close, toggle]
  );

  return (
    <SlideInContext.Provider value={value}>
      {children}
    </SlideInContext.Provider>
  );
}

export function useSlideIn() {
  const context = useContext(SlideInContext);
  if (!context) {
    throw new Error('useSlideIn must be used within a SlideInProvider');
  }
  return context;
}

/**
 * Hook para media queries responsivas
 */
export function useMediaQuery(query: string): boolean {
  const [matches, setMatches] = useState(false);

  useEffect(() => {
    const media = window.matchMedia(query);
    if (media.matches !== matches) {
      setMatches(media.matches);
    }
    const listener = () => setMatches(media.matches);
    media.addEventListener('change', listener);
    return () => media.removeEventListener('change', listener);
  }, [matches, query]);

  return matches;
}