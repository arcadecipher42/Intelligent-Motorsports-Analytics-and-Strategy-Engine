import React, { useMemo, useState } from 'react';
import { BrainCircuit, Layers, TrendingDown } from 'lucide-react';
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { PlotlyChart } from '../../components/charts/PlotlyChart';
import { CompoundBadge } from '../../components/common/CompoundBadge';
import { DataSourceBanner } from '../../components/common/DataSourceBanner';
import { KpiStat } from '../../components/common/KpiStat';
import { Panel } from '../../components/common/Panel';
import { driverService, predictionService, raceService } from '../../services/mock';
import { backend } from '../../services/api/backend';
import { useApiQuery } from '../../services/api/hooks';
import { useAppStore } from '../../store/useAppStore';
import type { TyreCompound } from '../../types/motorsport';
import { COMPOUND_META, formatLapTime } from '../../utils/formatters';

const SELECTABLE_COMPOUNDS: TyreCompound[] = ['SOFT', 'MEDIUM', 'HARD', 'INTER'];

export const TyreAnalyticsPage: React.FC = () => {
  const season = useAppStore((s) => s.season);
  const raceId = useAppStore((s) => s.raceId);
  const selectedDriverId = useAppStore((s) => s.selectedDriverId);
  const setSelectedDriverId = useAppStore((s) => s.setSelectedDriverId);
  const showConfidenceBands = useAppStore((s) => s.settings.showConfidenceBands);

  const [compound, setCompound] = useState<TyreCompound>('MEDIUM');
  const [tyreAge, setTyreAge] = useState<number>(14);
  const [showGru, setShowGru] = useState<boolean>(true);
  const [showBaseline, setShowBaseline] = useState<boolean>(true);

  const drivers = driverService.getDrivers();
  const driver = driverService.getDriverById(selectedDriverId);
  const race = raceService.getRaceById(season, raceId);

  const tyreQ = useApiQuery(
    () => backend.tyre(season, raceId, selectedDriverId, compound, tyreAge),
    [season, raceId, selectedDriverId, compound, tyreAge],
    () => predictionService.getTyreAnalytics(season, raceId, selectedDriverId, compound, tyreAge),
    { debounceMs: 200 }
  );
  const bundle = tyreQ.data;

  // Plotly traces separating Observed solid trace vs LSTM/GRU dashed forecast + shaded uncertainty band
  const plotlyTraces = useMemo(() => {
    const obsPoints = bundle.series.filter((p) => p.observedLapSec !== null);
    const futurePoints = bundle.series.filter((p) => p.lstmForecastSec !== null);

    const traces: Plotly.Data[] = [];

    if (showConfidenceBands && futurePoints.length > 1) {
      const upperX = futurePoints.map((p) => p.tyreAge);
      const upperY = futurePoints.map((p) => p.confidenceHighSec ?? p.lstmForecastSec);
      const lowerX = [...upperX].reverse();
      const lowerY = [...futurePoints.map((p) => p.confidenceLowSec ?? p.lstmForecastSec)].reverse();

      traces.push({
        x: [...upperX, ...lowerX],
        y: [...upperY, ...lowerY],
        fill: 'toself',
        fillcolor: 'rgba(245, 158, 11, 0.14)',
        line: { color: 'transparent' },
        name: 'LSTM 95% Demo Interval',
        type: 'scatter',
        hoverinfo: 'skip',
      });
    }

    traces.push({
      x: obsPoints.map((p) => p.tyreAge),
      y: obsPoints.map((p) => p.observedLapSec),
      mode: 'lines+markers',
      name: 'Observed Lap Time',
      line: { color: '#F4F6F9', width: 2.5 },
      marker: { size: 5, color: COMPOUND_META[compound].color },
      hovertemplate: 'Age %{x}L<br>Observed: %{y:.3f}s<extra></extra>',
    });

    traces.push({
      x: futurePoints.map((p) => p.tyreAge),
      y: futurePoints.map((p) => p.lstmForecastSec),
      mode: 'lines+markers',
      name: 'LSTM Forecast (Demo)',
      line: { color: '#F59E0B', width: 2.4, dash: 'dash' },
      marker: { size: 5, symbol: 'diamond-open', color: '#F59E0B' },
      hovertemplate: 'Age %{x}L<br>LSTM Demo: %{y:.3f}s<extra></extra>',
    });

    if (showGru) {
      traces.push({
        x: futurePoints.map((p) => p.tyreAge),
        y: futurePoints.map((p) => p.gruForecastSec),
        mode: 'lines',
        name: 'GRU Forecast (Demo)',
        line: { color: '#38BDF8', width: 2, dash: 'dot' },
        hovertemplate: 'Age %{x}L<br>GRU Demo: %{y:.3f}s<extra></extra>',
      });
    }

    if (showBaseline) {
      traces.push({
        x: bundle.series.map((p) => p.tyreAge),
        y: bundle.series.map((p) => p.baselineDegSec),
        mode: 'lines',
        name: 'Linear Deg Baseline',
        line: { color: '#64748B', width: 1.5, dash: 'longdashdot' },
        hovertemplate: 'Age %{x}L<br>Baseline: %{y:.3f}s<extra></extra>',
      });
    }

    return traces;
  }, [bundle, compound, showConfidenceBands, showGru, showBaseline]);

  return (
    <div className="space-y-3.5">
      <DataSourceBanner
        queries={[tyreQ]}
        label="TYRE MODELS"
        message="LSTM/GRU degradation forecasts are statistical estimates from historical laps, not guaranteed outcomes."
        notes={bundle.notes ?? []}
      />

      {/* Controls & Stint Strip */}
      <Panel
        title="Tyre Analytics & Degradation Workspace"
        subtitle={`${season} ${race.grandPrix} · Circuit Abrasion: ${race.abrasionLevel}`}
        accentTop
      >
        <div className="grid grid-cols-1 gap-3 md:grid-cols-12">
          {/* Driver Selector */}
          <div className="md:col-span-3">
            <label className="block text-[10px] font-semibold uppercase tracking-wider text-[#8A93A2]">
              Driver
            </label>
            <select
              value={selectedDriverId}
              onChange={(e) => setSelectedDriverId(e.target.value)}
              className="mt-1 w-full rounded border border-[#232834] bg-[#0F1218] px-2.5 py-1.5 text-xs font-medium text-white focus:border-[#E10600] focus:outline-none"
            >
              {drivers.map((d) => (
                <option key={d.id} value={d.id} className="bg-[#141820]">
                  #{d.number} {d.code} — {d.name} ({d.team})
                </option>
              ))}
            </select>
          </div>

          {/* Compound Selector */}
          <div className="md:col-span-4">
            <div className="text-[10px] font-semibold uppercase tracking-wider text-[#8A93A2]">
              Tyre Compound
            </div>
            <div className="mt-1 flex flex-wrap gap-1.5">
              {SELECTABLE_COMPOUNDS.map((c) => {
                const active = compound === c;
                const meta = COMPOUND_META[c];
                return (
                  <button
                    key={c}
                    type="button"
                    onClick={() => setCompound(c)}
                    className={`inline-flex items-center gap-1.5 rounded border px-2.5 py-1.5 font-mono text-xs font-semibold transition-colors ${
                      active
                        ? `${meta.bg} ${meta.border} text-white`
                        : 'border-[#232834] bg-[#0F1218] text-[#8A93A2] hover:text-white'
                    }`}
                  >
                    <span className="h-2 w-2 rounded-full" style={{ backgroundColor: meta.color }} />
                    {c}
                  </button>
                );
              })}
            </div>
          </div>

          {/* Tyre Age Slider */}
          <div className="md:col-span-3">
            <div className="flex items-center justify-between text-[10px] font-semibold uppercase tracking-wider text-[#8A93A2]">
              <span>Observed Stint Tyre Age</span>
              <span className="font-mono text-xs text-white">{tyreAge} Laps</span>
            </div>
            <input
              type="range"
              min={6}
              max={26}
              value={tyreAge}
              onChange={(e) => setTyreAge(Number(e.target.value))}
              className="mt-2.5 w-full cursor-pointer"
            />
          </div>

          {/* Layer Toggles */}
          <div className="flex flex-col justify-end gap-1.5 md:col-span-2">
            <label className="flex cursor-pointer items-center gap-2 text-xs text-[#CBD5E1]">
              <input
                type="checkbox"
                checked={showGru}
                onChange={(e) => setShowGru(e.target.checked)}
                className="accent-[#38BDF8]"
              />
              Show GRU Curve
            </label>
            <label className="flex cursor-pointer items-center gap-2 text-xs text-[#CBD5E1]">
              <input
                type="checkbox"
                checked={showBaseline}
                onChange={(e) => setShowBaseline(e.target.checked)}
                className="accent-[#64748B]"
              />
              Show Baseline Slope
            </label>
          </div>
        </div>

        {/* Stint KPI Summary */}
        <div className="mt-3 grid grid-cols-2 gap-2.5 sm:grid-cols-4">
          <KpiStat
            compact
            label="Selected Stint"
            value={`Stint #${bundle.currentStintNumber} · ${compound}`}
            subtext={`${driver.code} (${driver.team})`}
          />
          <KpiStat
            compact
            label="Current Tyre Age"
            value={`${tyreAge} Laps`}
            subtext={`Est. cliff around Age ${bundle.cliffLapEstimate}`}
            tone={tyreAge >= bundle.cliffLapEstimate - 2 ? 'critical' : 'default'}
          />
          <KpiStat
            compact
            label="LSTM Deg Rate (Demo)"
            value={`+${bundle.lstmDegSlopeSecPerLap.toFixed(3)}s / lap`}
            subtext={`Next 5-lap avg: ${formatLapTime(bundle.lstmNext5AvgSec)}`}
            tone="warning"
          />
          <KpiStat
            compact
            label="GRU Deg Rate (Demo)"
            value={`+${bundle.gruDegSlopeSecPerLap.toFixed(3)}s / lap`}
            subtext={`Next 5-lap avg: ${formatLapTime(bundle.gruNext5AvgSec)}`}
            tone="accent"
          />
        </div>
      </Panel>

      {/* Main Chart: Observed vs Forecasted Lap Times */}
      <Panel
        title="Observed Historical Lap Times vs Predicted Future Degradation (Plotly Telemetry)"
        subtitle="Solid white trace = observed stint laps · Dashed amber/blue = illustrative model forecast + cliff boundary"
        rightSlot={<CompoundBadge compound={compound} age={tyreAge} size="md" />}
      >
        <PlotlyChart
          height={330}
          data={plotlyTraces}
          layout={{
            xaxis: { title: { text: 'Tyre Age (Laps on Set)', font: { size: 11 } } },
            yaxis: { title: { text: 'Lap Time (Seconds)', font: { size: 11 } } },
            shapes: [
              {
                type: 'line',
                x0: tyreAge,
                x1: tyreAge,
                y0: 0,
                y1: 1,
                yref: 'paper',
                line: { color: '#94A3B8', width: 1.5, dash: 'dot' },
              },
              {
                type: 'line',
                x0: bundle.cliffLapEstimate,
                x1: bundle.cliffLapEstimate,
                y0: 0,
                y1: 1,
                yref: 'paper',
                line: { color: '#E10600', width: 1.5, dash: 'dash' },
              },
            ],
            annotations: [
              {
                x: tyreAge,
                y: 1,
                yref: 'paper',
                text: 'NOW',
                showarrow: false,
                font: { size: 10, color: '#CBD5E1' },
                yanchor: 'bottom',
              },
              {
                x: bundle.cliffLapEstimate,
                y: 1,
                yref: 'paper',
                text: 'EST. CLIFF',
                showarrow: false,
                font: { size: 10, color: '#FF6B66' },
                yanchor: 'bottom',
              },
            ],
          }}
        />
      </Panel>

      {/* Lower Row: Compound Comparison + LSTM & GRU Dedicated Panels */}
      <div className="grid grid-cols-1 gap-3.5 lg:grid-cols-12">
        <Panel
          title="Compound Degradation Comparison (30-Lap Horizon)"
          subtitle={`Cross-compound lap-time evolution on ${race.circuitName} (Demo)`}
          className="lg:col-span-6"
          rightSlot={<Layers className="h-4 w-4 text-[#8A93A2]" />}
        >
          <div className="h-[260px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={bundle.compoundComparison} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                <CartesianGrid stroke="#1E2430" strokeDasharray="3 3" />
                <XAxis dataKey="tyreAge" stroke="#677182" fontSize={11} tickFormatter={(v) => `L${v}`} />
                <YAxis
                  stroke="#677182"
                  fontSize={11}
                  domain={['auto', 'auto']}
                  tickFormatter={(v: number) => `${v.toFixed(1)}s`}
                  width={48}
                />
                <Tooltip
                  contentStyle={{
                    backgroundColor: '#141820',
                    borderColor: '#2E3545',
                    fontSize: '11px',
                    fontFamily: 'JetBrains Mono, monospace',
                  }}
                  formatter={(v: number) => `${v.toFixed(3)}s`}
                  labelFormatter={(v) => `Tyre Age: ${v} laps`}
                />
                <Legend wrapperStyle={{ fontSize: '11px' }} />
                <Line type="monotone" dataKey="SOFT" stroke="#EF4444" strokeWidth={2} dot={false} />
                <Line type="monotone" dataKey="MEDIUM" stroke="#F59E0B" strokeWidth={2} dot={false} />
                <Line type="monotone" dataKey="HARD" stroke="#E5E7EB" strokeWidth={2} dot={false} />
                <Line type="monotone" dataKey="INTER" stroke="#10B981" strokeWidth={1.6} strokeDasharray="4 3" dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Panel>

        {/* LSTM Prediction Panel */}
        <Panel
          title="LSTM Prediction Panel"
          subtitle="Illustrative sequence model output"
          className="lg:col-span-3"
          rightSlot={
            <span className="rounded border border-amber-500/40 bg-amber-500/10 px-1.5 py-0.5 font-mono text-[10px] font-bold text-amber-300">
              DEMO
            </span>
          }
        >
          <div className="space-y-2.5 text-xs">
            <div className="flex items-center gap-2 rounded border border-[#232834] bg-[#0F1218] p-2.5">
              <BrainCircuit className="h-5 w-5 shrink-0 text-amber-400" />
              <div>
                <div className="font-semibold text-white">Bi-LSTM Horizon Forecaster</div>
                <div className="text-[11px] text-[#8A93A2]">Captures non-linear thermal cliff onset</div>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-2">
              <KpiStat compact label="Next 5L Avg" value={formatLapTime(bundle.lstmNext5AvgSec)} tone="warning" />
              <KpiStat compact label="Slope / Lap" value={`+${bundle.lstmDegSlopeSecPerLap.toFixed(3)}s`} />
            </div>

            <div className="space-y-1">
              <div className="text-[10px] font-semibold uppercase tracking-wider text-[#8A93A2]">
                Forecast Checkpoints
              </div>
              {bundle.series
                .filter((p) => p.observedLapSec === null && p.lstmForecastSec !== null)
                .filter((_, idx) => idx === 0 || idx === 3 || idx === 7 || idx === 11)
                .map((p) => (
                  <div
                    key={p.tyreAge}
                    className="flex items-center justify-between rounded border border-[#232834] bg-[#0D1015] px-2.5 py-1 font-mono text-[11px]"
                  >
                    <span className="text-[#8A93A2]">Age {p.tyreAge}L</span>
                    <span className="font-semibold text-amber-300">
                      {formatLapTime(p.lstmForecastSec ?? 0)}
                    </span>
                  </div>
                ))}
            </div>
          </div>
        </Panel>

        {/* GRU Prediction Panel */}
        <Panel
          title="GRU Prediction Panel"
          subtitle="Illustrative gated recurrent output"
          className="lg:col-span-3"
          rightSlot={
            <span className="rounded border border-sky-500/40 bg-sky-500/10 px-1.5 py-0.5 font-mono text-[10px] font-bold text-sky-300">
              DEMO
            </span>
          }
        >
          <div className="space-y-2.5 text-xs">
            <div className="flex items-center gap-2 rounded border border-[#232834] bg-[#0F1218] p-2.5">
              <TrendingDown className="h-5 w-5 shrink-0 text-sky-400" />
              <div>
                <div className="font-semibold text-white">GRU Fast Regressor</div>
                <div className="text-[11px] text-[#8A93A2]">Low-latency stint slope estimator</div>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-2">
              <KpiStat compact label="Next 5L Avg" value={formatLapTime(bundle.gruNext5AvgSec)} tone="accent" />
              <KpiStat compact label="Slope / Lap" value={`+${bundle.gruDegSlopeSecPerLap.toFixed(3)}s`} />
            </div>

            <div className="space-y-1">
              <div className="text-[10px] font-semibold uppercase tracking-wider text-[#8A93A2]">
                Forecast Checkpoints
              </div>
              {bundle.series
                .filter((p) => p.observedLapSec === null && p.gruForecastSec !== null)
                .filter((_, idx) => idx === 0 || idx === 3 || idx === 7 || idx === 11)
                .map((p) => (
                  <div
                    key={p.tyreAge}
                    className="flex items-center justify-between rounded border border-[#232834] bg-[#0D1015] px-2.5 py-1 font-mono text-[11px]"
                  >
                    <span className="text-[#8A93A2]">Age {p.tyreAge}L</span>
                    <span className="font-semibold text-sky-300">
                      {formatLapTime(p.gruForecastSec ?? 0)}
                    </span>
                  </div>
                ))}
            </div>
          </div>
        </Panel>
      </div>
    </div>
  );
};
