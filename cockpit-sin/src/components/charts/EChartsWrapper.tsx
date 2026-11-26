/**
 * ECharts Wrapper — Componente reutilizável para gráficos Apache ECharts v6
 * Cockpit ONS-SIN
 */

import { useEffect, useRef, type RefObject, forwardRef } from 'react';
import * as echarts from 'echarts/core';
import {
  LineChart,
  BarChart,
  ScatterChart,
} from 'echarts/charts';
import {
  TitleComponent,
  TooltipComponent,
  GridComponent,
  LegendComponent,
  ToolboxComponent,
  DataZoomComponent,
  MarkAreaComponent,
  MarkPointComponent,
} from 'echarts/components';
import { CanvasRenderer } from 'echarts/renderers';

// Registrar componentes ECharts necessários
echarts.use([
  LineChart,
  BarChart,
  ScatterChart,
  TitleComponent,
  TooltipComponent,
  GridComponent,
  LegendComponent,
  ToolboxComponent,
  DataZoomComponent,
  MarkAreaComponent,
  MarkPointComponent,
  CanvasRenderer,
]);

// Type definitions para ECharts v6
export type EChartsOption = echarts.EChartsCoreOption;
export type EChartsInstance = echarts.ECharts;
export type ECElementEvent = echarts.ECElementEvent;
// Use any for action events since types vary
export type EChartsActionEvent = any;

interface EChartsWrapperProps {
  /** Ref do container div */
  containerRef: RefObject<HTMLDivElement>;
  /** Opções do ECharts */
  option: EChartsOption;
  /** Tema customizado (opcional) */
  theme?: object | string;
  /** Callback quando instância é criada */
  onInit?: (chart: EChartsInstance) => void;
  /** Callback quando gráfico é redimensionado */
  onResize?: () => void;
  /** Não limpar ao desmontar (para preservar estado) */
  notMerge?: boolean;
  /** Lazy update para performance */
  lazyUpdate?: boolean;
}

/**
 * Hook para criar e gerenciar instância ECharts
 */
export function useECharts(
  containerRef: RefObject<HTMLDivElement | null>,
  option: EChartsOption,
  {
    theme,
    onInit,
    onResize,
    notMerge = false,
    lazyUpdate = false,
  }: Omit<EChartsWrapperProps, 'containerRef' | 'option'> = {}
) {
  const chartRef = useRef<EChartsInstance | null>(null);
  const optionRef = useRef(option);
  const initializedRef = useRef(false);

  // Atualizar option ref quando mudar
  optionRef.current = option;

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    // Inicializar gráfico se não existir
    if (!chartRef.current) {
      chartRef.current = echarts.init(container, theme, {
        renderer: 'canvas',
        useDirtyRect: true,
      });

      if (onInit) {
        onInit(chartRef.current);
      }

      initializedRef.current = true;
    }

    // Aplicar opções
    if (chartRef.current) {
      chartRef.current.setOption(optionRef.current, {
        notMerge,
        lazyUpdate,
      });
    }

    // Resize observer para responsividade
    const resizeObserver = new ResizeObserver(() => {
      chartRef.current?.resize();
      onResize?.();
    });
    resizeObserver.observe(container);

    // Cleanup
    return () => {
      resizeObserver.disconnect();
      if (chartRef.current) {
        chartRef.current.dispose();
        chartRef.current = null;
        initializedRef.current = false;
      }
    };
  }, [containerRef, theme, notMerge, lazyUpdate, onInit, onResize]);

  // Atualizar opções quando option mudar (sem recriar gráfico)
  useEffect(() => {
    if (chartRef.current && initializedRef.current) {
      chartRef.current.setOption(optionRef.current, {
        notMerge,
        lazyUpdate,
      });
    }
  }, [option, notMerge, lazyUpdate]);

  // Retornar métodos de controle
  return {
    getInstance: () => chartRef.current,
    resize: () => chartRef.current?.resize(),
    dispatchAction: (payload: EChartsActionEvent) => chartRef.current?.dispatchAction(payload),
    convertToPixel: (finder: any, value: number[]) => chartRef.current?.convertToPixel(finder, value),
    convertFromPixel: (finder: any, value: number[]) => chartRef.current?.convertFromPixel(finder, value),
    getOption: () => chartRef.current?.getOption(),
    clear: () => chartRef.current?.clear(),
  };
}

/**
 * Componente ECharts pronto para uso
 */
export const ECharts = forwardRef<HTMLDivElement, React.HTMLAttributes<HTMLDivElement> & Omit<EChartsWrapperProps, 'containerRef'>>(
  ({ option, style = { width: '100%', height: '100%' }, className = '', theme, onInit, onResize, notMerge, lazyUpdate, ...rest }, ref) => {
    const containerRef = useRef<HTMLDivElement | null>(null);

    useECharts(containerRef, option, { theme, onInit, onResize, notMerge, lazyUpdate });

    // Expor ref para o container div
    useEffect(() => {
      if (ref && typeof ref === 'object' && 'current' in ref) {
        (ref as any).current = containerRef.current;
      }
    }, [ref]);

    return (
      <div
        ref={containerRef}
        style={style}
        className={className}
        {...rest}
      />
    );
  }
);

ECharts.displayName = 'ECharts';

/**
 * Utilitários para formatação de dados ECharts
 */
