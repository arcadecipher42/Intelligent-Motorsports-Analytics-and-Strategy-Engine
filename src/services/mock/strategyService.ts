import type {
  StrategyAlternative,
  StrategyEvaluationResult,
  StrategyRisk,
  StrategySimulationInput,
  StrategyStatusBadge,
  StrategyTimelineStint,
  TyreCompound,
} from '../../types/motorsport';
import { driverService } from './driverService';
import { raceService } from './raceService';

const COMPOUND_PACE_OFFSET: Record<TyreCompound, number> = {
  SOFT: -0.68,
  MEDIUM: -0.15,
  HARD: 0.34,
  INTER: 4.5,
  WET: 8.8,
};

const COMPOUND_DEG_PER_LAP: Record<TyreCompound, number> = {
  SOFT: 0.092,
  MEDIUM: 0.054,
  HARD: 0.032,
  INTER: 0.048,
  WET: 0.055,
};

const COMPOUND_CLIFF_AGE: Record<TyreCompound, number> = {
  SOFT: 17,
  MEDIUM: 27,
  HARD: 40,
  INTER: 30,
  WET: 34,
};

function computeStintLapTime(
  baseLapTimeSec: number,
  driverOffset: number,
  tyreMgmt: number,
  abrasionMult: number,
  compound: TyreCompound,
  age: number,
  raceLap: number
): number {
  const fuelBurnGain = -raceLap * 0.035;
  const degSlope = COMPOUND_DEG_PER_LAP[compound] * tyreMgmt * abrasionMult;
  const cliffAge = COMPOUND_CLIFF_AGE[compound] / abrasionMult;
  const cliffPenalty = age > cliffAge ? Math.pow(age - cliffAge, 1.5) * 0.145 : 0;
  return baseLapTimeSec + driverOffset + COMPOUND_PACE_OFFSET[compound] + fuelBurnGain + age * degSlope + cliffPenalty;
}

function simulateRemainingRaceTime(
  baseLapTimeSec: number,
  driverOffset: number,
  tyreMgmt: number,
  abrasionMult: number,
  currentLap: number,
  totalLaps: number,
  startCompound: TyreCompound,
  startAge: number,
  pitLaps: number[],
  compoundsAfterPit: TyreCompound[],
  effectivePitLossSec: number
): number {
  let totalSec = 0;
  let activeCompound = startCompound;
  let activeAge = startAge;
  let pitIdx = 0;

  for (let lap = currentLap + 1; lap <= totalLaps; lap++) {
    if (pitIdx < pitLaps.length && lap === pitLaps[pitIdx]) {
      totalSec += effectivePitLossSec;
      activeCompound = compoundsAfterPit[pitIdx] ?? 'HARD';
      activeAge = 1;
      pitIdx++;
    } else {
      activeAge++;
    }

    totalSec += computeStintLapTime(
      baseLapTimeSec,
      driverOffset,
      tyreMgmt,
      abrasionMult,
      activeCompound,
      activeAge,
      lap
    );
  }
  return Number(totalSec.toFixed(2));
}

