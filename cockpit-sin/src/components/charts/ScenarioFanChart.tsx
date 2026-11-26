/**
 * ScenarioFanChart — Gráfico de distribuição de cenários para MPC estocástico
 * Exibe distribuição de custos/ações entre cenários
 */
import { useMemo, useRef } from 'react';
import { ECharts, baseDarkTheme, echartsColors } from './EChartsWrapper';

interface ScenarioDataPoint {
  scenario: number;
  cost: number;
  battery_charge_kw?: number;
  battery_discharge_kw?: number;
  hydro_turbine_flow_lps?: number;
  grid_import_kw?: number;
  [key: string]: unknown;
}

interface ScenarioFanChartProps {
  /** Dados dos cenários */
  scenarios: ScenarioDataPoint[];
  /** Métrica a exibir */
  metric: keyof ScenarioDataPoint;
  /** Título do gráfico */
  title?: string;
  /** Altura do gráfico */
  height?: number;
  /** Unidade */
  unit?: string;
}

export function ScenarioFanChart({
  scenarios,
  metric = 'cost',
  title,
  height = 300,
  unit = '',
}: ScenarioFanChartProps) {
  const chartRef = useRef<HTMLDivElement | null>(null);

  const chartData = useMemo(() => {
    if (!scenarios.length) return { values: [], p10: null, p50: null, p90: null, mean: 0 };

    const values = scenarios
      .map((s) => s[metric] as number)
      .filter((v): v is number => typeof v === 'number' && Number.isFinite(v))
      .sort((a, b) => a - b);

    if (!values.length) return { values: [], p10: null, p50: null, p90: null, mean: 0 };

    const p10 = values[Math.floor(values.length * 0.1)];
    const p50 = values[Math.floor(values.length * 0.5)];
    const p90 = values[Math.floor(values.length * 0.9)];
    const mean = values.reduce((a, b) => a + b, 0) / values.length;

    return { values, p10, p50, p90, mean };
  }, [scenarios, metric]);

  const option = useMemo(() => {
    const series: any[] = [];

    // Histograma
    if (chartData.values.length > 0) {
      const min = Math.min(...chartData.values);
      const max = Math.max(...chartData.values);
      const binCount = Math.min(20, Math.max(5, Math.ceil(Math.sqrt(chartData.values.length))));
      const binWidth = (max - min) / binCount || 1;

      const bins = Array(binCount).fill(0);
      chartData.values.forEach((v) => {
        const binIdx = Math.min(binCount - 1, Math.floor((v - min) / binWidth));
        bins[binIdx]++;
      });

      const markLines = [
        { value: chartData.p10, label: 'P10', color: echartsColors.warning },
        { value: chartData.p50, label: 'P50', color: echartsColors.info },
        { value: chartData.p90, label: 'P90', color: echartsColors.nominal },
        { value: chartData.mean, label: 'Média', color: echartsColors.text },
      ].filter((r) => r.value != null).map((ref) => ({
        name: ref.label,
        xAxis: ref.value,
        lineStyle: { color: ref.color, width: 2, type: 'dashed' as const },
        label: {
          show: true,
          position: 'insideEndTop' as const,
          formatter: ref.label,
          color: ref.color,
          fontSize: 10,
          fontWeight: 'bold' as const,
          padding: [2, 6],
          backgroundColor: ref.color + '20',
          borderRadius: 3,
        },
        symbol: 'none',
      }));

      series.push({
        name: 'Distribuição',
        type: 'bar',
        data: bins.map((count, i) => ({
          value: count,
          itemStyle: {
            color: i / (binCount - 1) < 0.1 ? echartsColors.critical :
                    i / (binCount - 1) > 0.9 ? echartsColors.nominal :
                    echartsColors.info,
          },
        })),
        barWidth: '90%',
        barGap: '1%',
        z: 10,
        tooltip: {
          formatter: (params: any) => `
            <div style="font-family: Inter, sans-serif;">
              <div style="font-weight: 600; margin-bottom: 4px;">${params.name}</div>
              <div>Intervalo: ${(min + params.dataIndex * binWidth).toFixed(1)} - ${(min + (params.dataIndex + 1) * binWidth).toFixed(1)} ${unit}</div>
              <div>Frequência: ${params.value}</div>
            </div>
          `,
        },
        markLine: { data: markLines, animation: false },
      });
    }

    return {
      ...baseDarkTheme,
      animation: true,
      animationDuration: 300,
      animationEasing: 'cubicOut' as const,
      title: title ? { text: title, left: 'center', top: 10, textStyle: { color: echartsColors.text, fontSize: 14, fontWeight: 500 } } : undefined,
      legend: { ...baseDarkTheme.legend, show: false },
      tooltip: {
        ...baseDarkTheme.tooltip,
        trigger: 'axis',
      },
      grid: { left: 60, right: 40, top: title ? 50 : 30, bottom: 60 },
      xAxis: { ...baseDarkTheme.xAxis, name: `${metric} (${unit})`, nameLocation: 'middle', nameGap: 30 },
      yAxis: { ...baseDarkTheme.yAxis, name: 'Frequência', nameLocation: 'middle', nameGap: 40 },
      series,
    };
  }, [chartData, metric, unit, title]);

  return (
    <ECharts
      ref={chartRef}
      option={option}
      style={{ width: '100%', height }}
      className="echarts-chart"
    />
  );
}

export default ScenarioFanChart;
