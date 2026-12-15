import type {
  CompoundCurvePoint,
  SafetyCarModelMetrics,
  TyreAnalyticsBundle,
  TyreCompound,
  TyreModelMetrics,
  TyrePredictionPoint,
} from '../../types/motorsport';
import { driverService } from './driverService';
import { raceService } from './raceService';

const COMPOUND_PARAMS: Record<
  TyreCompound,
  { baseOffset: number; degSlope: number; cliffAge: number }
> = {
  SOFT: { baseOffset: -0.68, degSlope: 0.088, cliffAge: 18 },
  MEDIUM: { baseOffset: -0.15, degSlope: 0.052, cliffAge: 28 },
  HARD: { baseOffset: 0.36, degSlope: 0.031, cliffAge: 42 },
  INTER: { baseOffset: 4.8, degSlope: 0.045, cliffAge: 32 },
  WET: { baseOffset: 9.2, degSlope: 0.05, cliffAge: 35 },
};

export const predictionService = {
  getTyreAnalytics(
    season: number,
    raceId: string,
    driverId: string,
    compound: TyreCompound,
    currentTyreAge: number
  ): TyreAnalyticsBundle {
    const race = raceService.getRaceById(season, raceId);
    const driver = driverService.getDriverById(driverId);
    const params = COMPOUND_PARAMS[compound];
    const abrasionMult = race.abrasionLevel === 'High' ? 1.15 : race.abrasionLevel === 'Medium' ? 1.0 : 0.85;
    const effectiveSlope = params.degSlope * driver.tyreManagementFactor * abrasionMult;

    const observedLaps = Math.max(6, Math.min(26, currentTyreAge));
    const forecastHorizon = 14;
    const totalPoints = observedLaps + forecastHorizon;
    const cliffLapEstimate = Math.max(observedLaps + 2, Math.round(params.cliffAge / abrasionMult));

    const series: TyrePredictionPoint[] = [];

    for (let age = 1; age <= totalPoints; age++) {
      const fuelGain = -age * 0.036;
      const linearDeg = age * effectiveSlope;
      const cliffPenalty = age > cliffLapEstimate ? Math.pow(age - cliffLapEstimate, 1.55) * 0.14 : 0;
      const baseTime = race.baseLapTimeSec + driver.skillOffsetSec + params.baseOffset + fuelGain + linearDeg + cliffPenalty;

      if (age <= observedLaps) {
        const noise = Math.sin(age * 1.9 + driver.number) * 0.12;
        const obs = Number((baseTime + noise).toFixed(3));
        series.push({
          lap: age,
          tyreAge: age,
          observedLapSec: obs,
          lstmForecastSec: age === observedLaps ? obs : null,
          gruForecastSec: age === observedLaps ? obs : null,
          confidenceLowSec: null,
          confidenceHighSec: null,
          baselineDegSec: Number((baseTime - 0.05).toFixed(3)),
        });
      } else {
        const horizonStep = age - observedLaps;
        const lstmPred = Number((baseTime + Math.sin(age * 0.7) * 0.04).toFixed(3));
        const gruPred = Number((baseTime + 0.055 + horizonStep * 0.008).toFixed(3));
        const spread = 0.09 + horizonStep * 0.034;

        series.push({
          lap: age,
          tyreAge: age,
          observedLapSec: null,
          lstmForecastSec: lstmPred,
          gruForecastSec: gruPred,
          confidenceLowSec: Number((lstmPred - spread).toFixed(3)),
          confidenceHighSec: Number((lstmPred + spread).toFixed(3)),
          baselineDegSec: Number((baseTime - cliffPenalty * 0.45).toFixed(3)),
        });
      }
    }

    const futureOnly = series.filter((p) => p.lstmForecastSec !== null && p.observedLapSec === null);
    const next5 = futureOnly.slice(0, 5);
    const lstmNext5AvgSec = Number(
      (next5.reduce((s, p) => s + (p.lstmForecastSec ?? 0), 0) / Math.max(1, next5.length)).toFixed(3)
    );
    const gruNext5AvgSec = Number(
      (next5.reduce((s, p) => s + (p.gruForecastSec ?? 0), 0) / Math.max(1, next5.length)).toFixed(3)
    );

    const compoundComparison: CompoundCurvePoint[] = [];
    for (let age = 1; age <= 30; age++) {
      const calc = (comp: TyreCompound) => {
        const cp = COMPOUND_PARAMS[comp];
        const slope = cp.degSlope * abrasionMult;
        const cliff = age > cp.cliffAge / abrasionMult ? Math.pow(age - cp.cliffAge / abrasionMult, 1.5) * 0.13 : 0;
        return Number((race.baseLapTimeSec + cp.baseOffset + age * slope + cliff - age * 0.032).toFixed(3));
      };
      compoundComparison.push({
        tyreAge: age,
        SOFT: calc('SOFT'),
        MEDIUM: calc('MEDIUM'),
        HARD: calc('HARD'),
        INTER: calc('INTER'),
      });
    }

    return {
      driverId,
      compound,
      currentStintNumber: 1,
      currentTyreAge: observedLaps,
      cliffLapEstimate,
      lstmDegSlopeSecPerLap: Number(effectiveSlope.toFixed(3)),
      gruDegSlopeSecPerLap: Number((effectiveSlope * 1.06).toFixed(3)),
      lstmNext5AvgSec,
      gruNext5AvgSec,
      series,
      compoundComparison,
    };
  },

  getSafetyCarLapProbabilities(season: number, raceId: string): { lap: number; probabilityPct: number; vscPct: number }[] {
    const race = raceService.getRaceById(season, raceId);
    const points: { lap: number; probabilityPct: number; vscPct: number }[] = [];
    for (let lap = 1; lap <= race.totalLaps; lap += 2) {
      const startSpike = lap <= 3 ? 28 : 0;
      const pitWindowBump = lap >= 18 && lap <= 32 ? 12 : 0;
      const lateRaceBump = lap >= race.totalLaps - 10 ? 14 : 0;
      const base = race.safetyCarBaseProb * 48;
      const wave = Math.sin(lap * 0.35) * 4;
      const probabilityPct = Number(Math.min(88, Math.max(8, base + startSpike + pitWindowBump + lateRaceBump + wave)).toFixed(1));
      const vscPct = Number(Math.min(92, probabilityPct * 1.22).toFixed(1));
      points.push({ lap, probabilityPct, vscPct });
    }
    return points;
  },

  getTyreModelMetrics(): TyreModelMetrics[] {
    return [
      {
        id: 'lstm',
        name: 'LSTM Sequence Forecaster',
        architecture: '2-Layer Bi-LSTM (64 hidden) + Compound Embedding',
        status: 'Demo model',
        maeSec: 0.142,
        rmseSec: 0.198,
        r2Score: 0.914,
        inferenceLatencyMs: 6.4,
        trainingSamples: '48,200 stint-laps (illustrative)',
        lastValidated: 'Demo Snapshot v0.9',
        horizonErrors: [
          { horizonLap: '+1 Lap', mae: 0.088, rmse: 0.119 },
          { horizonLap: '+3 Laps', mae: 0.121, rmse: 0.168 },
          { horizonLap: '+5 Laps', mae: 0.149, rmse: 0.212 },
          { horizonLap: '+10 Laps', mae: 0.214, rmse: 0.289 },
        ],
      },
      {
        id: 'gru',
        name: 'GRU Temporal Regressor',
        architecture: 'Stacked GRU (48 hidden) + Track Temp Feature Gate',
        status: 'Demo model',
        maeSec: 0.156,
        rmseSec: 0.215,
        r2Score: 0.897,
        inferenceLatencyMs: 4.1,
        trainingSamples: '48,200 stint-laps (illustrative)',
        lastValidated: 'Demo Snapshot v0.9',
        horizonErrors: [
          { horizonLap: '+1 Lap', mae: 0.094, rmse: 0.127 },
          { horizonLap: '+3 Laps', mae: 0.135, rmse: 0.184 },
          { horizonLap: '+5 Laps', mae: 0.168, rmse: 0.231 },
          { horizonLap: '+10 Laps', mae: 0.239, rmse: 0.318 },
        ],
      },
      {
        id: 'baseline',
        name: 'Baseline Ridge Regression',
        architecture: 'L2 Linear Regression (Tyre Age + Fuel Load)',
        status: 'Trained model',
        maeSec: 0.284,
        rmseSec: 0.371,
        r2Score: 0.782,
        inferenceLatencyMs: 0.6,
        trainingSamples: '48,200 stint-laps (illustrative)',
        lastValidated: 'Demo Baseline',
        horizonErrors: [
          { horizonLap: '+1 Lap', mae: 0.182, rmse: 0.241 },
          { horizonLap: '+3 Laps', mae: 0.239, rmse: 0.314 },
          { horizonLap: '+5 Laps', mae: 0.296, rmse: 0.388 },
          { horizonLap: '+10 Laps', mae: 0.418, rmse: 0.524 },
        ],
      },
    ];
  },

  getSafetyCarModelMetrics(): SafetyCarModelMetrics {
    return {
      name: 'Safety Car Risk Classifier (XGBoost Demo)',
      status: 'Demo model',
      precision: 0.78,
      recall: 0.71,
      f1Score: 0.74,
      rocAuc: 0.86,
      rocCurve: [
        { fpr: 0.0, tpr: 0.0 },
        { fpr: 0.05, tpr: 0.36 },
        { fpr: 0.12, tpr: 0.58 },
        { fpr: 0.21, tpr: 0.74 },
        { fpr: 0.34, tpr: 0.85 },
        { fpr: 0.52, tpr: 0.92 },
        { fpr: 0.75, tpr: 0.97 },
        { fpr: 1.0, tpr: 1.0 },
      ],
      confusionMatrix: {
        tp: 46,
        fp: 13,
        fn: 19,
        tn: 242,
      },
    };
  },
};
