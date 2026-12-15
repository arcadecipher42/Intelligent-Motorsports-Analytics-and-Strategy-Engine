import React from 'react';
import { AlertTriangle, FlaskConical } from 'lucide-react';

interface DemoBannerProps {
  label?: string;
  message: string;
  tone?: 'amber' | 'neutral';
}

export const DemoBanner: React.FC<DemoBannerProps> = ({
  label = 'DEMO DATA',
  message,
  tone = 'amber',
}) => {
  const isAmber = tone === 'amber';
  return (
    <div
      className={`flex flex-wrap items-center justify-between gap-2 rounded-md border px-3 py-1.5 text-xs ${
        isAmber
          ? 'border-amber-500/35 bg-amber-500/10 text-amber-200'
          : 'border-[#232834] bg-[#141820] text-[#CBD5E1]'
      }`}
    >
      <div className="flex items-center gap-2">
        {isAmber ? (
          <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-amber-400" />
        ) : (
          <FlaskConical className="h-3.5 w-3.5 shrink-0 text-sky-400" />
        )}
        <span className="rounded bg-black/40 px-1.5 py-0.5 font-mono text-[10px] font-bold tracking-wider text-amber-300">
          {label}
        </span>
        <span className="text-[11px] leading-snug">{message}</span>
      </div>
    </div>
  );
};
