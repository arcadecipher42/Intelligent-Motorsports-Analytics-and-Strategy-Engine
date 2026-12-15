import React from 'react';

interface KpiStatProps {
  label: string;
  value: string | number;
  subtext?: string;
  tone?: 'default' | 'positive' | 'warning' | 'critical' | 'accent';
  compact?: boolean;
}

const TONE_MAP = {
  default: 'text-[#F4F6F9]',
  positive: 'text-[#00D26A]',
  warning: 'text-[#F59E0B]',
  critical: 'text-[#FF4D47]',
  accent: 'text-[#38BDF8]',
};

export const KpiStat: React.FC<KpiStatProps> = ({
  label,
  value,
  subtext,
  tone = 'default',
  compact = false,
}) => {
  return (
    <div
      className={`rounded border border-[#232834] bg-[#0F1218] ${
        compact ? 'px-2.5 py-2' : 'px-3 py-2.5'
      }`}
    >
      <div className="text-[10px] font-medium uppercase tracking-[0.08em] text-[#8A93A2]">{label}</div>
      <div className={`mt-1 font-mono text-base font-semibold tabular-nums leading-tight ${TONE_MAP[tone]}`}>
        {value}
      </div>
      {subtext && <div className="mt-0.5 truncate text-[11px] text-[#788292]">{subtext}</div>}
    </div>
  );
};
