/**
 * TimeSeriesChart — Gráfico de séries temporais para previsão de rampas
 * Cockpit ONS-SIN
 * ECharts com: Real, P10/P50/P90, Modelos toggle, Ramp markers, Tooltip rico
 */

import { useMemo, useCallback, useEffect, useRef } from 'react';
import { ECharts, useECharts, echartsColors, baseDarkTheme, echartsFormatters } from './EChartsWrapper';
import type { TimeSeriesPoint, ModelName, RampEvent } from '../../types';

interface TimeSeriesChartProps {
  /** Dados de série temporal */
  data: TimeSeriesPoint[];
  /** Eventos de rampa para marcadores */
  rampEvents?: RampEvent[];
  /** Modelos visíveis */
  visibleModels: ModelName[];
  /** Mostrar banda P10-P90 */
  showQuantiles: boolean;
  /** Mostrar marcadores de rampa */
  showRampMarkers: boolean;
  /** Horizonte ativo (para filtro de dados futuros) */
  horizon: string;
  /** Posição do time slider (horas relativas) */
  timePosition: number;
  /** Callback quando usuário clica em marcador de rampa */
  onRampMarkerClick?: (event: RampEvent) => void;
  /** Altura do gráfico */
  height?: number;
}

const MODEL_LABELS: Record<ModelName, string> = {
  patchtst: 'PatchTST',
  informer: 'Informer',
  lightgbm_quantile: 'LightGBM Quantile',
  xgboost: 'XGBoost',
  sarimax: 'SARIMAX',
};

const MODEL_COLORS: Record<ModelName, string> = {
  patchtst: echartsColors.patchtst,
  informer: echartsColors.informer,
  lightgbm_quantile: echartsColors.lightgbm_quantile,
  xgboost: echartsColors.xgboost,
  sarimax: echartsColors.sarimax,
};

