import React from 'react';
import { Menu, Radio, ShieldCheck, User } from 'lucide-react';
import { AVAILABLE_SESSIONS, raceService } from '../../services/mock/raceService';
import { useAppStore } from '../../store/useAppStore';

interface TopNavProps {
  onOpenMobileNav: () => void;
}

export const TopNav: React.FC<TopNavProps> = ({ onOpenMobileNav }) => {
  const season = useAppStore((s) => s.season);
  const raceId = useAppStore((s) => s.raceId);
  const session = useAppStore((s) => s.session);
  const demoLiveEnabled = useAppStore((s) => s.demoLiveEnabled);
  const liveRaceState = useAppStore((s) => s.liveRaceState);
  const setSeason = useAppStore((s) => s.setSeason);
  const setRaceId = useAppStore((s) => s.setRaceId);
  const setSession = useAppStore((s) => s.setSession);

  useAppStore((s) => s.catalogVersion); // re-render when the backend catalogue loads
  const seasons = raceService.getSeasons();
  const races = raceService.getRacesForSeason(season);

  return (
    <header className="sticky top-0 z-30 flex min-h-14 flex-wrap items-center justify-between gap-2 border-b border-[#232834] bg-[#0E1116]/95 px-3 py-2 backdrop-blur-sm lg:px-4">
      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          onClick={onOpenMobileNav}
          className="rounded border border-[#232834] bg-[#141820] p-1.5 text-[#CBD5E1] hover:text-white lg:hidden"
          aria-label="Open navigation menu"
        >
          <Menu className="h-4 w-4" />
        </button>

        {/* Season Selector */}
        <label className="flex items-center gap-1.5 rounded border border-[#232834] bg-[#141820] px-2 py-1 text-xs">
          <span className="text-[10px] font-semibold uppercase tracking-wider text-[#8A93A2]">Season</span>
          <select
            value={season}
            onChange={(e) => setSeason(Number(e.target.value))}
            className="bg-transparent font-mono text-xs font-semibold text-white focus:outline-none"
            aria-label="Select Season"
          >
            {seasons.map((yr) => (
              <option key={yr} value={yr} className="bg-[#141820] text-white">
                {yr}
              </option>
            ))}
          </select>
        </label>

        {/* Race Selector */}
        <label className="flex items-center gap-1.5 rounded border border-[#232834] bg-[#141820] px-2 py-1 text-xs">
          <span className="text-[10px] font-semibold uppercase tracking-wider text-[#8A93A2]">Grand Prix</span>
          <select
            value={raceId}
            onChange={(e) => setRaceId(e.target.value)}
            className="max-w-[180px] truncate bg-transparent text-xs font-semibold text-white focus:outline-none"
            aria-label="Select Grand Prix"
          >
            {races.map((r) => (
              <option key={r.id} value={r.id} className="bg-[#141820] text-white">
                R{String(r.round).padStart(2, '0')} · {r.grandPrix}
              </option>
            ))}
          </select>
        </label>

        {/* Session Selector */}
        <label className="flex items-center gap-1.5 rounded border border-[#232834] bg-[#141820] px-2 py-1 text-xs">
          <span className="text-[10px] font-semibold uppercase tracking-wider text-[#8A93A2]">Session</span>
          <select
            value={session}
            onChange={(e) => setSession(e.target.value as typeof session)}
            className="bg-transparent font-mono text-xs font-semibold text-white focus:outline-none"
            aria-label="Select Session"
          >
            {AVAILABLE_SESSIONS.map((sess) => (
              <option key={sess} value={sess} className="bg-[#141820] text-white">
                {sess}
              </option>
            ))}
          </select>
        </label>
      </div>

      {/* Right Status Strip */}
      <div className="flex flex-wrap items-center gap-2">
        <div className="hidden items-center gap-1.5 rounded border border-[#232834] bg-[#141820] px-2 py-1 text-[11px] sm:flex">
          <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" />
          <span className="text-[#8A93A2]">Data:</span>
          <span className="font-mono font-semibold text-emerald-400">MOCK READY</span>
        </div>

        <div
          className="flex items-center gap-1.5 rounded border border-amber-500/40 bg-amber-500/10 px-2 py-1 font-mono text-[10px] font-bold tracking-wider text-amber-300"
          title="All telemetry, timing, and predictions are simulated locally for demonstration."
        >
          DEMO MODE
        </div>

        <div
          className={`flex items-center gap-1.5 rounded border px-2 py-1 font-mono text-[11px] ${
            demoLiveEnabled
              ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300'
              : 'border-[#232834] bg-[#141820] text-[#9CA3AF]'
          }`}
        >
          <Radio className={`h-3 w-3 ${demoLiveEnabled ? 'animate-pulse text-emerald-400' : 'text-[#677182]'}`} />
          <span>
            {demoLiveEnabled ? `SIM LIVE L${liveRaceState.currentLap}/${liveRaceState.totalLaps}` : 'SIM STANDBY'}
          </span>
        </div>

        {/* Profile Placeholder */}
        <div className="flex items-center gap-2 rounded border border-[#232834] bg-[#141820] px-2 py-1">
          <div className="flex h-5 w-5 items-center justify-center rounded-full bg-[#E10600]/20 text-[#E10600]">
            <User className="h-3 w-3" />
          </div>
          <div className="hidden leading-none md:block">
            <div className="text-[11px] font-semibold text-white">Race Strategist</div>
            <div className="text-[9px] text-[#8A93A2]">Pit Wall Ops</div>
          </div>
        </div>
      </div>
    </header>
  );
};
