import React from 'react';
import { NavLink } from 'react-router-dom';
import {
  Activity,
  ChevronLeft,
  ChevronRight,
  Cpu,
  Disc,
  Gauge,
  GitBranch,
  LayoutDashboard,
  PlayCircle,
  Settings,
  X,
} from 'lucide-react';
import { useAppStore } from '../../store/useAppStore';

interface NavItem {
  to: string;
  label: string;
  shortTag: string;
  icon: React.ComponentType<{ className?: string }>;
}

const NAV_ITEMS: NavItem[] = [
  { to: '/', label: 'Overview', shortTag: 'OVR', icon: LayoutDashboard },
  { to: '/live-race', label: 'Live Race', shortTag: 'LIVE', icon: Activity },
  { to: '/tyre-analytics', label: 'Tyre Analytics', shortTag: 'TYRE', icon: Disc },
  { to: '/pit-strategy', label: 'Pit Strategy', shortTag: 'PIT', icon: GitBranch },
  { to: '/driver-analytics', label: 'Driver Analytics', shortTag: 'DRV', icon: Gauge },
  { to: '/race-simulation', label: 'Race Simulation', shortTag: 'SIM', icon: PlayCircle },
  { to: '/model-performance', label: 'Model Performance', shortTag: 'ML', icon: Cpu },
  { to: '/settings', label: 'Settings', shortTag: 'CFG', icon: Settings },
];

interface SidebarProps {
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

export const Sidebar: React.FC<SidebarProps> = ({ mobileOpen, onCloseMobile }) => {
  const collapsed = useAppStore((s) => s.sidebarCollapsed);
  const toggleSidebar = useAppStore((s) => s.toggleSidebar);
  const demoLiveEnabled = useAppStore((s) => s.demoLiveEnabled);

  return (
    <>
      {mobileOpen && (
        <div
          className="fixed inset-0 z-40 bg-black/60 backdrop-blur-[1px] lg:hidden"
          onClick={onCloseMobile}
        />
      )}

      <aside
        className={`fixed inset-y-0 left-0 z-50 flex flex-col border-r border-[#232834] bg-[#0E1116] transition-all duration-200 lg:static ${
          collapsed ? 'w-[68px]' : 'w-[236px]'
        } ${mobileOpen ? 'translate-x-0' : '-translate-x-full lg:translate-x-0'}`}
      >
        {/* Brand Header */}
        <div className="flex h-14 items-center justify-between border-b border-[#232834] px-3">
          <div className="flex items-center gap-2.5 overflow-hidden">
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded border border-[#E10600]/60 bg-[#E10600]/15">
              <svg viewBox="0 0 24 24" className="h-4 w-4 text-[#E10600]" fill="none" stroke="currentColor" strokeWidth="2.2">
                <path d="M3 16h4l3-8 4 10 3-6h4" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
            </div>
            {!collapsed && (
              <div className="min-w-0">
                <div className="flex items-center gap-1.5">
                  <span className="font-mono text-xs font-bold tracking-wider text-white">IMASE</span>
                  <span className="rounded bg-[#E10600] px-1 py-0.2 font-mono text-[9px] font-bold text-white">
                    F1
                  </span>
                </div>
                <p className="truncate text-[10px] text-[#8A93A2]">Strategy & Telemetry</p>
              </div>
            )}
          </div>

          <button
            type="button"
            onClick={onCloseMobile}
            className="rounded p-1 text-[#8A93A2] hover:text-white lg:hidden"
            aria-label="Close navigation"
          >
            <X className="h-4 w-4" />
          </button>

          <button
            type="button"
            onClick={toggleSidebar}
            className="hidden rounded border border-[#232834] bg-[#141820] p-1 text-[#8A93A2] transition-colors hover:border-[#374053] hover:text-white lg:inline-flex"
            aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          >
            {collapsed ? <ChevronRight className="h-3.5 w-3.5" /> : <ChevronLeft className="h-3.5 w-3.5" />}
          </button>
        </div>

        {/* Navigation Links */}
        <nav className="flex-1 space-y-1 overflow-y-auto px-2 py-3">
          {!collapsed && (
            <div className="px-2 pb-1.5 text-[10px] font-semibold uppercase tracking-[0.1em] text-[#677182]">
              Pit Wall Modules
            </div>
          )}
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.to === '/'}
                onClick={onCloseMobile}
                title={collapsed ? item.label : undefined}
                className={({ isActive }) =>
                  `group relative flex items-center gap-2.5 rounded px-2.5 py-2 text-xs font-medium transition-colors ${
                    isActive
                      ? 'bg-[#171C25] text-white'
                      : 'text-[#9CA3AF] hover:bg-[#13171F] hover:text-[#F4F6F9]'
                  }`
                }
              >
                {({ isActive }) => (
                  <>
                    {isActive && (
                      <span className="absolute inset-y-1 left-0 w-[3px] rounded-r bg-[#E10600]" />
                    )}
                    <Icon
                      className={`h-4 w-4 shrink-0 ${
                        isActive ? 'text-[#E10600]' : 'text-[#8A93A2] group-hover:text-white'
                      }`}
                    />
                    {!collapsed && <span className="flex-1 truncate">{item.label}</span>}
                    {!collapsed && item.to === '/live-race' && demoLiveEnabled && (
                      <span className="h-2 w-2 rounded-full bg-[#00D26A] animate-pulse" title="Demo live active" />
                    )}
                    {!collapsed && item.to === '/pit-strategy' && (
                      <span className="rounded border border-[#E10600]/40 bg-[#E10600]/15 px-1 py-0.5 font-mono text-[9px] font-semibold text-[#FF6B66]">
                        CORE
                      </span>
                    )}
                  </>
                )}
              </NavLink>
            );
          })}
        </nav>

        {/* Sidebar Footer */}
        <div className="border-t border-[#232834] p-2.5">
          {!collapsed ? (
            <div className="rounded border border-[#232834] bg-[#12161D] px-2.5 py-2">
              <div className="flex items-center justify-between">
                <span className="font-mono text-[10px] font-semibold text-amber-400">DEMO ENGINE</span>
                <span className="font-mono text-[10px] text-[#8A93A2]">v0.9-UI</span>
              </div>
              <p className="mt-1 text-[10px] leading-tight text-[#788292]">
                Local simulation layer active. FastAPI backend pending integration.
              </p>
            </div>
          ) : (
            <div className="flex justify-center">
              <span className="rounded border border-amber-500/40 bg-amber-500/10 px-1.5 py-0.5 font-mono text-[9px] font-bold text-amber-300">
                DEMO
              </span>
            </div>
          )}
        </div>
      </aside>
    </>
  );
};
