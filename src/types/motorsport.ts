export type TyreCompound = 'SOFT' | 'MEDIUM' | 'HARD' | 'INTER' | 'WET';

export type SessionType = 'Race' | 'Sprint' | 'Qualifying' | 'FP3';

export type TrackStatus = 'GREEN' | 'YELLOW' | 'VSC' | 'SC' | 'RED';

export type StrategyRisk = 'LOW' | 'MEDIUM' | 'HIGH';

export type StrategyStatusBadge = 'MONITOR' | 'BOX THIS LAP' | 'EXTEND STINT' | 'SC OPPORTUNITY' | 'HOLD';

export type ModelStatus = 'Demo model' | 'Trained model' | 'Not trained';

export type SafetyCarScenario = 'NONE' | 'VSC' | 'SC';

export type BackendDataSource = 'real' | 'synthetic' | 'mixed';

export interface RaceWeekend {
  id: string;
  season: number;
  round: number;
  grandPrix: string;
  circuitName: string;
  country: string;
  totalLaps: number;
  circuitLengthKm: number;
  raceDistanceKm: number;
  pitLaneLossSec: number;
  baseLapTimeSec: number;
  abrasionLevel: 'Low' | 'Medium' | 'High';
  overtakingDifficulty: 'Low' | 'Medium' | 'High';
  safetyCarBaseProb: number;
  dataSource?: BackendDataSource;
  hasLapData?: boolean;
  pitLossSource?: string;
}

export interface DriverProfile {
  id: string;
  code: string;
  number: number;
  name: string;
  team: string;
  teamColor: string;
  skillOffsetSec: number;
  tyreManagementFactor: number;
  aggressionIndex: number;
}

export interface StintRecord {
  stintNumber: number;
  compound: TyreCompound;
  startLap: number;
  endLap: number;
  laps: number;
  avgLapSec: number;
  degradationPerLapSec: number;
}

export interface TimingTowerEntry {
  position: number;
  startPosition: number;
  driverId: string;
  code: string;
  name: string;
  team: string;
  teamColor: string;
  gapToLeaderSec: number;
  intervalAheadSec: number;
  lastLapSec: number;
  bestLapSec: number;
  sector1Sec: number;
  sector2Sec: number;
  sector3Sec: number;
  compound: TyreCompound;
  tyreAge: number;
  pitStops: number;
  inPit: boolean;
  stints: StintRecord[];
}

export interface RaceEventItem {
  id: string;
  lap: number;
  timestamp: string;
  type: 'PIT' | 'OVERTAKE' | 'SC' | 'VSC' | 'FASTEST_LAP' | 'TRACK_STATUS' | 'WEATHER';
  severity: 'info' | 'warning' | 'critical' | 'positive';
  title: string;
  detail: string;
  driverCode?: string;
}

export interface LiveRaceState {
  raceId: string;
  season: number;
  session: SessionType;
  currentLap: number;
  totalLaps: number;
  trackStatus: TrackStatus;
  airTempC: number;
  trackTempC: number;
  humidityPct: number;
  rainProbabilityPct: number;
  safetyCarProbabilityPct: number;
  standings: TimingTowerEntry[];
  events: RaceEventItem[];
  lastUpdatedLabel: string;
  isSimulatedDemo: boolean;
  dataSource?: BackendDataSource;
  mode?: 'historical-replay';
}

export interface TyrePredictionPoint {
  lap: number;
  tyreAge: number;
  observedLapSec: number | null;
  lstmForecastSec: number | null;
  gruForecastSec: number | null;
  confidenceLowSec: number | null;
  confidenceHighSec: number | null;
  baselineDegSec: number;
  actualLapSec?: number | null;
}

export interface CompoundCurvePoint {
  tyreAge: number;
  SOFT: number;
  MEDIUM: number;
  HARD: number;
  INTER: number | null;
}

export interface TyreAnalyticsBundle {
  driverId: string;
  compound: TyreCompound;
  currentStintNumber: number;
  currentTyreAge: number;
  cliffLapEstimate: number;
  lstmDegSlopeSecPerLap: number;
  gruDegSlopeSecPerLap: number;
  lstmNext5AvgSec: number;
  gruNext5AvgSec: number;
  series: TyrePredictionPoint[];
  compoundComparison: CompoundCurvePoint[];
  dataSource?: BackendDataSource;
  forecastBasis?: string;
  modelsUsed?: string[];
  notes?: string[];
}

export interface StrategySimulationInput {
  raceId: string;
  driverId: string;
  currentLap: number;
  totalLaps: number;
  currentPosition: number;
  currentCompound: TyreCompound;
  tyreAge: number;
  plannedPitLap: number;
  targetNextCompound: TyreCompound;
  pitLaneLossSec: number;
  plannedStops: 1 | 2;
  safetyCarScenario: SafetyCarScenario;
  gapAheadSec: number;
  gapBehindSec: number;
  competitorTyreAge: number;
  competitorCompound: TyreCompound;
  recentLapSec: number;
  season?: number;
  aheadDriverId?: string;
  behindDriverId?: string;
  behindTyreAge?: number;
  behindCompound?: TyreCompound;
}

