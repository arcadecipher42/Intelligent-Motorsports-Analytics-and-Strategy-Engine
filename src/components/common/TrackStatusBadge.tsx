import React from 'react';
import type { TrackStatus } from '../../types/motorsport';
import { TRACK_STATUS_META } from '../../utils/formatters';

interface TrackStatusBadgeProps {
  status: TrackStatus;
}

export const TrackStatusBadge: React.FC<TrackStatusBadgeProps> = ({ status }) => {
  const meta = TRACK_STATUS_META[status];
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded border px-2 py-0.5 font-mono text-[11px] font-semibold tracking-wider ${meta.badgeClass}`}
    >
      <span className={`h-2 w-2 rounded-full ${meta.dotClass}`} />
      {meta.label}
    </span>
  );
};
