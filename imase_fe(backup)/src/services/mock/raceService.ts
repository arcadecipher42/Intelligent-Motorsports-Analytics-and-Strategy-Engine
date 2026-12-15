import type {
  LiveRaceState,
  RaceEventItem,
  RaceWeekend,
  SessionType,
  TimingTowerEntry,
  TyreCompound,
} from '../../types/motorsport';
import { catalog } from '../api/catalog';
import { driverService } from './driverService';

export const AVAILABLE_SEASONS = [2026, 2025, 2024];

export const AVAILABLE_SESSIONS: SessionType[] = ['Race', 'Sprint', 'Qualifying', 'FP3'];

const BASE_RACES: Omit<RaceWeekend, 'season'>[] = [
  {
    id: 'silverstone',
    round: 12,
    grandPrix: 'British Grand Prix',
    circuitName: 'Silverstone Circuit',
    country: 'United Kingdom',
    totalLaps: 52,
    circuitLengthKm: 5.891,
    raceDistanceKm: 306.198,
    pitLaneLossSec: 20.4,
    baseLapTimeSec: 88.65,
    abrasionLevel: 'High',
    overtakingDifficulty: 'Low',
    safetyCarBaseProb: 0.34,
  },
  {
    id: 'bahrain',
    round: 1,
    grandPrix: 'Bahrain Grand Prix',
    circuitName: 'Bahrain International Circuit',
    country: 'Bahrain',
    totalLaps: 57,
    circuitLengthKm: 5.412,
    raceDistanceKm: 308.238,
    pitLaneLossSec: 22.8,
    baseLapTimeSec: 93.4,
    abrasionLevel: 'High',
    overtakingDifficulty: 'Low',
    safetyCarBaseProb: 0.26,
  },
  {
    id: 'spa',
    round: 14,
    grandPrix: 'Belgian Grand Prix',
    circuitName: 'Circuit de Spa-Francorchamps',
    country: 'Belgium',
    totalLaps: 44,
    circuitLengthKm: 7.004,
    raceDistanceKm: 308.052,
    pitLaneLossSec: 21.6,
    baseLapTimeSec: 105.8,
    abrasionLevel: 'Medium',
    overtakingDifficulty: 'Low',
    safetyCarBaseProb: 0.42,
  },
  {
    id: 'monza',
    round: 16,
    grandPrix: 'Italian Grand Prix',
    circuitName: 'Autodromo Nazionale Monza',
    country: 'Italy',
    totalLaps: 53,
    circuitLengthKm: 5.793,
    raceDistanceKm: 306.72,
    pitLaneLossSec: 23.9,
    baseLapTimeSec: 82.1,
    abrasionLevel: 'Low',
    overtakingDifficulty: 'Low',
    safetyCarBaseProb: 0.31,
  },
  {
    id: 'suzuka',
    round: 4,
    grandPrix: 'Japanese Grand Prix',
    circuitName: 'Suzuka International Racing Course',
    country: 'Japan',
    totalLaps: 53,
    circuitLengthKm: 5.807,
    raceDistanceKm: 307.471,
    pitLaneLossSec: 22.1,
    baseLapTimeSec: 91.9,
    abrasionLevel: 'High',
    overtakingDifficulty: 'Medium',
    safetyCarBaseProb: 0.36,
  },
  {
    id: 'singapore',
    round: 18,
    grandPrix: 'Singapore Grand Prix',
    circuitName: 'Marina Bay Street Circuit',
    country: 'Singapore',
    totalLaps: 62,
    circuitLengthKm: 4.94,
    raceDistanceKm: 306.143,
    pitLaneLossSec: 27.4,
    baseLapTimeSec: 96.3,
    abrasionLevel: 'Medium',
    overtakingDifficulty: 'High',
    safetyCarBaseProb: 0.72,
  },
  {
    id: 'interlagos',
    round: 21,
    grandPrix: 'São Paulo Grand Prix',
    circuitName: 'Autódromo José Carlos Pace',
    country: 'Brazil',
    totalLaps: 71,
    circuitLengthKm: 4.309,
    raceDistanceKm: 305.879,
    pitLaneLossSec: 21.2,
    baseLapTimeSec: 72.4,
    abrasionLevel: 'Medium',
    overtakingDifficulty: 'Low',
    safetyCarBaseProb: 0.54,
  },
];

