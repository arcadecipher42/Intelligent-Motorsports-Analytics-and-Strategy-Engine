import React, { useEffect, useRef } from 'react';
import Plotly from 'plotly.js-dist-min';
import type { Config, Data, Layout } from 'plotly.js';

interface PlotlyChartProps {
  data: Data[];
  layout?: Partial<Layout>;
  config?: Partial<Config>;
  className?: string;
  height?: number;
}

export const PlotlyChart: React.FC<PlotlyChartProps> = ({
  data,
  layout = {},
  config = {},
  className = '',
  height = 280,
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const mergedLayout: Partial<Layout> = {
      autosize: true,
      height,
      paper_bgcolor: 'rgba(0,0,0,0)',
      plot_bgcolor: '#0D1015',
      font: {
        family: 'Inter, system-ui, sans-serif',
        color: '#9CA3AF',
        size: 11,
      },
      margin: { t: 24, r: 16, b: 38, l: 48 },
      xaxis: {
        gridcolor: '#1E2430',
        zerolinecolor: '#2B3240',
        linecolor: '#232834',
        ...(layout.xaxis ?? {}),
      },
      yaxis: {
        gridcolor: '#1E2430',
        zerolinecolor: '#2B3240',
        linecolor: '#232834',
        ...(layout.yaxis ?? {}),
      },
      legend: {
        orientation: 'h',
        y: 1.12,
        x: 0,
        font: { size: 10, color: '#CBD5E1' },
        ...(layout.legend ?? {}),
      },
      hoverlabel: {
        bgcolor: '#141820',
        bordercolor: '#323A4A',
        font: { family: 'JetBrains Mono, monospace', size: 11, color: '#F4F6F9' },
      },
      ...layout,
    };

    const mergedConfig: Partial<Config> = {
      responsive: true,
      displayModeBar: false,
      ...config,
    };

    void Plotly.react(el, data, mergedLayout, mergedConfig);

    const observer = new ResizeObserver(() => {
      if (el) {
        Plotly.Plots.resize(el);
      }
    });
    observer.observe(el);

    return () => {
      observer.disconnect();
    };
  }, [data, layout, config, height]);

  useEffect(() => {
    const el = containerRef.current;
    return () => {
      if (el) Plotly.purge(el);
    };
  }, []);

  return <div ref={containerRef} className={`w-full ${className}`} style={{ minHeight: height }} />;
};
