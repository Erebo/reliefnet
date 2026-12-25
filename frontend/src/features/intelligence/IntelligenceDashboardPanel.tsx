/**
 * ReliefNet — Intelligence Dashboard.
 *
 * Renders the four product-intelligence surfaces on one screen:
 *
 *   1. Operational gap alerts
 *   2. Auto-triage queue (location-aware priority scoring)
 *   3. Duplicate / similarity detection
 *   4. Resource recommendations and demand-vs-capacity forecast
 *
 * Everything comes from the live API.  When a request fails the section
 * says so rather than showing an empty state that could be mistaken for
 * "nothing to report".
 */

import React, { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowRight,
  BrainCircuit,
  CheckCircle2,
  Copy,
  Layers,
  Loader2,
  MapPin,
  RefreshCw,
  ShieldAlert,
  TrendingDown,
  Truck,
} from 'lucide-react';

import { intelligenceApi } from '../../api/intelligenceApi';
import { normaliseDashboard } from './dashboardShape';
import { SideDrawer } from '../../components/ui/SideDrawer';
import { ErrorBoundary } from '../../components/ui/ErrorBoundary';
import { formatDate } from '../../lib/utils';
import type {
  DuplicateReport,
  ForecastSummary,
  IntelligenceDashboard,
  TriageQueue,
} from '../../api/intelligence';

const PRIORITY_STYLE: Record<string, { chip: string; bar: string; dot: string }> = {
  CRITICAL: { chip: 'bg-red-50 text-red-700 border-red-200', bar: 'bg-red-500', dot: 'bg-red-500' },
  HIGH: { chip: 'bg-orange-50 text-orange-700 border-orange-200', bar: 'bg-orange-500', dot: 'bg-orange-500' },
  MEDIUM: { chip: 'bg-amber-50 text-amber-700 border-amber-200', bar: 'bg-amber-400', dot: 'bg-amber-400' },
  LOW: { chip: 'bg-slate-50 text-slate-600 border-slate-200', bar: 'bg-slate-400', dot: 'bg-slate-400' },
};

const TREND_STYLE: Record<string, { chip: string; label: string }> = {
  SHORTFALL: { chip: 'bg-red-50 text-red-700 border-red-200', label: 'Shortfall' },
  STEADY: { chip: 'bg-blue-50 text-blue-700 border-blue-200', label: 'Steady' },
  COVERED: { chip: 'bg-emerald-50 text-emerald-700 border-emerald-200', label: 'Covered' },
};

const GAP_SEVERITY_STYLE: Record<string, string> = {
  CRITICAL: 'bg-red-50 text-red-700 border-red-200',
  SEVERE: 'bg-orange-50 text-orange-700 border-orange-200',
  MODERATE: 'bg-amber-50 text-amber-700 border-amber-200',
  LOW: 'bg-slate-50 text-slate-600 border-slate-200',
};

/**
 * The dashboard payload drives several `.length` and `.map()` calls below.
 * A missing or non-array field would throw during render and blank the
 * whole page, so normalise the response into a shape that is safe to read.
 */

type SectionStatus = 'idle' | 'loading' | 'ready' | 'error';

interface IntelligenceDashboardContentProps {
  onOpenReport?: (reportId: number) => void;
}

