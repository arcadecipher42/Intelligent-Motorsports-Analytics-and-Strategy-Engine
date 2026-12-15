import React, { useEffect, useState } from 'react';
import {
  FastForward,
  GitCompare,
  Pause,
  Play,
  RotateCcw,
  SkipBack,
  SkipForward,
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
import { TimingTower } from '../../components/race/TimingTower';
import { driverService, raceService, simulationService } from '../../services/mock';
import { backend } from '../../services/api/backend';
import { useApiQuery } from '../../services/api/hooks';
import { useAppStore } from '../../store/useAppStore';
import type { TyreCompound } from '../../types/motorsport';
import { formatRaceTime } from '../../utils/formatters';

export const RaceSimulationPage: React.FC = () => {
  const season = useAppStore((s) => s.season);
  const raceId = useAppStore((s) => s.raceId);
  const selectedDriverId = useAppStore((s) => s.selectedDriverId);
  const setSeason = useAppStore((s) => s.setSeason);
  const setRaceId = useAppStore((s) => s.setRaceId);
  const setSelectedDriverId = useAppStore((s) => s.setSelectedDriverId);

  const seasons = raceService.getSeasons();
  const races = raceService.getRacesForSeason(season);
  const drivers = driverService.getDrivers();
  const race = raceService.getRaceById(season, raceId);

  const replayQ = useApiQuery(
    () => backend.replay(season, raceId),
    [season, raceId],
    () => simulationService.buildReplayTimeline(season, raceId)
  );
  const snapshots = replayQ.data;

  const [currentLapIdx, setCurrentLapIdx] = useState<number>(0);
  const [playing, setPlaying] = useState<boolean>(false);
  const [speedMultiplier, setSpeedMultiplier] = useState<number>(1);

  // Hypothetical What-If Pit Decision Controls
  const [hypoPitLap, setHypoPitLap] = useState<number>(Math.round(race.totalLaps * 0.48));
  const [hypoCompound, setHypoCompound] = useState<TyreCompound>('HARD');

  useEffect(() => {
    setCurrentLapIdx(0);
    setPlaying(false);
    setHypoPitLap(Math.round(race.totalLaps * 0.48));
  }, [season, raceId, race.totalLaps]);

  useEffect(() => {
    if (!playing) return;
    const ms = Math.round(900 / speedMultiplier);
    const timer = window.setInterval(() => {
      setCurrentLapIdx((prev) => {
        if (prev >= snapshots.length - 1) {
          setPlaying(false);
          return prev;
        }
        return prev + 1;
      });
    }, ms);
    return () => window.clearInterval(timer);
  }, [playing, speedMultiplier, snapshots.length]);

  const currentSnap = snapshots[currentLapIdx] ?? snapshots[0];

  const counterfactualQ = useApiQuery(
    () => backend.counterfactual(season, raceId, selectedDriverId, snapshots, hypoPitLap, hypoCompound),
    [season, raceId, selectedDriverId, snapshots, hypoPitLap, hypoCompound],
    () =>
      simulationService.simulateCounterfactualStrategy(season, raceId, selectedDriverId, snapshots, hypoPitLap, hypoCompound),
    { debounceMs: 250, enabled: replayQ.origin !== 'LOADING' }
  );
  const counterfactual = counterfactualQ.data;

  const selectedCar =
    currentSnap.standings.find((s) => s.driverId === selectedDriverId) ?? currentSnap.standings[0];

  return (
    <div className="space-y-3.5">
      <DataSourceBanner
        queries={[replayQ, counterfactualQ]}
        label="HISTORICAL REPLAY"
        message="Each lap shows only information available up to that lap. What-if results are hypothetical model estimates, kept separate from the historical record."
      />

      {/* Replay Transport & Selectors */}
      <Panel
        title="Historical Race Replay & Counterfactual Simulator"
        subtitle={`${season} ${race.grandPrix} · ${race.totalLaps} Laps`}
        accentTop
        rightSlot={<TrackStatusBadge status={currentSnap.trackStatus} />}
      >
        <div className="grid grid-cols-1 gap-3 lg:grid-cols-12">
          {/* Selectors */}
          <div className="grid grid-cols-3 gap-2 lg:col-span-5">
            <label className="text-[10px] font-semibold uppercase tracking-wider text-[#8A93A2]">
              Season
              <select
                value={season}
                onChange={(e) => setSeason(Number(e.target.value))}
                className="mt-1 w-full rounded border border-[#232834] bg-[#0F1218] px-2 py-1.5 font-mono text-xs text-white"
              >
                {seasons.map((s) => (
                  <option key={s} value={s} className="bg-[#141820]">
                    {s}
                  </option>
                ))}
              </select>
            </label>

            <label className="text-[10px] font-semibold uppercase tracking-wider text-[#8A93A2]">
              Grand Prix
              <select
                value={raceId}
                onChange={(e) => setRaceId(e.target.value)}
                className="mt-1 w-full rounded border border-[#232834] bg-[#0F1218] px-2 py-1.5 text-xs text-white"
              >
                {races.map((r) => (
                  <option key={r.id} value={r.id} className="bg-[#141820]">
                    {r.grandPrix}
                  </option>
                ))}
              </select>
            </label>

            <label className="text-[10px] font-semibold uppercase tracking-wider text-[#8A93A2]">
              Focus Driver
              <select
                value={selectedDriverId}
                onChange={(e) => setSelectedDriverId(e.target.value)}
                className="mt-1 w-full rounded border border-[#232834] bg-[#0F1218] px-2 py-1.5 font-mono text-xs text-white"
              >
                {drivers.map((d) => (
                  <option key={d.id} value={d.id} className="bg-[#141820]">
                    {d.code} — {d.name}
                  </option>
                ))}
              </select>
            </label>
          </div>

          {/* Playback Controls */}
          <div className="flex flex-wrap items-center justify-between gap-2 rounded border border-[#232834] bg-[#0F1218] px-3 py-2 lg:col-span-7">
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                onClick={() => {
                  setPlaying(false);
                  setCurrentLapIdx(0);
                }}
                className="rounded border border-[#232834] bg-[#171C25] p-1.5 text-[#CBD5E1] hover:text-white"
                title="Reset to Lap 1"
              >
                <RotateCcw className="h-3.5 w-3.5" />
              </button>
              <button
                type="button"
                onClick={() => {
                  setPlaying(false);
                  setCurrentLapIdx((i) => Math.max(0, i - 1));
                }}
                className="rounded border border-[#232834] bg-[#171C25] p-1.5 text-[#CBD5E1] hover:text-white"
                title="Backward 1 lap"
              >
                <SkipBack className="h-3.5 w-3.5" />
              </button>
              <button
                type="button"
                onClick={() => {
                  if (currentLapIdx >= snapshots.length - 1) setCurrentLapIdx(0);
                  setPlaying((p) => !p);
                }}
                className="inline-flex items-center gap-1.5 rounded bg-[#E10600] px-3 py-1.5 font-mono text-xs font-semibold text-white hover:bg-[#FF1E17]"
              >
                {playing ? (
                  <>
                    <Pause className="h-3.5 w-3.5" /> PAUSE
                  </>
                ) : (
                  <>
                    <Play className="h-3.5 w-3.5" /> PLAY
                  </>
                )}
              </button>
              <button
                type="button"
                onClick={() => {
                  setPlaying(false);
                  setCurrentLapIdx((i) => Math.min(snapshots.length - 1, i + 1));
                }}
                className="rounded border border-[#232834] bg-[#171C25] p-1.5 text-[#CBD5E1] hover:text-white"
                title="Forward 1 lap"
              >
                <SkipForward className="h-3.5 w-3.5" />
              </button>
            </div>

            <div className="flex items-center gap-2 font-mono text-xs">
              <span className="font-bold text-white">
                LAP {currentSnap.lap} / {race.totalLaps}
              </span>
            </div>

            <div className="flex items-center gap-1">
              <FastForward className="h-3.5 w-3.5 text-[#8A93A2]" />
              {[0.5, 1, 2, 4].map((spd) => (
                <button
                  key={spd}
                  type="button"
                  onClick={() => setSpeedMultiplier(spd)}
                  className={`rounded border px-2 py-0.5 font-mono text-[11px] font-semibold ${
                    speedMultiplier === spd
                      ? 'border-[#E10600] bg-[#E10600]/20 text-white'
                      : 'border-[#232834] bg-[#171C25] text-[#8A93A2] hover:text-white'
                  }`}
                >
                  {spd}x
                </button>
              ))}
            </div>
          </div>
        </div>

        {/* Lap Scrubber */}
        <div className="mt-3">
          <input
            type="range"
            min={0}
            max={Math.max(0, snapshots.length - 1)}
            value={currentLapIdx}
            onChange={(e) => {
              setPlaying(false);
              setCurrentLapIdx(Number(e.target.value));
            }}
            className="w-full cursor-pointer"
            aria-label="Replay lap scrubber"
          />
        </div>
      </Panel>

      {/* Main Split: Replay Standings + Hypothetical Pit Decision Comparison */}
      <div className="grid grid-cols-1 gap-3.5 xl:grid-cols-12">
        <Panel
          title={`Replay Timing Classification — Lap ${currentSnap.lap}`}
          subtitle="Positions, tyre states, and pit stops at selected replay lap (DEMO REPLAY)"
          className="xl:col-span-7"
          bodyClassName="p-0"
          rightSlot={<CompoundBadge compound={selectedCar.compound} age={selectedCar.tyreAge} />}
        >
          <TimingTower
            standings={currentSnap.standings}
            selectedDriverId={selectedDriverId}
            onSelectDriver={setSelectedDriverId}
            compact
          />
        </Panel>

        <div className="space-y-3.5 xl:col-span-5">
          {/* Hypothetical What-If Pit Decision */}
          <Panel
            title={`Counterfactual Pit Override · ${selectedCar.code}`}
            subtitle="Modify hypothetical pit lap & compound to compare simulated finish"
            accentTop
            rightSlot={<GitCompare className="h-4 w-4 text-[#E10600]" />}
          >
            <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
              <div className="rounded border border-[#232834] bg-[#0F1218] p-2.5">
                <div className="flex justify-between text-[11px]">
                  <span className="font-semibold uppercase text-[#8A93A2]">What-If Pit Lap</span>
                  <span className="font-mono font-bold text-[#38BDF8]">Lap {hypoPitLap}</span>
                </div>
                <input
                  type="range"
                  min={5}
                  max={race.totalLaps - 3}
                  value={hypoPitLap}
                  onChange={(e) => setHypoPitLap(Number(e.target.value))}
                  className="mt-2 w-full"
                />
              </div>

              <div className="rounded border border-[#232834] bg-[#0F1218] p-2.5">
                <div className="mb-1.5 text-[10px] font-semibold uppercase text-[#8A93A2]">
                  What-If Compound
                </div>
                <div className="grid grid-cols-3 gap-1">
                  {(['SOFT', 'MEDIUM', 'HARD'] as const).map((c) => (
                    <button
                      key={c}
                      type="button"
                      onClick={() => setHypoCompound(c)}
                      className={`rounded border py-1 font-mono text-[10px] font-semibold ${
                        hypoCompound === c
                          ? 'border-[#E10600] bg-[#E10600]/20 text-white'
                          : 'border-[#232834] bg-[#141820] text-[#8A93A2]'
                      }`}
                    >
                      {c}
                    </button>
                  ))}
                </div>
              </div>
            </div>

            <div className="mt-2.5 grid grid-cols-3 gap-2">
              <KpiStat
                compact
                label="Baseline Finish"
                value={`P${counterfactual.baselineFinishPos}`}
                subtext={formatRaceTime(counterfactual.baselineTotalTimeSec)}
              />
              <KpiStat
                compact
                label="What-If Finish"
                value={`P${counterfactual.simulatedFinishPos}`}
                subtext={formatRaceTime(counterfactual.simulatedTotalTimeSec)}
                tone={
                  counterfactual.simulatedFinishPos <= counterfactual.baselineFinishPos
                    ? 'positive'
                    : 'critical'
                }
              />
              <KpiStat
                compact
                label="Net Time Delta"
                value={`${counterfactual.timeDeltaSec >= 0 ? '+' : ''}${counterfactual.timeDeltaSec.toFixed(2)}s`}
                subtext={counterfactual.timeDeltaSec < 0 ? 'Faster overall' : 'Slower overall'}
                tone={counterfactual.timeDeltaSec < 0 ? 'positive' : 'warning'}
              />
            </div>

            <p className="mt-2.5 rounded border border-[#232834] bg-[#0D1015] p-2 text-xs text-[#CBD5E1]">
              {counterfactual.summary}
            </p>

            {/* Position Progression Chart */}
            <div className="mt-3 h-[190px] w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={counterfactual.lapByLapPosition} margin={{ top: 6, right: 8, left: 0, bottom: 0 }}>
                  <CartesianGrid stroke="#1E2430" strokeDasharray="3 3" />
                  <XAxis dataKey="lap" stroke="#677182" fontSize={10} tickFormatter={(v) => `L${v}`} />
                  <YAxis
                    stroke="#677182"
                    fontSize={10}
                    reversed
                    domain={[1, 12]}
                    tickFormatter={(v) => `P${v}`}
                    width={32}
                  />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#141820',
                      borderColor: '#2E3545',
                      fontSize: '11px',
                      fontFamily: 'JetBrains Mono, monospace',
                    }}
                    formatter={(v: number) => `P${v}`}
                    labelFormatter={(lap) => `Lap ${lap}`}
                  />
                  <Legend wrapperStyle={{ fontSize: '11px' }} />
                  <Line type="stepAfter" dataKey="baselinePos" name="Baseline Position" stroke="#9CA3AF" strokeWidth={1.8} dot={false} />
                  <Line type="stepAfter" dataKey="simulatedPos" name="What-If Position" stroke="#E10600" strokeWidth={2.2} dot={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </Panel>

          {/* Replay Events */}
          <Panel
            title="Replay Event Log"
            subtitle="Pit stops & Safety Car periods up to current lap"
          >
            <div className="max-h-[200px] space-y-1.5 overflow-y-auto pr-1">
              {currentSnap.events.length === 0 ? (
                <div className="py-4 text-center text-xs text-[#8A93A2]">
                  No race events logged yet on Lap {currentSnap.lap}.
                </div>
              ) : (
                currentSnap.events.map((ev) => (
                  <div
                    key={ev.id}
                    className="flex items-start justify-between gap-2 rounded border border-[#232834] bg-[#0F1218] px-2.5 py-1.5 text-xs"
                  >
                    <div>
                      <div className="font-semibold text-white">{ev.title}</div>
                      <div className="text-[11px] text-[#8A93A2]">{ev.detail}</div>
                    </div>
                    <span className="shrink-0 font-mono text-[10px] text-[#8A93A2]">L{ev.lap}</span>
                  </div>
                ))
              )}
            </div>
          </Panel>
        </div>
      </div>
    </div>
  );
};
