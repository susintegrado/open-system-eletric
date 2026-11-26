import { Wind, Sun, Droplets, Zap, BatteryCharging } from 'lucide-react';
import type { SourceTab, SourceTabMeta } from '../types';

export const SOURCE_TAB_META: Record<SourceTab, SourceTabMeta> = {
  wind: { id: 'wind', label: 'Eólica', shortLabel: 'Eólica', color: '#EAB308', icon: <Wind size={14} /> },
  solar: { id: 'solar', label: 'Solar', shortLabel: 'Solar', color: '#F59E0B', icon: <Sun size={14} /> },
  hydro: { id: 'hydro', label: 'Hídrica', shortLabel: 'Hídrica', color: '#3B82F6', icon: <Droplets size={14} /> },
  load: { id: 'load', label: 'Carga', shortLabel: 'Carga', color: '#EF4444', icon: <Zap size={14} /> },
  bess: { id: 'bess', label: 'Baterias (BESS)', shortLabel: 'BESS', color: '#10B981', icon: <BatteryCharging size={14} /> },
};
