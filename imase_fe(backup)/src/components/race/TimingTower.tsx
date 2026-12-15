import React from 'react';
import { ArrowDown, ArrowUp, Minus } from 'lucide-react';
import type { TimingTowerEntry } from '../../types/motorsport';
import { formatGap, formatLapTime } from '../../utils/formatters';
import { CompoundBadge } from '../common/CompoundBadge';

interface TimingTowerProps {
  standings: TimingTowerEntry[];
  selectedDriverId: string;
  onSelectDriver: (driverId: string) => void;
  compact?: boolean;
}

export const TimingTower: React.FC<TimingTowerProps> = ({
  standings,
  selectedDriverId,
  onSelectDriver,
  compact = true,
}) => {
  const fastestLap = Math.min(...standings.map((s) => s.bestLapSec));

  return (
    <div className="overflow-x-auto">
      <table className="w-full border-collapse text-left">
        <thead>
          <tr className="border-b border-[#232834] bg-[#0D1015] text-[10px] font-semibold uppercase tracking-[0.08em] text-[#8A93A2]">
            <th className="px-2.5 py-2">Pos</th>
            <th className="px-2 py-2">+/-</th>
            <th className="px-2.5 py-2">Driver</th>
            <th className="hidden px-2.5 py-2 sm:table-cell">Team</th>
            <th className="px-2.5 py-2 text-right">Gap</th>
            <th className="px-2.5 py-2 text-right">Last Lap</th>
            <th className="px-2.5 py-2 text-center">Tyre</th>
            <th className="px-2.5 py-2 text-center">Age</th>
            <th className="px-2.5 py-2 text-center">Stops</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-[#1D222D] text-xs">
          {standings.map((row) => {
            const isSelected = row.driverId === selectedDriverId;
            const posDelta = row.startPosition - row.position;
            const isPurple = Math.abs(row.lastLapSec - fastestLap) < 0.002;

            return (
              <tr
                key={row.driverId}
                onClick={() => onSelectDriver(row.driverId)}
                className={`cursor-pointer transition-colors ${
                  isSelected
                    ? 'bg-[#E10600]/12 hover:bg-[#E10600]/16'
                    : 'hover:bg-[#171C25]'
                }`}
              >
                <td className={`px-2.5 font-mono font-bold tabular-nums ${compact ? 'py-1.5' : 'py-2.5'}`}>
                  <div className="flex items-center gap-1.5">
                    <span
                      className="h-3.5 w-1 rounded-full"
                      style={{ backgroundColor: row.teamColor }}
                    />
                    <span className={row.position <= 3 ? 'text-white' : 'text-[#CBD5E1]'}>
                      {String(row.position).padStart(2, '0')}
                    </span>
                  </div>
                </td>

                <td className="px-2 font-mono text-[11px] tabular-nums">
                  {posDelta > 0 ? (
                    <span className="inline-flex items-center gap-0.5 text-emerald-400">
                      <ArrowUp className="h-3 w-3" />
                      {posDelta}
                    </span>
                  ) : posDelta < 0 ? (
                    <span className="inline-flex items-center gap-0.5 text-[#FF4D47]">
                      <ArrowDown className="h-3 w-3" />
                      {Math.abs(posDelta)}
                    </span>
                  ) : (
                    <span className="inline-flex items-center text-[#677182]">
                      <Minus className="h-3 w-3" />
                    </span>
                  )}
                </td>

                <td className="px-2.5">
                  <div className="flex items-center gap-2">
                    <span className="font-mono font-bold text-white">{row.code}</span>
                    <span className="hidden truncate text-[#9CA3AF] md:inline">{row.name}</span>
                    {row.inPit && (
                      <span className="rounded bg-amber-500/20 px-1 py-0.5 font-mono text-[9px] font-bold text-amber-300">
                        IN PIT
                      </span>
                    )}
                  </div>
                </td>

                <td className="hidden px-2.5 text-[#8A93A2] sm:table-cell">{row.team}</td>

                <td className="px-2.5 text-right font-mono tabular-nums text-[#CBD5E1]">
                  {formatGap(row.gapToLeaderSec)}
                </td>

                <td
                  className={`px-2.5 text-right font-mono tabular-nums ${
                    isPurple ? 'font-semibold text-purple-400' : 'text-[#F4F6F9]'
                  }`}
                >
                  {formatLapTime(row.lastLapSec)}
                </td>

                <td className="px-2.5 text-center">
                  <CompoundBadge compound={row.compound} />
                </td>

                <td className="px-2.5 text-center font-mono tabular-nums text-[#CBD5E1]">
                  {row.tyreAge}L
                </td>

                <td className="px-2.5 text-center font-mono tabular-nums text-[#9CA3AF]">
                  {row.pitStops}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
};
