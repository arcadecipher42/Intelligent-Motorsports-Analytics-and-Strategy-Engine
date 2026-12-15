import type { DriverProfile } from '../../types/motorsport';
import { catalog } from '../api/catalog';

export const DEMO_DRIVERS: DriverProfile[] = [
  {
    id: 'ver',
    code: 'VER',
    number: 1,
    name: 'Max Verstappen',
    team: 'Red Bull Racing',
    teamColor: '#3671C6',
    skillOffsetSec: -0.22,
    tyreManagementFactor: 0.92,
    aggressionIndex: 0.94,
  },
  {
    id: 'nor',
    code: 'NOR',
    number: 4,
    name: 'Lando Norris',
    team: 'McLaren',
    teamColor: '#FF8000',
    skillOffsetSec: -0.18,
    tyreManagementFactor: 0.94,
    aggressionIndex: 0.87,
  },
  {
    id: 'lec',
    code: 'LEC',
    number: 16,
    name: 'Charles Leclerc',
    team: 'Ferrari',
    teamColor: '#E8002D',
    skillOffsetSec: -0.16,
    tyreManagementFactor: 0.96,
    aggressionIndex: 0.91,
  },
  {
    id: 'pia',
    code: 'PIA',
    number: 81,
    name: 'Oscar Piastri',
    team: 'McLaren',
    teamColor: '#FF8000',
    skillOffsetSec: -0.11,
    tyreManagementFactor: 0.95,
    aggressionIndex: 0.84,
  },
  {
    id: 'ham',
    code: 'HAM',
    number: 44,
    name: 'Lewis Hamilton',
    team: 'Ferrari',
    teamColor: '#E8002D',
    skillOffsetSec: -0.12,
    tyreManagementFactor: 0.91,
    aggressionIndex: 0.88,
  },
  {
    id: 'rus',
    code: 'RUS',
    number: 63,
    name: 'George Russell',
    team: 'Mercedes',
    teamColor: '#27F4D2',
    skillOffsetSec: -0.07,
    tyreManagementFactor: 0.97,
    aggressionIndex: 0.86,
  },
  {
    id: 'sai',
    code: 'SAI',
    number: 55,
    name: 'Carlos Sainz',
    team: 'Williams',
    teamColor: '#64C4FF',
    skillOffsetSec: 0.08,
    tyreManagementFactor: 0.94,
    aggressionIndex: 0.83,
  },
  {
    id: 'ant',
    code: 'ANT',
    number: 12,
    name: 'Kimi Antonelli',
    team: 'Mercedes',
    teamColor: '#27F4D2',
    skillOffsetSec: 0.04,
    tyreManagementFactor: 1.01,
    aggressionIndex: 0.89,
  },
  {
    id: 'alo',
    code: 'ALO',
    number: 14,
    name: 'Fernando Alonso',
    team: 'Aston Martin',
    teamColor: '#229971',
    skillOffsetSec: 0.14,
    tyreManagementFactor: 0.93,
    aggressionIndex: 0.9,
  },
  {
    id: 'gas',
    code: 'GAS',
    number: 10,
    name: 'Pierre Gasly',
    team: 'Alpine',
    teamColor: '#0093CC',
    skillOffsetSec: 0.28,
    tyreManagementFactor: 1.0,
    aggressionIndex: 0.82,
  },
  {
    id: 'tsu',
    code: 'TSU',
    number: 22,
    name: 'Yuki Tsunoda',
    team: 'Racing Bulls',
    teamColor: '#6692FF',
    skillOffsetSec: 0.31,
    tyreManagementFactor: 1.03,
    aggressionIndex: 0.85,
  },
  {
    id: 'alb',
    code: 'ALB',
    number: 23,
    name: 'Alex Albon',
    team: 'Williams',
    teamColor: '#64C4FF',
    skillOffsetSec: 0.24,
    tyreManagementFactor: 0.96,
    aggressionIndex: 0.8,
  },
];

function activeDrivers(): DriverProfile[] {
  const d = catalog.anyDrivers();
  return d && d.length ? d : DEMO_DRIVERS;
}

export const driverService = {
  getDrivers(): DriverProfile[] {
    return activeDrivers();
  },
  getDriverById(id: string): DriverProfile {
    const all = activeDrivers();
    return all.find((d) => d.id === id) ?? all[0];
  },
};
