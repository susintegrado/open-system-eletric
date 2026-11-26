import type { ReactNode } from 'react';

type Row = Record<string, any>;

function Panel({ title, note, children }: { title: string; note?: string; children: ReactNode }) {
  return (
    <section className="rounded-lg border border-[var(--color-border)] bg-[var(--color-bg-card)] p-4 space-y-3">
      <div>
        <h3 className="text-sm font-semibold">{title}</h3>
        {note && <p className="mt-1 text-[11px] text-[var(--color-text-secondary)]">{note}</p>}
      </div>
      {children}
    </section>
  );
}

function Gate({ children }: { children: ReactNode }) {
  return <div className="rounded border border-dashed border-[var(--color-border)] p-4 text-xs text-[var(--color-text-secondary)]">{children}</div>;
}

function NumberChart({
  rows,
  lowKey,
  midKey,
  highKey,
  deltaKey,
  label,
}: {
  rows: Row[];
  lowKey: string;
  midKey: string;
  highKey: string;
  deltaKey?: string;
  label: string;
}) {
  const valid = rows.filter((row) => [row[lowKey], row[midKey], row[highKey]].every((value) => Number.isFinite(Number(value))));
  if (!valid.length) return <Gate>Sem série probabilística alinhada para exibir. Os dados permanecem bloqueados até a fonte e o gate de validação estarem disponíveis.</Gate>;
  const values = valid.flatMap((row) => [Number(row[lowKey]), Number(row[midKey]), Number(row[highKey])]);
  const min = Math.min(...values);
  const max = Math.max(...values);
  const span = Math.max(1, max - min);
  const x = (index: number) => 36 + (index / Math.max(1, valid.length - 1)) * 728;
  const y = (value: number) => 160 - ((value - min) / span) * 126;
  const path = (key: string) => valid.map((row, index) => `${index ? 'L' : 'M'} ${x(index)} ${y(Number(row[key]))}`).join(' ');
  const upper = valid.map((row, index) => `${x(index)},${y(Number(row[highKey]))}`).join(' ');
  const lower = valid.map((_, index) => `${x(valid.length - index - 1)},${y(Number(valid[valid.length - index - 1][lowKey]))}`).join(' ');
  const deltas = valid.filter((row) => deltaKey && Number.isFinite(Number(row[deltaKey])));
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap gap-3 text-[10px] text-[var(--color-text-secondary)]">
        <span className="text-sky-400">━━ P50 {label}</span><span className="text-sky-300">▰ Faixa P10–P90</span>
        {deltaKey && <span className="text-amber-400">━━ Delta</span>}
      </div>
      <svg viewBox="0 0 800 190" className="h-48 w-full" role="img" aria-label={`Faixa probabilística de ${label}`}>
        {[0, 1, 2, 3].map((i) => <line key={i} x1="36" x2="764" y1={28 + i * 42} y2={28 + i * 42} stroke="var(--color-border)" strokeDasharray="3 5" />)}
        <polygon points={`${upper} ${lower}`} fill="rgba(56,189,248,.16)" />
        <path d={path(midKey)} fill="none" stroke="#38bdf8" strokeWidth="2.5" />
        {deltaKey && deltas.length > 0 && <path d={path(deltaKey)} fill="none" stroke="#f59e0b" strokeWidth="1.7" strokeDasharray="5 4" />}
        <text x="36" y="180" fill="var(--color-text-muted)" fontSize="10">{String(valid[0].event_time ?? valid[0].hour_label ?? '')}</text>
        <text x="764" y="180" textAnchor="end" fill="var(--color-text-muted)" fontSize="10">{String(valid[valid.length - 1].event_time ?? valid[valid.length - 1].hour_label ?? '')}</text>
      </svg>
    </div>
  );
}

