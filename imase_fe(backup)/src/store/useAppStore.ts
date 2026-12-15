import { create } from 'zustand';
import { persist } from 'zustand/middleware';
import type { AppSettings, LiveRaceState, SessionType } from '../types/motorsport';
import { raceService } from '../services/mock/raceService';
import { simulationService } from '../services/mock/simulationService';
import { backend } from '../services/api/backend';
import type { DataOrigin } from '../services/api/apiClient';

interface AppStoreState {
  season: number;
  raceId: string;
  session: SessionType;
  selectedDriverId: string;
  comparisonDriverId: string;
  sidebarCollapsed: boolean;
  demoLiveEnabled: boolean;
  liveRaceState: LiveRaceState;
  settings: AppSettings;
  /** Bumped whenever the backend catalogue (seasons/races/drivers) is (re)loaded so views re-read it. */
  catalogVersion: number;
  /** Where liveRaceState came from: backend replay ('API') or the local demo generator ('MOCK'). */
  liveOrigin: DataOrigin;
  liveDataSource?: string;
  liveReason?: string;
  bumpCatalog: () => void;
  refreshLive: (lap?: number) => Promise<void>;

  setSeason: (season: number) => void;
  setRaceId: (raceId: string) => void;
  setSession: (session: SessionType) => void;
  setSelectedDriverId: (driverId: string) => void;
  setComparisonDriverId: (driverId: string) => void;
  toggleSidebar: () => void;
  setSidebarCollapsed: (collapsed: boolean) => void;
  setDemoLiveEnabled: (enabled: boolean) => void;
  tickLiveSimulation: () => void;
  resetDemoState: () => void;
  updateSettings: (partial: Partial<AppSettings>) => void;
}

const DEFAULT_SETTINGS: AppSettings = {
  theme: 'graphite',
  compactDensity: true,
  showConfidenceBands: true,
  speedUnit: 'kph',
  liveUpdateIntervalMs: 2500,
  defaultSeason: 2026,
  defaultRaceId: 'silverstone',
};

export const useAppStore = create<AppStoreState>()(
  persist(
    (set, get) => ({
      season: DEFAULT_SETTINGS.defaultSeason,
      raceId: DEFAULT_SETTINGS.defaultRaceId,
      session: 'Race',
      selectedDriverId: 'ver',
      comparisonDriverId: 'nor',
      sidebarCollapsed: false,
      demoLiveEnabled: false,
      liveRaceState: raceService.createInitialLiveState(DEFAULT_SETTINGS.defaultSeason, DEFAULT_SETTINGS.defaultRaceId, 'Race'),
      settings: DEFAULT_SETTINGS,
      catalogVersion: 0,
      liveOrigin: 'MOCK',
      liveDataSource: undefined,
      liveReason: undefined,

      bumpCatalog: () => set((s) => ({ catalogVersion: s.catalogVersion + 1 })),

      refreshLive: async (lap) => {
        const { season, raceId, session } = get();
        const res = await backend.liveState(season, raceId, session, lap);
        // ignore a stale answer if the user changed selection while it was in flight
        const now = get();
        if (now.season !== season || now.raceId !== raceId || now.session !== session) return;
        set({
          liveRaceState: res.data,
          liveOrigin: res.origin,
          liveDataSource: res.dataSource,
          liveReason: res.fallbackReason,
        });
      },

      setSeason: (season) => {
        const { raceId, session } = get();
        set({
          season,
          demoLiveEnabled: false,
          liveRaceState: raceService.createInitialLiveState(season, raceId, session),
        });
        void get().refreshLive();
      },

      setRaceId: (raceId) => {
        const { season, session } = get();
        set({
          raceId,
          demoLiveEnabled: false,
          liveRaceState: raceService.createInitialLiveState(season, raceId, session),
        });
        void get().refreshLive();
      },

      setSession: (session) => {
        const { season, raceId } = get();
        set({
          session,
          demoLiveEnabled: false,
          liveRaceState: raceService.createInitialLiveState(season, raceId, session),
        });
        void get().refreshLive();
      },

      setSelectedDriverId: (selectedDriverId) => set({ selectedDriverId }),
      setComparisonDriverId: (comparisonDriverId) => set({ comparisonDriverId }),
      toggleSidebar: () => set((s) => ({ sidebarCollapsed: !s.sidebarCollapsed })),
      setSidebarCollapsed: (sidebarCollapsed) => set({ sidebarCollapsed }),
      setDemoLiveEnabled: (demoLiveEnabled) => set({ demoLiveEnabled }),

      tickLiveSimulation: () => {
        const { liveOrigin, liveRaceState } = get();
        if (liveOrigin === 'API') {
          // backend replay: ask for the next lap (REST fallback used when the WebSocket is unavailable)
          if (liveRaceState.currentLap >= liveRaceState.totalLaps) return;
          void get().refreshLive(liveRaceState.currentLap + 1);
          return;
        }
        set((state) => ({
          liveRaceState: simulationService.advanceLiveRaceTick(state.liveRaceState),
        }));
      },

      resetDemoState: () => {
        const { season, raceId, session } = get();
        set({
          demoLiveEnabled: false,
          liveRaceState: raceService.createInitialLiveState(season, raceId, session),
        });
        void get().refreshLive();
      },

      updateSettings: (partial) =>
        set((state) => ({
          settings: { ...state.settings, ...partial },
        })),
    }),
    {
      name: 'imase-workstation-store',
      partialize: (state) => ({
        season: state.season,
        raceId: state.raceId,
        session: state.session,
        selectedDriverId: state.selectedDriverId,
        comparisonDriverId: state.comparisonDriverId,
        sidebarCollapsed: state.sidebarCollapsed,
        settings: state.settings,
      }),
    }
  )
);
