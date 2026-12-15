/**
 * Typed backend calls. Each one passes the existing local mock as its fallback, so the UI keeps
 * working (clearly labelled as demo data) when the backend is down or has no data yet.
 */
import type {
  CounterfactualResult,
  DriverTelemetryComparison,
  LiveRaceState,
  ReplayLapSnapshot,
  SafetyCarModelMetrics,
  SessionType,
  StrategyEvaluationResult,
  StrategySimulationInput,
  TyreAnalyticsBundle,
  TyreCompound,
  TyreModelMetrics,
} from '../../types/motorsport';
import { predictionService, raceService, simulationService, strategyService, telemetryService } from '../mock';
import { apiClient, type ApiResult } from './apiClient';
import { API_ENDPOINTS } from './endpoints';

export interface ModelPerformance {
  tyreModels: TyreModelMetrics[];
  safetyCar: SafetyCarModelMetrics;
  anyTrained?: boolean;
  dataSource?: 'real' | 'synthetic' | null;
}

export interface ScPoint {
  lap: number;
  probabilityPct: number;
  vscPct: number;
}

export const backend = {
  liveState(season: number, raceId: string, session: SessionType, lap?: number): Promise<ApiResult<LiveRaceState>> {
    return apiClient.get(
      API_ENDPOINTS.raceState(raceId),
      () => raceService.createInitialLiveState(season, raceId, session),
      { season, lap, session },
    );
  },

  telemetry(season: number, raceId: string, a: string, b: string): Promise<ApiResult<DriverTelemetryComparison>> {
    return apiClient.get(
      API_ENDPOINTS.telemetryCompare,
      () => telemetryService.getDriverComparison(season, raceId, a, b),
      { season, raceId, driverA: a, driverB: b },
    );
  },

  tyre(
    season: number,
    raceId: string,
    driverId: string,
    compound: TyreCompound,
    tyreAge: number,
  ): Promise<ApiResult<TyreAnalyticsBundle>> {
    return apiClient.get(
      API_ENDPOINTS.tyreForecast,
      () => predictionService.getTyreAnalytics(season, raceId, driverId, compound, tyreAge),
      { season, raceId, driverId, compound, tyreAge },
    );
  },

  async safetyCar(season: number, raceId: string): Promise<ApiResult<ScPoint[]>> {
    const res = await apiClient.get<{ points: ScPoint[] } | ScPoint[]>(
      API_ENDPOINTS.safetyCarProbability,
      () => predictionService.getSafetyCarLapProbabilities(season, raceId),
      { season, raceId },
    );
    const data = Array.isArray(res.data) ? res.data : res.data.points;
    return { ...res, data };
  },

  evaluateStrategy(input: StrategySimulationInput & { season?: number }): Promise<ApiResult<StrategyEvaluationResult>> {
    return apiClient.post(API_ENDPOINTS.strategyEvaluate, input, (p) => strategyService.evaluateStrategy(p));
  },

  async replay(season: number, raceId: string): Promise<ApiResult<ReplayLapSnapshot[]>> {
    const res = await apiClient.get<{ snapshots: ReplayLapSnapshot[] } | ReplayLapSnapshot[]>(
      API_ENDPOINTS.replayTimeline(raceId),
      () => simulationService.buildReplayTimeline(season, raceId),
      { season },
    );
    const data = Array.isArray(res.data) ? res.data : res.data.snapshots;
    return { ...res, data };
  },

  counterfactual(
    season: number,
    raceId: string,
    driverId: string,
    snapshots: ReplayLapSnapshot[],
    pitLap: number,
    compound: TyreCompound,
  ): Promise<ApiResult<CounterfactualResult>> {
    return apiClient.post(
      API_ENDPOINTS.counterfactual(raceId),
      { season, driverId, hypotheticalPitLap: pitLap, hypotheticalCompound: compound },
      () => simulationService.simulateCounterfactualStrategy(season, raceId, driverId, snapshots, pitLap, compound),
    );
  },

  modelPerformance(): Promise<ApiResult<ModelPerformance>> {
    return apiClient.get(API_ENDPOINTS.modelMetrics, () => ({
      tyreModels: predictionService.getTyreModelMetrics(),
      safetyCar: predictionService.getSafetyCarModelMetrics(),
      anyTrained: false,
    }));
  },
};