export const echartsFormatters = {
  /** Formata eixo Y em MW */
  axisMW: (value: number) => `${value.toLocaleString('pt-BR')} MW`,

  /** Formata tooltip MW */
  tooltipMW: (value: number) => `${value.toLocaleString('pt-BR')} MW`,

  /** Formata taxa MW/min */
  tooltipMWMin: (value: number) => `${value.toFixed(1)} MW/min`,

  /** Formata frequência Hz */
  tooltipHz: (value: number) => `${value.toFixed(2)} Hz`,

  /** Formata porcentagem */
  tooltipPct: (value: number) => `${value.toFixed(1)}%`,

  /** Formata hora local */
  tooltipTime: (timestamp: string | number) => {
    const date = typeof timestamp === 'string' ? new Date(timestamp) : new Date(timestamp);
    return date.toLocaleTimeString('pt-BR', {
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
      hour12: false,
      timeZone: 'America/Sao_Paulo',
    });
  },
};

/**
 * Cores do Design System para ECharts — derivadas de tokens CSS via getComputedStyle
 * Nota: estes são fallbacks; os componentes devem sobrescrever com valores do runtime quando possível
 */
export const echartsColors = {
  // Série principal
  observed: '#F1F5F9',
  median: '#A78BFA',        // P50 / PatchTST (violet sub-s)
  p10: '#A78BFA',
  p90: '#A78BFA',

  // Modelos
  patchtst: '#A78BFA',
  informer: '#2DD4BF',      // turquesa (sub-n)
  lightgbm_quantile: '#34D399', // nominal green
  xgboost: '#FBBF24',       // warning amber
  sarimax: '#F87171',       // critical red

  // Semânticas
  critical: '#F87171',
  warning: '#FBBF24',
  nominal: '#34D399',
  info: '#7DD3FC',

  // Subsistemas (Proposta A)
  se_co: '#60A5FA',   // blue
  ne: '#F0ABFC',      // magenta
  s: '#A78BFA',       // violet
  n: '#2DD4BF',       // turquesa

  // UI
  grid: '#34435E',
  text: '#8D9BB0',
  textPrimary: '#F1F5F9',
  background: '#0B1220',
  cardBg: '#121B2D',
};

/**
 * Opções base dark theme para ECharts — usa tokens do Design System
 */
export const baseDarkTheme = {
  backgroundColor: 'transparent',
  textStyle: {
    color: echartsColors.textPrimary,
    fontFamily: "'Inter', system-ui, sans-serif",
  },
  title: {
    textStyle: {
      color: echartsColors.textPrimary,
      fontWeight: 600,
    },
  },
  legend: {
    textStyle: {
      color: echartsColors.text,
      fontSize: 11,
    },
    itemWidth: 12,
    itemHeight: 8,
    padding: [0, 10],
  },
  grid: {
    left: 60,
    right: 30,
    top: 40,
    bottom: 60,
    containLabel: true,
  },
  xAxis: {
    type: 'category',
    boundaryGap: false,
    axisLine: {
      lineStyle: { color: echartsColors.grid },
    },
    axisTick: { show: false },
    axisLabel: {
      color: echartsColors.text,
      fontSize: 10,
      fontFamily: "'JetBrains Mono', monospace",
      margin: 8,
    },
    splitLine: {
      show: true,
      lineStyle: { color: echartsColors.grid, opacity: 0.3 },
    },
  },
  yAxis: {
    type: 'value',
    axisLine: {
      lineStyle: { color: echartsColors.grid },
    },
    axisTick: { show: false },
    axisLabel: {
      color: echartsColors.text,
      fontSize: 10,
      fontFamily: "'JetBrains Mono', monospace",
      margin: 8,
      formatter: (value: number) => `${value.toLocaleString('pt-BR')}`,
    },
    splitLine: {
      show: true,
      lineStyle: { color: echartsColors.grid, opacity: 0.3 },
    },
  },
  tooltip: {
    trigger: 'axis',
    axisPointer: {
      type: 'cross',
      lineStyle: { color: echartsColors.info, width: 1, type: 'dashed' },
      label: { backgroundColor: echartsColors.cardBg },
    },
    backgroundColor: echartsColors.cardBg,
    borderColor: echartsColors.grid,
    borderWidth: 1,
    textStyle: {
      color: echartsColors.textPrimary,
      fontFamily: "'Inter', system-ui, sans-serif",
      fontSize: 11,
    },
    padding: [10, 14],
    extraCssText: 'box-shadow: 0 4px 12px rgba(0,0,0,0.4); border-radius: 8px;',
  },
  dataZoom: [
    {
      type: 'inside',
      xAxisIndex: [0],
      filterMode: 'filter',
      zoomLock: false,
    },
    {
      type: 'slider',
      xAxisIndex: [0],
      filterMode: 'filter',
      height: 20,
      bottom: 10,
      handleIcon: 'M10.7,11.9H9.3c-4.9,0.3-8.8,4.4-8.8,9.4c0,5,3.9,9.1,8.8,9.4h1.3c4.9-0.3,8.8-4.4,8.8-9.4C19.5,16.3,15.6,12.2,10.7,11.9z M13.3,24.4H6.7v-1.2h6.6z M13.3,22H6.7v-1.2h6.6z M13.3,19.6H6.7v-1.2h6.6z',
      handleSize: '80%',
      handleStyle: { color: echartsColors.info },
      fillerColor: 'rgba(123, 147, 255, 0.2)',
      borderColor: echartsColors.grid,
      textStyle: { color: echartsColors.text },
    },
  ],
  toolbox: {
    right: 10,
    top: 10,
    iconStyle: {
      borderColor: echartsColors.text,
      emphasis: { borderColor: echartsColors.info },
    },
    feature: {
      saveAsImage: {
        type: 'png',
        pixelRatio: 2,
        backgroundColor: echartsColors.background,
        name: 'cockpit-sin-grafico',
        title: 'Exportar PNG',
      },
      dataView: {
        title: 'Dados',
        readOnly: true,
        lang: ['Dados', 'Fechar', 'Atualizar'],
      },
      restore: { title: 'Resetar Zoom' },
    },
  },
} as const;