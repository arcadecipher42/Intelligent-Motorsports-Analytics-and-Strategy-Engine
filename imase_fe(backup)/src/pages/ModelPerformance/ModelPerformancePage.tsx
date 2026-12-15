import React, { useMemo, useState } from 'react';
import { Cpu, ShieldAlert } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { PlotlyChart } from '../../components/charts/PlotlyChart';
import { DataSourceBanner } from '../../components/common/DataSourceBanner';
import { KpiStat } from '../../components/common/KpiStat';
import { Panel } from '../../components/common/Panel';
import { predictionService } from '../../services/mock';
import { backend } from '../../services/api/backend';
import { useApiQuery } from '../../services/api/hooks';
import type { ModelStatus } from '../../types/motorsport';

export const ModelPerformancePage: React.FC = () => {
  const modelQ = useApiQuery(
    () => backend.modelPerformance(),
    [],
    () => ({
      tyreModels: predictionService.getTyreModelMetrics(),
      safetyCar: predictionService.getSafetyCarModelMetrics(),
    })
  );
  const tyreModels = modelQ.data.tyreModels;
  const scModel = modelQ.data.safetyCar;

  const [statusFilter, setStatusFilter] = useState<'ALL' | ModelStatus>('ALL');

  const filteredModels = useMemo(
    () =>
      statusFilter === 'ALL'
        ? tyreModels
        : tyreModels.filter((m) => m.status === statusFilter),
    [tyreModels, statusFilter]
  );

  const horizonComparisonData = useMemo(() => {
    const horizons = ['+1 Lap', '+3 Laps', '+5 Laps', '+10 Laps'];
    return horizons.map((h, idx) => ({
      horizon: h,
      LSTM: tyreModels[0].horizonErrors[idx]?.mae ?? 0,
      GRU: tyreModels[1].horizonErrors[idx]?.mae ?? 0,
      Baseline: tyreModels[2].horizonErrors[idx]?.mae ?? 0,
    }));
  }, [tyreModels]);

  const rocData = useMemo<Plotly.Data[]>(() => {
    return [
      {
        x: scModel.rocCurve.map((p) => p.fpr),
        y: scModel.rocCurve.map((p) => p.tpr),
        mode: 'lines+markers',
        name: `Demo SC Classifier (AUC = ${scModel.rocAuc.toFixed(2)})`,
        line: { color: '#E10600', width: 2.5 },
        marker: { size: 5 },
      },
      {
        x: [0, 1],
        y: [0, 1],
        mode: 'lines',
        name: 'Random Baseline (0.50)',
        line: { color: '#64748B', width: 1.5, dash: 'dash' },
      },
    ];
  }, [scModel]);

  return (
    <div className="space-y-3.5">
      <DataSourceBanner
        queries={[modelQ]}
        label="MODEL EVALUATION"
        message={
          modelQ.origin === 'MOCK'
            ? 'These metrics are illustrative placeholders, not evaluation results of a trained model.'
            : 'Metrics are measured on held-out data (chronological split) by the backend training pipeline. Models flagged Demo are trained on synthetic data.'
        }
      />

      {/* Filter Bar */}
      <Panel
        title="Tyre Degradation Models (DEMO)"
        subtitle="Illustrative benchmark comparison: LSTM vs GRU vs Baseline Regression"
        accentTop
        rightSlot={
          <div className="flex flex-wrap items-center gap-1.5">
            {(['ALL', 'Demo model', 'Trained model', 'Not trained'] as const).map((st) => (
              <button
                key={st}
                type="button"
                onClick={() => setStatusFilter(st)}
                className={`rounded border px-2 py-1 font-mono text-[10px] font-semibold ${
                  statusFilter === st
                    ? 'border-[#E10600] bg-[#E10600]/20 text-white'
                    : 'border-[#232834] bg-[#0F1218] text-[#8A93A2] hover:text-white'
                }`}
              >
                {st}
              </button>
            ))}
          </div>
        }
      >
        {filteredModels.length === 0 ? (
          <div className="rounded border border-[#232834] bg-[#0F1218] py-8 text-center text-xs text-[#8A93A2]">
            No models currently have status &ldquo;{statusFilter}&rdquo; in this demo snapshot.
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-3 lg:grid-cols-3">
            {filteredModels.map((model) => {
              const badgeStyle =
                model.status === 'Trained model'
                  ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300'
                  : model.status === 'Demo model'
                  ? 'border-amber-500/40 bg-amber-500/15 text-amber-300'
                  : 'border-[#374053] bg-[#171C25] text-[#9CA3AF]';

              return (
                <div
                  key={model.id}
                  className="rounded border border-[#232834] bg-[#0F1218] p-3"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <Cpu className="h-4 w-4 text-sky-400" />
                      <div>
                        <div className="text-xs font-bold text-white">{model.name}</div>
                        <div className="text-[11px] text-[#8A93A2]">{model.architecture}</div>
                      </div>
                    </div>
                    <span className={`shrink-0 rounded border px-1.5 py-0.5 font-mono text-[10px] font-semibold ${badgeStyle}`}>
                      {model.status}
                    </span>
                  </div>

                  <div className="mt-3 grid grid-cols-3 gap-2">
                    <KpiStat compact label="MAE (DEMO)" value={`${model.maeSec.toFixed(3)}s`} tone="positive" />
                    <KpiStat compact label="RMSE (DEMO)" value={`${model.rmseSec.toFixed(3)}s`} tone="accent" />
                    <KpiStat compact label="R² (DEMO)" value={model.r2Score.toFixed(3)} />
                  </div>

                  <div className="mt-2.5 flex items-center justify-between border-t border-[#1D222D] pt-2 font-mono text-[10px] text-[#8A93A2]">
                    <span>Latency: {model.inferenceLatencyMs} ms</span>
                    <span>{model.trainingSamples}</span>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </Panel>

      {/* Horizon Error & Safety Car Evaluation */}
      <div className="grid grid-cols-1 gap-3.5 lg:grid-cols-12">
        <Panel
          title="Forecast Horizon MAE Comparison (DEMO)"
          subtitle="Illustrative error growth across +1 to +10 lap forecast horizons"
          className="lg:col-span-6"
        >
          <div className="h-[280px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={horizonComparisonData} margin={{ top: 10, right: 12, left: 0, bottom: 0 }}>
                <CartesianGrid stroke="#1E2430" strokeDasharray="3 3" />
                <XAxis dataKey="horizon" stroke="#677182" fontSize={11} />
                <YAxis
                  stroke="#677182"
                  fontSize={11}
                  tickFormatter={(v: number) => `${v.toFixed(2)}s`}
                  width={48}
                />
                <Tooltip
                  contentStyle={{
                    backgroundColor: '#141820',
                    borderColor: '#2E3545',
                    fontSize: '11px',
                    fontFamily: 'JetBrains Mono, monospace',
                  }}
                  formatter={(v: number) => `${v.toFixed(3)}s MAE (Demo)`}
                />
                <Legend wrapperStyle={{ fontSize: '11px' }} />
                <Bar dataKey="LSTM" fill="#F59E0B" radius={[3, 3, 0, 0]} />
                <Bar dataKey="GRU" fill="#38BDF8" radius={[3, 3, 0, 0]} />
                <Bar dataKey="Baseline" fill="#64748B" radius={[3, 3, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Panel>

        <Panel
          title="Safety Car Classification Model (DEMO)"
          subtitle={scModel.name}
          className="lg:col-span-6"
          rightSlot={
            <span className="inline-flex items-center gap-1 rounded border border-amber-500/40 bg-amber-500/10 px-2 py-0.5 font-mono text-[10px] font-semibold text-amber-300">
              <ShieldAlert className="h-3 w-3" /> {scModel.status}
            </span>
          }
        >
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            <KpiStat compact label="Precision (DEMO)" value={scModel.precision.toFixed(2)} tone="positive" />
            <KpiStat compact label="Recall (DEMO)" value={scModel.recall.toFixed(2)} tone="accent" />
            <KpiStat compact label="F1 Score (DEMO)" value={scModel.f1Score.toFixed(2)} tone="warning" />
            <KpiStat compact label="ROC-AUC (DEMO)" value={scModel.rocAuc.toFixed(2)} tone="positive" />
          </div>

          <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-12">
            <div className="sm:col-span-8">
              <PlotlyChart
                height={215}
                data={rocData}
                layout={{
                  margin: { t: 18, r: 10, b: 36, l: 42 },
                  xaxis: { title: { text: 'False Positive Rate', font: { size: 10 } }, range: [0, 1] },
                  yaxis: { title: { text: 'True Positive Rate', font: { size: 10 } }, range: [0, 1] },
                }}
              />
            </div>

            <div className="flex flex-col justify-center space-y-1.5 sm:col-span-4">
              <div className="text-[10px] font-semibold uppercase tracking-wider text-[#8A93A2]">
                Confusion Matrix (Demo)
              </div>
              <div className="grid grid-cols-2 gap-1.5 text-center font-mono text-xs">
                <div className="rounded border border-emerald-500/40 bg-emerald-500/15 p-2">
                  <div className="text-[9px] text-emerald-300">TP</div>
                  <div className="font-bold text-white">{scModel.confusionMatrix.tp}</div>
                </div>
                <div className="rounded border border-amber-500/40 bg-amber-500/15 p-2">
                  <div className="text-[9px] text-amber-300">FP</div>
                  <div className="font-bold text-white">{scModel.confusionMatrix.fp}</div>
                </div>
                <div className="rounded border border-red-500/40 bg-red-500/15 p-2">
                  <div className="text-[9px] text-red-300">FN</div>
                  <div className="font-bold text-white">{scModel.confusionMatrix.fn}</div>
                </div>
                <div className="rounded border border-[#232834] bg-[#0F1218] p-2">
                  <div className="text-[9px] text-[#8A93A2]">TN</div>
                  <div className="font-bold text-white">{scModel.confusionMatrix.tn}</div>
                </div>
              </div>
            </div>
          </div>
        </Panel>
      </div>
    </div>
  );
};