export const strategyService = {
  evaluateStrategy(input: StrategySimulationInput): StrategyEvaluationResult {
    const race = raceService.getRaceById(2025, input.raceId);
    const driver = driverService.getDriverById(input.driverId);
    const allDrivers = driverService.getDrivers();
    const abrasionMult = race.abrasionLevel === 'High' ? 1.15 : race.abrasionLevel === 'Medium' ? 1.0 : 0.85;

    // Effective pit loss drops dramatically under VSC (~35% discount) and SC (~48% discount)
    const pitLossMultiplier =
      input.safetyCarScenario === 'SC' ? 0.52 : input.safetyCarScenario === 'VSC' ? 0.65 : 1.0;
    const effectivePitLoss = Number((input.pitLaneLossSec * pitLossMultiplier).toFixed(2));

    const remainingLaps = Math.max(1, input.totalLaps - input.currentLap);
    const minCandidateLap = Math.min(input.totalLaps - 2, input.currentLap + 1);
    const maxCandidateLap = Math.max(minCandidateLap, input.totalLaps - 3);

    // Search optimal 1-stop pit lap from remaining race horizon
    let optimalPitLap = Math.min(maxCandidateLap, Math.max(minCandidateLap, input.plannedPitLap));
    let bestTimeSec = Number.POSITIVE_INFINITY;

    for (let candLap = minCandidateLap; candLap <= maxCandidateLap; candLap++) {
      const t = simulateRemainingRaceTime(
        race.baseLapTimeSec,
        driver.skillOffsetSec,
        driver.tyreManagementFactor,
        abrasionMult,
        input.currentLap,
        input.totalLaps,
        input.currentCompound,
        input.tyreAge,
        [candLap],
        [input.targetNextCompound],
        candLap <= input.currentLap + 2 ? effectivePitLoss : input.pitLaneLossSec
      );
      if (t < bestTimeSec) {
        bestTimeSec = t;
        optimalPitLap = candLap;
      }
    }

    // Window spans optimal +/- 2 laps bounded by race horizon
    const recommendedWindowStart = Math.max(input.currentLap + 1, optimalPitLap - 2);
    const recommendedWindowEnd = Math.min(input.totalLaps - 2, optimalPitLap + 2);

    const currentDegPerLapSec = Number(
      (COMPOUND_DEG_PER_LAP[input.currentCompound] * driver.tyreManagementFactor * abrasionMult).toFixed(3)
    );

    const cliffAge = COMPOUND_CLIFF_AGE[input.currentCompound] / abrasionMult;
    const lapsToCliff = cliffAge - input.tyreAge;

    let statusBadge: StrategyStatusBadge = 'MONITOR';
    if (input.safetyCarScenario !== 'NONE' && remainingLaps > 6) {
      statusBadge = 'SC OPPORTUNITY';
    } else if (optimalPitLap <= input.currentLap + 1 || lapsToCliff <= 1.5) {
      statusBadge = 'BOX THIS LAP';
    } else if (optimalPitLap - input.currentLap > 6) {
      statusBadge = 'EXTEND STINT';
    } else if (remainingLaps <= 4) {
      statusBadge = 'HOLD';
    }

    let strategyRisk: StrategyRisk = 'LOW';
    if (lapsToCliff < 2 || input.gapBehindSec < effectivePitLoss * 0.12) {
      strategyRisk = 'HIGH';
    } else if (input.safetyCarScenario !== 'NONE' || input.gapAheadSec < 2.2) {
      strategyRisk = 'MEDIUM';
    }

    // Future 5-lap average on user's planned pit lap
    let future5Sum = 0;
    let simAge = input.tyreAge;
    let simComp = input.currentCompound;
    for (let i = 1; i <= 5; i++) {
      const lap = Math.min(input.totalLaps, input.currentLap + i);
      if (lap === input.plannedPitLap) {
        simComp = input.targetNextCompound;
        simAge = 1;
      } else {
        simAge++;
      }
      future5Sum += computeStintLapTime(
        race.baseLapTimeSec,
        driver.skillOffsetSec,
        driver.tyreManagementFactor,
        abrasionMult,
        simComp,
        simAge,
        lap
      );
    }
    const estimatedFuture5LapAvgSec = Number((future5Sum / 5).toFixed(3));

    // Build Strategy Alternatives (Early, Standard, Delayed, 1-Stop, 2-Stop, Undercut, Overcut)
    const earlyLap = Math.max(input.currentLap + 1, optimalPitLap - 3);
    const standardLap = optimalPitLap;
    const delayedLap = Math.min(input.totalLaps - 2, optimalPitLap + 4);
    const twoStopLap1 = Math.max(input.currentLap + 1, Math.min(input.totalLaps - 12, input.currentLap + 2));
    const twoStopLap2 = Math.min(input.totalLaps - 5, twoStopLap1 + Math.max(8, Math.round(remainingLaps * 0.45)));

    const evalOption = (pitLaps: number[], comps: TyreCompound[], useEffectiveOnFirst: boolean) =>
      simulateRemainingRaceTime(
        race.baseLapTimeSec,
        driver.skillOffsetSec,
        driver.tyreManagementFactor,
        abrasionMult,
        input.currentLap,
        input.totalLaps,
        input.currentCompound,
        input.tyreAge,
        pitLaps,
        comps,
        useEffectiveOnFirst ? effectivePitLoss : input.pitLaneLossSec
      );

    const rawAlts: Omit<StrategyAlternative, 'deltaToOptimalSec' | 'projectedFinishPos'>[] = [
      {
        id: 'standard',
        name: `Standard Optimal (${input.currentCompound[0]}→${input.targetNextCompound[0]})`,
        category: 'Standard',
        pitLaps: [standardLap],
        compounds: [input.targetNextCompound],
        estimatedRemainingRaceTimeSec: evalOption([standardLap], [input.targetNextCompound], standardLap <= input.currentLap + 2),
        risk: 'LOW',
        summary: `Targets Lap ${standardLap} crossover where fresh ${input.targetNextCompound} pace offsets ${effectivePitLoss}s pit loss.`,
      },
      {
        id: 'early',
        name: `Early Stop / Aggressive (${input.currentCompound[0]}→${input.targetNextCompound[0]})`,
        category: 'Early',
        pitLaps: [earlyLap],
        compounds: [input.targetNextCompound],
        estimatedRemainingRaceTimeSec: evalOption([earlyLap], [input.targetNextCompound], earlyLap <= input.currentLap + 2),
        risk: 'MEDIUM',
        summary: `Protects against undercut from cars behind; increases late-stint thermal load by ${standardLap - earlyLap} laps.`,
      },
      {
        id: 'delayed',
        name: `Delayed Extension (${input.currentCompound[0]}→MEDIUM)`,
        category: 'Delayed',
        pitLaps: [delayedLap],
        compounds: ['MEDIUM'],
        estimatedRemainingRaceTimeSec: evalOption([delayedLap], ['MEDIUM'], false),
        risk: lapsToCliff < 5 ? 'HIGH' : 'MEDIUM',
        summary: `Extends current ${input.currentCompound} stint to Lap ${delayedLap} to wait for Safety Car or switch to fresher Mediums.`,
      },
      {
        id: 'one-stop',
        name: `Conservative One-Stop (${input.currentCompound[0]}→HARD)`,
        category: 'One-Stop',
        pitLaps: [Math.min(input.totalLaps - 3, standardLap + 1)],
        compounds: ['HARD'],
        estimatedRemainingRaceTimeSec: evalOption([Math.min(input.totalLaps - 3, standardLap + 1)], ['HARD'], false),
        risk: 'LOW',
        summary: `Minimizes pit-lane exposure (${input.pitLaneLossSec.toFixed(1)}s) with durable Hard compound to the flag.`,
      },
      {
        id: 'two-stop',
        name: `Attack Two-Stop (${input.currentCompound[0]}→M→S)`,
        category: 'Two-Stop',
        pitLaps: remainingLaps > 14 ? [twoStopLap1, twoStopLap2] : [earlyLap, Math.min(input.totalLaps - 2, earlyLap + 6)],
        compounds: ['MEDIUM', 'SOFT'],
        estimatedRemainingRaceTimeSec: evalOption(
          remainingLaps > 14 ? [twoStopLap1, twoStopLap2] : [earlyLap, Math.min(input.totalLaps - 2, earlyLap + 6)],
          ['MEDIUM', 'SOFT'],
          true
        ),
        risk: 'HIGH',
        summary: `Two high-grip stints; requires overtaking ${race.overtakingDifficulty === 'High' ? 'in heavy traffic (difficult)' : 'on track (~1.1s/lap pace advantage)'}.`,
      },
      {
        id: 'undercut',
        name: `Immediate Undercut (Lap ${input.currentLap + 1})`,
        category: 'Undercut',
        pitLaps: [input.currentLap + 1],
        compounds: [input.targetNextCompound],
        estimatedRemainingRaceTimeSec: evalOption([input.currentLap + 1], [input.targetNextCompound], true),
        risk: 'MEDIUM',
        summary: `Boxes next lap into clean air to exploit fresh tyre warm-up against car ahead (+${input.gapAheadSec.toFixed(2)}s gap).`,
      },
      {
        id: 'overcut',
        name: `Clean-Air Overcut (Lap ${Math.min(input.totalLaps - 2, input.currentLap + 4)})`,
        category: 'Overcut',
        pitLaps: [Math.min(input.totalLaps - 2, input.currentLap + 4)],
        compounds: [input.targetNextCompound],
        estimatedRemainingRaceTimeSec: evalOption([Math.min(input.totalLaps - 2, input.currentLap + 4)], [input.targetNextCompound], false),
        risk: lapsToCliff < 4 ? 'HIGH' : 'MEDIUM',
        summary: `Stays out in clean air while rivals hit traffic after pitting; relies on stable ${input.currentCompound} core temps.`,
      },
    ];

    const minAltTime = Math.min(...rawAlts.map((a) => a.estimatedRemainingRaceTimeSec));
    const alternatives: StrategyAlternative[] = rawAlts
      .map((alt) => {
        const delta = Number((alt.estimatedRemainingRaceTimeSec - minAltTime).toFixed(2));
        const posShift = delta < 0.8 ? -1 : delta > 6.5 ? 2 : delta > 3.0 ? 1 : 0;
        const projectedFinishPos = Math.max(1, Math.min(12, input.currentPosition + posShift));
        return {
          ...alt,
          deltaToOptimalSec: delta,
          projectedFinishPos,
        };
      })
      .sort((a, b) => a.deltaToOptimalSec - b.deltaToOptimalSec);

    // Undercut vs Overcut dedicated competitor math
    const aheadDriver = allDrivers[Math.max(0, input.currentPosition - 2)] ?? allDrivers[0];
    const behindDriver = allDrivers[Math.min(allDrivers.length - 1, input.currentPosition)] ?? allDrivers[1];

    const freshOutLapAdvantage =
      (COMPOUND_PACE_OFFSET[input.currentCompound] + input.tyreAge * currentDegPerLapSec) -
      (COMPOUND_PACE_OFFSET[input.targetNextCompound] + 1 * COMPOUND_DEG_PER_LAP[input.targetNextCompound]);
    const undercutGain2Laps = Number((freshOutLapAdvantage * 1.85 - input.gapAheadSec * 0.65).toFixed(2));
    const undercutSuccessPct = Math.round(Math.max(12, Math.min(92, 55 + undercutGain2Laps * 14)));

    const overcutGain = Number(
      ((input.competitorTyreAge - input.tyreAge) * 0.04 + (input.safetyCarScenario !== 'NONE' ? 3.2 : -0.45) + (lapsToCliff > 5 ? 0.65 : -1.1)).toFixed(2)
    );
    const overcutSuccessPct = Math.round(Math.max(10, Math.min(88, 46 + overcutGain * 12)));

    // Future lap-by-lap pace curves (next 12 laps)
    const futurePaceCurve: StrategyEvaluationResult['futurePaceCurve'] = [];
    const horizon = Math.min(14, remainingLaps);
    let stayAge = input.tyreAge;
    let optAge = input.tyreAge;
    let optComp = input.currentCompound;
    let userAge = input.tyreAge;
    let userComp = input.currentCompound;

    for (let i = 1; i <= horizon; i++) {
      const lap = input.currentLap + i;
      stayAge++;
      if (lap === optimalPitLap) {
        optComp = input.targetNextCompound;
        optAge = 1;
      } else {
        optAge++;
      }

      if (lap === input.plannedPitLap) {
        userComp = input.targetNextCompound;
        userAge = 1;
      } else {
        userAge++;
      }

      const stayOutSec = Number(
        computeStintLapTime(race.baseLapTimeSec, driver.skillOffsetSec, driver.tyreManagementFactor, abrasionMult, input.currentCompound, stayAge, lap).toFixed(3)
      );
      const pitOptimalSec = Number(
        (
          computeStintLapTime(race.baseLapTimeSec, driver.skillOffsetSec, driver.tyreManagementFactor, abrasionMult, optComp, optAge, lap) +
          (lap === optimalPitLap ? effectivePitLoss * 0.15 : 0)
        ).toFixed(3)
      );
      const userPlannedSec = Number(
        (
          computeStintLapTime(race.baseLapTimeSec, driver.skillOffsetSec, driver.tyreManagementFactor, abrasionMult, userComp, userAge, lap) +
          (lap === input.plannedPitLap ? effectivePitLoss * 0.15 : 0)
        ).toFixed(3)
      );

      futurePaceCurve.push({ lap, stayOutSec, pitOptimalSec, userPlannedSec });
    }

    // Stint progression timeline
    const stintStart = Math.max(1, input.currentLap - input.tyreAge + 1);
    const stintPlan: StrategyTimelineStint[] = [];
    if (stintStart > 1) {
      stintPlan.push({
        label: 'Stint 1 (Completed)',
        compound: 'SOFT',
        startLap: 1,
        endLap: stintStart - 1,
        isHistorical: true,
      });
    }
    stintPlan.push({
      label: stintStart > 1 ? 'Stint 2 (Active)' : 'Stint 1 (Active)',
      compound: input.currentCompound,
      startLap: stintStart,
      endLap: input.plannedPitLap,
      isHistorical: false,
    });

    if (input.plannedStops === 2 && input.plannedPitLap < input.totalLaps - 6) {
      const secondStop = Math.min(input.totalLaps - 3, input.plannedPitLap + Math.round((input.totalLaps - input.plannedPitLap) * 0.55));
      stintPlan.push({
        label: 'Stint +1 (Projected)',
        compound: input.targetNextCompound,
        startLap: input.plannedPitLap + 1,
        endLap: secondStop,
        isHistorical: false,
      });
      stintPlan.push({
        label: 'Final Sprint Stint',
        compound: 'SOFT',
        startLap: secondStop + 1,
        endLap: input.totalLaps,
        isHistorical: false,
      });
    } else {
      stintPlan.push({
        label: 'Final Stint (Projected)',
        compound: input.targetNextCompound,
        startLap: input.plannedPitLap + 1,
        endLap: input.totalLaps,
        isHistorical: false,
      });
    }

    const explanation =
      input.safetyCarScenario !== 'NONE'
        ? `${input.safetyCarScenario} reduces effective pit-lane loss from ${input.pitLaneLossSec.toFixed(1)}s to ${effectivePitLoss.toFixed(1)}s (-${(input.pitLaneLossSec - effectivePitLoss).toFixed(1)}s discount). Immediate service onto ${input.targetNextCompound} yields the lowest remaining race time.`
        : `Current ${input.currentCompound} set (age ${input.tyreAge}) is degrading at +${currentDegPerLapSec.toFixed(3)}s/lap with estimated thermal cliff around tyre age ${Math.round(cliffAge)}. Crossover onto ${input.targetNextCompound} peaks at Lap ${optimalPitLap} (window L${recommendedWindowStart}–L${recommendedWindowEnd}).`;

    return {
      recommendedWindowStart,
      recommendedWindowEnd,
      optimalPitLap,
      statusBadge,
      currentDegPerLapSec,
      strategyRisk,
      estimatedFuture5LapAvgSec,
      explanation,
      assumptions: [
        `Illustrative fuel burn compensation: -0.035s/lap over remaining ${remainingLaps} laps.`,
        `Circuit abrasion (${race.abrasionLevel}) multiplier: ${abrasionMult.toFixed(2)}x on base compound wear.`,
        `Effective pit-lane time loss: ${effectivePitLoss.toFixed(1)}s (${input.safetyCarScenario === 'NONE' ? 'Green flag baseline' : `${input.safetyCarScenario} discount applied`}).`,
        `Fresh ${input.targetNextCompound} warm-up offset modeled as ${COMPOUND_PACE_OFFSET[input.targetNextCompound].toFixed(2)}s vs reference lap.`,
      ],
      alternatives,
      undercut: {
        type: 'UNDERCUT',
        competitorCode: aheadDriver.code,
        competitorName: aheadDriver.name,
        competitorTeamColor: aheadDriver.teamColor,
        competitorTyreAge: input.competitorTyreAge,
        competitorCompound: input.competitorCompound,
        estimatedPaceDiffSec: Number(freshOutLapAdvantage.toFixed(2)),
        candidatePitLap: input.currentLap + 1,
        potentialPositionDelta: undercutGain2Laps > 0.35 ? 1 : 0,
        estimatedTimeAdvantageSec: undercutGain2Laps,
        successProbabilityPct: undercutSuccessPct,
        explanation:
          undercutGain2Laps > 0
            ? `Pitting on Lap ${input.currentLap + 1} gives ~${freshOutLapAdvantage.toFixed(2)}s/lap fresh-${input.targetNextCompound} pace vs ${aheadDriver.code}'s ${input.competitorTyreAge}-lap ${input.competitorCompound}, netting ${undercutGain2Laps >= 0 ? '+' : ''}${undercutGain2Laps.toFixed(2)}s over 2 out-laps.`
            : `Gap ahead (+${input.gapAheadSec.toFixed(2)}s) exceeds two-lap warm-up delta; undercut likely rejoins behind ${aheadDriver.code}.`,
      },
      overcut: {
        type: 'OVERCUT',
        competitorCode: behindDriver.code,
        competitorName: behindDriver.name,
        competitorTeamColor: behindDriver.teamColor,
        competitorTyreAge: Math.max(1, input.competitorTyreAge - 2),
        competitorCompound: input.competitorCompound,
        estimatedPaceDiffSec: Number((0.28 - currentDegPerLapSec * 2.5).toFixed(2)),
        candidatePitLap: Math.min(input.totalLaps - 2, input.currentLap + 4),
        potentialPositionDelta: overcutGain > 0.4 ? 1 : overcutGain < -0.5 ? -1 : 0,
        estimatedTimeAdvantageSec: overcutGain,
        successProbabilityPct: overcutSuccessPct,
        explanation:
          overcutGain > 0
            ? `Staying out to Lap ${Math.min(input.totalLaps - 2, input.currentLap + 4)} preserves track position while ${behindDriver.code} absorbs dirty air post-stop.`
            : `Rising tyre deg (+${currentDegPerLapSec.toFixed(3)}s/lap) makes delaying beyond Lap ${optimalPitLap} vulnerable to an early stop from ${behindDriver.code}.`,
      },
      stintPlan,
      candidatePitLaps: [earlyLap, optimalPitLap, delayedLap],
      historicalPitLaps: stintStart > 1 ? [stintStart - 1] : [],
      futurePaceCurve,
    };
  },
};
