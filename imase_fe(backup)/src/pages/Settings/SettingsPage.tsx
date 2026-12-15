import React from 'react';
import { Check, Database, Monitor, RefreshCw, Server, Sliders } from 'lucide-react';
import { DemoBanner } from '../../components/common/DemoBanner';
import { Panel } from '../../components/common/Panel';
import { apiClient } from '../../services/api/apiClient';
import { raceService } from '../../services/mock/raceService';
import { useAppStore } from '../../store/useAppStore';
import type { ThemeVariant } from '../../types/motorsport';

export const SettingsPage: React.FC = () => {
  const settings = useAppStore((s) => s.settings);
  const updateSettings = useAppStore((s) => s.updateSettings);
  const resetDemoState = useAppStore((s) => s.resetDemoState);
  const setSeason = useAppStore((s) => s.setSeason);
  const setRaceId = useAppStore((s) => s.setRaceId);

  const races = raceService.getRacesForSeason(settings.defaultSeason);

  const themes: { id: ThemeVariant; label: string; desc: string }[] = [
    { id: 'graphite', label: 'Near-Black Graphite (Default)', desc: 'Balanced pit-wall contrast (#0B0D10)' },
    { id: 'high-contrast', label: 'Pitwall High-Contrast', desc: 'Deep OLED black for dark garages (#050608)' },
    { id: 'slate', label: 'Carbon Slate', desc: 'Slightly lifted charcoal surface (#0E1116)' },
  ];

  const applyDefaultContext = () => {
    setSeason(settings.defaultSeason);
    setRaceId(settings.defaultRaceId);
  };

  return (
    <div className="space-y-3.5">
      <DemoBanner
        label="WORKSTATION CONFIGURATION"
        message="Preferences persist locally in browser storage. Backend API endpoints are pre-wired in src/services/api/ for future FastAPI integration."
        tone="neutral"
      />

      <div className="grid grid-cols-1 gap-3.5 lg:grid-cols-12">
        {/* Theme & Display */}
        <Panel
          title="Theme & Dashboard Preferences"
          subtitle="Visual ergonomics for pit-wall and telemetry workstations"
          className="lg:col-span-6"
          accentTop
          rightSlot={<Monitor className="h-4 w-4 text-[#8A93A2]" />}
        >
          <div className="space-y-4 text-xs">
            <div>
              <div className="mb-2 text-[10px] font-semibold uppercase tracking-wider text-[#8A93A2]">
                Color Surface Profile
              </div>
              <div className="space-y-2">
                {themes.map((t) => {
                  const active = settings.theme === t.id;
                  return (
                    <button
                      key={t.id}
                      type="button"
                      onClick={() => updateSettings({ theme: t.id })}
                      className={`flex w-full items-center justify-between rounded border px-3 py-2 text-left transition-colors ${
                        active
                          ? 'border-[#E10600] bg-[#E10600]/12 text-white'
                          : 'border-[#232834] bg-[#0F1218] text-[#CBD5E1] hover:border-[#374053]'
                      }`}
                    >
                      <div>
                        <div className="font-semibold">{t.label}</div>
                        <div className="text-[11px] text-[#8A93A2]">{t.desc}</div>
                      </div>
                      {active && <Check className="h-4 w-4 text-[#E10600]" />}
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="space-y-2 border-t border-[#232834] pt-3">
              <label className="flex cursor-pointer items-center justify-between rounded border border-[#232834] bg-[#0F1218] px-3 py-2">
                <div>
                  <div className="font-semibold text-white">Compact Table Density</div>
                  <div className="text-[11px] text-[#8A93A2]">Tighter timing tower row padding for high-density screens</div>
                </div>
                <input
                  type="checkbox"
                  checked={settings.compactDensity}
                  onChange={(e) => updateSettings({ compactDensity: e.target.checked })}
                  className="h-4 w-4 accent-[#E10600]"
                />
              </label>

              <label className="flex cursor-pointer items-center justify-between rounded border border-[#232834] bg-[#0F1218] px-3 py-2">
                <div>
                  <div className="font-semibold text-white">Show Tyre Forecast Confidence Bands</div>
                  <div className="text-[11px] text-[#8A93A2]">Render 95% illustrative uncertainty band in Plotly tyre charts</div>
                </div>
                <input
                  type="checkbox"
                  checked={settings.showConfidenceBands}
                  onChange={(e) => updateSettings({ showConfidenceBands: e.target.checked })}
                  className="h-4 w-4 accent-[#E10600]"
                />
              </label>

              <div className="flex items-center justify-between rounded border border-[#232834] bg-[#0F1218] px-3 py-2">
                <div>
                  <div className="font-semibold text-white">Telemetry Speed Units</div>
                  <div className="text-[11px] text-[#8A93A2]">Applies to Driver Analytics traces</div>
                </div>
                <div className="flex gap-1">
                  {(['kph', 'mph'] as const).map((unit) => (
                    <button
                      key={unit}
                      type="button"
                      onClick={() => updateSettings({ speedUnit: unit })}
                      className={`rounded border px-2.5 py-1 font-mono text-[11px] font-semibold uppercase ${
                        settings.speedUnit === unit
                          ? 'border-[#E10600] bg-[#E10600]/20 text-white'
                          : 'border-[#232834] bg-[#141820] text-[#8A93A2]'
                      }`}
                    >
                      {unit}
                    </button>
                  ))}
                </div>
              </div>
            </div>
          </div>
        </Panel>

        {/* Demo Simulation & Defaults */}
        <Panel
          title="Demo Data & Simulation Controls"
          subtitle="Configure local update frequency and default race weekend"
          className="lg:col-span-6"
          rightSlot={<Sliders className="h-4 w-4 text-[#8A93A2]" />}
        >
          <div className="space-y-4 text-xs">
            <div>
              <div className="mb-1.5 text-[10px] font-semibold uppercase tracking-wider text-[#8A93A2]">
                DEMO LIVE Update Frequency
              </div>
              <div className="grid grid-cols-4 gap-2">
                {[
                  { ms: 1000, label: '1.0s (Fast)' },
                  { ms: 2500, label: '2.5s (Std)' },
                  { ms: 4000, label: '4.0s' },
                  { ms: 6000, label: '6.0s' },
                ].map((opt) => (
                  <button
                    key={opt.ms}
                    type="button"
                    onClick={() => updateSettings({ liveUpdateIntervalMs: opt.ms })}
                    className={`rounded border py-1.5 font-mono text-[11px] font-semibold ${
                      settings.liveUpdateIntervalMs === opt.ms
                        ? 'border-[#E10600] bg-[#E10600]/20 text-white'
                        : 'border-[#232834] bg-[#0F1218] text-[#8A93A2] hover:text-white'
                    }`}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>
            </div>

            <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
              <label className="block">
                <span className="text-[10px] font-semibold uppercase tracking-wider text-[#8A93A2]">
                  Default Season
                </span>
                <select
                  value={settings.defaultSeason}
                  onChange={(e) => updateSettings({ defaultSeason: Number(e.target.value) })}
                  className="mt-1 w-full rounded border border-[#232834] bg-[#0F1218] px-2.5 py-1.5 font-mono text-xs text-white"
                >
                  {raceService.getSeasons().map((yr) => (
                    <option key={yr} value={yr} className="bg-[#141820]">
                      {yr}
                    </option>
                  ))}
                </select>
              </label>

              <label className="block">
                <span className="text-[10px] font-semibold uppercase tracking-wider text-[#8A93A2]">
                  Default Grand Prix
                </span>
                <select
                  value={settings.defaultRaceId}
                  onChange={(e) => updateSettings({ defaultRaceId: e.target.value })}
                  className="mt-1 w-full rounded border border-[#232834] bg-[#0F1218] px-2.5 py-1.5 text-xs text-white"
                >
                  {races.map((r) => (
                    <option key={r.id} value={r.id} className="bg-[#141820]">
                      {r.grandPrix}
                    </option>
                  ))}
                </select>
              </label>
            </div>

            <div className="flex flex-wrap gap-2 border-t border-[#232834] pt-3">
              <button
                type="button"
                onClick={applyDefaultContext}
                className="inline-flex items-center gap-1.5 rounded border border-[#232834] bg-[#171C25] px-3 py-1.5 font-medium text-white hover:border-[#374053]"
              >
                <Database className="h-3.5 w-3.5 text-sky-400" /> Apply Default Season & Race Now
              </button>
              <button
                type="button"
                onClick={resetDemoState}
                className="inline-flex items-center gap-1.5 rounded border border-red-500/40 bg-red-500/15 px-3 py-1.5 font-medium text-red-200 hover:bg-red-500/25"
              >
                <RefreshCw className="h-3.5 w-3.5" /> Reset Live Demo State
              </button>
            </div>
          </div>
        </Panel>
      </div>

      {/* Application & Backend Readiness Info */}
      <Panel
        title="Application Information & Backend Readiness"
        subtitle="IMASE Frontend Architecture Metadata"
        rightSlot={<Server className="h-4 w-4 text-emerald-400" />}
      >
        <div className="grid grid-cols-1 gap-3 text-xs sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded border border-[#232834] bg-[#0F1218] p-2.5">
            <div className="text-[10px] uppercase tracking-wider text-[#8A93A2]">Platform</div>
            <div className="mt-1 font-semibold text-white">Intelligent Motorsports Analytics & Strategy Engine</div>
          </div>
          <div className="rounded border border-[#232834] bg-[#0F1218] p-2.5">
            <div className="text-[10px] uppercase tracking-wider text-[#8A93A2]">Frontend Stack</div>
            <div className="mt-1 font-mono text-white">React 18 + TS + Vite + Tailwind + Recharts + Plotly</div>
          </div>
          <div className="rounded border border-[#232834] bg-[#0F1218] p-2.5">
            <div className="text-[10px] uppercase tracking-wider text-[#8A93A2]">Service Mode</div>
            <div className="mt-1 font-mono font-semibold text-amber-300">{apiClient.mode === 'API' ? 'BACKEND API' : 'LOCAL DEMO (backend not in use)'}</div>
          </div>
          <div className="rounded border border-[#232834] bg-[#0F1218] p-2.5">
            <div className="text-[10px] uppercase tracking-wider text-[#8A93A2]">Target FastAPI Base URL</div>
            <div className="mt-1 font-mono text-sky-300">{apiClient.baseUrl}</div>
          </div>
        </div>
      </Panel>
    </div>
  );
};
