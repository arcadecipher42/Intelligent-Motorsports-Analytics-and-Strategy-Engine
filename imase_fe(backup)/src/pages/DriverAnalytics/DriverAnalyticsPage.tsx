import React, { useMemo } from 'react';
import { ArrowLeftRight, Gauge } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  PolarAngleAxis,
  PolarGrid,
  PolarRadiusAxis,
  Radar,
  RadarChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { PlotlyChart } from '../../components/charts/PlotlyChart';
import { DataSourceBanner } from '../../components/common/DataSourceBanner';
import { KpiStat } from '../../components/common/KpiStat';
import { Panel } from '../../components/common/Panel';
import { driverService, raceService, telemetryService } from '../../services/mock';
import { backend } from '../../services/api/backend';
import { useApiQuery } from '../../services/api/hooks';
import { useAppStore } from '../../store/useAppStore';
import { formatDelta, formatLapTime } from '../../utils/formatters';

export const DriverAnalyticsPage: React.FC = () => {
  const season = useAppStore((s) => s.season);
  const raceId = useAppStore((s) => s.raceId);
  const selectedDriverId = useAppStore((s) => s.selectedDriverId);
  const comparisonDriverId = useAppStore((s) => s.comparisonDriverId);
  const speedUnit = useAppStore((s) => s.settings.speedUnit);

  const setSelectedDriverId = useAppStore((s) => s.setSelectedDriverId);
  const setComparisonDriverId = useAppStore((s) => s.setComparisonDriverId);

  const drivers = driverService.getDrivers();
  const race = raceService.getRaceById(season, raceId);

  const telemetryQ = useApiQuery(
    () => backend.telemetry(season, raceId, selectedDriverId, comparisonDriverId),
    [season, raceId, selectedDriverId, comparisonDriverId],
    () => telemetryService.getDriverComparison(season, raceId, selectedDriverId, comparisonDriverId)
  );
  const comparison = telemetryQ.data;

  const speedMult = speedUnit === 'mph' ? 0.621371 : 1;
  const unitLabel = speedUnit === 'mph' ? 'mph' : 'km/h';

  const swapDrivers = () => {
    const a = selectedDriverId;
    setSelectedDriverId(comparisonDriverId);
    setComparisonDriverId(a);
  };

  const telemetrySubplots = useMemo<Plotly.Data[]>(() => {
    const dist = comparison.traces.map((t) => t.distanceM);
    return [
      {
        x: dist,
        y: comparison.traces.map((t) => Number((t.speedKphA * speedMult).toFixed(1))),
        name: `${comparison.driverA.code} Speed`,
        type: 'scatter',
        mode: 'lines',
        line: { color: '#38BDF8', width: 2 },
        xaxis: 'x',
        yaxis: 'y',
        hovertemplate: `%{x}m<br>${comparison.driverA.code}: %{y} ${unitLabel}<extra></extra>`,
      },
      {
        x: dist,
        y: comparison.traces.map((t) => Number((t.speedKphB * speedMult).toFixed(1))),
        name: `${comparison.driverB.code} Speed`,
        type: 'scatter',
        mode: 'lines',
        line: { color: '#E10600', width: 2, dash: 'dot' },
        xaxis: 'x',
        yaxis: 'y',
        hovertemplate: `%{x}m<br>${comparison.driverB.code}: %{y} ${unitLabel}<extra></extra>`,
      },
      {
        x: dist,
        y: comparison.traces.map((t) => t.throttlePctA),
        name: `${comparison.driverA.code} Throttle %`,
        type: 'scatter',
        mode: 'lines',
        line: { color: '#00D26A', width: 1.8 },
        xaxis: 'x2',
        yaxis: 'y2',
        hovertemplate: `%{x}m<br>${comparison.driverA.code} Thr: %{y}%<extra></extra>`,
      },
      {
        x: dist,
        y: comparison.traces.map((t) => t.throttlePctB),
        name: `${comparison.driverB.code} Throttle %`,
        type: 'scatter',
        mode: 'lines',
        line: { color: '#F59E0B', width: 1.8, dash: 'dot' },
        xaxis: 'x2',
        yaxis: 'y2',
        hovertemplate: `%{x}m<br>${comparison.driverB.code} Thr: %{y}%<extra></extra>`,
      },
      {
        x: dist,
        y: comparison.traces.map((t) => t.brakePctA),
        name: `${comparison.driverA.code} Brake %`,
        type: 'scatter',
        mode: 'lines',
        fill: 'tozeroy',
        fillcolor: 'rgba(225, 6, 0, 0.14)',
        line: { color: '#EF4444', width: 1.6 },
        xaxis: 'x3',
        yaxis: 'y3',
        hovertemplate: `%{x}m<br>${comparison.driverA.code} Brk: %{y}%<extra></extra>`,
      },
      {
        x: dist,
        y: comparison.traces.map((t) => t.brakePctB),
        name: `${comparison.driverB.code} Brake %`,
        type: 'scatter',
        mode: 'lines',
        line: { color: '#A855F7', width: 1.6, dash: 'dot' },
        xaxis: 'x3',
        yaxis: 'y3',
        hovertemplate: `%{x}m<br>${comparison.driverB.code} Brk: %{y}%<extra></extra>`,
      },
    ];
  }, [comparison, speedMult, unitLabel]);

  return (
    <div className="space-y-3.5">
      <DataSourceBanner
        queries={[telemetryQ]}
        label="TELEMETRY"
        message={`Driver comparison for ${season} ${race.grandPrix} (${race.circuitLengthKm.toFixed(3)} km). Only channels present in the source data are plotted.`}
      />

      {/* Driver Selector Header */}
      <Panel
        title="Driver Telemetry & Head-to-Head Comparison"
        subtitle={`${race.circuitName} · ${race.circuitLengthKm.toFixed(3)} km`}
        accentTop
        rightSlot={
          <span className="inline-flex items-center gap-1 font-mono text-[11px] text-[#8A93A2]">
            <Gauge className="h-3.5 w-3.5 text-[#E10600]" /> Units: {unitLabel}
          </span>
        }
      >
        <div className="flex flex-wrap items-end gap-2.5">
          <div className="min-w-[210px] flex-1">
            <label className="block text-[10px] font-semibold uppercase tracking-wider text-sky-400">
              Driver A (Primary)
            </label>
            <select
              value={selectedDriverId}
              onChange={(e) => setSelectedDriverId(e.target.value)}
              className="mt-1 w-full rounded border border-sky-500/40 bg-[#0F1218] px-2.5 py-1.5 text-xs font-semibold text-white focus:outline-none"
            >
              {drivers.map((d) => (
                <option key={d.id} value={d.id} className="bg-[#141820]">
                  #{d.number} {d.code} — {d.name} ({d.team})
                </option>
              ))}
            </select>
          </div>

          <button
            type="button"
            onClick={swapDrivers}
            className="inline-flex items-center gap-1 rounded border border-[#232834] bg-[#171C25] px-2.5 py-1.5 text-xs font-medium text-[#CBD5E1] hover:border-[#374053] hover:text-white"
            title="Swap drivers"
          >
            <ArrowLeftRight className="h-3.5 w-3.5" /> Swap
          </button>

          <div className="min-w-[210px] flex-1">
            <label className="block text-[10px] font-semibold uppercase tracking-wider text-[#FF6B66]">
              Driver B (Comparison)
            </label>
            <select
              value={comparisonDriverId}
              onChange={(e) => setComparisonDriverId(e.target.value)}
              className="mt-1 w-full rounded border border-[#E10600]/40 bg-[#0F1218] px-2.5 py-1.5 text-xs font-semibold text-white focus:outline-none"
            >
              {drivers.map((d) => (
                <option key={d.id} value={d.id} className="bg-[#141820]">
                  #{d.number} {d.code} — {d.name} ({d.team})
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="mt-3 grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-6">
          <KpiStat
            compact
            label={`${comparison.driverA.code} Best Lap`}
            value={formatLapTime(comparison.bestLapA)}
            subtext={comparison.driverA.team}
            tone="accent"
          />
          <KpiStat
            compact
            label={`${comparison.driverB.code} Best Lap`}
            value={formatLapTime(comparison.bestLapB)}
            subtext={comparison.driverB.team}
          />
          <KpiStat
            compact
            label="Lap Delta (A - B)"
            value={formatDelta(comparison.bestLapA - comparison.bestLapB)}
            subtext={comparison.bestLapA <= comparison.bestLapB ? `${comparison.driverA.code} faster` : `${comparison.driverB.code} faster`}
            tone={comparison.bestLapA <= comparison.bestLapB ? 'positive' : 'critical'}
          />
          <KpiStat
            compact
            label={`Top Speed (${comparison.driverA.code})`}
            value={`${(comparison.topSpeedA * speedMult).toFixed(1)} ${unitLabel}`}
            subtext={`vs ${(comparison.topSpeedB * speedMult).toFixed(1)} ${unitLabel}`}
          />
          <KpiStat
            compact
            label="Full Throttle Avg"
            value={`${comparison.avgThrottleA}% vs ${comparison.avgThrottleB}%`}
            subtext={`${comparison.driverA.code} / ${comparison.driverB.code}`}
          />
          <KpiStat
            compact
            label="Tyre Mgmt Index"
            value={`${Math.round((2 - comparison.driverA.tyreManagementFactor) * 100)} / ${Math.round((2 - comparison.driverB.tyreManagementFactor) * 100)}`}
            subtext="Higher = gentler wear"
            tone="positive"
          />
        </div>
      </Panel>

      {/* Plotly Stacked Speed + Throttle + Brake Telemetry */}
      <Panel
        title="Speed Trace, Throttle % & Brake Application (Plotly Telemetry)"
        subtitle="Synchronized distance-domain telemetry channels across full circuit lap"
      >
        <PlotlyChart
          height={470}
          data={telemetrySubplots}
          layout={{
            grid: { rows: 3, columns: 1, pattern: 'independent', roworder: 'top to bottom' },
            margin: { t: 28, r: 16, b: 40, l: 54 },
            xaxis: { showticklabels: false, gridcolor: '#1E2430' },
            yaxis: { title: { text: `Speed (${unitLabel})`, font: { size: 10 } }, domain: [0.68, 1.0], gridcolor: '#1E2430' },
            xaxis2: { showticklabels: false, matches: 'x', gridcolor: '#1E2430' },
            yaxis2: { title: { text: 'Throttle %', font: { size: 10 } }, domain: [0.34, 0.62], range: [0, 105], gridcolor: '#1E2430' },
            xaxis3: { title: { text: 'Lap Distance (m)', font: { size: 11 } }, matches: 'x', gridcolor: '#1E2430' },
            yaxis3: { title: { text: 'Brake %', font: { size: 10 } }, domain: [0, 0.28], range: [0, 105], gridcolor: '#1E2430' },
          }}
        />
      </Panel>

      {/* Bottom Row: Lap Progression, Sector Comparisons, Circuit Radar */}
      <div className="grid grid-cols-1 gap-3.5 lg:grid-cols-12">
        <Panel
          title="Stint Lap-Time Progression"
          subtitle="24-lap stint pace trace (Demo)"
          className="lg:col-span-5"
        >
          <div className="h-[250px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={comparison.lapProgression} margin={{ top: 8, right: 10, left: 0, bottom: 0 }}>
                <CartesianGrid stroke="#1E2430" strokeDasharray="3 3" />
                <XAxis dataKey="lap" stroke="#677182" fontSize={11} tickFormatter={(v) => `L${v}`} />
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
                  labelFormatter={(lap) => `Lap ${lap}`}
                />
                <Legend wrapperStyle={{ fontSize: '11px' }} />
                <Line type="monotone" dataKey="lapTimeA" name={comparison.driverA.code} stroke="#38BDF8" strokeWidth={2} dot={false} />
                <Line type="monotone" dataKey="lapTimeB" name={comparison.driverB.code} stroke="#E10600" strokeWidth={2} dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Panel>

        <Panel
          title="Sector Split Comparisons"
          subtitle="Sector-by-sector delta (A vs B)"
          className="lg:col-span-4"
        >
          <div className="space-y-2.5">
            {comparison.sectors.map((sec) => {
              const aFaster = sec.deltaSec <= 0;
              return (
                <div key={sec.sector} className="rounded border border-[#232834] bg-[#0F1218] p-2.5 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-white">{sec.sector}</span>
                    <span
                      className={`font-mono font-bold tabular-nums ${
                        aFaster ? 'text-emerald-400' : 'text-[#FF4D47]'
                      }`}
                    >
                      {formatDelta(sec.deltaSec)}
                    </span>
                  </div>
                  <div className="mt-1.5 flex items-center justify-between font-mono text-[11px] text-[#9CA3AF]">
                    <span>
                      {comparison.driverA.code}: <strong className="text-sky-300">{sec.driverASec.toFixed(3)}s</strong>
                    </span>
                    <span>
                      {comparison.driverB.code}: <strong className="text-white">{sec.driverBSec.toFixed(3)}s</strong>
                    </span>
                  </div>
                </div>
              );
            })}

            <div className="h-[95px] w-full pt-1">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={comparison.sectors} margin={{ top: 4, right: 8, left: 0, bottom: 0 }}>
                  <CartesianGrid stroke="#1E2430" strokeDasharray="3 3" />
                  <XAxis dataKey="sector" stroke="#677182" fontSize={10} />
                  <YAxis stroke="#677182" fontSize={10} width={36} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#141820',
                      borderColor: '#2E3545',
                      fontSize: '11px',
                      fontFamily: 'JetBrains Mono, monospace',
                    }}
                    formatter={(v: number) => `${v >= 0 ? '+' : ''}${v.toFixed(3)}s`}
                  />
                  <Bar dataKey="deltaSec" name="Delta (A-B)" fill="#E10600" radius={[3, 3, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </Panel>

        <Panel
          title="Circuit Performance Profile"
          subtitle="Stint & cornering balance index"
          className="lg:col-span-3"
        >
          <div className="h-[250px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <RadarChart data={comparison.circuitRadar}>
                <PolarGrid stroke="#232834" />
                <PolarAngleAxis dataKey="axis" stroke="#9CA3AF" fontSize={10} />
                <PolarRadiusAxis domain={[70, 100]} stroke="#4B5563" fontSize={9} />
                <Radar
                  name={comparison.driverA.code}
                  dataKey="driverA"
                  stroke="#38BDF8"
                  fill="#38BDF8"
                  fillOpacity={0.22}
                />
                <Radar
                  name={comparison.driverB.code}
                  dataKey="driverB"
                  stroke="#E10600"
                  fill="#E10600"
                  fillOpacity={0.18}
                />
                <Legend wrapperStyle={{ fontSize: '11px' }} />
              </RadarChart>
            </ResponsiveContainer>
          </div>
        </Panel>
      </div>
    </div>
  );
};
