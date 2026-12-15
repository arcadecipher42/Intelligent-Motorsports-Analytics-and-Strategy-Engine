import type {
  CircuitSkillMetric,
  DriverLapProgression,
  DriverTelemetryComparison,
  SectorComparison,
  TelemetryTracePoint,
} from '../../types/motorsport';
import { driverService } from './driverService';
import { raceService } from './raceService';

export const telemetryService = {
  getDriverComparison(
    season: number,
    raceId: string,
    driverAId: string,
    driverBId: string
  ): DriverTelemetryComparison {
    const race = raceService.getRaceById(season, raceId);
    const driverA = driverService.getDriverById(driverAId);
    const driverB = driverService.getDriverById(driverBId);

    const trackDistM = Math.round(race.circuitLengthKm * 1000);
    const sampleCount = 110;
    const traces: TelemetryTracePoint[] = [];

    for (let i = 0; i <= sampleCount; i++) {
      const frac = i / sampleCount;
      const distanceM = Math.round(frac * trackDistM);

      // Build realistic multi-corner speed profile (straights + heavy braking hairpins + high-speed sweepers)
      const straightWave =
        Math.sin(frac * Math.PI * 2) * 35 +
        Math.cos(frac * Math.PI * 6) * 52 +
        Math.sin(frac * Math.PI * 10) * 28;

      const cornerDip1 = Math.exp(-Math.pow((frac - 0.16) / 0.04, 2)) * 145;
      const cornerDip2 = Math.exp(-Math.pow((frac - 0.44) / 0.05, 2)) * 120;
      const cornerDip3 = Math.exp(-Math.pow((frac - 0.72) / 0.035, 2)) * 165;
      const cornerDip4 = Math.exp(-Math.pow((frac - 0.91) / 0.03, 2)) * 135;

      const baseSpeed = Math.max(72, Math.min(334, 276 + straightWave * 0.45 - (cornerDip1 + cornerDip2 + cornerDip3 + cornerDip4)));

      // Subtle authentic driver style divergence in corner entry vs exit
      const styleBiasA = Math.sin(frac * 17) * 4.2 + (driverA.skillOffsetSec < driverB.skillOffsetSec ? 2.4 : -1.2);
      const styleBiasB = Math.cos(frac * 15) * 4.0 + (driverB.skillOffsetSec < driverA.skillOffsetSec ? 2.4 : -1.2);

      const speedKphA = Number(Math.max(68, Math.min(338, baseSpeed + styleBiasA)).toFixed(1));
      const speedKphB = Number(Math.max(68, Math.min(338, baseSpeed + styleBiasB)).toFixed(1));

      // Brake triggers right before/inside major dips
      const rawBrake =
        Math.exp(-Math.pow((frac - 0.145) / 0.018, 2)) +
        Math.exp(-Math.pow((frac - 0.425) / 0.022, 2)) +
        Math.exp(-Math.pow((frac - 0.705) / 0.018, 2)) +
        Math.exp(-Math.pow((frac - 0.895) / 0.016, 2));

      const brakePctA = Number(Math.min(100, Math.max(0, rawBrake * 96 + (rawBrake > 0.2 ? 3 : 0))).toFixed(0));
      const brakePctB = Number(Math.min(100, Math.max(0, rawBrake * 92 + (rawBrake > 0.25 ? 5 : 0))).toFixed(0));

      const throttlePctA = brakePctA > 12 ? Math.max(0, Math.round(14 - brakePctA * 0.14)) : Number(Math.min(100, Math.max(24, (speedKphA / 320) * 105)).toFixed(0));
      const throttlePctB = brakePctB > 12 ? Math.max(0, Math.round(16 - brakePctB * 0.15)) : Number(Math.min(100, Math.max(22, (speedKphB / 320) * 103)).toFixed(0));

      const gearA = Math.max(2, Math.min(8, Math.round(speedKphA / 41)));
      const gearB = Math.max(2, Math.min(8, Math.round(speedKphB / 41)));

      traces.push({
        distanceM,
        speedKphA,
        speedKphB,
        throttlePctA,
        throttlePctB,
        brakePctA,
        brakePctB,
        gearA,
        gearB,
      });
    }

    // Lap progression over 24 reference laps
    const lapProgression: DriverLapProgression[] = [];
    for (let lap = 1; lap <= 24; lap++) {
      const fuelEffect = -lap * 0.038;
      const degA = lap * 0.055 * driverA.tyreManagementFactor;
      const degB = lap * 0.058 * driverB.tyreManagementFactor;
      const oscA = Math.sin(lap * 1.4) * 0.11;
      const oscB = Math.cos(lap * 1.2) * 0.13;
      const pitSpikeA = lap === 17 ? 2.6 : 0;
      const pitSpikeB = lap === 19 ? 2.4 : 0;

      const lapTimeA = Number((race.baseLapTimeSec + driverA.skillOffsetSec + fuelEffect + degA + oscA + pitSpikeA).toFixed(3));
      const lapTimeB = Number((race.baseLapTimeSec + driverB.skillOffsetSec + fuelEffect + degB + oscB + pitSpikeB).toFixed(3));

      lapProgression.push({
        lap,
        lapTimeA,
        lapTimeB,
        deltaSec: Number((lapTimeA - lapTimeB).toFixed(3)),
      });
    }

    const bestLapA = Number((race.baseLapTimeSec + driverA.skillOffsetSec - 0.55).toFixed(3));
    const bestLapB = Number((race.baseLapTimeSec + driverB.skillOffsetSec - 0.49).toFixed(3));

    const sectors: SectorComparison[] = [
      {
        sector: 'Sector 1',
        driverASec: Number((bestLapA * 0.309).toFixed(3)),
        driverBSec: Number((bestLapB * 0.311).toFixed(3)),
        deltaSec: Number((bestLapA * 0.309 - bestLapB * 0.311).toFixed(3)),
      },
      {
        sector: 'Sector 2',
        driverASec: Number((bestLapA * 0.391).toFixed(3)),
        driverBSec: Number((bestLapB * 0.388).toFixed(3)),
        deltaSec: Number((bestLapA * 0.391 - bestLapB * 0.388).toFixed(3)),
      },
      {
        sector: 'Sector 3',
        driverASec: Number((bestLapA * 0.300).toFixed(3)),
        driverBSec: Number((bestLapB * 0.301).toFixed(3)),
        deltaSec: Number((bestLapA * 0.300 - bestLapB * 0.301).toFixed(3)),
      },
    ];

    const circuitRadar: CircuitSkillMetric[] = [
      { axis: 'High-Speed Corners', driverA: 94 - Math.round(driverA.skillOffsetSec * 12), driverB: 91 - Math.round(driverB.skillOffsetSec * 12) },
      { axis: 'Braking Stability', driverA: 91, driverB: 89 },
      { axis: 'Traction Exit', driverA: 88 + Math.round(driverA.aggressionIndex * 7), driverB: 87 + Math.round(driverB.aggressionIndex * 7) },
      { axis: 'Tyre Preservation', driverA: Math.round(100 - driverA.tyreManagementFactor * 8), driverB: Math.round(100 - driverB.tyreManagementFactor * 8) },
      { axis: 'Straight-Line Eff.', driverA: 92, driverB: 90 },
    ];

    const topSpeedA = Math.max(...traces.map((t) => t.speedKphA));
    const topSpeedB = Math.max(...traces.map((t) => t.speedKphB));
    const avgThrottleA = Number((traces.reduce((s, t) => s + t.throttlePctA, 0) / traces.length).toFixed(1));
    const avgThrottleB = Number((traces.reduce((s, t) => s + t.throttlePctB, 0) / traces.length).toFixed(1));

    return {
      driverA,
      driverB,
      bestLapA,
      bestLapB,
      topSpeedA,
      topSpeedB,
      avgThrottleA,
      avgThrottleB,
      traces,
      lapProgression,
      sectors,
      circuitRadar,
    };
  },
};
