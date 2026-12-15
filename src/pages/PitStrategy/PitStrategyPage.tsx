import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  ArrowDownRight,
  ArrowUpRight,
  CheckCircle2,
  GitBranch,
  Info,
  RotateCcw,
  Sliders,
  Timer,
} from 'lucide-react';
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
import { CompoundBadge } from '../../components/common/CompoundBadge';
import { DataSourceBanner } from '../../components/common/DataSourceBanner';
import { KpiStat } from '../../components/common/KpiStat';
import { Panel } from '../../components/common/Panel';
import { TrackStatusBadge } from '../../components/common/TrackStatusBadge';
import { StrategyTimeline } from '../../components/strategy/StrategyTimeline';
import { driverService, raceService, strategyService } from '../../services/mock';
import { backend } from '../../services/api/backend';
import { useApiQuery } from '../../services/api/hooks';
import { useAppStore } from '../../store/useAppStore';
import type { SafetyCarScenario, TyreCompound } from '../../types/motorsport';
import { formatLapTime, formatRaceTime } from '../../utils/formatters';

const DRY_COMPOUNDS: TyreCompound[] = ['SOFT', 'MEDIUM', 'HARD'];

export const PitStrategyPage: React.FC = () => {
  const season = useAppStore((s) => s.season);
  const raceId = useAppStore((s) => s.raceId);
  const selectedDriverId = useAppStore((s) => s.selectedDriverId);
  const setSelectedDriverId = useAppStore((s) => s.setSelectedDriverId);
  const liveRaceState = useAppStore((s) => s.liveRaceState);

  const drivers = driverService.getDrivers();
  const race = raceService.getRaceById(season, raceId);
  const standing =
    liveRaceState.standings.find((s) => s.driverId === selectedDriverId) ??
    liveRaceState.standings[0];

  const aheadCar = liveRaceState.standings[Math.max(0, standing.position - 2)];
  const behindCar = liveRaceState.standings[Math.min(liveRaceState.standings.length - 1, standing.position)];

  // Interactive Strategy Simulator State (Section E)
  const [currentLap, setCurrentLap] = useState<number>(liveRaceState.currentLap);
  const [currentCompound, setCurrentCompound] = useState<TyreCompound>(
    standing.compound === 'INTER' || standing.compound === 'WET' ? 'MEDIUM' : standing.compound
  );
  const [tyreAge, setTyreAge] = useState<number>(standing.tyreAge);
  const [plannedPitLap, setPlannedPitLap] = useState<number>(
    Math.min(race.totalLaps - 2, liveRaceState.currentLap + 4)
  );
  const [targetNextCompound, setTargetNextCompound] = useState<TyreCompound>(
    standing.compound === 'HARD' ? 'MEDIUM' : 'HARD'
  );
  const [pitLaneLossSec, setPitLaneLossSec] = useState<number>(race.pitLaneLossSec);
  const [plannedStops, setPlannedStops] = useState<1 | 2>(1);
  const [safetyCarScenario, setSafetyCarScenario] = useState<SafetyCarScenario>('NONE');

  // Sync defaults when race or selected driver changes
  const syncFromRaceState = () => {
    setCurrentLap(liveRaceState.currentLap);
    setCurrentCompound(
      standing.compound === 'INTER' || standing.compound === 'WET' ? 'MEDIUM' : standing.compound
    );
    setTyreAge(standing.tyreAge);
    setPlannedPitLap(Math.min(race.totalLaps - 2, liveRaceState.currentLap + 4));
    setTargetNextCompound(standing.compound === 'HARD' ? 'MEDIUM' : 'HARD');
    setPitLaneLossSec(race.pitLaneLossSec);
    setPlannedStops(1);
    setSafetyCarScenario(
      liveRaceState.trackStatus === 'SC'
        ? 'SC'
        : liveRaceState.trackStatus === 'VSC'
        ? 'VSC'
        : 'NONE'
    );
  };

  useEffect(() => {
    syncFromRaceState();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [raceId, selectedDriverId]);

  const gapAheadSec = standing.position === 1 ? 0 : standing.intervalAheadSec || 1.45;
  const gapBehindSec = behindCar && behindCar.driverId !== standing.driverId ? behindCar.intervalAheadSec || 1.9 : 2.8;

  const strategyInput = {
    season,
    raceId,
    driverId: selectedDriverId,
    currentLap,
    totalLaps: race.totalLaps,
    currentPosition: standing.position,
    currentCompound,
    tyreAge,
    plannedPitLap: Math.max(currentLap + 1, Math.min(race.totalLaps - 1, plannedPitLap)),
    targetNextCompound,
    pitLaneLossSec,
    plannedStops,
    safetyCarScenario,
    gapAheadSec,
    gapBehindSec,
    competitorTyreAge: aheadCar?.tyreAge ?? tyreAge + 2,
    competitorCompound: (aheadCar?.compound ?? 'MEDIUM') as TyreCompound,
    recentLapSec: standing.lastLapSec,
  };
  // Every control change re-runs the backend strategy engine (debounced so slider drags don't flood it).
  const strategyQ = useApiQuery(
    () => backend.evaluateStrategy(strategyInput),
    [JSON.stringify(strategyInput)],
    () => strategyService.evaluateStrategy(strategyInput),
    { debounceMs: 250 }
  );
  const evaluation = strategyQ.data;

  const remainingLaps = Math.max(0, race.totalLaps - currentLap);

  const statusBadgeColor =
    evaluation.statusBadge === 'BOX THIS LAP' || evaluation.statusBadge === 'SC OPPORTUNITY'
      ? 'border-[#E10600] bg-[#E10600]/20 text-[#FF6B66]'
      : evaluation.statusBadge === 'MONITOR'
      ? 'border-amber-500/50 bg-amber-500/15 text-amber-300'
      : 'border-emerald-500/50 bg-emerald-500/15 text-emerald-300';

  const riskTone =
    evaluation.strategyRisk === 'HIGH'
      ? 'critical'
      : evaluation.strategyRisk === 'MEDIUM'
      ? 'warning'
      : 'positive';

  return (
    <div className="space-y-3.5">
      <DataSourceBanner
        queries={[strategyQ]}
        label="STRATEGY ENGINE"
        message="Adjust any parameter to recalculate pit windows, stop laps, race time and undercut/overcut odds. Results are model estimates under the listed assumptions, not guarantees."
      />

      {/* A. Current Race Situation */}
      <Panel
        title="A. Current Race Situation"
        subtitle={`${season} ${race.grandPrix} · ${race.circuitName} (${race.totalLaps} Laps)`}
        accentTop
        rightSlot={
          <div className="flex flex-wrap items-center gap-2">
            <TrackStatusBadge
              status={
                safetyCarScenario === 'SC'
                  ? 'SC'
                  : safetyCarScenario === 'VSC'
                  ? 'VSC'
                  : 'GREEN'
              }
            />
            <select
              value={selectedDriverId}
              onChange={(e) => setSelectedDriverId(e.target.value)}
              className="rounded border border-[#232834] bg-[#0F1218] px-2.5 py-1 font-mono text-xs font-semibold text-white focus:border-[#E10600] focus:outline-none"
              aria-label="Select strategy focus driver"
            >
              {drivers.map((d) => (
                <option key={d.id} value={d.id} className="bg-[#141820]">
                  #{d.number} {d.code} — {d.name}
                </option>
              ))}
            </select>
          </div>
        }
      >
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 md:grid-cols-5 lg:grid-cols-10">
          <KpiStat compact label="Driver" value={standing.code} subtext={standing.team} />
          <KpiStat compact label="Position" value={`P${standing.position}`} subtext={`Grid P${standing.startPosition}`} />
          <KpiStat compact label="Current Lap" value={`L${currentLap}`} subtext={`of ${race.totalLaps}`} tone="accent" />
          <KpiStat compact label="Remaining" value={`${remainingLaps} Laps`} subtext={`${(remainingLaps * race.circuitLengthKm).toFixed(1)} km`} />
          <div className="rounded border border-[#232834] bg-[#0F1218] px-2.5 py-2">
            <div className="text-[10px] font-medium uppercase tracking-[0.08em] text-[#8A93A2]">Tyre / Age</div>
            <div className="mt-1">
              <CompoundBadge compound={currentCompound} age={tyreAge} size="md" />
            </div>
          </div>
          <KpiStat compact label="Recent Lap" value={formatLapTime(standing.lastLapSec)} subtext="Demo lap" />
          <KpiStat
            compact
            label="Gap Ahead"
            value={standing.position === 1 ? 'LEADER' : `+${gapAheadSec.toFixed(2)}s`}
            subtext={standing.position === 1 ? 'Clean air' : aheadCar?.code}
          />
          <KpiStat
            compact
            label="Gap Behind"
            value={`+${gapBehindSec.toFixed(2)}s`}
            subtext={behindCar?.code ?? 'Clear'}
          />
          <KpiStat
            compact
            label="Pit Lane Loss"
            value={`${pitLaneLossSec.toFixed(1)}s`}
            subtext={safetyCarScenario === 'NONE' ? 'Green flag' : `${safetyCarScenario} discount`}
            tone={safetyCarScenario === 'NONE' ? 'default' : 'positive'}
          />
          <KpiStat
            compact
            label="SC Status"
            value={safetyCarScenario === 'NONE' ? 'CLEAR' : safetyCarScenario}
            subtext={`SC Prob ${liveRaceState.safetyCarProbabilityPct}%`}
            tone={safetyCarScenario === 'NONE' ? 'positive' : 'critical'}
          />
        </div>
      </Panel>

      {/* B. Pit-Stop Forecasting + E. Interactive Strategy Simulator */}
      <div className="grid grid-cols-1 gap-3.5 xl:grid-cols-12">
        {/* B. Pit-Stop Forecasting */}
        <Panel
          title="B. Pit-Stop Forecasting & Recommendation"
          subtitle="Dynamic crossover & tyre degradation solver (Illustrative)"
          className="xl:col-span-7"
          accentTop
          rightSlot={
            <span className={`rounded border px-2.5 py-0.5 font-mono text-xs font-bold tracking-wider ${statusBadgeColor}`}>
              STATUS: {evaluation.statusBadge}
            </span>
          }
        >
          <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
            <div className="rounded border border-amber-500/40 bg-amber-500/10 px-3 py-2.5">
              <div className="text-[10px] font-semibold uppercase tracking-wider text-amber-300">
                Recommended Window
              </div>
              <div className="mt-1 font-mono text-xl font-bold tabular-nums text-white">
                Lap {evaluation.recommendedWindowStart}–{evaluation.recommendedWindowEnd}
              </div>
            </div>

            <div className="rounded border border-emerald-500/40 bg-emerald-500/10 px-3 py-2.5">
              <div className="text-[10px] font-semibold uppercase tracking-wider text-emerald-300">
                Optimal Est. Stop
              </div>
              <div className="mt-1 font-mono text-xl font-bold tabular-nums text-white">
                Lap {evaluation.optimalPitLap}
              </div>
            </div>

            <KpiStat
              label="Current Tyre Deg"
              value={`+${evaluation.currentDegPerLapSec.toFixed(3)}s/L`}
              subtext={`5L Future Avg: ${formatLapTime(evaluation.estimatedFuture5LapAvgSec)}`}
              tone="warning"
            />

            <KpiStat
              label="Strategy Risk"
              value={evaluation.strategyRisk}
              subtext={`Next compound: ${targetNextCompound}`}
              tone={riskTone}
            />
          </div>

          {/* Recommendation Explanation */}
          <div className="mt-3 rounded border border-[#232834] bg-[#0D1015] p-3">
            <div className="flex items-start gap-2">
              <GitBranch className="mt-0.5 h-4 w-4 shrink-0 text-[#E10600]" />
              <div>
                <div className="text-[11px] font-semibold uppercase tracking-wider text-[#F4F6F9]">
                  Why This Recommendation Was Generated
                </div>
                <p className="mt-1 text-xs leading-relaxed text-[#CBD5E1]">{evaluation.explanation}</p>
              </div>
            </div>
          </div>

          {/* Future Lap-Time Forecast Chart */}
          <div className="mt-3">
            <div className="mb-1 flex items-center justify-between text-[11px] text-[#8A93A2]">
              <span className="font-semibold uppercase tracking-wider">
                Estimated Future Lap Times (Stay Out vs Optimal vs Your Planned Stop L{plannedPitLap})
              </span>
              <span className="font-mono text-[10px]">Illustrative Simulation</span>
            </div>
            <div className="h-[220px] w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={evaluation.futurePaceCurve} margin={{ top: 8, right: 10, left: 0, bottom: 0 }}>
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
                    labelFormatter={(lap) => `Race Lap ${lap}`}
                  />
                  <Legend wrapperStyle={{ fontSize: '11px' }} />
                  <Line type="monotone" dataKey="stayOutSec" name="Stay Out (No Pit)" stroke="#EF4444" strokeWidth={1.8} strokeDasharray="4 3" dot={false} />
                  <Line type="monotone" dataKey="pitOptimalSec" name={`Optimal Stop (L${evaluation.optimalPitLap})`} stroke="#00D26A" strokeWidth={2.2} dot={false} />
                  <Line type="monotone" dataKey="userPlannedSec" name={`Simulated Stop (L${plannedPitLap})`} stroke="#38BDF8" strokeWidth={2} dot={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>
        </Panel>

        {/* E. Interactive Strategy Simulator */}
        <Panel
          title="E. Interactive Strategy Simulator"
          subtitle="Modify parameters to test hypothetical race scenarios live"
          className="xl:col-span-5"
          rightSlot={
            <button
              type="button"
              onClick={syncFromRaceState}
              className="inline-flex items-center gap-1 rounded border border-[#232834] bg-[#171C25] px-2 py-1 text-[11px] font-medium text-[#CBD5E1] hover:border-[#374053] hover:text-white"
            >
              <RotateCcw className="h-3 w-3" /> Sync Live State
            </button>
          }
        >
          <div className="space-y-3 text-xs">
            {/* Sliders Grid */}
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div className="rounded border border-[#232834] bg-[#0F1218] p-2.5">
                <div className="flex justify-between">
                  <span className="text-[10px] font-semibold uppercase tracking-wider text-[#8A93A2]">Current Lap</span>
                  <span className="font-mono font-bold text-white">L{currentLap} / {race.totalLaps}</span>
                </div>
                <input
                  type="range"
                  min={5}
                  max={race.totalLaps - 4}
                  value={currentLap}
                  onChange={(e) => {
                    const next = Number(e.target.value);
                    setCurrentLap(next);
                    if (plannedPitLap <= next) {
                      setPlannedPitLap(Math.min(race.totalLaps - 1, next + 2));
                    }
                  }}
                  className="mt-2 w-full"
                />
              </div>

              <div className="rounded border border-[#232834] bg-[#0F1218] p-2.5">
                <div className="flex justify-between">
                  <span className="text-[10px] font-semibold uppercase tracking-wider text-[#8A93A2]">Tyre Age</span>
                  <span className="font-mono font-bold text-white">{tyreAge} Laps</span>
                </div>
                <input
                  type="range"
                  min={1}
                  max={36}
                  value={tyreAge}
                  onChange={(e) => setTyreAge(Number(e.target.value))}
                  className="mt-2 w-full"
                />
              </div>

              <div className="rounded border border-[#232834] bg-[#0F1218] p-2.5">
                <div className="flex justify-between">
                  <span className="text-[10px] font-semibold uppercase tracking-wider text-[#8A93A2]">Planned Pit Lap</span>
                  <span className="font-mono font-bold text-[#38BDF8]">Lap {plannedPitLap}</span>
                </div>
                <input
                  type="range"
                  min={currentLap + 1}
                  max={race.totalLaps - 1}
                  value={Math.max(currentLap + 1, plannedPitLap)}
                  onChange={(e) => setPlannedPitLap(Number(e.target.value))}
                  className="mt-2 w-full"
                />
              </div>

              <div className="rounded border border-[#232834] bg-[#0F1218] p-2.5">
                <div className="flex justify-between">
                  <span className="text-[10px] font-semibold uppercase tracking-wider text-[#8A93A2]">Pit-Lane Loss</span>
                  <span className="font-mono font-bold text-white">{pitLaneLossSec.toFixed(1)}s</span>
                </div>
                <input
                  type="range"
                  min={14}
                  max={32}
                  step={0.2}
                  value={pitLaneLossSec}
                  onChange={(e) => setPitLaneLossSec(Number(e.target.value))}
                  className="mt-2 w-full"
                />
              </div>
            </div>

            {/* Compound Selectors */}
            <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
              <div>
                <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-[#8A93A2]">
                  Current Tyre Compound
                </div>
                <div className="grid grid-cols-3 gap-1">
                  {DRY_COMPOUNDS.map((c) => (
                    <button
                      key={`cur-${c}`}
                      type="button"
                      onClick={() => setCurrentCompound(c)}
                      className={`rounded border py-1 font-mono text-[11px] font-semibold ${
                        currentCompound === c
                          ? 'border-[#E10600] bg-[#E10600]/20 text-white'
                          : 'border-[#232834] bg-[#0F1218] text-[#8A93A2] hover:text-white'
                      }`}
                    >
                      {c}
                    </button>
                  ))}
                </div>
              </div>

              <div>
                <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-[#8A93A2]">
                  Target Next Compound
                </div>
                <div className="grid grid-cols-3 gap-1">
                  {DRY_COMPOUNDS.map((c) => (
                    <button
                      key={`next-${c}`}
                      type="button"
                      onClick={() => setTargetNextCompound(c)}
                      className={`rounded border py-1 font-mono text-[11px] font-semibold ${
                        targetNextCompound === c
                          ? 'border-emerald-500 bg-emerald-500/20 text-white'
                          : 'border-[#232834] bg-[#0F1218] text-[#8A93A2] hover:text-white'
                      }`}
                    >
                      {c}
                    </button>
                  ))}
                </div>
              </div>
            </div>

            {/* Stops & Safety Car Scenario */}
            <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
              <div>
                <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-[#8A93A2]">
                  Planned Number of Stops
                </div>
                <div className="grid grid-cols-2 gap-1.5">
                  {([1, 2] as const).map((stops) => (
                    <button
                      key={stops}
                      type="button"
                      onClick={() => setPlannedStops(stops)}
                      className={`rounded border py-1.5 font-mono text-xs font-semibold ${
                        plannedStops === stops
                          ? 'border-[#E10600] bg-[#E10600]/20 text-white'
                          : 'border-[#232834] bg-[#0F1218] text-[#8A93A2] hover:text-white'
                      }`}
                    >
                      {stops}-Stop Plan
                    </button>
                  ))}
                </div>
              </div>

              <div>
                <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-[#8A93A2]">
                  Safety Car Scenario
                </div>
                <div className="grid grid-cols-3 gap-1">
                  {(['NONE', 'VSC', 'SC'] as const).map((sc) => (
                    <button
                      key={sc}
                      type="button"
                      onClick={() => setSafetyCarScenario(sc)}
                      className={`rounded border py-1.5 font-mono text-[11px] font-semibold ${
                        safetyCarScenario === sc
                          ? sc === 'NONE'
                            ? 'border-emerald-500 bg-emerald-500/20 text-white'
                            : 'border-amber-500 bg-amber-500/20 text-amber-200'
                          : 'border-[#232834] bg-[#0F1218] text-[#8A93A2] hover:text-white'
                      }`}
                    >
                      {sc === 'NONE' ? 'Green' : sc}
                    </button>
                  ))}
                </div>
              </div>
            </div>

            {/* Transparent Assumptions */}
            <div className="rounded border border-[#232834] bg-[#0D1015] p-2.5">
              <div className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider text-[#8A93A2]">
                <Sliders className="h-3 w-3 text-sky-400" /> Transparent Simulation Assumptions
              </div>
              <ul className="mt-1.5 space-y-1 text-[11px] text-[#9CA3AF]">
                {evaluation.assumptions.map((a, idx) => (
                  <li key={idx} className="flex items-start gap-1.5">
                    <Info className="mt-0.5 h-3 w-3 shrink-0 text-[#677182]" />
                    <span>{a}</span>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </Panel>
      </div>

      {/* D. Visual Race-Lap Strategy Timeline */}
      <Panel
        title="D. Strategy Timeline & Stint Progression"
        subtitle="Full race distance visualization: current lap, recommended pit window, candidate pit laps & compound stints"
      >
        <StrategyTimeline
          totalLaps={race.totalLaps}
          currentLap={currentLap}
          windowStart={evaluation.recommendedWindowStart}
          windowEnd={evaluation.recommendedWindowEnd}
          optimalPitLap={evaluation.optimalPitLap}
          plannedPitLap={plannedPitLap}
          candidatePitLaps={evaluation.candidatePitLaps}
          historicalPitLaps={evaluation.historicalPitLaps}
          stintPlan={evaluation.stintPlan}
        />
      </Panel>

      {/* C. Strategy Alternatives Comparison */}
      <Panel
        title="C. Strategy Alternatives Matrix"
        subtitle="Estimated remaining race time & deltas across Early, Standard, Delayed, 1-Stop, 2-Stop, Undercut & Overcut"
        bodyClassName="p-0"
      >
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-left text-xs">
            <thead>
              <tr className="border-b border-[#232834] bg-[#0D1015] text-[10px] font-semibold uppercase tracking-[0.08em] text-[#8A93A2]">
                <th className="px-3 py-2.5">Strategy Option</th>
                <th className="px-3 py-2.5">Type</th>
                <th className="px-3 py-2.5">Pit Lap(s)</th>
                <th className="px-3 py-2.5">Next Compound(s)</th>
                <th className="px-3 py-2.5 text-right">Est. Remaining Time</th>
                <th className="px-3 py-2.5 text-right">Delta vs Optimal</th>
                <th className="px-3 py-2.5 text-center">Proj. Finish</th>
                <th className="px-3 py-2.5 text-center">Risk</th>
                <th className="hidden px-3 py-2.5 lg:table-cell">Engineering Notes</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#1D222D]">
              {evaluation.alternatives.map((alt) => {
                const isBest = alt.deltaToOptimalSec === 0;
                const riskClass =
                  alt.risk === 'HIGH'
                    ? 'border-red-500/40 bg-red-500/15 text-red-300'
                    : alt.risk === 'MEDIUM'
                    ? 'border-amber-500/40 bg-amber-500/15 text-amber-300'
                    : 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300';

                return (
                  <tr
                    key={alt.id}
                    className={isBest ? 'bg-emerald-500/10' : 'hover:bg-[#171C25]'}
                  >
                    <td className="px-3 py-2.5 font-semibold text-white">
                      <div className="flex items-center gap-1.5">
                        {isBest && <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-400" />}
                        <span>{alt.name}</span>
                      </div>
                    </td>
                    <td className="px-3 py-2.5 font-mono text-[11px] text-[#CBD5E1]">{alt.category}</td>
                    <td className="px-3 py-2.5 font-mono tabular-nums text-white">
                      {alt.pitLaps.map((l) => `L${l}`).join(' + ')}
                    </td>
                    <td className="px-3 py-2.5">
                      <div className="flex flex-wrap gap-1">
                        {alt.compounds.map((c, idx) => (
                          <CompoundBadge key={`${alt.id}-${c}-${idx}`} compound={c} />
                        ))}
                      </div>
                    </td>
                    <td className="px-3 py-2.5 text-right font-mono tabular-nums text-[#F4F6F9]">
                      {formatRaceTime(alt.estimatedRemainingRaceTimeSec)}
                    </td>
                    <td
                      className={`px-3 py-2.5 text-right font-mono font-semibold tabular-nums ${
                        isBest ? 'text-emerald-400' : alt.deltaToOptimalSec < 2.5 ? 'text-amber-300' : 'text-[#9CA3AF]'
                      }`}
                    >
                      {isBest ? 'OPTIMAL' : `+${alt.deltaToOptimalSec.toFixed(2)}s`}
                    </td>
                    <td className="px-3 py-2.5 text-center font-mono font-bold text-white">
                      P{alt.projectedFinishPos}
                    </td>
                    <td className="px-3 py-2.5 text-center">
                      <span className={`rounded border px-1.5 py-0.5 font-mono text-[10px] font-semibold ${riskClass}`}>
                        {alt.risk}
                      </span>
                    </td>
                    <td className="hidden px-3 py-2.5 text-[11px] text-[#8A93A2] lg:table-cell">
                      {alt.summary}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Panel>

      {/* F. Undercut & Overcut Dedicated Panels */}
      <div className="grid grid-cols-1 gap-3.5 lg:grid-cols-2">
        {[evaluation.undercut, evaluation.overcut].map((panel) => {
          const isPositive = panel.estimatedTimeAdvantageSec >= 0;
          const isUndercut = panel.type === 'UNDERCUT';
          return (
            <Panel
              key={panel.type}
              title={`F. ${isUndercut ? 'Undercut Analysis (Attacking Ahead)' : 'Overcut Analysis (Defending Behind)'}`}
              subtitle={`Illustrative calculation vs ${panel.competitorName} (${panel.competitorCode})`}
              rightSlot={
                <span className="rounded border border-amber-500/40 bg-amber-500/10 px-2 py-0.5 font-mono text-[10px] font-bold text-amber-300">
                  {panel.successProbabilityPct}% SUCCESS EST.
                </span>
              }
            >
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                <KpiStat
                  compact
                  label="Target Competitor"
                  value={panel.competitorCode}
                  subtext={`${panel.competitorCompound} · Age ${panel.competitorTyreAge}L`}
                />
                <KpiStat
                  compact
                  label="Est. Pace Delta"
                  value={`${panel.estimatedPaceDiffSec >= 0 ? '+' : ''}${panel.estimatedPaceDiffSec.toFixed(2)}s/L`}
                  subtext={`Candidate Lap ${panel.candidatePitLap}`}
                  tone={panel.estimatedPaceDiffSec >= 0 ? 'positive' : 'warning'}
                />
                <KpiStat
                  compact
                  label="Est. Time Advantage"
                  value={`${panel.estimatedTimeAdvantageSec >= 0 ? '+' : ''}${panel.estimatedTimeAdvantageSec.toFixed(2)}s`}
                  subtext="Illustrative 2-lap net"
                  tone={isPositive ? 'positive' : 'critical'}
                />
                <div className="rounded border border-[#232834] bg-[#0F1218] px-2.5 py-2">
                  <div className="text-[10px] font-medium uppercase tracking-[0.08em] text-[#8A93A2]">
                    Position Outcome
                  </div>
                  <div className="mt-1 flex items-center gap-1 font-mono text-base font-semibold">
                    {panel.potentialPositionDelta > 0 ? (
                      <span className="inline-flex items-center text-emerald-400">
                        <ArrowUpRight className="h-4 w-4" /> +{panel.potentialPositionDelta} POS
                      </span>
                    ) : panel.potentialPositionDelta < 0 ? (
                      <span className="inline-flex items-center text-[#FF4D47]">
                        <ArrowDownRight className="h-4 w-4" /> {panel.potentialPositionDelta} POS
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1 text-amber-300">
                        <Timer className="h-3.5 w-3.5" /> HOLD POS
                      </span>
                    )}
                  </div>
                </div>
              </div>

              <div className="mt-3 flex items-start gap-2 rounded border border-[#232834] bg-[#0D1015] p-2.5 text-xs text-[#CBD5E1]">
                {isPositive ? (
                  <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
                ) : (
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
                )}
                <p className="leading-relaxed">{panel.explanation}</p>
              </div>
            </Panel>
          );
        })}
      </div>
    </div>
  );
};
