import type { TrackStatus, TyreCompound } from '../types/motorsport';

export function formatLapTime(seconds: number): string {
  if (!Number.isFinite(seconds) || seconds <= 0) return '--:--.---';
  const mins = Math.floor(seconds / 60);
  const secs = seconds % 60;
  const secStr = secs.toFixed(3).padStart(6, '0');
  return `${mins}:${secStr}`;
}

export function formatGap(seconds: number): string {
  if (seconds <= 0.001) return 'LEADER';
  if (seconds >= 60) {
    const laps = Math.floor(seconds / 90);
    return laps >= 1 ? `+${laps} LAP` : `+${seconds.toFixed(1)}s`;
  }
  return `+${seconds.toFixed(3)}s`;
}

export function formatDelta(seconds: number): string {
  const sign = seconds > 0 ? '+' : '';
  return `${sign}${seconds.toFixed(3)}s`;
}

export function formatRaceTime(totalSeconds: number): string {
  const hrs = Math.floor(totalSeconds / 3600);
  const mins = Math.floor((totalSeconds % 3600) / 60);
  const secs = (totalSeconds % 60).toFixed(1).padStart(4, '0');
  if (hrs > 0) {
    return `${hrs}h ${String(mins).padStart(2, '0')}m ${secs}s`;
  }
  return `${mins}m ${secs}s`;
}

export const COMPOUND_META: Record<
  TyreCompound,
  { short: string; label: string; color: string; bg: string; border: string; textClass: string }
> = {
  SOFT: {
    short: 'S',
    label: 'Soft',
    color: '#EF4444',
    bg: 'bg-red-500/15',
    border: 'border-red-500/50',
    textClass: 'text-red-400',
  },
  MEDIUM: {
    short: 'M',
    label: 'Medium',
    color: '#F59E0B',
    bg: 'bg-amber-500/15',
    border: 'border-amber-500/50',
    textClass: 'text-amber-400',
  },
  HARD: {
    short: 'H',
    label: 'Hard',
    color: '#E5E7EB',
    bg: 'bg-zinc-200/15',
    border: 'border-zinc-300/40',
    textClass: 'text-zinc-200',
  },
  INTER: {
    short: 'I',
    label: 'Intermediate',
    color: '#10B981',
    bg: 'bg-emerald-500/15',
    border: 'border-emerald-500/50',
    textClass: 'text-emerald-400',
  },
  WET: {
    short: 'W',
    label: 'Full Wet',
    color: '#38BDF8',
    bg: 'bg-sky-500/15',
    border: 'border-sky-500/50',
    textClass: 'text-sky-400',
  },
};

export const TRACK_STATUS_META: Record<
  TrackStatus,
  { label: string; badgeClass: string; dotClass: string }
> = {
  GREEN: {
    label: 'TRACK CLEAR',
    badgeClass: 'bg-emerald-500/15 text-emerald-400 border-emerald-500/40',
    dotClass: 'bg-emerald-400',
  },
  YELLOW: {
    label: 'YELLOW FLAG',
    badgeClass: 'bg-amber-500/15 text-amber-400 border-amber-500/40',
    dotClass: 'bg-amber-400',
  },
  VSC: {
    label: 'VIRTUAL SAFETY CAR',
    badgeClass: 'bg-amber-500/20 text-amber-300 border-amber-400/60',
    dotClass: 'bg-amber-400 animate-pulse',
  },
  SC: {
    label: 'SAFETY CAR DEPLOYED',
    badgeClass: 'bg-red-500/20 text-red-300 border-red-500/60',
    dotClass: 'bg-red-500 animate-pulse',
  },
  RED: {
    label: 'RED FLAG',
    badgeClass: 'bg-red-600/25 text-red-300 border-red-500',
    dotClass: 'bg-red-500 animate-pulse',
  },
};
