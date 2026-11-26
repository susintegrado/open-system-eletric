/**
 * FanChart — Gráfico de banda probabilística (P10-P50-P90) para previsões
 * Exibe banda de confiança e linha mediana
 */
import { useMemo, useRef } from 'react';
import { ECharts, baseDarkTheme, echartsColors } from './EChartsWrapper';

interface FanChartDataPoint {
  time: string;           // ISO timestamp or formatted time
  p10: number | null;
  p50: number | null;
  p90: number | null;
  observed?: number | null;
  median?: number | null; // alias for p50
}

interface FanChartProps {
  /** Dados da série temporal com quantis */
  data: FanChartDataPoint[];
  /** Mostrar linha observada real */
  showObserved?: boolean;
  /** Título do eixo Y */
  yAxisLabel?: string;
  /** Unidade do eixo Y */
  unit?: string;
  /** Altura do gráfico */
  height?: number;
  /** Título do gráfico */
  title?: string;
  /** Callback ao clicar em ponto */
  onPointClick?: (dataPoint: FanChartDataPoint, index: number) => void;
}

export function FanChart({
  data,
  showObserved = true,
  yAxisLabel = 'Potência',
  unit = 'MW',
  height = 400,
  title,
}: FanChartProps) {
  const chartRef = useRef<HTMLDivElement | null>(null);

  const chartData = useMemo(() => {
    if (!data.length) {
      return { categories: [], p10: [], p50: [], p90: [], observed: [] };
    }
    const categories = data.map((d) => {
      const date = new Date(d.time);
      return date.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit', hour12: false });
    });
    const p10 = data.map((d) => d.p10 ?? null);
    const p50 = data.map((d) => d.p50 ?? d.median ?? null);
    const p90 = data.map((d) => d.p90 ?? null);
    const observed = data.map((d) => d.observed ?? null);
    return { categories, p10, p50, p90, observed };
  }, [data]);

  const option = useMemo(() => {
    const series: any[] = [];

    // 1. Banda P10-P90 (Área entre p10 e p90)
    series.push(
      {
        name: 'P90',
        type: 'line',
        data: chartData.p90,
        smooth: true,
        showSymbol: false,
        lineStyle: { width: 0 },
        areaStyle: {
          color: {
            type: 'linear',
            x: 0, y: 0, x2: 0, y2: 1,
            colorStops: [
              { offset: 0, color: echartsColors.info + '33' },
              { offset: 1, color: echartsColors.info + '00' },
            ],
          },
        },
        z: 10,
        tooltip: { show: false },
      },
      {
        name: 'P10',
        type: 'line',
        data: chartData.p10,
        smooth: true,
        showSymbol: false,
        lineStyle: { width: 0 },
        areaStyle: {
          color: {
            type: 'linear',
            x: 0, y: 0, x2: 0, y2: 1,
            colorStops: [
              { offset: 0, color: echartsColors.info + '1A' },
              { offset: 1, color: echartsColors.info + '00' },
            ],
          },
        },
        z: 10,
        tooltip: { show: false },
      }
    );

    // 2. Linha P50 (Mediana)
    series.push({
      name: 'Previsão P50 (Mediana)',
      type: 'line',
      data: chartData.p50,
      smooth: true,
      showSymbol: false,
      lineStyle: {
        color: echartsColors.info,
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
              <span style="width: 10px; height: 10px; border-radius: 50%; background: ${echartsColors.info};"></span>
              <span>P50: <strong>${params.value !== null ? params.value.toLocaleString('pt-BR') : '—'} ${unit}</strong></span>
            </div>
            <div style="color: #9CA3AF; font-size: 10px;">${chartData.categories[params.dataIndex]}</div>
            <div style="color: #9CA3AF; font-size: 10px; margin-top: 4px;">P10: ${chartData.p10[params.dataIndex]?.toLocaleString('pt-BR') ?? '—'} | P90: ${chartData.p90[params.dataIndex]?.toLocaleString('pt-BR') ?? '—'}</div>
          </div>
        `,
      },
    });

    // Observada
    if (showObserved) {
      series.push({
        name: 'Observado',
        type: 'line',
        data: chartData.observed,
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
                <span>Real: <strong>${params.value !== null ? params.value.toLocaleString('pt-BR') : '—'} ${unit}</strong></span>
              </div>
              <div style="color: #9CA3AF; font-size: 10px;">${chartData.categories[params.dataIndex]}</div>
            </div>
          `,
        },
      });
    }

    return {
      ...baseDarkTheme,
      animation: true,
      animationDuration: 300,
      animationEasing: 'cubicOut' as const,
      title: title ? { text: title, left: 'center', top: 10, textStyle: { color: echartsColors.text, fontSize: 14, fontWeight: 500 } } : undefined,
      legend: {
        ...baseDarkTheme.legend,
        data: ['Previsão P50 (Mediana)', ...(showObserved ? ['Observado'] : []), 'Banda P10-P90'],
        selected: { 'Banda P10-P90': true },
      },
      tooltip: {
        ...baseDarkTheme.tooltip,
        trigger: 'axis',
        axisPointer: { type: 'cross', label: { backgroundColor: echartsColors.info } },
      },
      grid: { left: 70, right: 40, top: title ? 50 : 30, bottom: 60 },
      xAxis: {
        ...baseDarkTheme.xAxis,
        data: chartData.categories,
        boundaryGap: false,
      },
      yAxis: {
        ...baseDarkTheme.yAxis,
        name: yAxisLabel,
        nameLocation: 'middle',
        nameGap: 45,
        nameTextStyle: { color: echartsColors.text, fontSize: 11 },
      },
      series,
    };
  }, [chartData, showObserved, yAxisLabel, unit, title]);

  return (
    <ECharts
      ref={chartRef}
      option={option}
      style={{ width: '100%', height }}
      className="echarts-chart"
    />
  );
}

export default FanChart;