export function ProbabilisticFanAndDeltaChart({ rows, type = 'load' }: { rows: Row[]; type?: 'load' | 'price' }) {
  const price = type === 'price';
  return (
    <Panel title={price ? 'Faixa probabilística do PLD sombra' : 'Previsão de carga líquida e Delta-ONS'}
      note="Quantis observados no motor; uma série vazia indica ausência de fonte ou gate não aprovado.">
      <NumberChart rows={rows || []}
        lowKey={price ? 'pld_sombra_p10_brl_mwh' : 'hermes_net_load_p10_mw'}
        midKey={price ? 'pld_sombra_p50_brl_mwh' : 'hermes_net_load_p50_mw'}
        highKey={price ? 'pld_sombra_p90_brl_mwh' : 'hermes_net_load_p90_mw'}
        deltaKey={price ? undefined : 'delta_p50_vs_ons_mw'} label={price ? 'R$/MWh' : 'MW'} />
    </Panel>
  );
}

export function CurtailmentTriangleChart({ data }: { data: Row }) {
  const events: Row[] = data?.curtailment_constrained_off?.events || [];
  const rows = events.filter((row) => row.available_mwmed != null || row.limited_mwmed != null || row.verified_mwmed != null).slice().reverse();
  const codes = [
    ['ENE', 'Energia não alocada; não ressarcível pela regra informada.'],
    ['PAR', 'Restrição do parecer de acesso; parcela não ressarcível.'],
    ['REL', 'Indisponibilidade externa; candidato a ESS após franquia anual aplicável.'],
    ['CNF', 'Confiabilidade elétrica; elegibilidade depende de data, origem externa e requisitos regulatórios.'],
  ];
  return (
    <Panel title="Curvas de constrained-off e auditoria de pleito" note="A classificação por evento é candidata à apuração, não confirmação de pagamento CCEE.">
      {!rows.length ? <Gate>O ONS ainda não forneceu as três curvas disponíveis, limitadas e verificadas nos eventos importados.</Gate> : (
        <div className="space-y-2">
          <div className="flex gap-4 text-[10px]"><span className="text-slate-400">Disponível ONS</span><span className="text-rose-400">Limitada ONS</span><span className="text-emerald-400">Verificada SCADA</span></div>
          <div className="overflow-x-auto"><table className="w-full text-xs"><thead><tr><th className="p-2 text-left">Instante</th><th className="p-2 text-right">Disponível MWmed</th><th className="p-2 text-right">Limitada MWmed</th><th className="p-2 text-right">Verificada MWmed</th><th className="p-2 text-left">Código</th></tr></thead><tbody>
            {rows.slice(-48).map((row, index) => <tr key={`${row.event_time}-${index}`} className="border-t border-[var(--color-border)]"><td className="p-2">{row.event_time}</td><td className="p-2 text-right">{row.available_mwmed ?? '—'}</td><td className="p-2 text-right">{row.limited_mwmed ?? '—'}</td><td className="p-2 text-right">{row.verified_mwmed ?? '—'}</td><td className="p-2">{row.reason_code_raw || row.reason_code}</td></tr>)}
          </tbody></table></div>
        </div>
      )}
      <div className="grid gap-2 sm:grid-cols-2">{codes.map(([code, description]) => <div key={code} className="rounded border border-[var(--color-border)] p-2 text-[11px]"><b>{code}</b> — {description}</div>)}</div>
      <p className="text-[10px] text-[var(--color-text-muted)]">Lei 15.269/2025: o sistema aplica o corte temporal de 25/11/2025 e separa ENE + PAR de REL/CNF elegível. Parecer de acesso, falha técnica, franquias e regras do contrato ainda condicionam o resultado.</p>
    </Panel>
  );
}

