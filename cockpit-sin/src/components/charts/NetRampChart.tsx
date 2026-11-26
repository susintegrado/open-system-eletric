import { useMemo } from 'react';
import { ECharts, type EChartsOption, echartsColors } from './EChartsWrapper';
import type { NetRampPoint } from '../../services/api';

export interface RampEventMarker {
  start: string;
  end: string;
  severity: 'CRITICAL' | 'WARNING' | 'NOMINAL';
  eventType: string;
  deltaPowerMW: number;
}

interface NetRampChartProps {
  data: NetRampPoint[];
  rampEvents?: RampEventMarker[];
  height?: number;
}

/**
 * Rampa Líquida — o cruzamento central para a banca:
 *    net = (eólica + solar + hídrica) − carga
 * Mostra as 4 séries observadas + a série líquida em destaque, com
 * áreas dos eventos OpSDA sobrepostas (o "porquê" de cada rampa).
 */
export function NetRampChart({ data, rampEvents = [], height = 430 }: NetRampChartProps) {
  const option = useMemo<EChartsOption>(() => {
    const t = (p: NetRampPoint) => p.source_timestamp;
    const series = (key: keyof NetRampPoint & ('wind_mwmed' | 'solar_mwmed' | 'hydro_mwmed' | 'load_mwmed' | 'net_mwmed')) =>
      data.map((p) => p[key]);

    // markArea for OpSDA ramp events
    const markAreaData = rampEvents.map((e) => [
      { name: `${e.eventType} ${e.deltaPowerMW >= 0 ? '+' : ''}${Math.round(e.deltaPowerMW)} MW`, xAxis: e.start },
      { xAxis: e.end },
    ]);

    return {
      backgroundColor: 'transparent',
      animation: false,
      legend: {
        type: 'scroll',
        top: 0,
        textStyle: { color: '#9CA3AF', fontSize: 10 },
        itemWidth: 12,
        itemHeight: 8,
        data: ['Eólica', 'Solar', 'Hídrica', 'Carga', 'Líquida'],
      },
      grid: { left: 74, right: 24, top: 34, bottom: 86, containLabel: false },
      tooltip: {
        trigger: 'axis',
        axisPointer: { type: 'cross', lineStyle: { color: '#64748B', type: 'dashed' } },
        backgroundColor: '#111827',
        borderColor: '#374151',
        textStyle: { color: '#F9FAFB', fontSize: 12 },
        renderMode: 'richText',
        formatter: (params: unknown) => {
          const items = (Array.isArray(params) ? params : []) as Array<{
            seriesName: string;
            value?: number | null;
            marker: string;
            dataIndex: number;
          }>;
          if (!items.length) return '';
          const time = data[items[0].dataIndex ?? 0]?.source_timestamp ?? '';
          const rows = items
            .map((it) => {
              const v = it.value;
              const formatted = v === null || v === undefined || Number.isNaN(Number(v))
                ? 'sem leitura'
                : `${Number(v).toLocaleString('pt-BR', { maximumFractionDigits: 1 })} MWmed`;
              return `${it.marker} ${it.seriesName}: <strong>${formatted}</strong>`;
            })
            .join('<br/>');
          return `<strong>${time.replace('T', ' ').slice(0, 16)}</strong><br/>${rows}`;
        },
      },
      xAxis: {
        type: 'category',
        data: data.map(t),
        boundaryGap: false,
        axisLine: { lineStyle: { color: '#374151' } },
        axisTick: { show: false },
        axisLabel: { color: '#9CA3AF', fontSize: 10, hideOverlap: true, formatter: (v: string) => v.replace('T', ' ').slice(0, 16) },
      },
      yAxis: {
        type: 'value',
        name: 'MWmed',
        nameTextStyle: { color: '#9CA3AF', padding: [0, 0, 8, 0] },
        axisLine: { show: false },
        axisTick: { show: false },
        axisLabel: { color: '#9CA3AF', fontSize: 10, formatter: (v: number) => v.toLocaleString('pt-BR') },
        splitLine: { lineStyle: { color: '#243043', type: 'dashed' } },
      },
      dataZoom: [
        { type: 'inside', xAxisIndex: 0, filterMode: 'none' },
        {
          type: 'slider',
          xAxisIndex: 0,
          bottom: 12,
          height: 18,
          borderColor: '#374151',
          backgroundColor: '#111827',
          fillerColor: 'rgba(139, 92, 246, 0.12)',
          handleStyle: { color: '#8B5CF6' },
          textStyle: { color: '#9CA3AF' },
        },
      ],
      series: [
        {
          name: 'Líquida',
          type: 'line',
          data: series('net_mwmed'),
          connectNulls: false,
          showSymbol: false,
          lineStyle: { color: '#F9FAFB', width: 2.4 },
          areaStyle: { color: 'rgba(249,250,251,0.06)' },
          z: 5,
          emphasis: { focus: 'series' },
        },
        {
          name: 'Eólica',
          type: 'line',
          data: series('wind_mwmed'),
          connectNulls: false,
          showSymbol: false,
          lineStyle: { color: echartsColors.ne, width: 1.6 },
          emphasis: { focus: 'series' },
        },
        {
          name: 'Solar',
          type: 'line',
          data: series('solar_mwmed'),
          connectNulls: false,
          showSymbol: false,
          lineStyle: { color: echartsColors.warning, width: 1.6 },
          emphasis: { focus: 'series' },
        },
        {
          name: 'Hídrica',
          type: 'line',
          data: series('hydro_mwmed'),
          connectNulls: false,
          showSymbol: false,
          lineStyle: { color: echartsColors.info, width: 1.6 },
          emphasis: { focus: 'series' },
        },
        {
          name: 'Carga',
          type: 'line',
          data: series('load_mwmed'),
          connectNulls: false,
          showSymbol: false,
          lineStyle: { color: echartsColors.critical, width: 1.6, type: 'dashed' },
          emphasis: { focus: 'series' },
        },
        {
          name: 'Rampas OpSDA',
          type: 'scatter',
          data: [],
          markArea: {
            silent: true,
            itemStyle: {
              color: 'rgba(239, 68, 68, 0.10)',
              borderColor: 'rgba(239, 68, 68, 0.35)',
              borderWidth: 1,
            },
            label: { show: false },
            data: markAreaData,
          },
        },
      ],
    };
  }, [data, rampEvents]);

  return (
    <ECharts
      option={option}
      notMerge
      style={{ width: '100%', height }}
      className="min-h-[320px]"
      aria-label="Rampa líquida: geração total menos carga, com fontes e eventos OpSDA"
    />
  );
}
