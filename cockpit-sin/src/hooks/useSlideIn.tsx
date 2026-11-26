import { createContext, useContext, useState, useCallback, useMemo, type ReactNode } from 'react';

type SlideInType = 'alerts' | 'actions' | 'asset-detail' | 'chat' | null;

interface SlideInContextValue {
  openSlideIn: (type: SlideInType) => void;
  closeSlideIn: () => void;
  activeSlideIn: SlideInType;
  isOpen: boolean;
}

const SlideInContext = createContext<SlideInContextValue | null>(null);

interface SlideInProviderProps {
  children: ReactNode;
}

export function SlideInProvider({ children }: SlideInProviderProps) {
  const [activeSlideIn, setActiveSlideIn] = useState<SlideInType>(null);

  const openSlideIn = useCallback((type: SlideInType) => {
    setActiveSlideIn(type);
  }, []);

  const closeSlideIn = useCallback(() => {
    setActiveSlideIn(null);
  }, []);

  const value = useMemo(
    () => ({
      openSlideIn,
      closeSlideIn,
      activeSlideIn,
      isOpen: activeSlideIn !== null,
    }),
    [activeSlideIn, openSlideIn, closeSlideIn]
  );

  return <SlideInContext.Provider value={value}>{children}</SlideInContext.Provider>;
}

export function useSlideIn() {
  const context = useContext(SlideInContext);
  if (!context) {
    throw new Error('useSlideIn must be used within a SlideInProvider');
  }
  return context;
}