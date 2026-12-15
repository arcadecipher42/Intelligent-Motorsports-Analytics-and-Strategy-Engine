/** FastAPI backend endpoint registry (see backend README). */
export const API_ENDPOINTS = {
  seasons: '/api/v1/seasons',
  races: '/api/v1/races',
  raceState: (raceId: string) => `/api/v1/races/${raceId}/live-state`,
  drivers: '/api/v1/drivers',
  telemetryCompare: '/api/v1/telemetry/compare',
  tyreForecast: '/api/v1/predictions/tyre-degradation',
  safetyCarProbability: '/api/v1/predictions/safety-car',
  strategyEvaluate: '/api/v1/strategy/evaluate',
  replayTimeline: (raceId: string) => `/api/v1/simulation/${raceId}/replay`,
  counterfactual: (raceId: string) => `/api/v1/simulation/${raceId}/counterfactual`,
  modelMetrics: '/api/v1/models/performance',
  liveSocket: (raceId: string) => `/ws/live/${raceId}`,
} as const;
