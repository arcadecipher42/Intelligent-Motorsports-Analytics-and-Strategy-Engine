import React, { useEffect, useState } from 'react';
import { Outlet } from 'react-router-dom';
import { useLiveSimulationTimer } from '../../hooks/useLiveSimulationTimer';
import { loadCatalog } from '../../services/api/catalog';
import { raceService } from '../../services/mock/raceService';
import { driverService } from '../../services/mock/driverService';
import { useAppStore } from '../../store/useAppStore';
import { Sidebar } from './Sidebar';
import { TopNav } from './TopNav';

export const AppShell: React.FC = () => {
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const theme = useAppStore((s) => s.settings.theme);
  const season = useAppStore((s) => s.season);
  const catalogVersion = useAppStore((s) => s.catalogVersion);

  // Run global live race tick (backend replay stream, or local demo) when LIVE is toggled on
  useLiveSimulationTimer();

  // Load the catalogue (seasons, races, drivers) from the backend; silently keeps the local demo data if unavailable.
  useEffect(() => {
    let cancelled = false;
    void loadCatalog(season).then((res) => {
      if (cancelled) return;
      const st = useAppStore.getState();
      if (res.origin === 'API') {
        // reconcile persisted selections with what the backend actually has
        const seasons = raceService.getSeasons();
        if (!seasons.includes(st.season)) {
          st.setSeason(seasons[0]);
          return;
        }
        const races = raceService.getRacesForSeason(st.season);
        if (races.length && !races.some((r) => r.id === st.raceId)) st.setRaceId(races[0].id);
        const drivers = driverService.getDrivers();
        if (drivers.length && !drivers.some((d) => d.id === st.selectedDriverId)) st.setSelectedDriverId(drivers[0].id);
        if (drivers.length > 1 && !drivers.some((d) => d.id === st.comparisonDriverId)) st.setComparisonDriverId(drivers[1].id);
      }
      st.bumpCatalog();
      void st.refreshLive();
    });
    return () => {
      cancelled = true;
    };
  }, [season]);

  const themeClass =
    theme === 'high-contrast'
      ? 'theme-high-contrast'
      : theme === 'slate'
      ? 'theme-slate'
      : '';

  return (
    <div className={`flex min-h-screen bg-[var(--bg-primary)] text-[var(--text-primary)] ${themeClass}`}>
      <Sidebar mobileOpen={mobileNavOpen} onCloseMobile={() => setMobileNavOpen(false)} />
      <div className="flex min-w-0 flex-1 flex-col">
        <TopNav onOpenMobileNav={() => setMobileNavOpen(true)} />
        <main className="flex-1 overflow-y-auto p-3 lg:p-4">
          <div className="mx-auto max-w-[1680px]">
            <Outlet key={catalogVersion} />
          </div>
        </main>
      </div>
    </div>
  );
};