export function RunToRunChickletMatrix({ rows }: { rows: Row[] }) {
  const groups = new Map<string, Row[]>();
  (rows || []).forEach((row) => groups.set(row.basin_id, [...(groups.get(row.basin_id) || []), row]));
  return <Panel title="Evolução de rodada meteorológica" note="Compara valores por bacia, variável, horário válido e ciclo de previsão.">
    {!groups.size ? <Gate>Sem vintages meteorológicos por bacia com valores e ciclos comparáveis.</Gate> : <div className="space-y-2">{Array.from(groups.entries()).slice(0, 12).map(([basin, values]) => <div key={basin} className="flex flex-wrap items-center gap-2"><span className="w-28 truncate text-xs">{basin}</span>{values.slice(0, 8).map((row, index) => <div key={`${row.cycle_utc}-${index}`} title={`${row.variable}: ${row.value} ${row.unit}; ${row.cycle_utc}`} className={`h-9 min-w-20 rounded px-2 py-1 text-[9px] ${row.direction === 'subiu' ? 'bg-emerald-500/20 text-emerald-300' : row.direction === 'caiu' ? 'bg-rose-500/20 text-rose-300' : 'bg-slate-500/20 text-slate-300'}`}><div>{row.cycle_utc?.slice(11, 16) || 'ciclo'}</div><div>{row.value} {row.unit}</div></div>)}</div>)}</div>}
  </Panel>;
}

export function HistoricalAnalogsAndOemPanel({ analogs, omData }: { analogs: Row[]; omData: Row }) {
  const windows: Row[] = omData?.windows || [];
  return <Panel title="Dias análogos e janelas candidatas de O&M" note="Analogias são por forma horária do PLD; O&M só pode ser liberada após validar vento, raios/CAPE e risco elétrico.">
    <div className="grid gap-4 lg:grid-cols-2">
      <div><h4 className="mb-2 text-xs font-semibold">Top dias análogos observados</h4>{analogs?.length ? <div className="space-y-1">{analogs.slice(0, 5).map((row, index) => <div key={`${row.date}-${index}`} className="flex justify-between rounded bg-[var(--color-bg-secondary)] p-2 text-[11px]"><span>{row.date} · similaridade {row.similarity_score}</span><span>PLD médio R$ {row.capture_price_brl_mwh}/MWh</span></div>)}</div> : <Gate>Sem janela histórica completa ou PLD sombra aprovado para comparação.</Gate>}</div>
      <div><h4 className="mb-2 text-xs font-semibold">O&M — {omData?.candidate_count || 0} candidatos D+7</h4>{windows.length ? <div className="max-h-44 overflow-auto">{windows.slice(0, 12).map((row, index) => <div key={`${row.event_time}-${index}`} className="flex justify-between border-b border-[var(--color-border)] py-1 text-[11px]"><span>{row.event_time}</span><span>{Number(row.generation_p50_mw).toFixed(0)} MW médios</span></div>)}</div> : <Gate>Sem previsão por subsistema.</Gate>}<p className="mt-2 text-[10px] text-amber-300">{omData?.safety_gate?.weather_status || 'Segurança meteorológica pendente.'}</p></div>
    </div>
  </Panel>;
}

export function BessRevenueWaterfallChart({ data }: { data: Row }) {
  const waterfall = data?.revenue_waterfall;
  const rows = waterfall ? [
    { label: 'Arbitragem bruta', value: Number(waterfall.gross_arbitrage_brl || 0) },
    { label: 'Degradação LFP', value: -Number(waterfall.degradation_cost_brl || 0) },
    { label: 'Valor líquido', value: Number(waterfall.net_operating_value_brl || 0) },
    { label: 'ENE absorvida (MWh)', value: Number(waterfall.curtailment_absorption_mwh || 0) },
  ] : [];
  const max = Math.max(1, ...rows.map((row) => Math.abs(row.value)));
  return <Panel title="Cascata de receita BESS e benchmark perfect-foresight" note={data?.revenue_waterfall?.capture_metric_status || 'Aguardando série de preço e despacho.'}>
    {!rows.length ? <Gate>O otimizador ainda não encontrou uma janela com PLD/ONS suficientes.</Gate> : <div className="grid gap-3 sm:grid-cols-4">{rows.map((row) => <div key={row.label} className="space-y-1"><div className="h-28 rounded bg-[var(--color-bg-secondary)] p-2 flex items-end"><div className={`w-full rounded ${row.value < 0 ? 'bg-rose-500/70' : 'bg-sky-500/70'}`} style={{ height: `${Math.max(4, Math.abs(row.value) / max * 100)}%` }} /></div><div className="text-[10px]">{row.label}</div><b className="text-xs">{row.label.includes('MWh') ? `${row.value.toFixed(2)} MWh` : `R$ ${row.value.toFixed(2)}`}</b></div>)}</div>}
    <div className="text-xs">Perfect-foresight capturado: {waterfall?.perfect_foresight_capture_pct == null ? 'não mensurável sem despacho BESS realizado' : `${waterfall.perfect_foresight_capture_pct}%`}</div>
  </Panel>;
}

