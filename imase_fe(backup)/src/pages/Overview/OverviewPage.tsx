import React from 'react';
import { Link } from 'react-router-dom';
import {
  Activity,
  ArrowRight,
  Cpu,
  Disc,
  Flag,
  GitBranch,
  ShieldAlert,
  Thermometer,
} from 'lucide-react';
import {
  Area,
  AreaChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { CompoundBadge } from '../../components/common/CompoundBadge';
import { DataSourceBanner } from '../../components/common/DataSourceBanner';
import { KpiStat } from '../../components/common/KpiStat';
import { Panel } from '../../components/common/Panel';
import { TrackStatusBadge } from '../../components/common/TrackStatusBadge';
import {
  driverService,
  predictionService,
  raceService,
  strategyService,
  telemetryService,
} from '../../services/mock';
import { backend } from '../../services/api/backend';
import { useApiQuery } from '../../services/api/hooks';
import type { TyreCompound } from '../../types/motorsport';
import { useAppStore } from '../../store/useAppStore';
import { formatGap, formatLapTime } from '../../utils/formatters';

export const OverviewPage: React.FC = () => {
  const season = useAppStore((s) => s.season);
  const raceId = useAppStore((s) => s.raceId);
  const session = useAppStore((s) => s.session);
  const selectedDriverId = useAppStore((s) => s.selectedDriverId);
  const comparisonDriverId = useAppStore((s) => s.comparisonDriverId);
  const liveRaceState = useAppStore((s) => s.liveRaceState);
  const setSelectedDriverId = useAppStore((s) => s.setSelectedDriverId);

  const drivers = driverService.getDrivers();
  const race = raceService.getRaceById(season, raceId);
  const selectedDriver = driverService.getDriverById(selectedDriverId);
  const driverStanding =
    liveRaceState.standings.find((s) => s.driverId === selectedDriverId) ?? liveRaceState.standings[0];

  const telemetryQ = useApiQuery(
    () => backend.telemetry(season, raceId, selectedDriverId, comparisonDriverId),
    [season, raceId, selectedDriverId, comparisonDriverId],
    () => telemetryService.getDriverComparison(season, raceId, selectedDriverId, comparisonDriverId)
  );
  const telemetry = telemetryQ.data;

  const tyreQ = useApiQuery(
    () => backend.tyre(season, raceId, selectedDriverId, driverStanding.compound, driverStanding.tyreAge),
    [season, raceId, selectedDriverId, driverStanding.compound, driverStanding.tyreAge],
    () =>
      predictionService.getTyreAnalytics(season, raceId, selectedDriverId, driverStanding.compound, driverStanding.tyreAge),
    { debounceMs: 150 }
  );
  const tyreBundle = tyreQ.data;

  const scQ = useApiQuery(
    () => backend.safetyCar(season, raceId),
    [season, raceId],
    () => predictionService.getSafetyCarLapProbabilities(season, raceId)
  );
  const scProbSeries = scQ.data;

  const strategyInput = {
    season,
    raceId,
    driverId: selectedDriverId,
    currentLap: liveRaceState.currentLap,
    totalLaps: liveRaceState.totalLaps,
    currentPosition: driverStanding.position,
    currentCompound: driverStanding.compound,
    tyreAge: driverStanding.tyreAge,
    plannedPitLap: Math.min(liveRaceState.totalLaps - 2, liveRaceState.currentLap + 5),
    targetNextCompound: (driverStanding.compound === 'HARD' ? 'MEDIUM' : 'HARD') as TyreCompound,
    pitLaneLossSec: race.pitLaneLossSec,
    plannedStops: 1 as 1 | 2,
    safetyCarScenario: (liveRaceState.trackStatus === 'SC' ? 'SC' : liveRaceState.trackStatus === 'VSC' ? 'VSC' : 'NONE') as
      | 'SC'
      | 'VSC'
      | 'NONE',
    gapAheadSec: driverStanding.intervalAheadSec || 1.4,
    gapBehindSec: liveRaceState.standings[driverStanding.position]?.intervalAheadSec ?? 1.8,
    competitorTyreAge: driverStanding.tyreAge + 2,
    competitorCompound: 'MEDIUM' as TyreCompound,
    recentLapSec: driverStanding.lastLapSec,
  };
  const strategyQ = useApiQuery(
    () => backend.evaluateStrategy(strategyInput),
    [JSON.stringify(strategyInput)],
    () => strategyService.evaluateStrategy(strategyInput),
    { debounceMs: 250 }
  );
  const strategySummary = strategyQ.data;

  const modelQ = useApiQuery(
    () => backend.modelPerformance(),
    [],
    () => ({
      tyreModels: predictionService.getTyreModelMetrics(),
      safetyCar: predictionService.getSafetyCarModelMetrics(),
    })
  );
  const tyreModels = modelQ.data.tyreModels;
  const scModel = modelQ.data.safetyCar;
  const queries = [telemetryQ, tyreQ, scQ, strategyQ, modelQ];

  return (
    <div className="space-y-3.5">
      <DataSourceBanner
        queries={queries}
        label="WORKSTATION"
        message={`${season} ${race.grandPrix} (${session}). Switch Season, Grand Prix, or Driver to update all modules.`}
      />

      {/* 1. Race Overview Panel */}
      <Panel
        title="Race Engineering Overview"
        subtitle={`${race.circuitName} · ${race.country} · Round ${race.round}`}
        accentTop
        rightSlot={
          <div className="flex flex-wrap items-center gap-2">
            <TrackStatusBadge status={liveRaceState.trackStatus} />
            <label className="flex items-center gap-1.5 rounded border border-[#232834] bg-[#0F1218] px-2 py-1 text-xs">
              <span className="text-[10px] font-semibold uppercase tracking-wider text-[#8A93A2]">Focus Driver</span>
              <select
                value={selectedDriverId}
                onChange={(e) => setSelectedDriverId(e.target.value)}
                className="bg-transparent font-mono text-xs font-semibold text-white focus:outline-none"
              >
                {drivers.map((d) => (
                  <option key={d.id} value={d.id} className="bg-[#141820] text-white">
                    #{d.number} {d.code} — {d.name}
                  </option>
                ))}
              </select>
            </label>
          </div>
        }
      >
        <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-6">
          <KpiStat
            label="Grand Prix / Season"
            value={`${race.grandPrix}`}
            subtext={`${season} · ${session} · ${race.raceDistanceKm.toFixed(1)} km`}
          />
          <KpiStat
            label="Race Progress"
            value={`Lap ${liveRaceState.currentLap} / ${liveRaceState.totalLaps}`}
            subtext={`${liveRaceState.totalLaps - liveRaceState.currentLap} laps remaining`}
            tone="accent"
          />
          <KpiStat
            label="Selected Driver"
            value={`P${driverStanding.position} · ${selectedDriver.code}`}
            subtext={`${selectedDriver.team} (${formatGap(driverStanding.gapToLeaderSec)})`}
          />
          <KpiStat
            label="Active Tyre Stint"
            value={`${driverStanding.compound} · L${driverStanding.tyreAge}`}
            subtext={`Last lap ${formatLapTime(driverStanding.lastLapSec)}`}
            tone={driverStanding.tyreAge > 18 ? 'warning' : 'positive'}
          />
          <KpiStat
            label="Track Conditions"
            value={`${liveRaceState.trackTempC.toFixed(1)}°C Trk`}
            subtext={`Air ${liveRaceState.airTempC}°C · Rain ${liveRaceState.rainProbabilityPct}%`}
          />
          <KpiStat
            label="SC Risk Index"
            value={`${liveRaceState.safetyCarProbabilityPct}%`}
            subtext={`Pit Loss ~${race.pitLaneLossSec.toFixed(1)}s`}
            tone={liveRaceState.safetyCarProbabilityPct >= 50 ? 'critical' : 'warning'}
          />
        </div>

        {/* Available Prediction Modules Strip */}
        <div className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded border border-[#232834] bg-[#0D1015] px-3 py-2">
          <div className="flex flex-wrap items-center gap-2 text-[11px]">
            <span className="font-mono font-semibold uppercase tracking-wider text-[#8A93A2]">
              Active Prediction Modules:
            </span>
            <Link
              to="/tyre-analytics"
              className="inline-flex items-center gap-1 rounded border border-[#232834] bg-[#141820] px-2 py-0.5 text-[#CBD5E1] hover:border-[#E10600]/60 hover:text-white"
            >
              <Disc className="h-3 w-3 text-amber-400" /> LSTM/GRU Tyre Forecast
            </Link>
            <Link
              to="/pit-strategy"
              className="inline-flex items-center gap-1 rounded border border-[#E10600]/40 bg-[#E10600]/15 px-2 py-0.5 font-medium text-white hover:bg-[#E10600]/25"
            >
              <GitBranch className="h-3 w-3 text-[#E10600]" /> Pit Window & Undercut Engine
            </Link>
            <Link
              to="/driver-analytics"
              className="inline-flex items-center gap-1 rounded border border-[#232834] bg-[#141820] px-2 py-0.5 text-[#CBD5E1] hover:border-[#38BDF8]/60 hover:text-white"
            >
              <Activity className="h-3 w-3 text-sky-400" /> Telemetry Trace Comparator
            </Link>
            <Link
              to="/race-simulation"
              className="inline-flex items-center gap-1 rounded border border-[#232834] bg-[#141820] px-2 py-0.5 text-[#CBD5E1] hover:border-emerald-500/60 hover:text-white"
            >
              <Flag className="h-3 w-3 text-emerald-400" /> Counterfactual Replay
            </Link>
          </div>
          <span className="font-mono text-[10px] text-[#8A93A2]">
            Abrasion: <strong className="text-white">{race.abrasionLevel}</strong> · Overtaking:{' '}
            <strong className="text-white">{race.overtakingDifficulty}</strong>
          </span>
        </div>
      </Panel>

      {/* Row 2: Driver Performance Comparison & Tyre Degradation Overview */}
      <div className="grid grid-cols-1 gap-3.5 xl:grid-cols-12">
        <Panel
          title="Driver Performance Comparison"
          subtitle={`Stint lap-time progression: ${telemetry.driverA.code} vs ${telemetry.driverB.code} (Demo)`}
          className="xl:col-span-7"
          rightSlot={
            <Link
              to="/driver-analytics"
              className="inline-flex items-center gap-1 text-[11px] font-medium text-[#38BDF8] hover:underline"
            >
              Full Telemetry <ArrowRight className="h-3 w-3" />
            </Link>
          }
        >
          <div className="h-[240px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={telemetry.lapProgression} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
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
                  formatter={(value: number) => `${value.toFixed(3)}s`}
                  labelFormatter={(lap) => `Lap ${lap}`}
                />
                <Legend wrapperStyle={{ fontSize: '11px' }} />
                <Line
                  type="monotone"
                  dataKey="lapTimeA"
                  name={`${telemetry.driverA.code} (${telemetry.driverA.team})`}
                  stroke={telemetry.driverA.teamColor}
                  strokeWidth={2}
                  dot={false}
                />
                <Line
                  type="monotone"
                  dataKey="lapTimeB"
                  name={`${telemetry.driverB.code} (${telemetry.driverB.team})`}
                  stroke="#E10600"
                  strokeWidth={2}
                  strokeDasharray="4 3"
                  dot={false}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Panel>

        <Panel
          title="Tyre Degradation Overview"
          subtitle={`${selectedDriver.code} active ${driverStanding.compound} stint — observed vs LSTM forecast (Demo)`}
          className="xl:col-span-5"
          rightSlot={
            <div className="flex items-center gap-2">
              <CompoundBadge compound={driverStanding.compound} age={driverStanding.tyreAge} />
              <Link
                to="/tyre-analytics"
                className="inline-flex items-center gap-1 text-[11px] font-medium text-[#38BDF8] hover:underline"
              >
                Analyze <ArrowRight className="h-3 w-3" />
              </Link>
            </div>
          }
        >
          <div className="h-[240px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={tyreBundle.series} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                <CartesianGrid stroke="#1E2430" strokeDasharray="3 3" />
                <XAxis dataKey="tyreAge" stroke="#677182" fontSize={11} tickFormatter={(v) => `A${v}`} />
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
                  labelFormatter={(a) => `Tyre Age: ${a} laps`}
                />
                <Legend wrapperStyle={{ fontSize: '11px' }} />
                <Line
                  type="monotone"
                  dataKey="observedLapSec"
                  name="Observed"
                  stroke="#F4F6F9"
                  strokeWidth={2}
                  dot={false}
                  connectNulls={false}
                />
                <Line
                  type="monotone"
                  dataKey="lstmForecastSec"
                  name="LSTM Forecast (Demo)"
                  stroke="#F59E0B"
                  strokeWidth={2}
                  strokeDasharray="5 3"
                  dot={false}
                  connectNulls={false}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Panel>
      </div>

      {/* Row 3: Pit Strategy Summary + Safety Car Probability + Recent Events */}
      <div className="grid grid-cols-1 gap-3.5 lg:grid-cols-12">
        <Panel
          title="Pit-Stop Strategy Summary"
          subtitle={`Illustrative strategy call for ${selectedDriver.code}`}
          className="lg:col-span-4"
          accentTop
          rightSlot={
            <Link
              to="/pit-strategy"
              className="inline-flex items-center gap-1 rounded bg-[#E10600] px-2 py-0.5 text-[11px] font-semibold text-white hover:bg-[#FF1E17]"
            >
              Open Workstation <ArrowRight className="h-3 w-3" />
            </Link>
          }
        >
          <div className="space-y-3">
            <div className="grid grid-cols-2 gap-2">
              <KpiStat
                compact
                label="Recommended Window"
                value={`Lap ${strategySummary.recommendedWindowStart}–${strategySummary.recommendedWindowEnd}`}
                tone="warning"
              />
              <KpiStat
                compact
                label="Optimal Pit Lap"
                value={`Lap ${strategySummary.optimalPitLap}`}
                subtext={`Status: ${strategySummary.statusBadge}`}
                tone="positive"
              />
            </div>

            <div className="rounded border border-[#232834] bg-[#0D1015] p-2.5 text-xs leading-relaxed text-[#CBD5E1]">
              {strategySummary.explanation}
            </div>

            <div className="space-y-1.5">
              <div className="text-[10px] font-semibold uppercase tracking-wider text-[#8A93A2]">
                Top Strategy Options (Illustrative)
              </div>
              {strategySummary.alternatives.slice(0, 3).map((alt) => (
                <div
                  key={alt.id}
                  className="flex items-center justify-between rounded border border-[#232834] bg-[#0F1218] px-2.5 py-1.5 text-xs"
                >
                  <span className="truncate font-medium text-[#F4F6F9]">{alt.name}</span>
                  <span
                    className={`font-mono font-semibold tabular-nums ${
                      alt.deltaToOptimalSec === 0 ? 'text-emerald-400' : 'text-[#9CA3AF]'
                    }`}
                  >
                    {alt.deltaToOptimalSec === 0 ? 'OPTIMAL' : `+${alt.deltaToOptimalSec.toFixed(2)}s`}
                  </span>
                </div>
              ))}
            </div>
          </div>
        </Panel>

        <Panel
          title="Safety Car Probability Profile"
          subtitle="Circuit lap-by-lap incident & VSC risk curve (Illustrative Demo)"
          className="lg:col-span-4"
          rightSlot={
            <span className="inline-flex items-center gap-1 rounded border border-amber-500/40 bg-amber-500/10 px-2 py-0.5 font-mono text-[10px] font-semibold text-amber-300">
              <ShieldAlert className="h-3 w-3" /> {liveRaceState.safetyCarProbabilityPct}% NOW
            </span>
          }
        >
          <div className="h-[225px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={scProbSeries} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                <CartesianGrid stroke="#1E2430" strokeDasharray="3 3" />
                <XAxis dataKey="lap" stroke="#677182" fontSize={11} tickFormatter={(v) => `L${v}`} />
                <YAxis
                  stroke="#677182"
                  fontSize={11}
                  domain={[0, 100]}
                  tickFormatter={(v) => `${v}%`}
                  width={38}
                />
                <Tooltip
                  contentStyle={{
                    backgroundColor: '#141820',
                    borderColor: '#2E3545',
                    fontSize: '11px',
                    fontFamily: 'JetBrains Mono, monospace',
                  }}
                  formatter={(v: number) => `${v}%`}
                  labelFormatter={(lap) => `Race Lap ${lap}`}
                />
                <Legend wrapperStyle={{ fontSize: '11px' }} />
                <Area
                  type="monotone"
                  dataKey="vscPct"
                  name="VSC Risk %"
                  stroke="#F59E0B"
                  fill="#F59E0B"
                  fillOpacity={0.14}
                  strokeWidth={1.6}
                />
                <Area
                  type="monotone"
                  dataKey="probabilityPct"
                  name="Full SC Risk %"
                  stroke="#E10600"
                  fill="#E10600"
                  fillOpacity={0.2}
                  strokeWidth={2}
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </Panel>

        <Panel
          title="Recent Race Events"
          subtitle="Latest race control & telemetry feed (Demo)"
          className="lg:col-span-4"
          rightSlot={
            <Link
              to="/live-race"
              className="inline-flex items-center gap-1 text-[11px] font-medium text-[#38BDF8] hover:underline"
            >
              Live Tower <ArrowRight className="h-3 w-3" />
            </Link>
          }
        >
          <div className="max-h-[225px] space-y-2 overflow-y-auto pr-1">
            {liveRaceState.events.slice(0, 6).map((ev) => (
              <div
                key={ev.id}
                className="rounded border border-[#232834] bg-[#0F1218] px-2.5 py-2 text-xs"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-[#F4F6F9]">{ev.title}</span>
                  <span className="shrink-0 rounded bg-[#171C25] px-1.5 py-0.5 font-mono text-[10px] text-[#8A93A2]">
                    L{ev.lap}
                  </span>
                </div>
                <p className="mt-0.5 text-[11px] text-[#8A93A2]">{ev.detail}</p>
              </div>
            ))}
          </div>
        </Panel>
      </div>

      {/* 7. Model Status Indicators */}
      <Panel
        title="Predictive Model Status Indicators"
        subtitle="Frontend demonstration readiness — illustrative metrics only"
        collapsible
        rightSlot={
          <Link
            to="/model-performance"
            className="inline-flex items-center gap-1 text-[11px] font-medium text-[#38BDF8] hover:underline"
          >
            Model Diagnostics <ArrowRight className="h-3 w-3" />
          </Link>
        }
      >
        <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
          {tyreModels.map((m) => (
            <div
              key={m.id}
              className="flex items-start justify-between gap-2 rounded border border-[#232834] bg-[#0F1218] p-2.5"
            >
              <div className="min-w-0">
                <div className="flex items-center gap-1.5">
                  <Cpu className="h-3.5 w-3.5 text-sky-400" />
                  <span className="truncate text-xs font-semibold text-white">{m.name}</span>
                </div>
                <div className="mt-1 font-mono text-[11px] text-[#8A93A2]">
                  DEMO MAE: {m.maeSec.toFixed(3)}s · R²: {m.r2Score.toFixed(3)}
                </div>
              </div>
              <span className="shrink-0 rounded border border-amber-500/40 bg-amber-500/10 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-amber-300">
                {m.status}
              </span>
            </div>
          ))}

          <div className="flex items-start justify-between gap-2 rounded border border-[#232834] bg-[#0F1218] p-2.5">
            <div className="min-w-0">
              <div className="flex items-center gap-1.5">
                <Thermometer className="h-3.5 w-3.5 text-[#E10600]" />
                <span className="truncate text-xs font-semibold text-white">{scModel.name}</span>
              </div>
              <div className="mt-1 font-mono text-[11px] text-[#8A93A2]">
                DEMO ROC-AUC: {scModel.rocAuc.toFixed(2)} · F1: {scModel.f1Score.toFixed(2)}
              </div>
            </div>
            <span className="shrink-0 rounded border border-amber-500/40 bg-amber-500/10 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-amber-300">
              {scModel.status}
            </span>
          </div>
        </div>
      </Panel>
    </div>
  );
};