export const IntelligenceDashboardContent: React.FC<IntelligenceDashboardContentProps> = ({
  onOpenReport,
}) => {
  const navigate = useNavigate();

  const [status, setStatus] = useState<SectionStatus>('loading');
  const [error, setError] = useState<string | null>(null);
  const [data, setData] = useState<IntelligenceDashboard | null>(null);

  const [selectedUpazila, setSelectedUpazila] = useState<string>('');
  const [availableSectors, setAvailableSectors] = useState<string[]>([]);

  const load = useCallback(async () => {
    setStatus('loading');
    setError(null);
    try {
      const response = await intelligenceApi.dashboard(
        selectedUpazila || undefined,
        10,
      );
      const normalised = normaliseDashboard(response.data);
      setData(normalised);
      const rowSectors = (normalised.forecast?.rows ?? []).map((r) => r.upazila).filter(Boolean);
      if (rowSectors.length > 0) {
        setAvailableSectors((prev) => Array.from(new Set([...prev, ...rowSectors])).sort());
      }
      setStatus('ready');
    } catch (err: any) {
      // Prefer the interceptor's message (which explains a misrouted or 404
      // base URL) over the generic server detail, which is usually just
      // "Not Found" and tells the reader nothing actionable.
      setError(
        err?.message ||
          err?.response?.data?.detail ||
          'Could not reach the intelligence API',
      );
      setStatus('error');
    }
  }, [selectedUpazila]);

  useEffect(() => {
    load();
  }, [load]);

  const triage: TriageQueue | undefined = data?.triage;
  const duplicates: DuplicateReport | undefined = data?.duplicates;
  const forecast: ForecastSummary | undefined = data?.forecast;

  return (
    <section className="space-y-3">
      {/* ── Controls (title lives in the drawer header) ─────────────── */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <select
            value={selectedUpazila}
            onChange={(e) => setSelectedUpazila(e.target.value)}
            className="px-2.5 py-1.5 text-[11px] font-semibold bg-white border border-slate-200 rounded-lg text-slate-700 focus:outline-none focus:ring-2 focus:ring-indigo-200"
          >
            <option value="">All sectors</option>
            {availableSectors.map((sector) => (
              <option key={sector} value={sector}>
                {sector}
              </option>
            ))}
          </select>
          <button
            onClick={load}
            disabled={status === 'loading'}
            className="flex items-center gap-1.5 px-2.5 py-1.5 bg-white hover:bg-slate-50 border border-slate-200 text-slate-700 text-[11px] font-bold rounded-lg transition-colors disabled:opacity-50"
          >
            <RefreshCw className={`w-3 h-3 ${status === 'loading' ? 'animate-spin' : ''}`} />
            Refresh
          </button>
        </div>

        {data && (
          <div className="text-[10px] font-mono text-slate-500">
            LIVE DB · {data.gap_count} gap{data.gap_count === 1 ? '' : 's'} · {data.triage.queue_length} queued
            {(data as any).generated_at ? ` · ${formatDate((data as any).generated_at)}` : ''}
          </div>
        )}
      </div>

      {status === 'loading' && (
        <div className="bg-white border border-slate-200 rounded-xl p-8 flex items-center justify-center gap-2 text-xs text-slate-500">
          <Loader2 className="w-4 h-4 animate-spin" />
          Loading live intelligence…
        </div>
      )}

      {status === 'error' && (
        <div className="bg-red-50 border border-red-200 rounded-xl p-4 flex items-start gap-2.5">
          <AlertTriangle className="w-4 h-4 text-red-600 flex-shrink-0 mt-0.5" />
          <div className="min-w-0">
            <div className="text-xs font-black text-red-800">Intelligence unavailable</div>
            <div className="text-[11px] text-red-700 mt-0.5 break-words">{error}</div>
            {/404|No API route/i.test(error ?? '') && (
              <div className="text-[10px] text-red-600 mt-1.5 font-mono leading-relaxed bg-red-100/60 border border-red-200 rounded-lg p-2">
                The frontend is deployed but no backend serves the API. Point
                VITE_API_BASE_URL at the deployed backend (e.g.
                https://&lt;backend&gt;/api/v1) and rebuild.
              </div>
            )}
            <button
              onClick={load}
              className="mt-2 px-2.5 py-1 bg-red-600 hover:bg-red-700 text-white text-[10px] font-bold rounded-lg"
            >
              Retry
            </button>
          </div>
        </div>
      )}

      {status === 'ready' && data && (
        <div className="space-y-3">

          {/* ── Intelligence KPI strip ──────────────────────────────── */}
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            {[
              {
                icon: ShieldAlert,
                label: 'Operational Gaps',
                value: data.gap_count,
                sub: data.gap_count ? 'needs attention' : 'all clear',
                color: 'text-red-600',
                bg: 'bg-red-50',
              },
              {
                icon: Layers,
                label: 'Duplicate Clusters',
                value: duplicates?.cluster_count ?? 0,
                sub: `${duplicates?.duplicate_pair_count ?? 0} similar pairs`,
                color: 'text-purple-600',
                bg: 'bg-purple-50',
              },
              {
                icon: AlertTriangle,
                label: 'Triage Queue',
                value: triage?.queue_length ?? 0,
                sub: 'reports awaiting dispatch',
                color: 'text-orange-600',
                bg: 'bg-orange-50',
              },
              {
                icon: TrendingDown,
                label: 'Sector Shortfall',
                value: forecast?.total_shortfall ?? 0,
                sub: `${forecast?.sectors_in_shortfall ?? 0} sector(s) short`,
                color: 'text-amber-600',
                bg: 'bg-amber-50',
              },
            ].map((k) => (
              <div key={k.label} className="bg-white border border-slate-200 rounded-xl p-3 shadow-sm">
                <div className="flex items-center justify-between mb-1.5">
                  <span className="text-[10px] font-bold text-slate-500 uppercase tracking-wider">
                    {k.label}
                  </span>
                  <span className={`${k.bg} ${k.color} p-1.5 rounded-lg`}>
                    <k.icon className="w-3.5 h-3.5" />
                  </span>
                </div>
                <div className="text-lg font-black text-slate-900 font-mono">{k.value}</div>
                <div className="text-[10px] text-slate-400 mt-0.5">{k.sub}</div>
              </div>
            ))}
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">

            {/* ── Gap alerts ──────────────────────────────────────── */}
            <div className="bg-white border border-slate-200 rounded-xl shadow-sm">
              <div className="px-4 py-3 border-b border-slate-100 flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <ShieldAlert className="w-4 h-4 text-red-600" />
                  <h3 className="text-[11px] font-black text-slate-900 uppercase tracking-wider">
                    Operational Gaps
                  </h3>
                </div>
                <span className="text-[10px] text-slate-400 font-mono">{data.gap_count} open</span>
              </div>
              <div className="p-3 space-y-2 max-h-72 overflow-y-auto">
                {data.gaps.length === 0 && (
                  <div className="flex items-center gap-2 text-[11px] text-emerald-700 bg-emerald-50 border border-emerald-200 rounded-lg px-3 py-2.5">
                    <CheckCircle2 className="w-3.5 h-3.5 flex-shrink-0" />
                    No operational gaps detected.
                  </div>
                )}
                {data.gaps.map((gap, i) => (
                  <div key={gap.id ?? i} className="border border-slate-200 rounded-lg p-3 hover:border-slate-300 transition-colors">
                    <div className="flex items-start justify-between gap-2">
                      <div className="text-[11px] font-black text-slate-900 leading-snug">
                        {gap.title}
                      </div>
                      <span
                        className={`text-[9px] font-black uppercase px-1.5 py-0.5 rounded border flex-shrink-0 ${
                          GAP_SEVERITY_STYLE[gap.severity] ?? GAP_SEVERITY_STYLE.LOW
                        }`}
                      >
                        {gap.severity}
                      </span>
                    </div>
                    <div className="flex items-center gap-2 mt-1.5 flex-wrap">
                      <span className="text-[9px] font-bold uppercase px-1.5 py-0.5 rounded bg-slate-100 text-slate-600">
                        {gap.gap_type}
                      </span>
                      {gap.upazila && (
                        <span className="text-[10px] text-slate-500 flex items-center gap-0.5">
                          <MapPin className="w-2.5 h-2.5" />
                          {gap.upazila}
                        </span>
                      )}
                      <span className="text-[10px] text-slate-400 font-mono">
                        {gap.report_count} reports · {gap.verified_households_affected} households
                      </span>
                    </div>
                    {gap.recommended_action && (
                      <div className="mt-2 text-[10px] text-slate-600 bg-slate-50 border border-slate-100 rounded-md px-2 py-1.5 leading-relaxed">
                        <span className="font-bold text-slate-700">Action:</span>{' '}
                        {gap.recommended_action}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>

            {/* ── Auto-triage queue ────────────────────────────────── */}
            <div className="bg-white border border-slate-200 rounded-xl shadow-sm">
              <div className="px-4 py-3 border-b border-slate-100 flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <BrainCircuit className="w-4 h-4 text-indigo-600" />
                  <h3 className="text-[11px] font-black text-slate-900 uppercase tracking-wider">
                    Auto-Triage Priority
                  </h3>
                </div>
                <span className="text-[10px] text-slate-400 font-mono">
                  {triage?.queue_length ?? 0} queued
                </span>
              </div>
              <div className="p-3 space-y-2 max-h-72 overflow-y-auto">
                {triage?.items.length === 0 && (
                  <div className="flex items-center gap-2 text-[11px] text-slate-500 bg-slate-50 border border-slate-200 rounded-lg px-3 py-2.5">
                    <CheckCircle2 className="w-3.5 h-3.5 flex-shrink-0" />
                    Nothing is waiting to be dispatched.
                  </div>
                )}
                {triage?.items.map((item) => {
                  const style = PRIORITY_STYLE[item.priority] ?? PRIORITY_STYLE.LOW;
                  return (
                    <div key={item.report_id} className="border border-slate-200 rounded-lg p-3 hover:border-slate-300 transition-colors">
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex items-center gap-2 min-w-0">
                          <span className={`w-2 h-2 rounded-full flex-shrink-0 ${style.dot}`} />
                          <span className="text-[11px] font-black text-slate-900">
                            Report #{item.report_id}
                          </span>
                          <span className={`text-[9px] font-black uppercase px-1.5 py-0.5 rounded border ${style.chip}`}>
                            {item.priority}
                          </span>
                        </div>
                        <span className="text-xs font-black font-mono text-slate-900 flex-shrink-0">
                          {Math.round(item.score)}
                          <span className="text-[9px] text-slate-400 font-medium">/100</span>
                        </span>
                      </div>

                      {/* Score bar */}
                      <div className="mt-2 h-1.5 bg-slate-100 rounded-full overflow-hidden">
                        <div
                          className={`h-full ${style.bar} rounded-full transition-all`}
                          style={{ width: `${Math.min(100, Math.max(2, item.score))}%` }}
                        />
                      </div>

                      <div className="mt-2 text-[10px] text-slate-600 leading-relaxed">
                        {item.rationale}
                      </div>

                      {/* Contributing signals */}
                      <div className="mt-2 flex flex-wrap gap-1">
                        {item.signals
                          .filter((s) => s.points > 0)
                          .map((s) => (
                            <span
                              key={s.label}
                              title={s.detail}
                              className="text-[9px] font-semibold px-1.5 py-0.5 rounded bg-slate-100 text-slate-600 border border-slate-200"
                            >
                              {s.label} +{Math.round(s.points)}
                            </span>
                          ))}
                      </div>

                      <button
                        onClick={() => {
                          if (onOpenReport) {
                            onOpenReport(item.report_id);
                          } else {
                            navigate(`/reports/${item.report_id}`);
                          }
                        }}
                        className="mt-2 flex items-center gap-1 text-[10px] font-bold text-indigo-600 hover:text-indigo-700"
                      >
                        Open report <ArrowRight className="w-3 h-3" />
                      </button>
                    </div>
                  );
                })}
              </div>
            </div>

            {/* ── Duplicate detection ──────────────────────────────── */}
            <div className="bg-white border border-slate-200 rounded-xl shadow-sm">
              <div className="px-4 py-3 border-b border-slate-100 flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Copy className="w-4 h-4 text-purple-600" />
                  <h3 className="text-[11px] font-black text-slate-900 uppercase tracking-wider">
                    Duplicate Detection
                  </h3>
                </div>
                <span className="text-[10px] text-slate-400 font-mono">
                  {duplicates?.cluster_count ?? 0} clusters
                </span>
              </div>
              <div className="p-3 space-y-2 max-h-72 overflow-y-auto">
                {duplicates?.clusters.length === 0 && (
                  <div className="flex items-center gap-2 text-[11px] text-emerald-700 bg-emerald-50 border border-emerald-200 rounded-lg px-3 py-2.5">
                    <CheckCircle2 className="w-3.5 h-3.5 flex-shrink-0" />
                    No duplicate reports detected.
                  </div>
                )}
                {duplicates?.clusters.map((cluster) => (
                  <div key={cluster.cluster_id} className="border border-purple-200 bg-purple-50/40 rounded-lg p-3">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[11px] font-black text-slate-900">
                        Cluster #{cluster.cluster_id}
                      </span>
                      <span className="text-[9px] font-black uppercase px-1.5 py-0.5 rounded bg-purple-100 text-purple-700 border border-purple-200">
                        {Math.round(cluster.max_score * 100)}% match
                      </span>
                    </div>
                    <div className="mt-1.5 flex flex-wrap gap-1">
                      {cluster.report_ids.map((rid) => (
                        <button
                          key={rid}
                          onClick={() => {
                            if (onOpenReport) {
                              onOpenReport(rid);
                            } else {
                              navigate(`/reports/${rid}`);
                            }
                          }}
                          className={`text-[10px] font-mono font-bold px-1.5 py-0.5 rounded border ${
                            rid === cluster.representative_report_id
                              ? 'bg-slate-900 text-white border-slate-900'
                              : 'bg-white text-slate-600 border-slate-300 hover:border-slate-400'
                          }`}
                        >
                          #{rid}
                        </button>
                      ))}
                    </div>
                    <div className="mt-2 text-[10px] text-slate-600 leading-relaxed">
                      {cluster.reason}
                    </div>
                    {cluster.report_ids.length > 1 && (
                      <div className="mt-1.5 text-[9px] font-bold uppercase text-purple-700">
                        {cluster.report_ids.length - 1} report(s) may be double-counted
                      </div>
                    )}
                  </div>
                ))}

                {duplicates?.pairs.length ? (
                  <details className="text-[10px] text-slate-500">
                    <summary className="cursor-pointer font-semibold hover:text-slate-700">
                      View {duplicates.pairs.length} scored pair(s)
                    </summary>
                    <div className="mt-1.5 space-y-1.5">
                      {duplicates.pairs.map((p, i) => (
                        <div key={`${p.report_a_id}-${p.report_b_id}-${i}`} className="text-[10px] text-slate-600 border border-slate-200 rounded-md px-2 py-1.5">
                          <span className="font-mono font-bold">
                            #{p.report_a_id} ↔ #{p.report_b_id}
                          </span>
                          <span className="text-slate-400 font-mono ml-1">
                            {Math.round(p.score * 100)}%
                          </span>
                          <div className="text-slate-500 mt-0.5">{p.reason}</div>
                        </div>
                      ))}
                    </div>
                  </details>
                ) : null}
              </div>
            </div>

            {/* ── Forecast + recommendations ───────────────────────── */}
            <div className="bg-white border border-slate-200 rounded-xl shadow-sm">
              <div className="px-4 py-3 border-b border-slate-100 flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Truck className="w-4 h-4 text-emerald-600" />
                  <h3 className="text-[11px] font-black text-slate-900 uppercase tracking-wider">
                    Demand vs Capacity
                  </h3>
                </div>
                <span className="text-[10px] text-slate-400 font-mono">
                  {forecast?.sectors_analysed ?? 0} sectors
                </span>
              </div>
              <div className="p-3 space-y-2 max-h-72 overflow-y-auto">
                {forecast?.rows.length === 0 && (
                  <div className="flex items-center gap-2 text-[11px] text-slate-500 bg-slate-50 border border-slate-200 rounded-lg px-3 py-2.5">
                    No open demand in any sector.
                  </div>
                )}
                {forecast?.rows.map((row) => {
                  const style = TREND_STYLE[row.trend] ?? TREND_STYLE.COVERED;
                  const pct = Math.round(Math.min(1, row.coverage_ratio) * 100);
                  return (
                    <div key={row.upazila} className="border border-slate-200 rounded-lg p-3">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-[11px] font-black text-slate-900">{row.upazila}</span>
                        <span className={`text-[9px] font-black uppercase px-1.5 py-0.5 rounded border ${style.chip}`}>
                          {style.label}
                        </span>
                      </div>

                      <div className="mt-2 h-1.5 bg-slate-100 rounded-full overflow-hidden">
                        <div
                          className={`h-full rounded-full transition-all ${
                            row.trend === 'SHORTFALL' ? 'bg-red-500' : 'bg-emerald-500'
                          }`}
                          style={{ width: `${Math.max(2, pct)}%` }}
                        />
                      </div>

                      <div className="mt-2 flex flex-wrap gap-x-3 gap-y-1 text-[10px] font-mono text-slate-500">
                        <span>need {row.required_quantity}</span>
                        <span>have {row.available_capacity}</span>
                        {row.projected_shortfall > 0 && (
                          <span className="text-red-600 font-bold">short {row.projected_shortfall}</span>
                        )}
                        <span className="text-slate-400">
                          {row.households_in_need} households · {row.open_reports} reports
                        </span>
                      </div>

                      <div className="mt-1.5 text-[10px] text-slate-600 leading-relaxed">{row.detail}</div>
                    </div>
                  );
                })}
              </div>
            </div>
          </div>

          {/* ── Recommended providers for the selected sector ─────── */}
          {selectedUpazila && data.coverage && (
            <div className="bg-white border border-slate-200 rounded-xl shadow-sm">
              <div className="px-4 py-3 border-b border-slate-100 flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Truck className="w-4 h-4 text-emerald-600" />
                  <h3 className="text-[11px] font-black text-slate-900 uppercase tracking-wider">
                    Recommended Providers · {selectedUpazila}
                  </h3>
                </div>
                <span
                  className={`text-[9px] font-black uppercase px-1.5 py-0.5 rounded border ${
                    data.coverage.fully_covered
                      ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                      : 'bg-red-50 text-red-700 border-red-200'
                  }`}
                >
                  {data.coverage.fully_covered ? 'Fully covered' : 'Shortfall'}
                </span>
              </div>
              <div className="p-3 grid grid-cols-1 md:grid-cols-2 gap-2">
                {data.recommendations[0]?.providers.length === 0 && (
                  <div className="text-[11px] text-slate-500 bg-slate-50 border border-slate-200 rounded-lg px-3 py-2.5 md:col-span-2">
                    No verified provider currently holds stock matching this sector&rsquo;s needs.
                  </div>
                )}
                {data.recommendations[0]?.providers.map((p) => (
                  <div key={p.provider_id} className="border border-slate-200 rounded-lg p-3">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[11px] font-black text-slate-900">
                        #{p.rank} {p.provider_name}
                      </span>
                      {p.in_operating_area && (
                        <span className="text-[9px] font-black uppercase px-1.5 py-0.5 rounded bg-emerald-50 text-emerald-700 border border-emerald-200">
                          In area
                        </span>
                      )}
                    </div>
                    <div className="mt-1 text-[10px] text-slate-500 font-mono">{p.provider_type} · {p.phone}</div>
                    <div className="mt-1.5 flex flex-wrap gap-1">
                      {p.matched_categories.map((c) => (
                        <span key={c} className="text-[9px] font-semibold px-1.5 py-0.5 rounded bg-slate-100 text-slate-600 border border-slate-200">
                          {c}
                        </span>
                      ))}
                    </div>
                    <div className="mt-2 text-[10px] text-slate-600 leading-relaxed">{p.reasoning}</div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </section>
  );
};

// ─── Drawer wrapper ──────────────────────────────────────────────────────────

/**
 * Compact trigger that opens the intelligence dashboard in a side drawer.
 *
 * The dashboard is a dense, live surface. Keeping it behind a button leaves
 * the overview page uncrowded while the data stays one click away.
 */
interface IntelligenceDrawerProps {
  criticalGapsCount?: number;
  onSelectReport?: (reportId: number) => void;
}

export const IntelligenceDrawer: React.FC<IntelligenceDrawerProps> = ({
  criticalGapsCount,
  onSelectReport,
}) => {
  const [isOpen, setIsOpen] = useState(false);

  const handleOpenReport = (reportId: number) => {
    setIsOpen(false);
    if (onSelectReport) {
      onSelectReport(reportId);
    }
  };

  return (
    <>
      <button
        type="button"
        onClick={() => setIsOpen(true)}
        className="group min-h-[40px] inline-flex items-center gap-2 px-3.5 py-2 bg-white hover:bg-slate-50 border border-slate-300 text-slate-800 rounded-lg text-xs font-semibold transition-colors"
        aria-haspopup="dialog"
        aria-expanded={isOpen}
      >
        <BrainCircuit className="w-4 h-4 text-slate-700" aria-hidden="true" />
        <span>Intelligence Drawer</span>
        {typeof criticalGapsCount === 'number' && (
          <span
            className={`px-1.5 py-0.5 rounded font-mono text-xs font-semibold ${
              criticalGapsCount > 0
                ? 'bg-red-50 text-red-800 border border-red-200'
                : 'bg-slate-100 text-slate-700 border border-slate-200'
            }`}
          >
            {criticalGapsCount} {criticalGapsCount === 1 ? 'Gap' : 'Gaps'}
          </span>
        )}
        <ArrowRight className="w-3.5 h-3.5 text-slate-500 group-hover:translate-x-0.5 transition-transform" aria-hidden="true" />
      </button>

      <SideDrawer
        isOpen={isOpen}
        onClose={() => setIsOpen(false)}
        title="Intelligence & Gap Dashboard"
        subtitle="Auto-triage, duplicate detection, resource matching and demand forecast"
        icon={BrainCircuit}
        width="xl"
      >
        <ErrorBoundary label="Intelligence dashboard">
          <IntelligenceDashboardContent onOpenReport={onSelectReport ? handleOpenReport : undefined} />
        </ErrorBoundary>
      </SideDrawer>
    </>
  );
};