export interface StrategyAlternative {
  id: string;
  name: string;
  category: 'Early' | 'Standard' | 'Delayed' | 'One-Stop' | 'Two-Stop' | 'Undercut' | 'Overcut';
  pitLaps: number[];
  compounds: TyreCompound[];
  estimatedRemainingRaceTimeSec: number;
  deltaToOptimalSec: number;
  projectedFinishPos: number;
  risk: StrategyRisk;
  summary: string;
}

export interface UndercutOvercutMetric {
  type: 'UNDERCUT' | 'OVERCUT';
  competitorCode: string;
  competitorName: string;
  competitorTeamColor: string;
  competitorTyreAge: number;
  competitorCompound: TyreCompound;
  estimatedPaceDiffSec: number;
  candidatePitLap: number;
  potentialPositionDelta: number;
  estimatedTimeAdvantageSec: number;
  successProbabilityPct: number;
  explanation: string;
}

export interface StrategyTimelineStint {
  label: string;
  compound: TyreCompound;
  startLap: number;
  endLap: number;
  isHistorical: boolean;
}

export interface StrategyEvaluationResult {
  recommendedWindowStart: number;
  recommendedWindowEnd: number;
  optimalPitLap: number;
  statusBadge: StrategyStatusBadge;
  currentDegPerLapSec: number;
  strategyRisk: StrategyRisk;
  estimatedFuture5LapAvgSec: number;
  explanation: string;
  assumptions: string[];
  alternatives: StrategyAlternative[];
  undercut: UndercutOvercutMetric;
  overcut: UndercutOvercutMetric;
  stintPlan: StrategyTimelineStint[];
  candidatePitLaps: number[];
  historicalPitLaps: number[];
  futurePaceCurve: {
    lap: number;
    stayOutSec: number;
    pitOptimalSec: number;
    userPlannedSec: number;
  }[];
  dataSource?: BackendDataSource;
  parameterBasis?: string;
  disclaimer?: string;
}

export interface TelemetryTracePoint {
  distanceM: number;
  speedKphA: number;
  speedKphB: number;
  throttlePctA: number;
  throttlePctB: number;
  brakePctA: number;
  brakePctB: number;
  gearA: number;
  gearB: number;
  rpmA?: number | null;
  rpmB?: number | null;
  drsA?: number | null;
  drsB?: number | null;
}

export interface DriverLapProgression {
  lap: number;
  lapTimeA: number;
  lapTimeB: number;
  deltaSec: number;
}

export interface SectorComparison {
  sector: string;
  driverASec: number;
  driverBSec: number;
  deltaSec: number;
}

export interface CircuitSkillMetric {
  axis: string;
  driverA: number;
  driverB: number;
}

export interface DriverTelemetryComparison {
  driverA: DriverProfile;
  driverB: DriverProfile;
  bestLapA: number;
  bestLapB: number;
  topSpeedA: number;
  topSpeedB: number;
  avgThrottleA: number;
  avgThrottleB: number;
  traces: TelemetryTracePoint[];
  lapProgression: DriverLapProgression[];
  sectors: SectorComparison[];
  circuitRadar: CircuitSkillMetric[];
  dataSource?: BackendDataSource;
  telemetryLapA?: number;
  telemetryLapB?: number;
  channelsAvailable?: string[];
  notes?: string[];
}

export interface ReplayLapSnapshot {
  lap: number;
  trackStatus: TrackStatus;
  standings: TimingTowerEntry[];
  events: RaceEventItem[];
}

export interface CounterfactualResult {
  baselineFinishPos: number;
  simulatedFinishPos: number;
  baselineTotalTimeSec: number;
  simulatedTotalTimeSec: number;
  timeDeltaSec: number;
  lapByLapPosition: {
    lap: number;
    baselinePos: number;
    simulatedPos: number;
  }[];
  summary: string;
  assumptions?: string[];
  isHypothetical?: boolean;
}

export interface TyreModelMetrics {
  id: 'lstm' | 'gru' | 'baseline';
  name: string;
  architecture: string;
  status: ModelStatus;
  maeSec: number;
  rmseSec: number;
  r2Score: number;
  inferenceLatencyMs: number;
  trainingSamples: string;
  lastValidated: string;
  horizonErrors: { horizonLap: string; mae: number; rmse: number }[];
  dataSource?: BackendDataSource | null;
  trained?: boolean;
  message?: string;
}

export interface SafetyCarModelMetrics {
  name: string;
  status: ModelStatus;
  precision: number;
  recall: number;
  f1Score: number;
  rocAuc: number;
  rocCurve: { fpr: number; tpr: number }[];
  confusionMatrix: {
    tp: number;
    fp: number;
    fn: number;
    tn: number;
  };
  accuracy?: number;
  prAuc?: number;
  threshold?: number;
  positiveRate?: number;
  featureImportance?: { feature: string; importance: number }[];
  dataSource?: BackendDataSource | null;
  trained?: boolean;
  target?: string;
  windowLaps?: number;
  candidates?: {
    algorithm: string;
    name: string;
    rocAuc: number | null;
    prAuc: number | null;
    f1: number | null;
    isPrimary: boolean;
    reliable: boolean;
  }[];
  message?: string;
}

export type ThemeVariant = 'graphite' | 'high-contrast' | 'slate';

export interface AppSettings {
  theme: ThemeVariant;
  compactDensity: boolean;
  showConfidenceBands: boolean;
  speedUnit: 'kph' | 'mph';
  liveUpdateIntervalMs: number;
  defaultSeason: number;
  defaultRaceId: string;
}
