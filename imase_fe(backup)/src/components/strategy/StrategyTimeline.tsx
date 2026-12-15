import React from 'react';
import type { StrategyTimelineStint } from '../../types/motorsport';
import { COMPOUND_META } from '../../utils/formatters';

interface StrategyTimelineProps {
  totalLaps: number;
  currentLap: number;
  windowStart: number;
  windowEnd: number;
  optimalPitLap: number;
  plannedPitLap: number;
  candidatePitLaps: number[];
  historicalPitLaps: number[];
  stintPlan: StrategyTimelineStint[];
}

export const StrategyTimeline: React.FC<StrategyTimelineProps> = ({
  totalLaps,
  currentLap,
  windowStart,
  windowEnd,
  optimalPitLap,
  plannedPitLap,
  candidatePitLaps,
  historicalPitLaps,
  stintPlan,
}) => {
  const pct = (lap: number) => Math.max(0, Math.min(100, (lap / totalLaps) * 100));

  const windowLeft = pct(windowStart);
  const windowWidth = Math.max(2, pct(windowEnd) - windowLeft);

  return (
    <div className="space-y-3">
      {/* Legend */}
      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#8A93A2]">
        <div className="flex flex-wrap items-center gap-3">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-sm bg-white" /> Current Lap (L{currentLap})
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-4 rounded-sm border border-amber-400/60 bg-amber-500/25" /> Pit Window (L{windowStart}–L{windowEnd})
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-[#00D26A]" /> Optimal Stop (L{optimalPitLap})
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-[#E10600]" /> Simulated Stop (L{plannedPitLap})
          </span>
        </div>
        <span className="font-mono text-[10px]">Total Distance: {totalLaps} Laps</span>
      </div>

      {/* Lap Axis & Markers */}
      <div className="relative rounded border border-[#232834] bg-[#0B0D10] px-3 py-4">
        {/* Predicted Pit Window Band */}
        <div className="relative h-10 w-full rounded bg-[#141820]">
          <div
            className="absolute inset-y-0 rounded border border-amber-400/50 bg-amber-500/20"
            style={{ left: `${windowLeft}%`, width: `${windowWidth}%` }}
            title={`Recommended Pit Window: Laps ${windowStart}–${windowEnd}`}
          />

          {/* Historical Pit Events */}
          {historicalPitLaps.map((lap) => (
            <div
              key={`hist-${lap}`}
              className="absolute top-0 bottom-0 w-0.5 bg-sky-400"
              style={{ left: `${pct(lap)}%` }}
              title={`Historical Pit Stop: Lap ${lap}`}
            >
              <span className="absolute -top-4 -translate-x-1/2 rounded bg-sky-500/20 px-1 font-mono text-[9px] text-sky-300">
                P L{lap}
              </span>
            </div>
          ))}

          {/* Candidate Pit Laps */}
          {candidatePitLaps.map((lap, i) => (
            <div
              key={`cand-${lap}-${i}`}
              className="absolute top-2 bottom-2 w-0.5 bg-[#4B5563]"
              style={{ left: `${pct(lap)}%` }}
              title={`Candidate Pit Lap ${lap}`}
            />
          ))}

          {/* Current Lap Marker */}
          <div
            className="absolute -top-1 -bottom-1 w-0.5 bg-white shadow-[0_0_8px_rgba(255,255,255,0.6)]"
            style={{ left: `${pct(currentLap)}%` }}
          >
            <span className="absolute -bottom-4 -translate-x-1/2 font-mono text-[9px] font-bold text-white">
              L{currentLap}
            </span>
          </div>

          {/* Optimal Pit Lap Dot */}
          <div
            className="absolute top-1/2 h-3.5 w-3.5 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-[#0B0D10] bg-[#00D26A]"
            style={{ left: `${pct(optimalPitLap)}%` }}
            title={`Optimal Pit Lap: L${optimalPitLap}`}
          />

          {/* User Simulated Pit Lap Marker */}
          <div
            className="absolute top-1/2 h-3.5 w-3.5 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-white bg-[#E10600]"
            style={{ left: `${pct(plannedPitLap)}%` }}
            title={`Simulated Pit Lap: L${plannedPitLap}`}
          />
        </div>

        {/* Stint Progression Bar */}
        <div className="mt-6">
          <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-[#8A93A2]">
            Tyre Stint Progression
          </div>
          <div className="flex h-7 w-full overflow-hidden rounded border border-[#232834]">
            {stintPlan.map((stint, idx) => {
              const span = Math.max(1, stint.endLap - stint.startLap + 1);
              const widthPct = (span / totalLaps) * 100;
              const meta = COMPOUND_META[stint.compound];
              return (
                <div
                  key={`${stint.label}-${idx}`}
                  style={{
                    width: `${widthPct}%`,
                    borderRight: idx < stintPlan.length - 1 ? '2px solid #0B0D10' : undefined,
                  }}
                  className={`flex items-center justify-center gap-1 overflow-hidden px-1.5 text-[10px] font-mono font-semibold ${meta.bg} ${meta.textClass} ${
                    stint.isHistorical ? 'opacity-65' : ''
                  }`}
                  title={`${stint.label}: ${stint.compound} (Laps ${stint.startLap}–${stint.endLap})`}
                >
                  <span className="h-2 w-2 shrink-0 rounded-full" style={{ backgroundColor: meta.color }} />
                  <span className="truncate">
                    {stint.compound[0]} · L{stint.startLap}–{stint.endLap}
                  </span>
                </div>
              );
            })}
          </div>
        </div>
      </div>
    </div>
  );
};
