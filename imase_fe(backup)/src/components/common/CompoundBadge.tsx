import React from 'react';
import type { TyreCompound } from '../../types/motorsport';
import { COMPOUND_META } from '../../utils/formatters';

interface CompoundBadgeProps {
  compound: TyreCompound;
  age?: number;
  size?: 'sm' | 'md';
}

export const CompoundBadge: React.FC<CompoundBadgeProps> = ({ compound, age, size = 'sm' }) => {
  const meta = COMPOUND_META[compound];

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded border px-1.5 py-0.5 font-mono font-semibold tabular-nums ${meta.bg} ${meta.border} ${meta.textClass} ${
        size === 'sm' ? 'text-[11px]' : 'text-xs'
      }`}
    >
      <span
        className="inline-block h-2 w-2 rounded-full"
        style={{ backgroundColor: meta.color }}
      />
      <span>{meta.short}</span>
      {age !== undefined && <span className="text-[#CBD5E1]">L{age}</span>}
    </span>
  );
};
