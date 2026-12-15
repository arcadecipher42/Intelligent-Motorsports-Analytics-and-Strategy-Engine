import type {
  CounterfactualResult,
  LiveRaceState,
  RaceEventItem,
  ReplayLapSnapshot,
  TrackStatus,
  TyreCompound,
} from '../../types/motorsport';
import { raceService } from './raceService';

export const simulationService = {
  advanceLiveRaceTick(prev: LiveRaceState): LiveRaceState {
    if (prev.currentLap >= prev.totalLaps) {
      return {
        ...prev,
        lastUpdatedLabel: 'Checkered Flag (Demo Complete)',
      };
    }

    const race = raceService.getRaceById(prev.season, prev.raceId);
    const nextLap = prev.currentLap + 1;

    // Occasionally transition track status realistically
    let nextStatus: TrackStatus = prev.trackStatus;
    const roll = Math.random();
    if (prev.trackStatus === 'GREEN') {
      if (roll < 0.06) nextStatus = 'VSC';
      else if (roll < 0.1) nextStatus = 'SC';
      else if (roll < 0.16) nextStatus = 'YELLOW';
    } else if (prev.trackStatus === 'YELLOW') {
      nextStatus = roll < 0.65 ? 'GREEN' : 'VSC';
    } else if (prev.trackStatus === 'VSC' || prev.trackStatus === 'SC') {
      if (roll < 0.42) nextStatus = 'GREEN';
    }

    const newEvents: RaceEventItem[] = [];
    const nowTime = new Date().toTimeString().slice(0, 8);

    if (nextStatus !== prev.trackStatus) {
      newEvents.push({
        id: `sim-ev-${nextLap}-${Date.now()}`,
        lap: nextLap,
        timestamp: nowTime,
        type: nextStatus === 'SC' ? 'SC' : nextStatus === 'VSC' ? 'VSC' : 'TRACK_STATUS',
        severity: nextStatus === 'SC' ? 'critical' : nextStatus === 'GREEN' ? 'positive' : 'warning',
        title:
          nextStatus === 'GREEN'
            ? 'Green Flag — Racing Resumes'
            : nextStatus === 'SC'
            ? 'Safety Car Deployed (Simulated)'
            : nextStatus === 'VSC'
            ? 'Virtual Safety Car Active (Simulated)'
            : 'Local Yellow Flag Sector 2',
        detail: `Simulated race control transition on Lap ${nextLap}/${prev.totalLaps}.`,
      });
    }

    // Update each car's lap time, tyre age, and occasional pit stop
    const updatedCars = prev.standings.map((car) => {
      const paceFactor = nextStatus === 'SC' ? 1.32 : nextStatus === 'VSC' ? 1.24 : 1.0;
      const degPenalty = car.tyreAge * (car.compound === 'SOFT' ? 0.08 : car.compound === 'MEDIUM' ? 0.05 : 0.03);
      const jitter = (Math.random() - 0.48) * 0.42;

      const shouldPit =
        nextLap < prev.totalLaps - 3 &&
        ((car.compound === 'SOFT' && car.tyreAge >= 17 && Math.random() < 0.45) ||
          (car.compound === 'MEDIUM' && car.tyreAge >= 25 && Math.random() < 0.35) ||
          ((nextStatus === 'SC' || nextStatus === 'VSC') && car.tyreAge >= 13 && Math.random() < 0.4));

      if (shouldPit) {
        const nextComp: TyreCompound = car.compound === 'HARD' ? 'MEDIUM' : 'HARD';
        const pitLoss = nextStatus === 'SC' ? race.pitLaneLossSec * 0.52 : nextStatus === 'VSC' ? race.pitLaneLossSec * 0.65 : race.pitLaneLossSec;
        const lapSec = Number((race.baseLapTimeSec * paceFactor + pitLoss + jitter).toFixed(3));

        newEvents.push({
          id: `sim-pit-${car.code}-${nextLap}`,
          lap: nextLap,
          timestamp: nowTime,
          type: 'PIT',
          severity: 'info',
          title: `${car.code} pits for ${nextComp}`,
          detail: `Simulated pit stop on Lap ${nextLap} (~${pitLoss.toFixed(1)}s pit-lane delta).`,
          driverCode: car.code,
        });

        return {
          ...car,
          compound: nextComp,
          tyreAge: 1,
          pitStops: car.pitStops + 1,
          inPit: true,
          lastLapSec: lapSec,
          cumulativeDelta: car.gapToLeaderSec + lapSec,
        };
      }

      const lapSec = Number(
        ((race.baseLapTimeSec + (car.position - 1) * 0.04 + degPenalty + jitter) * paceFactor).toFixed(3)
      );
      const bestLapSec = nextStatus === 'GREEN' && lapSec < car.bestLapSec ? lapSec : car.bestLapSec;
      const s1 = Number((lapSec * 0.31).toFixed(3));
      const s2 = Number((lapSec * 0.39).toFixed(3));
      const s3 = Number((lapSec - s1 - s2).toFixed(3));

      return {
        ...car,
        tyreAge: car.tyreAge + 1,
        inPit: false,
        lastLapSec: lapSec,
        bestLapSec,
        sector1Sec: s1,
        sector2Sec: s2,
        sector3Sec: s3,
        cumulativeDelta: car.gapToLeaderSec + lapSec,
      };
    });

    // Re-sort by cumulative progress; compress gaps if SC
    updatedCars.sort((a, b) => a.cumulativeDelta - b.cumulativeDelta);
    const leaderCum = updatedCars[0].cumulativeDelta;

    const newStandings = updatedCars.map((car, idx) => {
      const prevPos = car.position;
      const newPos = idx + 1;
      if (newPos < prevPos && !car.inPit && prev.trackStatus === 'GREEN') {
        newEvents.push({
          id: `sim-pass-${car.code}-${nextLap}`,
          lap: nextLap,
          timestamp: nowTime,
          type: 'OVERTAKE',
          severity: 'positive',
          title: `${car.code} moves up to P${newPos}`,
          detail: `Gained ${prevPos - newPos} position(s) on Lap ${nextLap}.`,
          driverCode: car.code,
        });
      }

      const rawGap = idx === 0 ? 0 : Math.max(0.25, car.cumulativeDelta - leaderCum);
      const compressedGap = nextStatus === 'SC' ? Math.min(rawGap, idx * 0.65) : rawGap;
      const prevCarGap = idx === 0 ? 0 : Math.max(0.25, updatedCars[idx - 1].cumulativeDelta - leaderCum);
      const prevCompressed = nextStatus === 'SC' ? Math.min(prevCarGap, (idx - 1) * 0.65) : prevCarGap;

      const { cumulativeDelta: _, ...rest } = car;
      void _;
      return {
        ...rest,
        position: newPos,
        gapToLeaderSec: Number(compressedGap.toFixed(3)),
        intervalAheadSec: idx === 0 ? 0 : Number(Math.max(0.18, compressedGap - prevCompressed).toFixed(3)),
      };
    });

    const scProb =
      nextStatus === 'SC'
        ? 95
        : nextStatus === 'VSC'
        ? 72
        : Math.max(12, Math.min(82, prev.safetyCarProbabilityPct + Math.round((Math.random() - 0.5) * 8)));

    return {
      ...prev,
      currentLap: nextLap,
      trackStatus: nextStatus,
      safetyCarProbabilityPct: scProb,
      standings: newStandings,
      events: [...newEvents, ...prev.events].slice(0, 24),
      lastUpdatedLabel: `Simulated Tick @ ${nowTime}`,
      isSimulatedDemo: true,
    };
  },

  buildReplayTimeline(season: number, raceId: string): ReplayLapSnapshot[] {
    const race = raceService.getRaceById(season, raceId);
    const baseState = raceService.createInitialLiveState(season, raceId, 'Race');
    const totalLaps = race.totalLaps;
    const snapshots: ReplayLapSnapshot[] = [];

    // Deterministic scripted pit windows and SC window for historical demo replay
    const scStart = Math.round(totalLaps * 0.54);
    const scEnd = scStart + 3;

    let cars = baseState.standings.map((c, idx) => ({
      ...c,
      position: c.startPosition,
      tyreAge: 1,
      pitStops: 0,
      compound: (idx % 3 === 0 ? 'SOFT' : 'MEDIUM') as TyreCompound,
      totalElapsedSec: idx * 0.45,
      lastLapSec: race.baseLapTimeSec,
    }));

    cars.sort((a, b) => a.totalElapsedSec - b.totalElapsedSec);
    const eventsHistory: RaceEventItem[] = [];

    for (let lap = 1; lap <= totalLaps; lap++) {
      const trackStatus: TrackStatus = lap >= scStart && lap <= scEnd ? 'SC' : 'GREEN';
      if (lap === scStart) {
        eventsHistory.unshift({
          id: `rep-sc-${lap}`,
          lap,
          timestamp: `Lap ${lap}`,
          type: 'SC',
          severity: 'critical',
          title: 'Safety Car Deployed (Demo Replay)',
          detail: `Incident in Turn 9 prompts Safety Car until Lap ${scEnd}.`,
        });
      } else if (lap === scEnd + 1) {
        eventsHistory.unshift({
          id: `rep-grn-${lap}`,
          lap,
          timestamp: `Lap ${lap}`,
          type: 'TRACK_STATUS',
          severity: 'positive',
          title: 'Green Flag Restart',
          detail: 'Safety Car enters pit lane; racing resumes.',
        });
      }

      cars = cars.map((car, idx) => {
        const plannedPit = car.compound === 'SOFT' ? 16 + (idx % 4) : 24 + (idx % 5);
        const isScPit = lap === scStart + 1 && car.pitStops === 0 && idx % 2 === 0;
        const boxesThisLap = (lap === plannedPit && car.pitStops === 0) || isScPit;

        let lapTime = race.baseLapTimeSec + (idx - 5) * 0.045 - lap * 0.028 + car.tyreAge * (car.compound === 'SOFT' ? 0.075 : 0.045);
        if (trackStatus === 'SC') lapTime *= 1.3;

        if (boxesThisLap) {
          const nextComp: TyreCompound = car.compound === 'SOFT' ? 'HARD' : 'MEDIUM';
          const pitLoss = trackStatus === 'SC' ? race.pitLaneLossSec * 0.52 : race.pitLaneLossSec;
          lapTime += pitLoss;
          eventsHistory.unshift({
            id: `rep-pit-${car.code}-${lap}`,
            lap,
            timestamp: `Lap ${lap}`,
            type: 'PIT',
            severity: 'info',
            title: `${car.code} boxed for ${nextComp}`,
            detail: `Pit-lane delta +${pitLoss.toFixed(1)}s on Lap ${lap}.`,
            driverCode: car.code,
          });
          return {
            ...car,
            compound: nextComp,
            tyreAge: 1,
            pitStops: car.pitStops + 1,
            inPit: true,
            lastLapSec: Number(lapTime.toFixed(3)),
            totalElapsedSec: car.totalElapsedSec + lapTime,
          };
        }

        return {
          ...car,
          tyreAge: car.tyreAge + 1,
          inPit: false,
          lastLapSec: Number(lapTime.toFixed(3)),
          totalElapsedSec: car.totalElapsedSec + lapTime,
        };
      });

      cars.sort((a, b) => a.totalElapsedSec - b.totalElapsedSec);
      const leaderTime = cars[0].totalElapsedSec;

      const standings = cars.map((c, idx) => {
        const gap = idx === 0 ? 0 : trackStatus === 'SC' ? Math.min(c.totalElapsedSec - leaderTime, idx * 0.65) : c.totalElapsedSec - leaderTime;
        const prevGap = idx === 0 ? 0 : trackStatus === 'SC' ? Math.min(cars[idx - 1].totalElapsedSec - leaderTime, (idx - 1) * 0.65) : cars[idx - 1].totalElapsedSec - leaderTime;
        return {
          ...c,
          position: idx + 1,
          gapToLeaderSec: Number(gap.toFixed(3)),
          intervalAheadSec: idx === 0 ? 0 : Number(Math.max(0.15, gap - prevGap).toFixed(3)),
        };
      });

      snapshots.push({
        lap,
        trackStatus,
        standings,
        events: eventsHistory.slice(0, 14),
      });
    }

    return snapshots;
  },

  simulateCounterfactualStrategy(
    season: number,
    raceId: string,
    driverId: string,
    snapshots: ReplayLapSnapshot[],
    hypotheticalPitLap: number,
    hypotheticalCompound: TyreCompound
  ): CounterfactualResult {
    const race = raceService.getRaceById(season, raceId);
    const totalLaps = snapshots.length;
    const scStart = Math.round(totalLaps * 0.54);
    const scEnd = scStart + 3;

    const baselineFinal = snapshots[totalLaps - 1]?.standings.find((s) => s.driverId === driverId);
    const baselineFinishPos = baselineFinal?.position ?? 5;

    // Reconstruct baseline cumulative time for selected driver
    let baselineTotal = 0;
    let simulatedTotal = 0;
    let simComp: TyreCompound = snapshots[0]?.standings.find((s) => s.driverId === driverId)?.compound ?? 'MEDIUM';
    let simAge = 1;

    const lapByLapPosition: CounterfactualResult['lapByLapPosition'] = [];

    for (let i = 0; i < totalLaps; i++) {
      const snap = snapshots[i];
      const lap = snap.lap;
      const baseRow = snap.standings.find((s) => s.driverId === driverId);
      const basePos = baseRow?.position ?? baselineFinishPos;
      const baseLapTime = baseRow?.lastLapSec ?? race.baseLapTimeSec;
      baselineTotal += baseLapTime;

      const isSc = lap >= scStart && lap <= scEnd;
      const degSlope = simComp === 'SOFT' ? 0.085 : simComp === 'MEDIUM' ? 0.05 : 0.03;
      const compOffset = simComp === 'SOFT' ? -0.58 : simComp === 'MEDIUM' ? -0.1 : 0.35;
      let simLapTime = race.baseLapTimeSec + compOffset - lap * 0.028 + simAge * degSlope;
      if (isSc) simLapTime *= 1.3;

      if (lap === hypotheticalPitLap) {
        const pitLoss = isSc ? race.pitLaneLossSec * 0.52 : race.pitLaneLossSec;
        simLapTime += pitLoss;
        simComp = hypotheticalCompound;
        simAge = 1;
      } else {
        simAge++;
      }

      simulatedTotal += simLapTime;
      const cumDelta = simulatedTotal - baselineTotal;
      const posShift = Math.round(cumDelta / 3.8);
      const simulatedPos = Math.max(1, Math.min(12, basePos + posShift));

      lapByLapPosition.push({
        lap,
        baselinePos: basePos,
        simulatedPos,
      });
    }

    const timeDeltaSec = Number((simulatedTotal - baselineTotal).toFixed(2));
    const simulatedFinishPos = lapByLapPosition[lapByLapPosition.length - 1]?.simulatedPos ?? baselineFinishPos;
    const posDiff = baselineFinishPos - simulatedFinishPos;

    const summary =
      timeDeltaSec < -0.5
        ? `Boxing on Lap ${hypotheticalPitLap} for ${hypotheticalCompound} saves ${Math.abs(timeDeltaSec).toFixed(2)}s vs baseline (${posDiff > 0 ? `gains +${posDiff} pos` : 'holds position'}).`
        : timeDeltaSec > 0.5
        ? `Boxing on Lap ${hypotheticalPitLap} for ${hypotheticalCompound} loses +${timeDeltaSec.toFixed(2)}s vs baseline (${posDiff < 0 ? `drops ${Math.abs(posDiff)} pos` : 'holds position'}).`
        : `Hypothetical Lap ${hypotheticalPitLap} (${hypotheticalCompound}) yields near-neutral race time (${timeDeltaSec >= 0 ? '+' : ''}${timeDeltaSec.toFixed(2)}s).`;

    return {
      baselineFinishPos,
      simulatedFinishPos,
      baselineTotalTimeSec: Number(baselineTotal.toFixed(2)),
      simulatedTotalTimeSec: Number(simulatedTotal.toFixed(2)),
      timeDeltaSec,
      lapByLapPosition,
      summary,
    };
  },
};
