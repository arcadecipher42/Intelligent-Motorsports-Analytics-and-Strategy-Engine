import React from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AppShell } from './components/layout/AppShell';
import { DriverAnalyticsPage } from './pages/DriverAnalytics/DriverAnalyticsPage';
import { LiveRacePage } from './pages/LiveRace/LiveRacePage';
import { ModelPerformancePage } from './pages/ModelPerformance/ModelPerformancePage';
import { OverviewPage } from './pages/Overview/OverviewPage';
import { PitStrategyPage } from './pages/PitStrategy/PitStrategyPage';
import { RaceSimulationPage } from './pages/RaceSimulation/RaceSimulationPage';
import { SettingsPage } from './pages/Settings/SettingsPage';
import { TyreAnalyticsPage } from './pages/TyreAnalytics/TyreAnalyticsPage';

export const App: React.FC = () => {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<AppShell />}>
          <Route index element={<OverviewPage />} />
          <Route path="live-race" element={<LiveRacePage />} />
          <Route path="tyre-analytics" element={<TyreAnalyticsPage />} />
          <Route path="pit-strategy" element={<PitStrategyPage />} />
          <Route path="driver-analytics" element={<DriverAnalyticsPage />} />
          <Route path="race-simulation" element={<RaceSimulationPage />} />
          <Route path="model-performance" element={<ModelPerformancePage />} />
          <Route path="settings" element={<SettingsPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
};

export default App;