export function TimeSeriesChart({
  data,
  rampEvents = [],
  visibleModels,
  showQuantiles,
  showRampMarkers,
  horizon,
  timePosition,
  onRampMarkerClick,
  height = 500,
}: TimeSeriesChartProps) {
  const chartRef = useRef<HTMLDivElement | null>(null);

  // Preparar todos os dados derivados em um único useMemo
  const chartData = useMemo(() => {
    if (!data.length) {
      return {
        categories: [],
        observed: [],
        p10: [],
        p50: [],
        p90: [],
        models: {} as Record<ModelName, number[]>,
        nowIndex: -1,
      };
    }

    const categories = data.map((d) => {
      const date = new Date(d.time);
      return date.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit', hour12: false });
    });

    const observed = data.map((d) => d.observedMW);
    const p10 = data.map((d) => d.p10MW);
    const p50 = data.map((d) => d.p50MW);
    const p90 = data.map((d) => d.p90MW);

    const models: Record<ModelName, number[]> = {} as Record<ModelName, number[]>;
    (Object.keys(MODEL_LABELS) as ModelName[]).forEach((model) => {
      models[model] = data.map((d) => d.models[model]);
    });

    const nowIndex = data.findIndex((d) => new Date(d.time) >= new Date());

    return { categories, observed, p10, p50, p90, models, nowIndex };
  }, [data]);

  // Preparar markAreas para rampas
  const markAreas = useMemo(() => {
    if (!showRampMarkers || !rampEvents.length) return [];

    return rampEvents.map((event) => {
      const startIdx = data.findIndex((d) => new Date(d.time) >= new Date(event.startTime));
      const endIdx = data.findIndex((d) => new Date(d.time) >= new Date(event.endTime));

      if (startIdx === -1 || endIdx === -1) return null;

      const isDown = event.type === 'RAMP_DOWN';
      const severityColor = isDown ? echartsColors.critical : echartsColors.warning;

      return {
        name: `Rampa ${event.type}`,
        itemStyle: {
          color: severityColor + '33',
          borderColor: severityColor,
          borderWidth: 1,
        },
        label: {
          show: true,
          position: 'insideTop',
          formatter: `${isDown ? '▼' : '▲'} ${event.type} (${event.severity})`,
          color: severityColor,
          fontSize: 10,
          fontWeight: 'bold',
        },
        emphasis: {
          itemStyle: { color: severityColor + '4D' },
        },
        data: [
          { xAxis: startIdx },
          { xAxis: endIdx },
        ],
      };
    }).filter(Boolean);
  }, [showRampMarkers, rampEvents, data]);

  // Preparar markPoints para tooltips de rampa
  const markPoints = useMemo(() => {
    if (!showRampMarkers || !rampEvents.length) return [];

    return rampEvents.map((event) => {
      const startIdx = data.findIndex((d) => new Date(d.time) >= new Date(event.startTime));
      if (startIdx === -1) return null;

      const isDown = event.type === 'RAMP_DOWN';
      const severityColor = isDown ? echartsColors.critical : echartsColors.warning;

      return {
        name: `${isDown ? '▼' : '▲'} Rampa ${event.severity}`,
        coord: [startIdx, data[startIdx]?.p50MW || 0],
        value: event,
        symbol: isDown ? 'arrowDown' : 'arrowUp',
        symbolSize: 14,
        symbolOffset: [0, -20],
        itemStyle: { color: severityColor },
        label: { show: false },
        emphasis: {
          label: {
            show: true,
            formatter: (params: any) => {
              const e = params.value as RampEvent;
              return `${isDown ? '▼' : '▲'} ${e.severity}\n${e.deltaPowerMW > 0 ? '+' : ''}${e.deltaPowerMW.toLocaleString('pt-BR')} MW\n${e.rampRateMWPerMin.toFixed(1)} MW/min`;
            },
            color: '#fff',
            backgroundColor: severityColor,
            borderRadius: 4,
            padding: [6, 8],
            fontSize: 10,
          },
        },
      };
    }).filter(Boolean);
  }, [showRampMarkers, rampEvents, data]);

  // Callback para click em markPoint
  const handleChartClick = useCallback((params: any) => {
    if (params.componentType === 'markPoint' && params.value && onRampMarkerClick) {
      onRampMarkerClick(params.value as RampEvent);
    }
  }, [onRampMarkerClick]);

  // Extrair dados do chartData para uso na option
  const { categories, observed, p10, p50, p90, models, nowIndex } = chartData;

  // Construir opção ECharts
  const option = useMemo(() => {
    const series: any[] = [];

    // 1. Banda P10-P90 (Area)
    if (showQuantiles) {
      series.push({
        name: 'Banda P10-P90',
        type: 'line',
        data: p90,
        smooth: true,
        showSymbol: false,
        lineStyle: { width: 0 },
        areaStyle: {
          color: {
            type: 'linear',
            x: 0, y: 0, x2: 0, y2: 1,
            colorStops: [
              { offset: 0, color: MODEL_COLORS.patchtst + '33' },
              { offset: 1, color: MODEL_COLORS.patchtst + '00' },
            ],
          },
        },
        z: 10,
        tooltip: { show: false },
      }, {
        name: 'P10',
        type: 'line',
        data: p10,
        smooth: true,
        showSymbol: false,
        lineStyle: { width: 0 },
        areaStyle: {
          color: {
            type: 'linear',
            x: 0, y: 0, x2: 0, y2: 1,
            colorStops: [
              { offset: 0, color: MODEL_COLORS.patchtst + '1A' },
              { offset: 1, color: MODEL_COLORS.patchtst + '00' },
            ],
          },
        },
        z: 10,
        tooltip: { show: false },
      });
    }

    // 2. Linha P50 (Mediana/Previsão Principal)
    series.push({
      name: 'Previsão P50 (PatchTST)',
      type: 'line',
      data: p50,
      smooth: true,
      showSymbol: false,
      lineStyle: {
        color: MODEL_COLORS.patchtst,
        width: 2,
        type: 'dashed',
        opacity: 0.9,
      },
      z: 20,
      tooltip: {
        formatter: (params: any) => `
          <div style="font-family: Inter, sans-serif;">
            <div style="font-weight: 600; margin-bottom: 4px;">${params.name}</div>
            <div style="display: flex; align-items: center; gap: 8px; margin: 4px 0;">
              <span style="width: 10px; height: 10px; border-radius: 50%; background: ${MODEL_COLORS.patchtst};"></span>
              <span>P50: <strong>${echartsFormatters.tooltipMW(params.value)}</strong></span>
            </div>
            <div style="color: #9CA3AF; font-size: 10px;">${categories[params.dataIndex]}</div>
          </div>
        `,
      },
    });

    // 3. Carga Real Observada
    series.push({
      name: 'Carga Real Observada',
      type: 'line',
      data: observed,
      smooth: true,
      showSymbol: false,
      lineStyle: {
        color: echartsColors.observed,
        width: 2.5,
        opacity: 0.95,
      },
      z: 30,
      tooltip: {
        formatter: (params: any) => `
          <div style="font-family: Inter, sans-serif;">
            <div style="font-weight: 600; margin-bottom: 4px;">${params.name}</div>
            <div style="display: flex; align-items: center; gap: 8px; margin: 4px 0;">
              <span style="width: 10px; height: 10px; border-radius: 50%; background: ${echartsColors.observed};"></span>
              <span>Real: <strong>${echartsFormatters.tooltipMW(params.value)}</strong></span>
            </div>
            <div style="color: #9CA3AF; font-size: 10px;">${categories[params.dataIndex]}</div>
          </div>
        `,
      },
    });

    // 4. Modelos visíveis (toggle)
    visibleModels.forEach((model) => {
      series.push({
        name: MODEL_LABELS[model],
        type: 'line',
        data: models[model],
        smooth: true,
        showSymbol: false,
        lineStyle: {
          color: MODEL_COLORS[model],
          width: 1.5,
          type: model === 'patchtst' ? 'dashed' : 'solid',
          opacity: 0.7,
        },
        z: 15,
        tooltip: {
          formatter: (params: any) => `
            <div style="font-family: Inter, sans-serif;">
              <div style="font-weight: 600; margin-bottom: 4px;">${params.name}</div>
              <div style="display: flex; align-items: center; gap: 8px; margin: 4px 0;">
                <span style="width: 10px; height: 10px; border-radius: 50%; background: ${MODEL_COLORS[model]};"></span>
                <span>${MODEL_LABELS[model]}: <strong>${echartsFormatters.tooltipMW(params.value)}</strong></span>
              </div>
              <div style="color: #9CA3AF; font-size: 10px;">${categories[params.dataIndex]}</div>
            </div>
          `,
        },
      });
    });

    // Now line (tempo atual)
    const markLine = nowIndex >= 0 ? [{
      name: 'AGORA',
      xAxis: nowIndex,
      lineStyle: {
        color: echartsColors.info,
        width: 2,
        type: 'dashed',
        opacity: 0.8,
      },
      label: {
        show: true,
        position: 'start',
        formatter: 'AGORA',
        color: echartsColors.info,
        fontSize: 10,
        fontWeight: 'bold',
        padding: [2, 6],
        backgroundColor: echartsColors.info + '20',
        borderRadius: 3,
      },
      symbol: 'none',
    }] : [];

    return {
      ...baseDarkTheme,
      animation: true,
      animationDuration: 300,
      animationEasing: 'cubicOut' as const,
      legend: {
        ...baseDarkTheme.legend,
        data: [
          'Carga Real Observada',
          'Previsão P50 (PatchTST)',
          ...(showQuantiles ? ['Banda P10-P90'] : []),
          ...visibleModels.map((m) => MODEL_LABELS[m]),
        ],
        selected: visibleModels.reduce((acc, m) => ({ ...acc, [MODEL_LABELS[m]]: true }), {}),
      },
      xAxis: {
        ...baseDarkTheme.xAxis,
        data: categories,
      },
      yAxis: baseDarkTheme.yAxis,
      series,
      markArea: {
        data: markAreas,
        animation: false,
      },
      markPoint: {
        data: markPoints,
        animation: false,
      },
      markLine: {
        data: markLine,
        animation: false,
        z: 100,
      },
      graphic: [
        {
          type: 'text',
          left: 'right',
          top: 10,
          style: {
            text: `Horizonte: ${horizon}`,
            font: '500 11px Inter, sans-serif',
            fill: echartsColors.text,
          },
          z: 50,
        },
      ],
    };
  }, [
    categories,
    observed,
    p10,
    p50,
    p90,
    models,
    nowIndex,
    visibleModels,
    showQuantiles,
    showRampMarkers,
    rampEvents,
    horizon,
    markAreas,
    markPoints,
  ]);

  // ECharts instance ref
  const chartInstance = useECharts(chartRef, option, {
    onInit: (chart) => {
      chart.on('click', handleChartClick);
    },
  });

  // Sincronizar time slider com dataZoom
  useEffect(() => {
    const chart = chartInstance.getInstance();
    if (!chart) return;

    const totalPoints = data.length;
    if (totalPoints === 0) return;

    const currentIndex = Math.max(0, Math.min(totalPoints - 1, nowIndex + Math.round(timePosition * 4)));
    const windowSize = 30;
    const start = Math.max(0, (currentIndex / totalPoints) * 100 - windowSize / 2);
    const end = Math.min(100, start + windowSize);

    chart.dispatchAction({
      type: 'dataZoom',
      start: Math.max(0, start),
      end: Math.min(100, end),
    });
  }, [timePosition, data, nowIndex, chartInstance]);

  return (
    <ECharts
      ref={chartRef}
      option={option}
      style={{ width: '100%', height }}
      className="echarts-chart"
    />
  );
}