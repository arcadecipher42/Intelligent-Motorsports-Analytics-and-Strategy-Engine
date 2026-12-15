import React from 'react';
import { AlertTriangle, CheckCircle2, FlaskConical, Loader2 } from 'lucide-react';
import type { QueryState } from '../../services/api/hooks';

type AnyQuery = Pick<QueryState<unknown>, 'origin' | 'dataSource' | 'fallbackReason' | 'loading'>;

interface Props {
  /** Queries the page depends on; the banner reflects the least trustworthy one. */
  queries: AnyQuery[];
  label: string;
  message: string;
  /** Extra backend notes (e.g. forecast basis) shown after the message. */
  notes?: string[];
}

/** Tells the user, on every page, whether they are looking at real data, synthetic demo data, or local mock data. */
export const DataSourceBanner: React.FC<Props> = ({ queries, label, message, notes = [] }) => {
  const mock = queries.find((q) => q.origin === 'MOCK');
  const loading = queries.some((q) => q.origin === 'LOADING');
  const synthetic = queries.some((q) => q.origin === 'API' && q.dataSource === 'synthetic');

  const allReal = queries.every((q) => q.origin === 'API' && q.dataSource === 'real');
  let tone: 'ok' | 'warn' | 'info' = allReal ? 'ok' : 'info';
  // 'REAL' is claimed only when the backend explicitly says so; otherwise the label stays neutral.
  let tag = allReal ? 'BACKEND · REAL F1 DATA' : 'BACKEND';
  let detail = message;
  if (mock) {
    tone = 'warn';
    tag = 'LOCAL DEMO DATA';
    detail = `${message} Backend not used: ${mock.fallbackReason ?? 'unavailable'}.`;
  } else if (loading) {
    tone = 'info';
    tag = 'LOADING';
  } else if (synthetic) {
    tone = 'warn';
    tag = 'BACKEND · SYNTHETIC DEMO DATA';
    detail = `${message} The backend database holds simulated races, not real F1 data.`;
  }

  const cls =
    tone === 'ok'
      ? 'border-emerald-500/35 bg-emerald-500/10 text-emerald-200'
      : tone === 'warn'
      ? 'border-amber-500/35 bg-amber-500/10 text-amber-200'
      : 'border-[#232834] bg-[#141820] text-[#CBD5E1]';
  const Icon = tone === 'ok' ? CheckCircle2 : tone === 'warn' ? (mock ? AlertTriangle : FlaskConical) : Loader2;

  return (
    <div className={`flex flex-wrap items-center gap-2 rounded-md border px-3 py-1.5 text-xs ${cls}`} role="status">
      <Icon className={`h-3.5 w-3.5 shrink-0 ${tone === 'info' ? 'animate-spin' : ''}`} />
      <span className="rounded bg-black/40 px-1.5 py-0.5 font-mono text-[10px] font-bold tracking-wider">{label}</span>
      <span className="rounded bg-black/40 px-1.5 py-0.5 font-mono text-[10px] font-bold tracking-wider">{tag}</span>
      <span className="text-[11px] leading-snug">{detail}</span>
      {notes.map((n) => (
        <span key={n} className="basis-full pl-5 text-[10px] leading-snug opacity-80">
          • {n}
        </span>
      ))}
    </div>
  );
};
