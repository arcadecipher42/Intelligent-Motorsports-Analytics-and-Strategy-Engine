import React from 'react';
import { Link } from 'react-router-dom';
import {
  AlertOctagon,
  ArrowRight,
  Pause,
  Play,
  RotateCcw,
  ShieldAlert,
  StepForward,
} from 'lucide-react';
import { CompoundBadge } from '../../components/common/CompoundBadge';
import { DemoBanner } from '../../components/common/DemoBanner';
import { KpiStat } from '../../components/common/KpiStat';
import { Panel } from '../../components/common/Panel';
import { TrackStatusBadge } from '../../components/common/TrackStatusBadge';
import { TimingTower } from '../../components/race/TimingTower';
import { raceService } from '../../services/mock';
import { useAppStore } from '../../store/useAppStore';
import { formatGap, formatLapTime } from '../../utils/formatters';

export const LiveRacePage: React.FC = () => {
  const liveRaceState = useAppStore((s) => s.liveRaceState);
  const demoLiveEnabled = useAppStore((s) => s.demoLiveEnabled);
  const selectedDriverId = useAppStore((s) => s.selectedDriverId);
  const compactDensity = useAppStore((s) => s.settings.compactDensity);
  const intervalMs = useAppStore((s) => s.settings.liveUpdateIntervalMs);
  const liveOrigin = useAppStore((s) => s.liveOrigin);
  const liveDataSource = useAppStore((s) => s.liveDataSource);
  const liveReason = useAppStore((s) => s.liveReason);

  const setDemoLiveEnabled = useAppStore((s) => s.setDemoLiveEnabled);
  const tickLiveSimulation = useAppStore((s) => s.tickLiveSimulation);
  const resetDemoState = useAppStore((s) => s.resetDemoState);
  const setSelectedDriverId = useAppStore((s) => s.setSelectedDriverId);

  const race = raceService.getRaceById(liveRaceState.season, liveRaceState.raceId);
  const selectedEntry =
    liveRaceState.standings.find((s) => s.driverId === selectedDriverId) ??
    liveRaceState.standings[0];

  const isScActive = liveRaceState.trackStatus === 'SC';
  const isVscActive = liveRaceState.trackStatus === 'VSC';

  return (
    <div className="space-y-3.5">
      {liveOrigin === 'API' ? (
        <DemoBanner
          label={liveDataSource === 'synthetic' ? 'BACKEND · SYNTHETIC REPLAY' : 'HISTORICAL REPLAY'}
          tone="neutral"
          message={`Lap-by-lap replay of a stored race${liveDataSource === 'synthetic' ? ' (simulated demo data, not real F1)' : ''}; it is not live FIA timing. Press LIVE to step through laps (${(intervalMs / 1000).toFixed(1)}s per lap).`}
        />
      ) : (
        <DemoBanner
          label="SIMULATED DEMO DATA"
          message={`Local stochastic lap simulator (${(intervalMs / 1000).toFixed(1)}s tick). It does NOT represent actual live Formula 1 FIA timing.${liveReason ? ` Backend not used: ${liveReason}.` : ''}`}
        />
      )}

      {/* Top Live Control Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-[#232834] bg-[#12161D] px-3.5 py-2.5">
        <div className="flex flex-wrap items-center gap-3">
          <div>
            <div className="text-[10px] font-semibold uppercase tracking-wider text-[#8A93A2]">
              {liveRaceState.season} {race.grandPrix} · {liveRaceState.session}
            </div>
            <div className="flex items-center gap-2.5">
              <span className="font-mono text-lg font-bold tabular-nums text-white">
                LAP {liveRaceState.currentLap} / {liveRaceState.totalLaps}
              </span>
              <TrackStatusBadge status={liveRaceState.trackStatus} />
            </div>
          </div>

          <div className="flex items-center gap-2">
            <span
              className={`inline-flex items-center gap-1 rounded border px-2 py-1 font-mono text-[11px] font-semibold ${
                isScActive
                  ? 'border-red-500 bg-red-500/20 text-red-300'
                  : 'border-[#232834] bg-[#0F1218] text-[#677182]'
              }`}
            >
              <AlertOctagon className="h-3.5 w-3.5" />
              SC: {isScActive ? 'ACTIVE' : 'OFF'}
            </span>
            <span
              className={`inline-flex items-center gap-1 rounded border px-2 py-1 font-mono text-[11px] font-semibold ${
                isVscActive
                  ? 'border-amber-400 bg-amber-500/20 text-amber-300'
                  : 'border-[#232834] bg-[#0F1218] text-[#677182]'
              }`}
            >
              <ShieldAlert className="h-3.5 w-3.5" />
              VSC: {isVscActive ? 'ACTIVE' : 'OFF'}
            </span>
          </div>
        </div>

        {/* Simulation Controls */}
        <div className="flex flex-wrap items-center gap-2">
          <span className="hidden font-mono text-[11px] text-[#8A93A2] sm:inline">
            {liveRaceState.lastUpdatedLabel}
          </span>

          <button
            type="button"
            onClick={() => setDemoLiveEnabled(!demoLiveEnabled)}
            className={`inline-flex items-center gap-1.5 rounded border px-3 py-1.5 font-mono text-xs font-semibold transition-colors ${
              demoLiveEnabled
                ? 'border-emerald-500/60 bg-emerald-500/20 text-emerald-300 hover:bg-emerald-500/30'
                : 'border-[#E10600] bg-[#E10600] text-white hover:bg-[#FF1E17]'
            }`}
          >
            {demoLiveEnabled ? (
              <>
                <Pause className="h-3.5 w-3.5" /> DEMO LIVE: ON
              </>
            ) : (
              <>
                <Play className="h-3.5 w-3.5" /> DEMO LIVE: OFF
              </>
            )}
          </button>

          <button
            type="button"
            onClick={tickLiveSimulation}
            disabled={liveRaceState.currentLap >= liveRaceState.totalLaps}
            className="inline-flex items-center gap-1 rounded border border-[#232834] bg-[#171C25] px-2.5 py-1.5 text-xs font-medium text-[#CBD5E1] hover:border-[#374053] hover:text-white disabled:opacity-40"
          >
            <StepForward className="h-3.5 w-3.5" /> +1 Lap
          </button>

          <button
            type="button"
            onClick={resetDemoState}
            className="inline-flex items-center gap-1 rounded border border-[#232834] bg-[#171C25] px-2.5 py-1.5 text-xs font-medium text-[#CBD5E1] hover:border-[#374053] hover:text-white"
          >
            <RotateCcw className="h-3.5 w-3.5" /> Reset
          </button>
        </div>
      </div>

      {/* Main Split: Timing Tower (Left) + Selected Driver & Event Feed (Right) */}
      <div className="grid grid-cols-1 gap-3.5 xl:grid-cols-12">
        <Panel
          title="Live Timing Tower (Simulated Demo Data)"
          subtitle="Click any driver row to inspect telemetry & pit strategy context"
          className="xl:col-span-8"
          bodyClassName="p-0"
          rightSlot={
            <span className="font-mono text-[10px] text-[#8A93A2]">
              {liveRaceState.standings.length} CARS CLASSIFIED
            </span>
          }
        >
          <TimingTower
            standings={liveRaceState.standings}
            selectedDriverId={selectedDriverId}
            onSelectDriver={setSelectedDriverId}
            compact={compactDensity}
          />
        </Panel>

        <div className="space-y-3.5 xl:col-span-4">
          <Panel
            title={`Selected Driver · ${selectedEntry.code}`}
            subtitle={`${selectedEntry.name} (${selectedEntry.team})`}
            accentTop
            rightSlot={<CompoundBadge compound={selectedEntry.compound} age={selectedEntry.tyreAge} size="md" />}
          >
            <div className="grid grid-cols-2 gap-2">
              <KpiStat
                compact
                label="Position"
                value={`P${selectedEntry.position}`}
                subtext={`Grid P${selectedEntry.startPosition}`}
              />
              <KpiStat
                compact
                label="Gap to Leader"
                value={formatGap(selectedEntry.gapToLeaderSec)}
                subtext={`Interval: ${selectedEntry.position === 1 ? '—' : `+${selectedEntry.intervalAheadSec.toFixed(3)}s`}`}
              />
              <KpiStat
                compact
                label="Last Lap"
                value={formatLapTime(selectedEntry.lastLapSec)}
                subtext={`Best: ${formatLapTime(selectedEntry.bestLapSec)}`}
                tone="positive"
              />
              <KpiStat
                compact
                label="Pit Stops"
                value={selectedEntry.pitStops}
                subtext={`Stint Age: ${selectedEntry.tyreAge} laps`}
              />
            </div>

            <div className="mt-2.5 grid grid-cols-3 gap-2 rounded border border-[#232834] bg-[#0D1015] p-2 text-center font-mono text-xs">
              <div>
                <div className="text-[10px] text-[#8A93A2]">S1</div>
                <div className="font-semibold text-[#F4F6F9]">{selectedEntry.sector1Sec.toFixed(3)}s</div>
              </div>
              <div>
                <div className="text-[10px] text-[#8A93A2]">S2</div>
                <div className="font-semibold text-[#F4F6F9]">{selectedEntry.sector2Sec.toFixed(3)}s</div>
              </div>
              <div>
                <div className="text-[10px] text-[#8A93A2]">S3</div>
                <div className="font-semibold text-[#F4F6F9]">{selectedEntry.sector3Sec.toFixed(3)}s</div>
              </div>
            </div>

            <div className="mt-3 flex items-center justify-between gap-2">
              <Link
                to="/pit-strategy"
                className="inline-flex flex-1 items-center justify-center gap-1.5 rounded bg-[#E10600] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#FF1E17]"
              >
                Evaluate Pit Strategy <ArrowRight className="h-3.5 w-3.5" />
              </Link>
              <Link
                to="/tyre-analytics"
                className="inline-flex items-center justify-center rounded border border-[#232834] bg-[#171C25] px-3 py-1.5 text-xs font-medium text-[#CBD5E1] hover:text-white"
              >
                Tyre Model
              </Link>
            </div>
          </Panel>

          <Panel
            title="Race Event Timeline"
            subtitle="Simulated pit calls, overtakes & track control messages"
          >
            <div className="max-h-[340px] space-y-2 overflow-y-auto pr-1">
              {liveRaceState.events.map((ev) => {
                const borderColor =
                  ev.severity === 'critical'
                    ? 'border-l-red-500'
                    : ev.severity === 'warning'
                    ? 'border-l-amber-400'
                    : ev.severity === 'positive'
                    ? 'border-l-emerald-400'
                    : 'border-l-sky-400';

                return (
                  <div
                    key={ev.id}
                    className={`rounded border border-[#232834] border-l-2 bg-[#0F1218] px-2.5 py-2 text-xs ${borderColor}`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-white">{ev.title}</span>
                      <span className="font-mono text-[10px] text-[#8A93A2]">
                        L{ev.lap} · {ev.timestamp}
                      </span>
                    </div>
                    <p className="mt-0.5 text-[11px] text-[#8A93A2]">{ev.detail}</p>
                  </div>
                );
              })}
            </div>
          </Panel>
        </div>
      </div>
    </div>
  );
};
