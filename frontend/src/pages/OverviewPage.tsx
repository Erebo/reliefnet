import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import {
  MessageSquare, ShieldCheck, Truck,
  AlertTriangle, MapPin, ArrowRight,
  RefreshCw, X, ExternalLink, Loader2
} from 'lucide-react';

import { apiClient } from '../api/client';
import { useScenario } from '../context/ScenarioContext';
import { IntelligenceDrawer } from '../features/intelligence/IntelligenceDashboardPanel';
import { InlineErrorAlert } from '../components/ui/InlineErrorAlert';
import { Modal } from '../components/ui/Modal';
import { StatusBadge } from '../components/ui/StatusBadge';
import { formatDate, formatTimeAgo, getApiErrorMessage } from '../lib/utils';
import type {
  CommunityReport,
  FloodSimulation,
  Institution,
  OverviewMetrics,
  ReliefAssignment,
} from '../types';

// Reference Flood Scenario metadata (clearly marked historical/simulated)
const FLOOD_SCENARIOS = [
  {
    id: 'feni',
    name: 'Feni & Muhuri River Flood',
    district: 'Feni',
    badge: 'bg-red-600',
    border: 'border-amber-200',
    severity: 'CRITICAL',
    referenceDate: 'Aug 2024 Reference',
    lat: 22.98, lon: 91.41,
  },
  {
    id: 'noakhali',
    name: 'Meghna Coastal Surge',
    district: 'Noakhali',
    badge: 'bg-orange-500',
    border: 'border-amber-200',
    severity: 'SEVERE',
    referenceDate: 'Aug 2024 Reference',
    lat: 22.76, lon: 91.22,
  },
  {
    id: 'sylhet',
    name: 'Sylhet Surma Flash Flood',
    district: 'Sylhet',
    badge: 'bg-amber-500',
    border: 'border-amber-200',
    severity: 'HIGH',
    referenceDate: 'Jun 2024 Reference',
    lat: 25.07, lon: 91.93,
  },
];

const SIMULATED_SMS_SAMPLES: Record<string, { sender: string; message: string }> = {
  feni: {
    sender: '+8801799445566',
    message: 'Sonagazi Sadar e pani 4 feet uthse. 12 poribar panibondi, boat rescue o dry food dorkar.',
  },
  noakhali: {
    sender: '+8801799445577',
    message: 'Companiganj Musapur e tidal water dhukse. 20 family trapped, drinking water o rescue boat dorkar.',
  },
  sylhet: {
    sender: '+8801799445588',
    message: 'Gowainghat haor e pani barse. 15 poribar school shelter e, food o medicine dorkar.',
  },
};

const REPORT_STATUS_DISPLAY: Record<string, { label: string; color: string; dot: string }> = {
  UNVERIFIED:           { label: 'Pending Review', color: 'bg-slate-100 text-slate-700 border-slate-200', dot: 'bg-slate-400' },
  PENDING_VERIFICATION: { label: 'Pending Review', color: 'bg-orange-50 text-orange-700 border-orange-200', dot: 'bg-orange-500' },
  VERIFIED:             { label: 'Verified', color: 'bg-emerald-50 text-emerald-700 border-emerald-200', dot: 'bg-emerald-500' },
  PARTIALLY_VERIFIED:   { label: 'Partially Verified', color: 'bg-amber-50 text-amber-700 border-amber-200', dot: 'bg-amber-500' },
  IN_PROGRESS:          { label: 'In Progress', color: 'bg-blue-50 text-blue-700 border-blue-200', dot: 'bg-blue-500' },
  RESOLVED:             { label: 'Resolved', color: 'bg-emerald-50 text-emerald-700 border-emerald-200', dot: 'bg-emerald-600' },
  REJECTED:             { label: 'Rejected', color: 'bg-red-50 text-red-700 border-red-200', dot: 'bg-red-500' },
};

