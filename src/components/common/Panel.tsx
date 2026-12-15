import React, { useState } from 'react';
import { ChevronDown, ChevronUp } from 'lucide-react';

interface PanelProps {
  title: string;
  subtitle?: string;
  rightSlot?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
  bodyClassName?: string;
  collapsible?: boolean;
  defaultOpen?: boolean;
  accentTop?: boolean;
}

export const Panel: React.FC<PanelProps> = ({
  title,
  subtitle,
  rightSlot,
  children,
  className = '',
  bodyClassName = '',
  collapsible = false,
  defaultOpen = true,
  accentTop = false,
}) => {
  const [open, setOpen] = useState(defaultOpen);

  return (
    <section
      className={`rounded-md border border-[#232834] bg-[#12161D] shadow-sm ${
        accentTop ? 'border-t-2 border-t-[#E10600]' : ''
      } ${className}`}
    >
      <header className="flex items-center justify-between gap-2 border-b border-[#232834] px-3.5 py-2.5">
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <h2 className="truncate text-xs font-semibold uppercase tracking-[0.08em] text-[#F4F6F9]">
              {title}
            </h2>
          </div>
          {subtitle && <p className="mt-0.5 truncate text-[11px] text-[#8A93A2]">{subtitle}</p>}
        </div>
        <div className="flex shrink-0 items-center gap-2">
          {rightSlot}
          {collapsible && (
            <button
              type="button"
              onClick={() => setOpen((v) => !v)}
              aria-label={open ? 'Collapse panel' : 'Expand panel'}
              className="rounded border border-[#232834] bg-[#171C25] p-1 text-[#8A93A2] transition-colors hover:border-[#374053] hover:text-white"
            >
              {open ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
            </button>
          )}
        </div>
      </header>
      {open && <div className={`p-3.5 ${bodyClassName}`}>{children}</div>}
    </section>
  );
};