function deterministicHash(str: string): number {
  let h = 2166136261;
  for (let i = 0; i < str.length; i++) {
    h ^= str.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return Math.abs(h);
}

export const raceService = {
  getSeasons(): number[] {
    const s = catalog.seasons();
    return s && s.length ? s : AVAILABLE_SEASONS;
  },

  getSessions(): SessionType[] {
    return AVAILABLE_SESSIONS;
  },

  getRacesForSeason(season: number): RaceWeekend[] {
    const real = catalog.races(season);
    if (real && real.length) return real;
    return BASE_RACES.map((r) => ({ ...r, season }));
  },

  getRaceById(season: number, raceId: string): RaceWeekend {
    const races = this.getRacesForSeason(season);
    return races.find((r) => r.id === raceId) ?? races[0];
  },

  createInitialLiveState(season: number, raceId: string, session: SessionType): LiveRaceState {
    const race = this.getRaceById(season, raceId);
    const seed = deterministicHash(`${season}-${raceId}-${session}`);
    const currentLap = session === 'Race' ? Math.max(14, Math.min(race.totalLaps - 14, Math.round(race.totalLaps * 0.42))) : session === 'Sprint' ? 11 : 1;
    const totalLaps = session === 'Sprint' ? Math.max(17, Math.round(race.totalLaps * 0.34)) : race.totalLaps;

    const compoundsPool: TyreCompound[] = ['MEDIUM', 'MEDIUM', 'SOFT', 'MEDIUM', 'HARD', 'MEDIUM', 'SOFT', 'HARD', 'MEDIUM', 'HARD', 'MEDIUM', 'SOFT'];

    // Build deterministically ordered standings with realistic intervals
    const orderedDrivers = [...driverService.getDrivers()].sort((a, b) => {
      const scoreA = a.skillOffsetSec + ((deterministicHash(a.id + seed) % 100) - 50) * 0.004;
      const scoreB = b.skillOffsetSec + ((deterministicHash(b.id + seed) % 100) - 50) * 0.004;
      return scoreA - scoreB;
    });

    let cumulativeGap = 0;
    const standings: TimingTowerEntry[] = orderedDrivers.map((drv, idx) => {
      const interval = idx === 0 ? 0 : 0.75 + ((deterministicHash(drv.code + seed + idx) % 240) / 100);
      cumulativeGap += interval;
      const compound = compoundsPool[idx % compoundsPool.length];
      const alreadyPitted = idx === 2 || idx === 6 || idx === 9;
      const pitStops = session === 'Race' && alreadyPitted ? 1 : 0;
      const tyreAge = alreadyPitted ? 5 + (idx % 4) : currentLap;
      const baseLap = race.baseLapTimeSec + drv.skillOffsetSec + tyreAge * (compound === 'SOFT' ? 0.085 : compound === 'MEDIUM' ? 0.055 : 0.032);
      const s1 = Number((baseLap * 0.31).toFixed(3));
      const s2 = Number((baseLap * 0.39).toFixed(3));
      const s3 = Number((baseLap - s1 - s2).toFixed(3));

      const startPos = ((idx + (seed % 3)) % orderedDrivers.length) + 1;

      return {
        position: idx + 1,
        startPosition: startPos,
        driverId: drv.id,
        code: drv.code,
        name: drv.name,
        team: drv.team,
        teamColor: drv.teamColor,
        gapToLeaderSec: idx === 0 ? 0 : Number(cumulativeGap.toFixed(3)),
        intervalAheadSec: idx === 0 ? 0 : Number(interval.toFixed(3)),
        lastLapSec: Number(baseLap.toFixed(3)),
        bestLapSec: Number((race.baseLapTimeSec + drv.skillOffsetSec - 0.35).toFixed(3)),
        sector1Sec: s1,
        sector2Sec: s2,
        sector3Sec: s3,
        compound,
        tyreAge,
        pitStops,
        inPit: false,
        stints: alreadyPitted
          ? [
              {
                stintNumber: 1,
                compound: 'SOFT',
                startLap: 1,
                endLap: currentLap - tyreAge,
                laps: currentLap - tyreAge,
                avgLapSec: Number((race.baseLapTimeSec + 0.4).toFixed(3)),
                degradationPerLapSec: 0.082,
              },
              {
                stintNumber: 2,
                compound,
                startLap: currentLap - tyreAge + 1,
                endLap: currentLap,
                laps: tyreAge,
                avgLapSec: Number(baseLap.toFixed(3)),
                degradationPerLapSec: compound === 'HARD' ? 0.031 : 0.052,
              },
            ]
          : [
              {
                stintNumber: 1,
                compound,
                startLap: 1,
                endLap: currentLap,
                laps: currentLap,
                avgLapSec: Number((baseLap - 0.25).toFixed(3)),
                degradationPerLapSec: compound === 'SOFT' ? 0.084 : compound === 'MEDIUM' ? 0.054 : 0.032,
              },
            ],
      };
    });

    const events: RaceEventItem[] = [
      {
        id: 'ev-1',
        lap: 1,
        timestamp: '14:03:12',
        type: 'TRACK_STATUS',
        severity: 'info',
        title: 'Lights Out & Clean Start',
        detail: `${orderedDrivers[0].code} leads through Turn 1; clean getaway across the grid.`,
      },
      {
        id: 'ev-2',
        lap: Math.max(4, currentLap - 11),
        timestamp: '14:15:40',
        type: 'OVERTAKE',
        severity: 'positive',
        title: `${orderedDrivers[1].code} clears ${orderedDrivers[3].code} into braking zone`,
        detail: `DRS-assisted pass on main straight (+0.41s exit delta).`,
        driverCode: orderedDrivers[1].code,
      },
      {
        id: 'ev-3',
        lap: Math.max(7, currentLap - 6),
        timestamp: '14:24:08',
        type: 'PIT',
        severity: 'info',
        title: `${orderedDrivers[2].code} boxes for undercut attempt`,
        detail: `2.38s stationary stop. Fitted fresh ${standings[2]?.compound ?? 'HARD'} set.`,
        driverCode: orderedDrivers[2].code,
      },
      {
        id: 'ev-4',
        lap: Math.max(9, currentLap - 3),
        timestamp: '14:31:55',
        type: 'FASTEST_LAP',
        severity: 'positive',
        title: `Purple Lap — ${orderedDrivers[0].code}`,
        detail: `Clocked personal & session best in clean air on Lap ${Math.max(9, currentLap - 3)}.`,
        driverCode: orderedDrivers[0].code,
      },
      {
        id: 'ev-5',
        lap: currentLap,
        timestamp: '14:37:19',
        type: 'WEATHER',
        severity: 'warning',
        title: 'Track Temperature Evolution',
        detail: `Track surface at ${(33 + (seed % 9)).toFixed(1)}°C; front-left thermal deg rising for early starters.`,
      },
    ];

    return {
      raceId,
      season,
      session,
      currentLap,
      totalLaps,
      trackStatus: 'GREEN',
      airTempC: 21 + (seed % 6),
      trackTempC: 33 + (seed % 9),
      humidityPct: 48 + (seed % 22),
      rainProbabilityPct: raceId === 'silverstone' || raceId === 'spa' ? 28 : 8,
      safetyCarProbabilityPct: Math.round(race.safetyCarBaseProb * 100),
      standings,
      events,
      lastUpdatedLabel: 'Initialized (Demo Snapshot)',
      isSimulatedDemo: true,
    };
  },
};
