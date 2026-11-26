import { useMemo, useRef } from 'react';
import { ECharts, type EChartsOption, echartsColors } from './EChartsWrapper';
import type { GenerationObservation } from '../../services/api';

interface ObservedGenerationChartProps {
  data: GenerationObservation[];
  height?: number;
  sourceColor?: string;
}

export function ObservedGenerationChart({ data, height = 430, sourceColor }: ObservedGenerationChartProps) {
  const chartRef = useRef<HTMLDivElement | null>(null);
  const color = sourceColor || echartsColors.ne;

  const option = useMemo<EChartsOption>(() => {
    const categories = data.map((point) => point.source_timestamp);
    const values = data.map((point) => point.value_mwmed);
    const negativeMarkers = data
      .filter((point) => point.negative_component_count > 0 && point.value_mwmed !== null)
      .map((point) => ({
        name: `${point.negative_component_count} componente(s) negativo(s)`,
        coord: [point.source_timestamp, point.value_mwmed],
        value: point.negative_component_count,
        symbol: 'diamond',
        symbolSize: 9,
        itemStyle: { color: echartsColors.warning, borderColor: '#0A0E17', borderWidth: 1 },
      }));

    const rgb = hexToRgb(color);

    return {
      backgroundColor: 'transparent',
      animation: false,
      grid: { left: 74, right: 24, top: 28, bottom: 86, containLabel: false },
      tooltip: {
        trigger: 'axis',
        axisPointer: { type: 'cross', lineStyle: { color: echartsColors.grid, type: 'dashed' } },
        backgroundColor: echartsColors.cardBg,
        borderColor: echartsColors.grid,
        textStyle: { color: echartsColors.textPrimary, fontSize: 12 },
        formatter: (items: unknown) => {
          const first = (Array.isArray(items) ? items[0] : null) as
            | { axisValue?: string; value?: number | null; dataIndex?: number }
            | null;
          if (!first) return '';
          const point = data[first.dataIndex ?? -1];
          const value = first.value;
          const formatted = value === null || value === undefined
            ? 'Sem leitura agregada'
            : `${Number(value).toLocaleString('pt-BR', { maximumFractionDigits: 3 })} MWmed`;
          const quality = point?.quality_flags.length
            ? `<div style="margin-top:4px;color:${echartsColors.warning}">${point.quality_flags.join(' · ')}</div>`
            : '';
          return `<strong>${first.axisValue ?? ''}</strong><br/>Geração observada: ${formatted}${quality}`;
        },
      },
      xAxis: {
        type: 'category',
        data: categories,
        boundaryGap: false,
        axisLine: { lineStyle: { color: echartsColors.grid } },
        axisTick: { show: false },
        axisLabel: {
          color: echartsColors.text,
          fontSize: 10,
          hideOverlap: true,
          formatter: (value: string) => value.replace('T', ' ').slice(0, 16),
        },
      },
      yAxis: {
        type: 'value',
        name: 'MWmed',
        nameTextStyle: { color: echartsColors.text, padding: [0, 0, 8, 0] },
        axisLine: { show: false },
        axisTick: { show: false },
        axisLabel: {
          color: echartsColors.text,
          fontSize: 10,
          formatter: (value: number) => Number(value).toLocaleString('pt-BR'),
        },
        splitLine: { lineStyle: { color: echartsColors.grid, type: 'dashed' } },
      },
      dataZoom: [
        { type: 'inside', xAxisIndex: 0, filterMode: 'none' },
        {
          type: 'slider',
          xAxisIndex: 0,
          bottom: 12,
          height: 18,
          borderColor: echartsColors.grid,
          backgroundColor: echartsColors.background,
          fillerColor: `rgba(${rgb}, 0.14)`,
          handleStyle: { color },
          textStyle: { color: echartsColors.text },
        },
      ],
      series: [
        {
          name: 'Geração observada',
          type: 'line',
          data: values,
          connectNulls: false,
          showSymbol: false,
          smooth: false,
          lineStyle: { color, width: 1.8 },
          areaStyle: { color: `rgba(${rgb}, 0.08)` },
          emphasis: { focus: 'series' },
          markPoint: {
            symbol: 'diamond',
            symbolSize: 9,
            label: { show: false },
            data: negativeMarkers,
          },
        },
      ],
    };
  }, [data, color]);

  return (
    <ECharts
      ref={chartRef}
      option={option}
      notMerge
      style={{ width: '100%', height }}
      className="min-h-[320px]"
      aria-label="Série horária observada de geração agregada"
    />
  );
}

function hexToRgb(hex: string): string {
  const cleanHex = hex.replace('#', '');
  const r = parseInt(cleanHex.slice(0, 2), 16);
  const g = parseInt(cleanHex.slice(2, 4), 16);
  const b = parseInt(cleanHex.slice(4, 6), 16);
  return `${r}, ${g}, ${b}`;
}
