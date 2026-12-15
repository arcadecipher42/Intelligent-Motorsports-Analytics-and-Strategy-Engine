/**
 * In-memory catalogue (seasons, races, drivers) loaded from the backend.
 * The synchronous mock services consult it first, so pages keep their simple synchronous lookups
 * while the data itself comes from the backend whenever it is available.
 */
import type { DriverProfile, RaceWeekend } from '../../types/motorsport';
import { API_ENDPOINTS } from './endpoints';
import { apiClient, type BackendDataSource, type DataOrigin } from './apiClient';

const state: {
  seasons: number[] | null;
  races: Record<number, RaceWeekend[]>;
  drivers: Record<number, DriverProfile[]>;
  origin: DataOrigin;
  dataSource?: BackendDataSource;
  reason?: string;
} = { seasons: null, races: {}, drivers: {}, origin: 'MOCK' };

export const catalog = {
  seasons: (): number[] | null => state.seasons,
  races: (season: number): RaceWeekend[] | null => state.races[season] ?? null,
  drivers: (season: number): DriverProfile[] | null => state.drivers[season] ?? null,
  anyDrivers: (): DriverProfile[] | null => Object.values(state.drivers).find((d) => d.length) ?? null,
  origin: (): DataOrigin => state.origin,
  dataSource: (): BackendDataSource | undefined => state.dataSource,
  reason: (): string | undefined => state.reason,
  clear(): void {
    state.seasons = null;
    state.races = {};
    state.drivers = {};
  },
};

export interface CatalogLoad {
  origin: DataOrigin;
  seasons: number[];
  races: RaceWeekend[];
  drivers: DriverProfile[];
}

/** Load seasons + the given season's races and drivers. Resolves with origin 'MOCK' (and leaves the cache
 *  empty) when the backend cannot answer, so the existing demo data keeps working. */
export async function loadCatalog(season: number): Promise<CatalogLoad> {
  const seasonsRes = await apiClient.get<number[]>(API_ENDPOINTS.seasons, () => []);
  if (seasonsRes.origin !== 'API') {
    state.origin = 'MOCK';
    state.reason = seasonsRes.fallbackReason;
    return { origin: 'MOCK', seasons: [], races: [], drivers: [] };
  }
  state.origin = 'API';
  state.reason = undefined;
  state.seasons = seasonsRes.data;
  const racesRes = await apiClient.get<RaceWeekend[]>(API_ENDPOINTS.races, () => [], { season });
  const driversRes = await apiClient.get<DriverProfile[]>(API_ENDPOINTS.drivers, () => [], { season });
  if (racesRes.origin === 'API') state.races[season] = racesRes.data;
  if (driversRes.origin === 'API') state.drivers[season] = driversRes.data;
  state.dataSource = racesRes.data[0]?.dataSource as BackendDataSource | undefined;
  return {
    origin: 'API',
    seasons: seasonsRes.data,
    races: racesRes.data,
    drivers: driversRes.data,
  };
}
