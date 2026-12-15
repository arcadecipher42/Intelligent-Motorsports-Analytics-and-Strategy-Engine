import { useEffect } from 'react';
import { apiClient } from '../services/api/apiClient';
import { API_ENDPOINTS } from '../services/api/endpoints';
import { useAppStore } from '../store/useAppStore';

/**
 * Drives the "LIVE" toggle. With the backend, it streams a historical replay over a WebSocket
 * (falling back to polling the REST endpoint one lap at a time); without it, it ticks the local demo simulation.
 */
export function useLiveSimulationTimer(): void {
  const demoLiveEnabled = useAppStore((s) => s.demoLiveEnabled);
  const intervalMs = useAppStore((s) => s.settings.liveUpdateIntervalMs);
  const tickLiveSimulation = useAppStore((s) => s.tickLiveSimulation);
  const liveOrigin = useAppStore((s) => s.liveOrigin);
  const season = useAppStore((s) => s.season);
  const raceId = useAppStore((s) => s.raceId);

  useEffect(() => {
    if (!demoLiveEnabled) return;
    let timer: number | undefined;
    let ws: WebSocket | undefined;
    let closed = false;

    const startPolling = () => {
      if (timer === undefined) timer = window.setInterval(tickLiveSimulation, intervalMs);
    };

    if (liveOrigin === 'API' && typeof WebSocket !== 'undefined') {
      try {
        const startLap = useAppStore.getState().liveRaceState.currentLap + 1;
        ws = new WebSocket(apiClient.wsUrl(API_ENDPOINTS.liveSocket(raceId), { season, intervalMs, startLap }));
        ws.onmessage = (ev) => {
          try {
            const msg = JSON.parse(String(ev.data));
            if (msg.type === 'state') {
              useAppStore.setState({ liveRaceState: msg.data, liveOrigin: 'API' });
            } else if (msg.type === 'complete') {
              useAppStore.getState().setDemoLiveEnabled(false);
            }
          } catch {
            /* ignore malformed frame */
          }
        };
        ws.onerror = () => startPolling();
        ws.onclose = () => {
          if (!closed && useAppStore.getState().demoLiveEnabled) startPolling();
        };
      } catch {
        startPolling();
      }
    } else {
      startPolling();
    }

    return () => {
      closed = true;
      if (timer !== undefined) window.clearInterval(timer);
      ws?.close();
    };
  }, [demoLiveEnabled, intervalMs, tickLiveSimulation, liveOrigin, season, raceId]);
}