const RELIEF_STATUS_DISPLAY = {
  AWAITING_RELIEF:   { label: 'Awaiting Relief', color: 'bg-red-50 text-red-700 border-red-200', dot: 'bg-red-500' },
  RELIEF_DISPATCHED: { label: 'Relief Dispatched', color: 'bg-blue-50 text-blue-700 border-blue-200', dot: 'bg-blue-500' },
  DELIVERED:         { label: 'Delivered ✓', color: 'bg-emerald-50 text-emerald-700 border-emerald-200', dot: 'bg-emerald-600' },
};

function parseNeedsList(needType?: string | null): string[] {
  if (!needType) return [];
  return needType.split(',').map((s) => s.trim()).filter(Boolean);
}

export const OverviewPage: React.FC = () => {
  const navigate = useNavigate();
  const { reportId: routeReportId } = useParams<{ reportId?: string }>();
  const { activeScenarioId } = useScenario();

  const [metrics, setMetrics] = useState<(OverviewMetrics & { last_updated?: string }) | null>(null);
  const [reports, setReports] = useState<CommunityReport[]>([]);
  const [assignments, setAssignments] = useState<ReliefAssignment[]>([]);
  const [institutions, setInstitutions] = useState<Institution[]>([]);
  const [simulations, setSimulations] = useState<FloodSimulation[]>([]);

  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [verifyingReportId, setVerifyingReportId] = useState<number | null>(null);
  const [isSimulatingSMS, setIsSimulatingSMS] = useState(false);
  const [notificationToast, setNotificationToast] = useState<string | null>(null);

  // Report Detail Modal (also supports /reports/:reportId)
  const [inspectedReportId, setInspectedReportId] = useState<number | null>(null);
  const [inspectedReport, setInspectedReport] = useState<CommunityReport | null>(null);
  const [inspectedLoading, setInspectedLoading] = useState(false);
  const [inspectedError, setInspectedError] = useState<string | null>(null);

  const scenario = FLOOD_SCENARIOS.find((s) => s.id === activeScenarioId) || FLOOD_SCENARIOS[0];

  const loadOverviewData = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const [metricsRes, reportsRes, instRes, simRes, asgRes] = await Promise.all([
        apiClient.get<OverviewMetrics & { last_updated?: string }>('/overview/metrics'),
        apiClient.get<CommunityReport[]>('/reports', { params: { limit: 50 } }),
        apiClient.get<Institution[]>('/institutions', { params: { limit: 200 } }),
        apiClient.get<FloodSimulation[]>('/flood/simulations'),
        apiClient.get<ReliefAssignment[]>('/assignments').catch((err) => {
          // VIEWER role cannot list assignments; preserve empty list without failing the page
          if (err?.response?.status === 403) return { data: [] as ReliefAssignment[] };
          throw err;
        }),
      ]);

      setMetrics(metricsRes.data);
      setReports(Array.isArray(reportsRes.data) ? reportsRes.data : []);
      setInstitutions(Array.isArray(instRes.data) ? instRes.data : []);
      setSimulations(Array.isArray(simRes.data) ? simRes.data : []);
      setAssignments(Array.isArray(asgRes.data) ? asgRes.data : []);
    } catch (err) {
      setLoadError(getApiErrorMessage(err, 'Failed to load command overview data from the backend.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadOverviewData();
  }, [loadOverviewData]);

  // Open Report Detail Modal when /reports/:reportId route is visited or selected from Intelligence Drawer
  const openReportDetail = useCallback(async (id: number) => {
    setInspectedReportId(id);
    setInspectedLoading(true);
    setInspectedError(null);
    try {
      const res = await apiClient.get<CommunityReport>(`/reports/${id}`);
      setInspectedReport(res.data);
    } catch (err) {
      setInspectedError(getApiErrorMessage(err, `Could not load report #${id}.`));
      setInspectedReport(null);
    } finally {
      setInspectedLoading(false);
    }
  }, []);

  useEffect(() => {
    if (routeReportId) {
      const parsed = parseInt(routeReportId, 10);
      if (!Number.isNaN(parsed)) {
        void openReportDetail(parsed);
      }
    }
  }, [routeReportId, openReportDetail]);

  const closeReportModal = () => {
    setInspectedReportId(null);
    setInspectedReport(null);
    setInspectedError(null);
    if (routeReportId) {
      navigate('/overview', { replace: true });
    }
  };

  const findMatchingInstitution = (report: CommunityReport): Institution | undefined => {
    if (institutions.length === 0) return undefined;
    return (
      institutions.find(
        (i) =>
          report.upazila &&
          i.upazila.toLowerCase() === report.upazila.toLowerCase() &&
          (!report.union || (i.union && i.union.toLowerCase() === report.union.toLowerCase()))
      ) ||
      institutions.find((i) => report.upazila && i.upazila.toLowerCase() === report.upazila.toLowerCase()) ||
      institutions.find((i) => report.district && i.district.toLowerCase() === report.district.toLowerCase())
    );
  };

  const handleJumpToReportLocation = (report: CommunityReport) => {
    const inst = findMatchingInstitution(report);
    const lat = report.latitude ?? inst?.latitude ?? scenario.lat;
    const lon = report.longitude ?? inst?.longitude ?? scenario.lon;
    const areaLabel = [report.union, report.upazila, report.district].filter(Boolean).join(', ') || scenario.district;
    const params = new URLSearchParams({
      scenario: activeScenarioId,
      lat: String(lat),
      lon: String(lon),
      zoom: '14.5',
      area: areaLabel,
    });
    if (inst) params.set('instId', String(inst.id));
    navigate(`/map?${params.toString()}`);
  };

  const handleSimulateInboundSMS = async () => {
    setIsSimulatingSMS(true);
    setActionError(null);
    const sample = SIMULATED_SMS_SAMPLES[activeScenarioId] || SIMULATED_SMS_SAMPLES.feni;
    try {
      const res = await apiClient.post('/sms/simulate', sample);
      setNotificationToast(
        `Simulated SMS ingested -> Report #${res.data.report_id} (${res.data.upazila || scenario.district}, ${res.data.severity})`
      );
      setTimeout(() => setNotificationToast(null), 6000);
      await loadOverviewData();
    } catch (err) {
      setActionError(getApiErrorMessage(err, 'Failed to simulate inbound SMS.'));
    } finally {
      setIsSimulatingSMS(false);
    }
  };

  const handleVerifyReport = async (reportId: number) => {
    setVerifyingReportId(reportId);
    setActionError(null);
    try {
      await apiClient.patch(`/reports/${reportId}`, { status: 'VERIFIED' });
      await loadOverviewData();
    } catch (err) {
      setActionError(getApiErrorMessage(err, `Failed to verify report #${reportId}.`));
    } finally {
      setVerifyingReportId(null);
    }
  };

  const activeSimulation = useMemo(
    () => simulations.find((s) => s.affected_district.toLowerCase() === scenario.district.toLowerCase()),
    [simulations, scenario.district]
  );

  // Build Relief Need List from verified / in-progress / resolved backend reports
  const reliefNeedRows = useMemo(() => {
    const relevant = reports.filter((r) =>
      ['VERIFIED', 'PARTIALLY_VERIFIED', 'IN_PROGRESS', 'RESOLVED'].includes(r.status)
    );
    return relevant.map((r) => {
      const linkedAssignment =
        (r.assignment_id ? assignments.find((a) => a.id === r.assignment_id) : undefined) ||
        assignments.find(
          (a) =>
            r.upazila &&
            a.destination_upazila.toLowerCase() === r.upazila.toLowerCase() &&
            a.status !== 'CANCELLED'
        );

      let reliefStatus: keyof typeof RELIEF_STATUS_DISPLAY = 'AWAITING_RELIEF';
      if (r.status === 'RESOLVED' || linkedAssignment?.status === 'DELIVERED') {
        reliefStatus = 'DELIVERED';
      } else if (r.status === 'IN_PROGRESS' || linkedAssignment) {
        reliefStatus = 'RELIEF_DISPATCHED';
      }

      return {
        report: r,
        area: [r.union, r.upazila, r.district].filter(Boolean).join(', ') || 'Unspecified Area',
        needs: parseNeedsList(r.need_type),
        reliefStatus,
        reliefBy: linkedAssignment?.provider_name || null,
      };
    });
  }, [reports, assignments]);

  return (
    <div className="max-w-4xl mx-auto py-6 px-4 space-y-7">
      {/* ── Header ──────────────────────────────────────────────────── */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-5 border-b border-slate-200">
        <div>
          <div className="flex flex-wrap items-center gap-2 mb-1">
            <span className="inline-flex items-center px-2 py-0.5 rounded bg-emerald-50 border border-emerald-200 text-[10px] font-mono font-bold text-emerald-700">
              LIVE DB
            </span>
            {metrics?.last_updated && (
              <span className="text-[10px] font-mono text-slate-500">
                Updated {formatDate(metrics.last_updated)}
              </span>
            )}
          </div>
          <h1 className="text-xl font-black text-slate-900 tracking-tight">Command Overview & Pipeline</h1>
          <p className="text-xs text-slate-500 mt-0.5">
            Live database reports, verification status, and relief dispatch pipeline
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={() => void handleSimulateInboundSMS()}
            disabled={isSimulatingSMS}
            className="flex items-center gap-1.5 px-3 py-2 bg-indigo-600 hover:bg-indigo-700 text-white rounded-xl text-xs font-bold transition-all shadow-sm disabled:opacity-50"
            title="Posts a simulated distress SMS to /api/v1/sms/simulate"
          >
            <MessageSquare className="w-3.5 h-3.5" />
            {isSimulatingSMS ? 'Simulating SMS…' : 'Simulate Inbound SMS'}
          </button>

          <button
            onClick={() => navigate('/map')}
            className="flex-shrink-0 flex items-center gap-1.5 px-3.5 py-2 bg-slate-900 hover:bg-slate-700 text-white rounded-xl text-xs font-bold transition-all shadow-sm"
          >
            <MapPin className="w-3.5 h-3.5" /> Open Map <ArrowRight className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      {loadError && (
        <InlineErrorAlert message={loadError} onRetry={() => void loadOverviewData()} disabled={loading} />
      )}

      {actionError && (
        <InlineErrorAlert message={actionError} onRetry={() => setActionError(null)} retryLabel="Dismiss" />
      )}

      {/* ── Gateway Notification Toast ─────────────────────── */}
      {notificationToast && (
        <div className="bg-slate-900 text-white rounded-xl px-4 py-3 border border-slate-800 shadow-xl flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <span className="inline-flex rounded-full h-2.5 w-2.5 bg-emerald-500" />
            <span className="text-xs font-semibold text-slate-200">{notificationToast}</span>
          </div>
          <button onClick={() => setNotificationToast(null)} className="text-slate-400 hover:text-white p-1">
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      )}

      {/* ── Reference Flood Scenario Banner (Clearly Marked Historical/Simulated) ── */}
      <div className={`flex items-center gap-3 px-4 py-2.5 bg-white border-2 ${scenario.border} rounded-xl shadow-sm`}>
        <span className={`w-2.5 h-2.5 rounded-full ${scenario.badge} flex-shrink-0`} />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-1.5 text-[10px] font-bold uppercase tracking-wider">
            <span className="text-amber-700">Reference Flood Scenario</span>
            <span className="px-1.5 py-0.2 bg-amber-100 text-amber-900 border border-amber-300 rounded font-mono">
              SIMULATED · {scenario.referenceDate}
            </span>
            {activeSimulation?.simulated_at && (
              <span className="text-slate-400 font-mono normal-case">
                Seeded {formatDate(activeSimulation.simulated_at)}
              </span>
            )}
          </div>
          <div className="text-xs font-black text-slate-900 flex items-center gap-1.5 mt-0.5">
            <span>{scenario.name}</span>
            <span className="text-[10px] text-slate-500 font-medium">
              ({scenario.district} · Modeled {scenario.severity} — not live flood telemetry)
            </span>
          </div>
        </div>
        <button
          onClick={() => navigate('/map')}
          className="ml-2 px-2.5 py-1 bg-slate-100 hover:bg-slate-200 text-slate-700 text-[10px] font-bold rounded-lg transition-colors flex items-center gap-1 cursor-pointer flex-shrink-0"
          title="Change reference flood scenario on Response Map"
        >
          Change on Map <ExternalLink className="w-3 h-3 text-slate-500" />
        </button>
      </div>

      {/* ── Pipeline Summary KPIs (Live DB) ──────────────────────────── */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        {[
          {
            icon: MessageSquare,
            label: 'Total Reports',
            value: metrics?.total_reports ?? '—',
            sub: `${metrics?.critical_needs ?? 0} critical/severe open`,
            color: 'text-indigo-600',
            bg: 'bg-indigo-50',
          },
          {
            icon: ShieldCheck,
            label: 'Pending Verification',
            value: metrics?.pending_verifications ?? '—',
            sub: 'needs ground check',
            color: 'text-orange-600',
            bg: 'bg-orange-50',
          },
          {
            icon: AlertTriangle,
            label: 'Active Operations',
            value: metrics?.active_operations ?? '—',
            sub: `${metrics?.in_transit ?? 0} in transit`,
            color: 'text-red-600',
            bg: 'bg-red-50',
          },
          {
            icon: Truck,
            label: 'Delivered Aid',
            value: metrics?.delivered_aid ?? '—',
            sub: `${metrics?.critical_gaps ?? 0} critical gap(s)`,
            color: 'text-emerald-600',
            bg: 'bg-emerald-50',
          },
        ].map((k) => (
          <div key={k.label} className="bg-white border border-slate-200 rounded-2xl p-3.5 shadow-sm">
            <div className="flex items-center justify-between mb-2">
              <span className="text-[10px] font-bold text-slate-500 uppercase tracking-wider">{k.label}</span>
              <span className={`${k.bg} ${k.color} p-1.5 rounded-lg`}><k.icon className="w-3.5 h-3.5" /></span>
            </div>
            <div className="text-xl font-black text-slate-900 font-mono">{loading && !metrics ? '…' : k.value}</div>
            <div className="text-[10px] text-slate-500 mt-0.5">{k.sub}</div>
          </div>
        ))}
      </div>

      {/* ── Intelligence & Gap Dashboard (live API, opens in a side drawer) ── */}
      <div className="flex items-center justify-between flex-wrap gap-2">
        <IntelligenceDrawer onSelectReport={(rid) => void openReportDetail(rid)} />
        <button
          onClick={() => void loadOverviewData()}
          disabled={loading}
          className="inline-flex items-center gap-1.5 px-2.5 py-1.5 bg-white hover:bg-slate-50 border border-slate-200 text-slate-700 text-[11px] font-bold rounded-lg transition-colors disabled:opacity-50"
        >
          <RefreshCw className={`w-3 h-3 ${loading ? 'animate-spin' : ''}`} />
          Refresh Overview
        </button>
      </div>

      {/* ── STEP 1: SMS / Community Distress Inbox (Live DB) ─────────── */}
      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <span className="w-5 h-5 rounded-full bg-slate-900 text-white text-[10px] font-black flex items-center justify-center flex-shrink-0">1</span>
            <div>
              <h2 className="text-xs font-black text-slate-900 uppercase tracking-wider">
                Distress Report Inbox ({reports.length})
              </h2>
              <p className="text-[11px] text-slate-500">Live records from /api/v1/reports — persisted in database</p>
            </div>
          </div>
          <span className="text-[10px] text-slate-500 font-mono">LIVE DB</span>
        </div>

        {loading && reports.length === 0 ? (
          <div className="bg-white border border-slate-200 rounded-xl p-6 flex items-center justify-center gap-2 text-xs text-slate-500">
            <Loader2 className="w-4 h-4 animate-spin" />
            Loading distress reports…
          </div>
        ) : reports.length === 0 ? (
          <div className="bg-white border border-slate-200 rounded-xl p-6 text-center text-xs text-slate-500">
            No distress reports recorded in the database yet.
          </div>
        ) : (
          <div className="space-y-2.5">
            {reports.map((rep) => {
              const sc = REPORT_STATUS_DISPLAY[rep.status] || REPORT_STATUS_DISPLAY.UNVERIFIED;
              const needs = parseNeedsList(rep.need_type);
              const inst = findMatchingInstitution(rep);
              const areaTitle = [rep.union, rep.upazila, rep.district].filter(Boolean).join(', ') || 'Unspecified Location';
              const isPending = rep.status === 'UNVERIFIED' || rep.status === 'PENDING_VERIFICATION';

              return (
                <div key={rep.id} className="bg-white border border-slate-200 hover:border-slate-300 rounded-xl p-4 flex flex-col sm:flex-row sm:items-start gap-3.5 transition-all shadow-sm">
                  <div className="flex-shrink-0 w-8 h-8 rounded-full bg-indigo-50 border border-indigo-100 flex items-center justify-center mt-0.5">
                    <MessageSquare className="w-4 h-4 text-indigo-600" />
                  </div>

                  <div className="flex-1 min-w-0 space-y-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <button
                        onClick={() => handleJumpToReportLocation(rep)}
                        className="group flex items-center gap-1.5 bg-red-50 hover:bg-red-100 border border-red-200 hover:border-red-300 text-red-800 px-2.5 py-1 rounded-lg text-xs font-bold transition-all shadow-xs cursor-pointer"
                        title="Click to jump to this location on Response Map"
                      >
                        <MapPin className="w-3.5 h-3.5 text-red-600 group-hover:scale-110 transition-transform" />
                        <span>{areaTitle}</span>
                        {inst && (
                          <span className="text-[10px] text-red-600/80 font-medium">· {inst.name}</span>
                        )}
                        <ExternalLink className="w-3 h-3 text-red-500 group-hover:translate-x-0.5 transition-transform" />
                      </button>

                      <span className="px-1.5 py-0.5 bg-slate-100 border border-slate-200 rounded text-[10px] font-mono text-slate-600">
                        #{rep.id} · {rep.source}
                      </span>
                      {rep.sender_phone && (
                        <span className="text-[10px] text-slate-500 font-mono">{rep.sender_phone}</span>
                      )}
                      <span className="text-[10px] text-slate-500" title={formatDate(rep.created_at)}>
                        · {formatDate(rep.created_at)} ({formatTimeAgo(rep.created_at)})
                      </span>
                    </div>

                    <p className="text-xs text-slate-800 leading-relaxed bg-slate-50 border border-slate-100 rounded-lg p-2.5 italic">
                      "{rep.raw_message}"
                    </p>

                    <div className="flex flex-wrap items-center gap-1.5">
                      {needs.length > 0 ? (
                        needs.map((nd) => (
                          <span key={nd} className="px-2 py-0.5 bg-slate-100 text-slate-700 border border-slate-200 rounded-full text-[9px] font-semibold">
                            {nd}
                          </span>
                        ))
                      ) : (
                        <span className="text-[10px] text-slate-400">No need categories specified</span>
                      )}
                      {rep.households_affected ? (
                        <span className="text-[10px] text-slate-500 font-mono ml-1">
                          · {rep.households_affected} households
                        </span>
                      ) : null}
                    </div>
                  </div>

                  <div className="flex-shrink-0 flex flex-col items-end gap-2">
                    <span className={`px-2.5 py-1 border rounded-full text-[10px] font-bold flex items-center gap-1.5 ${sc.color}`}>
                      <span className={`w-1.5 h-1.5 rounded-full ${sc.dot}`} />
                      {sc.label}
                    </span>

                    <div className="flex items-center gap-1.5">
                      <button
                        onClick={() => void openReportDetail(rep.id)}
                        className="px-2 py-1 bg-white hover:bg-slate-50 border border-slate-200 text-slate-700 rounded-lg text-[10px] font-bold transition-colors cursor-pointer"
                      >
                        Details
                      </button>

                      {isPending && (
                        <>
                          <button
                            onClick={() => handleJumpToReportLocation(rep)}
                            className="px-2.5 py-1 bg-slate-900 hover:bg-slate-800 text-white rounded-lg text-[10px] font-bold flex items-center gap-1 transition-colors shadow-sm cursor-pointer"
                            title="Jump to exact location on Map"
                          >
                            <MapPin className="w-3 h-3 text-red-400" /> Verify on Map
                          </button>

                          <button
                            onClick={() => void handleVerifyReport(rep.id)}
                            disabled={verifyingReportId === rep.id}
                            className="px-2.5 py-1 bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 text-white rounded-lg text-[10px] font-bold flex items-center gap-1 transition-colors shadow-sm cursor-pointer"
                            title="Mark report verified in the database"
                          >
                            <ShieldCheck className="w-3 h-3" />
                            {verifyingReportId === rep.id ? 'Saving…' : 'Quick Verify'}
                          </button>
                        </>
                      )}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </section>

      {/* ── STEP 2: Relief Need List (Live DB) ───────────────────────── */}
      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <span className="w-5 h-5 rounded-full bg-slate-900 text-white text-[10px] font-black flex items-center justify-center flex-shrink-0">2</span>
            <div>
              <h2 className="text-xs font-black text-slate-900 uppercase tracking-wider">
                Relief Need List ({reliefNeedRows.length})
              </h2>
              <p className="text-[11px] text-slate-500">Verified disaster reports and their real dispatch status</p>
            </div>
          </div>
          <button onClick={() => navigate('/operations')}
            className="text-xs font-bold text-slate-600 hover:text-slate-900 flex items-center gap-1 transition-colors">
            Fleet Operations <ArrowRight className="w-3.5 h-3.5" />
          </button>
        </div>

        <div className="bg-white border border-slate-200 rounded-2xl overflow-hidden shadow-sm">
          <div className="px-4 py-2.5 bg-slate-50 border-b border-slate-100 grid grid-cols-12 gap-2 text-[10px] font-black text-slate-500 uppercase tracking-wider">
            <div className="col-span-5">Verified Location</div>
            <div className="col-span-4">Urgent Needs</div>
            <div className="col-span-3 text-right">Relief Status</div>
          </div>

          {reliefNeedRows.length === 0 ? (
            <div className="px-4 py-6 text-center text-xs text-slate-500">
              No verified relief needs awaiting dispatch right now.
            </div>
          ) : (
            reliefNeedRows.map((row, i) => {
              const sc = RELIEF_STATUS_DISPLAY[row.reliefStatus];
              return (
                <div key={row.report.id}
                  className={`px-4 py-3 grid grid-cols-12 gap-2 items-center text-xs transition-colors hover:bg-slate-50/80 ${i < reliefNeedRows.length - 1 ? 'border-b border-slate-100' : ''}`}>
                  <div className="col-span-5 flex items-center gap-2 min-w-0">
                    <span className={`w-2 h-2 rounded-full ${sc.dot} flex-shrink-0`} />
                    <button
                      onClick={() => handleJumpToReportLocation(row.report)}
                      className="font-bold text-slate-900 hover:text-red-600 truncate text-left cursor-pointer transition-colors"
                    >
                      {row.area}
                    </button>
                  </div>

                  <div className="col-span-4 flex flex-wrap gap-1">
                    {row.needs.length > 0 ? (
                      row.needs.map((nd) => (
                        <span key={nd} className="px-1.5 py-0.5 bg-slate-100 text-slate-700 rounded text-[9px] font-medium">{nd}</span>
                      ))
                    ) : (
                      <span className="text-[10px] text-slate-400">—</span>
                    )}
                  </div>

                  <div className="col-span-3 flex flex-col items-end gap-1">
                    <span className={`px-2 py-0.5 border rounded-full text-[9px] font-bold whitespace-nowrap ${sc.color}`}>{sc.label}</span>
                    {row.reliefBy && (
                      <span className="text-[9px] text-slate-500 text-right">by {row.reliefBy}</span>
                    )}
                    {row.reliefStatus === 'AWAITING_RELIEF' && (
                      <button onClick={() => navigate('/operations')}
                        className="text-[9px] text-blue-600 hover:text-blue-800 font-bold underline">
                        Assign Convoy →
                      </button>
                    )}
                  </div>
                </div>
              );
            })
          )}
        </div>
      </section>

      {/* ── Report Detail Modal (supports /reports/:id & Intelligence "Open report") ── */}
      <Modal
        isOpen={inspectedReportId !== null}
        onClose={closeReportModal}
        title={inspectedReport ? `Community Report #${inspectedReport.id}` : `Report #${inspectedReportId ?? ''}`}
        subtitle={
          inspectedReport
            ? `${[inspectedReport.union, inspectedReport.upazila, inspectedReport.district].filter(Boolean).join(', ')} · Source: ${inspectedReport.source}`
            : 'Loading live report record'
        }
      >
        {inspectedLoading && (
          <div className="py-6 flex items-center justify-center gap-2 text-xs text-slate-500">
            <Loader2 className="w-4 h-4 animate-spin" />
            Loading report details…
          </div>
        )}

        {inspectedError && (
          <InlineErrorAlert
            message={inspectedError}
            onRetry={() => inspectedReportId && void openReportDetail(inspectedReportId)}
          />
        )}

        {!inspectedLoading && inspectedReport && (
          <div className="space-y-3 text-xs">
            <div className="flex flex-wrap items-center gap-2">
              <StatusBadge status={inspectedReport.status} size="sm" />
              <StatusBadge status={inspectedReport.severity} size="sm" />
              {inspectedReport.is_trapped && (
                <span className="px-2 py-0.5 bg-red-100 text-red-800 border border-red-200 rounded text-[10px] font-bold">
                  TRAPPED
                </span>
              )}
              <span className="text-[11px] text-slate-500 font-mono ml-auto">
                {formatDate(inspectedReport.created_at)}
              </span>
            </div>

            <div className="p-3 bg-slate-50 border border-slate-200 rounded-lg italic text-slate-800 leading-relaxed">
              "{inspectedReport.raw_message}"
            </div>

            <div className="grid grid-cols-2 gap-2 bg-white border border-slate-200 rounded-lg p-3">
              <div>
                <span className="text-[10px] text-slate-500 block">Households Affected</span>
                <strong className="font-mono text-slate-900">{inspectedReport.households_affected ?? '—'}</strong>
              </div>
              <div>
                <span className="text-[10px] text-slate-500 block">People Affected</span>
                <strong className="font-mono text-slate-900">{inspectedReport.people_affected ?? '—'}</strong>
              </div>
              <div>
                <span className="text-[10px] text-slate-500 block">Needs</span>
                <strong className="text-slate-900">{inspectedReport.need_type || '—'}</strong>
              </div>
              <div>
                <span className="text-[10px] text-slate-500 block">Sender Phone</span>
                <strong className="font-mono text-slate-900">{inspectedReport.sender_phone || 'Protected / N/A'}</strong>
              </div>
            </div>

            <div className="flex justify-end gap-2 pt-2 border-t border-slate-100">
              <button
                type="button"
                onClick={closeReportModal}
                className="px-3 py-1.5 border border-slate-300 text-slate-700 rounded-lg text-xs font-semibold"
              >
                Close
              </button>
              <button
                type="button"
                onClick={() => {
                  const target = inspectedReport;
                  closeReportModal();
                  handleJumpToReportLocation(target);
                }}
                className="px-3.5 py-1.5 bg-slate-900 hover:bg-slate-800 text-white rounded-lg text-xs font-bold flex items-center gap-1.5"
              >
                <MapPin className="w-3.5 h-3.5 text-red-400" />
                View on Map
              </button>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
};