export function HockeyStickThermalChart({ shadowRows, verticalLoad }: { shadowRows?: Row[]; verticalLoad?: Row }) {
  return <Panel title="Sensibilidade de preço e carga vertical" note="A pilha de CVU térmico e a telemetria por subestação só aparecem quando houver fonte conectada.">
    {shadowRows?.length ? <NumberChart rows={shadowRows} lowKey="pld_sombra_p10_brl_mwh" midKey="pld_sombra_p50_brl_mwh" highKey="pld_sombra_p90_brl_mwh" label="PLD / R$/MWh" /> : <Gate>Curva térmica indisponível: não há série de CVU e o gate OOS do PLD sombra ainda precisa aprovar os dados.</Gate>}
    {verticalLoad?.series?.length ? <div className="max-h-36 overflow-auto text-[11px]">{verticalLoad.series.slice(0, 8).map((row: Row, index: number) => <div key={`${row.event_time}-${index}`} className="flex justify-between border-t border-[var(--color-border)] py-1"><span>{row.substation_name}</span><span>{row.net_load_mw} MW {row.reverse_flow ? '· fluxo reverso' : ''}</span></div>)}</div> : <p className="text-[10px] text-[var(--color-text-muted)]">{verticalLoad?.missing_reason || 'Telemetria por subestação não conectada.'}</p>}
  </Panel>;
}

export function HourlyExposureChart({ rows }: { rows: Row[] }) {
  const values = rows || [];
  const max = Math.max(1, ...values.map((row) => Math.abs(Number(row.portfolio_mtm_brl_h || 0))));
  return <Panel title="Exposição horária MCP e Shape Risk" note="MTM horário por contratos cadastrados contra o perfil observado de PLD; exposição de geração requer vínculo CEG.">
    {!values.length ? <Gate>Sem PLD horário oficial no período para calcular o perfil de exposição.</Gate> : <div className="grid grid-cols-12 gap-1 sm:grid-cols-24">{values.map((row) => <div key={row.hour} className="flex flex-col items-center gap-1"><div className="flex h-24 w-full items-end rounded bg-[var(--color-bg-secondary)]"><div title={`${row.hour}:00 · PLD P50 R$ ${row.pld_p50_brl_mwh}/MWh`} className={`w-full rounded-t ${row.portfolio_mtm_brl_h < 0 ? 'bg-rose-500/80' : 'bg-emerald-500/80'}`} style={{ height: `${Math.max(3, Math.abs(Number(row.portfolio_mtm_brl_h || 0)) / max * 100)}%` }} /></div><span className="text-[9px]">{String(row.hour).padStart(2, '0')}</span></div>)}</div>}
    {!!values.length && <div className="overflow-x-auto"><table className="w-full text-[10px]"><thead><tr><th className="p-1 text-left">Hora</th><th className="p-1 text-right">PLD P50</th><th className="p-1 text-right">P90</th><th className="p-1 text-right">MTM contrato R$/h</th></tr></thead><tbody>{values.map((row) => <tr key={`detail-${row.hour}`} className="border-t border-[var(--color-border)]"><td className="p-1">{String(row.hour).padStart(2, '0')}:00</td><td className="p-1 text-right">{row.pld_p50_brl_mwh}</td><td className="p-1 text-right">{row.pld_p90_brl_mwh}</td><td className="p-1 text-right">{row.portfolio_mtm_brl_h}</td></tr>)}</tbody></table></div>}
  </Panel>;
}
