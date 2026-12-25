import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import {
  ArrowRight,
  ChevronDown,
  Loader2,
  MapPin,
  RefreshCw,
  Sparkles,
} from 'lucide-react';

import { apiClient } from '../api/client';
import { intelligenceApi } from '../api/intelligenceApi';
import type { DuplicateCluster, IntelligenceDashboard } from '../api/intelligence';
import { useScenario } from '../context/ScenarioContext';
import { normaliseDashboard } from '../features/intelligence/dashboardShape';
import { InlineErrorAlert } from '../components/ui/InlineErrorAlert';
import { Modal } from '../components/ui/Modal';
import { SideDrawer } from '../components/ui/SideDrawer';
import { StatusBadge } from '../components/ui/StatusBadge';
import {
  formatDate,
  formatTimeAgo,
  getApiErrorMessage,
} from '../lib/utils';
import type {
  CommunityReport,
  Institution,
  OverviewMetrics,
  ReliefAssignment,
} from '../types';

const FLOOD_SCENARIOS = [
  {
    id: 'feni',
    name: 'Feni & Muhuri River Flood',
    district: 'Feni',
    severity: 'CRITICAL',
    referenceDate: 'Aug 2024',
    lat: 22.98,
    lon: 91.41,
  },
  {
    id: 'noakhali',
    name: 'Meghna Coastal Surge',
    district: 'Noakhali',
    severity: 'SEVERE',
    referenceDate: 'Aug 2024',
    lat: 22.76,
    lon: 91.22,
  },
  {
    id: 'sylhet',
    name: 'Sylhet Surma Flash Flood',
    district: 'Sylhet',
    severity: 'HIGH',
    referenceDate: 'Jun 2024',
    lat: 25.07,
    lon: 91.93,
  },
];

type InboxFilter = 'OPEN' | 'URGENT' | 'PENDING' | 'RESOLVED' | 'ALL';
type DrawerSection = 'action' | 'duplicates' | 'analysis' | 'missing';

interface ReportGroup {
  key: string;
  lead: CommunityReport;
  siblings: CommunityReport[];
  cluster: DuplicateCluster | null;
}

const SEVERITY_WEIGHT: Record<string, number> = {
  CRITICAL: 4,
  SEVERE: 3,
  MODERATE: 2,
  LOW: 1,
};

const SEVERITY_STYLE: Record<string, { label: string; dot: string; text: string }> = {
  CRITICAL: { label: 'Critical', dot: 'bg-red-600', text: 'text-red-700' },
  SEVERE: { label: 'Severe', dot: 'bg-amber-500', text: 'text-amber-700' },
  MODERATE: { label: 'Moderate', dot: 'bg-slate-400', text: 'text-slate-600' },
  LOW: { label: 'Low', dot: 'bg-slate-300', text: 'text-slate-500' },
};

function parseNeedsList(needType?: string | null): string[] {
  if (!needType) return [];
  return needType
    .split(',')
    .map((s) => s.trim())
    .filter(Boolean);
}

function formatReportLocation(rep: CommunityReport, fallback?: string): string {
  const parts = [rep.locality_details, rep.union, rep.upazila, rep.district].filter(Boolean);
  if (parts.length > 0) return parts.join(', ');
  if (rep.division) return rep.division;
  return fallback || 'Not enough data';
}

function findLinkedAssignment(
  report: CommunityReport,
  assignments: ReliefAssignment[]
): ReliefAssignment | undefined {
  if (report.assignment_id) {
    const byId = assignments.find((a) => a.id === report.assignment_id && a.status !== 'CANCELLED');
    if (byId) return byId;
  }
  if (!report.upazila) return undefined;
  return assignments.find(
    (a) =>
      a.destination_upazila.toLowerCase() === report.upazila!.toLowerCase() &&
      a.status !== 'CANCELLED'
  );
}

function isReportClosed(rep: CommunityReport): boolean {
  return rep.status === 'RESOLVED' || rep.status === 'REJECTED';
}

function isReportPending(rep: CommunityReport): boolean {
  return rep.status === 'UNVERIFIED' || rep.status === 'PENDING_VERIFICATION';
}

function isReportUrgent(rep: CommunityReport): boolean {
  return Boolean(rep.is_trapped) || rep.severity === 'CRITICAL' || rep.severity === 'SEVERE';
}

function isReportUnassigned(rep: CommunityReport, assignments: ReliefAssignment[]): boolean {
  if (isReportClosed(rep) || rep.status === 'IN_PROGRESS') return false;
  return !rep.assignment_id && !findLinkedAssignment(rep, assignments);
}

function getReportPriorityTier(rep: CommunityReport, assignments: ReliefAssignment[]): number {
  const unassigned = isReportUnassigned(rep, assignments);
  const urgent = isReportUrgent(rep);
  if (urgent && unassigned) return 0;
  if (unassigned) return 1;
  if (!isReportClosed(rep)) return 2;
  return 3;
}

export const OverviewPage: React.FC = () => {
  const navigate = useNavigate();
  const { reportId: routeReportId } = useParams<{ reportId?: string }>();
  const { activeScenarioId } = useScenario();
  const histPopoverRef = useRef<HTMLDivElement | null>(null);

  const [metrics, setMetrics] = useState<(OverviewMetrics & { last_updated?: string }) | null>(null);
  const [reports, setReports] = useState<CommunityReport[]>([]);
  const [assignments, setAssignments] = useState<ReliefAssignment[]>([]);
  const [institutions, setInstitutions] = useState<Institution[]>([]);

  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [verifyingReportId, setVerifyingReportId] = useState<number | null>(null);

  const [inboxFilter, setInboxFilter] = useState<InboxFilter>('OPEN');
  const [visibleLimit, setVisibleLimit] = useState(5);
  const [selectedReportId, setSelectedReportId] = useState<number | null>(null);
  const [expandedDuplicateGroups, setExpandedDuplicateGroups] = useState<Record<string, boolean>>({});
  const [histDetailsOpen, setHistDetailsOpen] = useState(false);

  // Slide-over Intelligence drawer state
  const [intelDrawerOpen, setIntelDrawerOpen] = useState(false);
  const [openDrawerSection, setOpenDrawerSection] = useState<DrawerSection | null>('action');
  const [intelSector, setIntelSector] = useState('');
  const [intelSectors, setIntelSectors] = useState<string[]>([]);
  const [intelData, setIntelData] = useState<IntelligenceDashboard | null>(null);
  const [allDuplicateClusters, setAllDuplicateClusters] = useState<DuplicateCluster[]>([]);
  const [intelLoading, setIntelLoading] = useState(true);
  const [intelError, setIntelError] = useState<string | null>(null);

  // Modal state (/reports/:id or Full record button)
  const [inspectedReportId, setInspectedReportId] = useState<number | null>(null);
  const [inspectedReport, setInspectedReport] = useState<CommunityReport | null>(null);
  const [inspectedLoading, setInspectedLoading] = useState(false);
  const [inspectedError, setInspectedError] = useState<string | null>(null);

  const scenario = FLOOD_SCENARIOS.find((s) => s.id === activeScenarioId) || FLOOD_SCENARIOS[0];

  useEffect(() => {
    if (!histDetailsOpen) return;
    const handlePointerDown = (e: MouseEvent) => {
      if (histPopoverRef.current && !histPopoverRef.current.contains(e.target as Node)) {
        setHistDetailsOpen(false);
      }
    };
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setHistDetailsOpen(false);
    };
    document.addEventListener('mousedown', handlePointerDown);
    window.addEventListener('keydown', handleKeyDown);
    return () => {
      document.removeEventListener('mousedown', handlePointerDown);
      window.removeEventListener('keydown', handleKeyDown);
    };
  }, [histDetailsOpen]);

  const loadIntelligence = useCallback(async (sector: string) => {
    setIntelLoading(true);
    setIntelError(null);
    try {
      const response = await intelligenceApi.dashboard(sector || undefined, 10);
      const normalised = normaliseDashboard(response.data);
      setIntelData(normalised);
      if (!sector) {
        setAllDuplicateClusters(normalised.duplicates?.clusters ?? []);
      }
      const rowSectors = (normalised.forecast?.rows ?? []).map((r) => r.upazila).filter(Boolean);
      if (rowSectors.length > 0) {
        setIntelSectors((prev) => Array.from(new Set([...prev, ...rowSectors])).sort());
      }
    } catch (err) {
      setIntelError(getApiErrorMessage(err, 'Could not load Intelligence data.'));
    } finally {
      setIntelLoading(false);
    }
  }, []);

  const loadOverviewData = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const [metricsRes, reportsRes, instRes, asgRes] = await Promise.all([
        apiClient.get<OverviewMetrics & { last_updated?: string }>('/overview/metrics'),
        apiClient.get<CommunityReport[]>('/reports', { params: { limit: 100 } }),
        apiClient.get<Institution[]>('/institutions', { params: { limit: 200 } }),
        apiClient.get<ReliefAssignment[]>('/assignments').catch((err) => {
          if (err?.response?.status === 403) return { data: [] as ReliefAssignment[] };
          throw err;
        }),
      ]);

      setMetrics(metricsRes.data);
      setReports(Array.isArray(reportsRes.data) ? reportsRes.data : []);
      setInstitutions(Array.isArray(instRes.data) ? instRes.data : []);
      setAssignments(Array.isArray(asgRes.data) ? asgRes.data : []);
    } catch (err) {
      setLoadError(getApiErrorMessage(err, 'Failed to load overview data from backend.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadOverviewData();
  }, [loadOverviewData]);

  useEffect(() => {
    void loadIntelligence(intelSector);
  }, [intelSector, loadIntelligence]);

  const handleOpenIntelDrawer = () => {
    setOpenDrawerSection('action');
    setIntelDrawerOpen(true);
  };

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
      institutions.find(
        (i) => report.upazila && i.upazila.toLowerCase() === report.upazila.toLowerCase()
      ) ||
      institutions.find(
        (i) => report.district && i.district.toLowerCase() === report.district.toLowerCase()
      )
    );
  };

  const handleJumpToReportLocation = (report: CommunityReport) => {
    const matchedScenario = report.district
      ? FLOOD_SCENARIOS.find((s) => s.district.toLowerCase() === report.district!.toLowerCase())
      : undefined;
    const targetScenario = matchedScenario || scenario;
    const inst = findMatchingInstitution(report);
    const lat = report.latitude ?? inst?.latitude ?? targetScenario.lat;
    const lon = report.longitude ?? inst?.longitude ?? targetScenario.lon;
    const areaLabel =
      [report.union, report.upazila, report.district].filter(Boolean).join(', ') || targetScenario.district;
    const params = new URLSearchParams({
      scenario: targetScenario.id,
      lat: String(lat),
      lon: String(lon),
      zoom: '14.5',
      area: areaLabel,
    });
    if (inst) params.set('instId', String(inst.id));
    navigate(`/map?${params.toString()}`);
  };

  const handleVerifyReport = async (reportId: number) => {
    setVerifyingReportId(reportId);
    setActionError(null);
    try {
      await apiClient.patch(`/reports/${reportId}`, { status: 'VERIFIED' });
      await Promise.all([loadOverviewData(), loadIntelligence(intelSector)]);
    } catch (err) {
      setActionError(getApiErrorMessage(err, `Failed to verify report #${reportId}.`));
    } finally {
      setVerifyingReportId(null);
    }
  };

  const sortedReports = useMemo(() => {
    return [...reports].sort((a, b) => {
      const tierDiff = getReportPriorityTier(a, assignments) - getReportPriorityTier(b, assignments);
      if (tierDiff !== 0) return tierDiff;

      const trappedDiff = Number(Boolean(b.is_trapped)) - Number(Boolean(a.is_trapped));
      if (trappedDiff !== 0) return trappedDiff;

      const sevDiff = (SEVERITY_WEIGHT[b.severity] || 0) - (SEVERITY_WEIGHT[a.severity] || 0);
      if (sevDiff !== 0) return sevDiff;

      const pendingDiff = Number(isReportPending(b)) - Number(isReportPending(a));
      if (pendingDiff !== 0) return pendingDiff;

      return new Date(b.created_at).getTime() - new Date(a.created_at).getTime();
    });
  }, [reports, assignments]);

  const openReports = useMemo(() => sortedReports.filter((r) => !isReportClosed(r)), [sortedReports]);
  const urgentReports = useMemo(
    () => openReports.filter((r) => isReportUrgent(r)),
    [openReports]
  );
  const pendingReports = useMemo(() => openReports.filter((r) => isReportPending(r)), [openReports]);
  const resolvedReports = useMemo(() => sortedReports.filter((r) => isReportClosed(r)), [sortedReports]);

  const filteredReports = useMemo(() => {
    switch (inboxFilter) {
      case 'OPEN':
        return openReports;
      case 'URGENT':
        return urgentReports;
      case 'PENDING':
        return pendingReports;
      case 'RESOLVED':
        return resolvedReports;
      default:
        return sortedReports;
    }
  }, [inboxFilter, openReports, urgentReports, pendingReports, resolvedReports, sortedReports]);

  const reportById = useMemo(() => {
    const map = new Map<number, CommunityReport>();
    reports.forEach((r) => map.set(r.id, r));
    return map;
  }, [reports]);

  // Group possible duplicates together visually without ever deleting or merging rows.
  const clusterByReportId = useMemo(() => {
    const map = new Map<number, DuplicateCluster>();
    allDuplicateClusters.forEach((cluster) => {
      cluster.report_ids.forEach((rid) => map.set(rid, cluster));
    });
    return map;
  }, [allDuplicateClusters]);

  const reportGroups = useMemo<ReportGroup[]>(() => {
    const groups: ReportGroup[] = [];
    const groupedClusterIds = new Set<number>();
    const filteredIdSet = new Set(filteredReports.map((r) => r.id));

    for (const rep of filteredReports) {
      const cluster = clusterByReportId.get(rep.id) ?? null;
      if (cluster) {
        if (groupedClusterIds.has(cluster.cluster_id)) {
          continue;
        }
        const membersInView = filteredReports.filter(
          (candidate) => cluster.report_ids.includes(candidate.id) && filteredIdSet.has(candidate.id)
        );
        if (membersInView.length > 1) {
          groupedClusterIds.add(cluster.cluster_id);
          groups.push({
            key: `cluster-${cluster.cluster_id}`,
            lead: membersInView[0],
            siblings: membersInView.slice(1),
            cluster,
          });
          continue;
        }
      }

      groups.push({
        key: `report-${rep.id}`,
        lead: rep,
        siblings: [],
        cluster: null,
      });
    }

    return groups;
  }, [filteredReports, clusterByReportId]);

  const visibleGroups = useMemo(
    () => reportGroups.slice(0, visibleLimit),
    [reportGroups, visibleLimit]
  );

  const selectedReport = useMemo(() => {
    if (selectedReportId && reportById.has(selectedReportId)) {
      return reportById.get(selectedReportId)!;
    }
    return filteredReports[0] ?? sortedReports[0] ?? null;
  }, [selectedReportId, reportById, filteredReports, sortedReports]);

  const reliefNeedRows = useMemo(() => {
    const relevant = sortedReports.filter((r) =>
      ['VERIFIED', 'PARTIALLY_VERIFIED', 'IN_PROGRESS', 'RESOLVED'].includes(r.status)
    );
    const mapped = relevant.map((r) => {
      const linkedAssignment = findLinkedAssignment(r, assignments);
      let reliefStatus: 'AWAITING_RELIEF' | 'RELIEF_DISPATCHED' | 'DELIVERED' = 'AWAITING_RELIEF';
      if (r.status === 'RESOLVED' || linkedAssignment?.status === 'DELIVERED') {
        reliefStatus = 'DELIVERED';
      } else if (r.status === 'IN_PROGRESS' || linkedAssignment) {
        reliefStatus = 'RELIEF_DISPATCHED';
      }
      return {
        report: r,
        area: formatReportLocation(r),
        needs: parseNeedsList(r.need_type),
        reliefStatus,
        providerName: linkedAssignment?.provider_name || null,
      };
    });

    const statusOrder = { AWAITING_RELIEF: 0, RELIEF_DISPATCHED: 1, DELIVERED: 2 };
    return mapped.sort((a, b) => statusOrder[a.reliefStatus] - statusOrder[b.reliefStatus]);
  }, [sortedReports, assignments]);

  const drawerDuplicateInsights = useMemo(() => {
    const clusters = intelData?.duplicates?.clusters ?? [];
    if (clusters.length > 0) {
      return clusters.map((c) => {
        const matchedReports = c.report_ids
          .map((id) => reportById.get(id))
          .filter((r): r is CommunityReport => Boolean(r));
        const places = Array.from(
          new Set(matchedReports.map((r) => formatReportLocation(r)).filter(Boolean))
        );
        const messages = Array.from(
          new Set(matchedReports.map((r) => r.raw_message.trim()).filter(Boolean))
        );
        return {
          key: `c-${c.cluster_id}`,
          placesText: places.length > 0 ? places.join(' & ') : 'same area',
          ids: c.report_ids,
          scorePct: Math.round(c.max_score * 100),
          messages,
          reason: c.reason,
          targetId: c.representative_report_id,
        };
      });
    }

    const pairs = intelData?.duplicates?.pairs ?? [];
    return pairs.map((p, idx) => {
      const repA = reportById.get(p.report_a_id);
      const repB = reportById.get(p.report_b_id);
      const matchedReports = [repA, repB].filter((r): r is CommunityReport => Boolean(r));
      const places = Array.from(
        new Set(matchedReports.map((r) => formatReportLocation(r)).filter(Boolean))
      );
      const messages = Array.from(
        new Set(matchedReports.map((r) => r.raw_message.trim()).filter(Boolean))
      );
      return {
        key: `p-${p.report_a_id}-${p.report_b_id}-${idx}`,
        placesText: places.length > 0 ? places.join(' & ') : 'matched location',
        ids: [p.report_a_id, p.report_b_id],
        scorePct: Math.round(p.score * 100),
        messages,
        reason: p.reason,
        targetId: p.report_a_id,
      };
    });
  }, [intelData, reportById]);

  const priorityItems = useMemo(() => intelData?.triage?.items ?? [], [intelData]);

  const missingReliefInsights = useMemo(() => {
    const rows = intelData?.forecast?.rows ?? [];
    const targetLower = intelSector.trim().toLowerCase();
    const sectorsMissing = rows.filter((row) => {
      if (targetLower && row.upazila.toLowerCase() !== targetLower) return false;
      return row.projected_shortfall > 0 || (row.required_quantity > 0 && row.delivered_quantity === 0);
    });
    const awaitingDispatch = reliefNeedRows.filter((item) => {
      if (item.reliefStatus !== 'AWAITING_RELIEF') return false;
      if (targetLower && (item.report.upazila || '').toLowerCase() !== targetLower) return false;
      return true;
    });
    return { sectorsMissing, awaitingDispatch };
  }, [intelData, reliefNeedRows, intelSector]);

  const toggleDrawerSection = (sec: DrawerSection) => {
    setOpenDrawerSection((prev) => (prev === sec ? null : sec));
  };

  const handleFilterChange = (next: InboxFilter) => {
    setInboxFilter(next);
    setVisibleLimit(5);
  };

  const toggleDuplicateGroup = (key: string) => {
    setExpandedDuplicateGroups((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  const revealReportInList = (reportId: number) => {
    setSelectedReportId(reportId);
    const grp = reportGroups.find(
      (g) => g.lead.id === reportId || g.siblings.some((s) => s.id === reportId)
    );
    if (grp && grp.siblings.length > 0) {
      setExpandedDuplicateGroups((prev) => ({ ...prev, [grp.key]: true }));
    }
    const groupIdx = reportGroups.findIndex(
      (g) => g.lead.id === reportId || g.siblings.some((s) => s.id === reportId)
    );
    if (groupIdx >= visibleLimit) {
      setVisibleLimit(groupIdx + 1);
    }
    setIntelDrawerOpen(false);
  };

  const renderReportRow = (rep: CommunityReport, isNested = false) => {
    const sev = SEVERITY_STYLE[rep.severity] || SEVERITY_STYLE.MODERATE;
    const locationText = formatReportLocation(rep);
    const isPending = isReportPending(rep);
    const isSelected = selectedReport?.id === rep.id;
    const needs = parseNeedsList(rep.need_type);
    const inst = findMatchingInstitution(rep);

    return (
      <article
        key={rep.id}
        onClick={() => setSelectedReportId(rep.id)}
        className={`cursor-pointer transition-colors space-y-1.5 ${
          isNested ? 'pl-8 pr-5 py-3 bg-slate-50/50 border-t border-slate-100' : 'px-5 py-4'
        } ${
          isSelected
            ? 'bg-sky-50/60 border-l-2 border-l-sky-700'
            : isNested
            ? 'border-l-2 border-l-amber-300 hover:bg-slate-100/60'
            : 'hover:bg-slate-50/60'
        }`}
      >
        <div className="flex items-center justify-between gap-3 text-xs">
          <div className="flex items-center gap-2 min-w-0">
            <span className={`inline-flex items-center gap-1.5 font-medium flex-shrink-0 ${sev.text}`}>
              <span className={`w-2 h-2 rounded-full ${sev.dot}`} aria-hidden="true" />
              <span>{sev.label}</span>
            </span>
            <span className="text-slate-300" aria-hidden="true">·</span>
            <span className="font-medium text-slate-900 truncate">{locationText}</span>
            {isNested && (
              <span className="text-slate-500 flex-shrink-0">#{rep.id}</span>
            )}
          </div>

          <span className="font-mono tabular-nums text-slate-500 flex-shrink-0">
            {formatTimeAgo(rep.created_at)}
          </span>
        </div>

        <div className="flex items-center justify-between gap-4">
          <p
            className={`text-sm text-slate-800 font-bangla min-w-0 flex-1 ${
              isSelected ? 'leading-relaxed' : 'truncate'
            }`}
          >
            “{rep.raw_message}”
          </p>

          {isSelected && (
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                handleJumpToReportLocation(rep);
              }}
              className="min-h-[32px] px-3 py-1 rounded-md bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold whitespace-nowrap flex-shrink-0 transition-colors"
            >
              {isPending ? 'Verify on map' : 'View on map'}
            </button>
          )}
        </div>

        {isSelected && (
          <div
            onClick={(e) => e.stopPropagation()}
            className="pt-1.5 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500 cursor-default"
          >
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1 font-mono tabular-nums">
              <span>#{rep.id}</span>
              <span>{formatDate(rep.created_at)}</span>
              {rep.sender_phone && <span>{rep.sender_phone}</span>}
              {inst && <span className="font-sans">{inst.name}</span>}
              {needs.length > 0 && <span className="font-sans">{needs.join(', ')}</span>}
            </div>

            <div className="flex items-center gap-3">
              {isPending && (
                <button
                  type="button"
                  onClick={() => void handleVerifyReport(rep.id)}
                  disabled={verifyingReportId === rep.id}
                  className="text-sky-700 hover:text-sky-900 font-semibold disabled:opacity-50"
                >
                  {verifyingReportId === rep.id ? 'Saving…' : 'Mark verified'}
                </button>
              )}
              <button
                type="button"
                onClick={() => void openReportDetail(rep.id)}
                className="text-slate-700 hover:text-slate-900 font-medium underline"
              >
                Full record
              </button>
            </div>
          </div>
        )}
      </article>
    );
  };

  return (
    <div className="max-w-4xl mx-auto w-full space-y-5">
      {/* ── Slim Header ─────────────────────────────────────────────────── */}
      <header className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-slate-200/80">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5 min-w-0">
          <h1 className="text-lg font-semibold text-slate-900 tracking-tight">
            Command Overview
          </h1>
          <span className="text-xs text-slate-500 font-mono tabular-nums">
            {metrics?.last_updated ? `Synced ${formatDate(metrics.last_updated)}` : 'Live DB'}
          </span>

          {/* Historical Reference Tag (details on hover or tap) */}
          <div
            ref={histPopoverRef}
            className="relative inline-block"
            onMouseEnter={() => setHistDetailsOpen(true)}
            onMouseLeave={() => setHistDetailsOpen(false)}
          >
            <button
              type="button"
              onClick={() => setHistDetailsOpen((p) => !p)}
              aria-expanded={histDetailsOpen}
              className="px-2 py-0.5 rounded bg-slate-100 hover:bg-slate-200/70 text-slate-700 text-xs font-medium transition-colors"
            >
              Historical reference · Aug 2024
            </button>

            {histDetailsOpen && (
              <div
                role="tooltip"
                className="absolute left-0 top-full mt-1.5 w-72 bg-white border border-slate-200 rounded-lg shadow-lg p-3 z-30 text-xs text-slate-600 space-y-1"
              >
                <div className="font-semibold text-slate-900">{scenario.name}</div>
                <div>
                  {scenario.district} · Reference flood extent ({scenario.referenceDate})
                </div>
                <div>Not live flood telemetry. Used only as map background context.</div>
                <button
                  type="button"
                  onClick={() => {
                    setHistDetailsOpen(false);
                    navigate('/map');
                  }}
                  className="font-semibold text-sky-700 hover:text-sky-900 pt-0.5"
                >
                  Change on map
                </button>
              </div>
            )}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 flex-shrink-0">
          <button
            type="button"
            onClick={() => void Promise.all([loadOverviewData(), loadIntelligence(intelSector)])}
            disabled={loading}
            aria-label="Refresh overview data"
            className="min-h-[34px] px-2.5 py-1 rounded-md text-slate-600 hover:text-slate-900 hover:bg-slate-100 text-xs font-medium inline-flex items-center gap-1.5 transition-colors disabled:opacity-50"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} aria-hidden="true" />
            <span className="hidden sm:inline">Refresh</span>
          </button>

          <button
            type="button"
            onClick={handleOpenIntelDrawer}
            aria-expanded={intelDrawerOpen}
            className="min-h-[34px] px-3 py-1.5 rounded-md border border-slate-200 bg-white hover:bg-slate-50 text-slate-800 text-xs font-semibold inline-flex items-center gap-1.5 transition-colors"
          >
            <Sparkles className="w-3.5 h-3.5 text-sky-700" aria-hidden="true" />
            <span>Intelligence</span>
          </button>

          <button
            type="button"
            onClick={() => navigate('/map')}
            className="min-h-[34px] px-3.5 py-1.5 rounded-md bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold inline-flex items-center gap-1.5 transition-colors"
          >
            <span>Open Response Map</span>
            <ArrowRight className="w-3.5 h-3.5" aria-hidden="true" />
          </button>
        </div>
      </header>

      {loadError && (
        <InlineErrorAlert message={loadError} onRetry={() => void loadOverviewData()} disabled={loading} />
      )}

      {actionError && (
        <InlineErrorAlert message={actionError} onRetry={() => setActionError(null)} retryLabel="Dismiss" />
      )}

      {/* ── Centered Full-Width Distress Report List ────────────────────── */}
      <section
        aria-label="Distress reports"
        className="bg-white rounded-lg border border-slate-200/80 overflow-hidden"
      >
        <div className="px-5 py-3.5 border-b border-slate-100 flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-semibold text-slate-900">
            Distress reports
          </h2>

          <div
            role="group"
            aria-label="Filter reports"
            className="flex flex-wrap items-center gap-1 text-xs"
          >
            {[
              { id: 'OPEN' as InboxFilter, label: `Open (${openReports.length})` },
              {
                id: 'URGENT' as InboxFilter,
                label: `Urgent (${urgentReports.length})`,
                isUrgent: urgentReports.length > 0,
              },
              { id: 'PENDING' as InboxFilter, label: `Pending (${pendingReports.length})` },
              { id: 'RESOLVED' as InboxFilter, label: `Resolved (${resolvedReports.length})` },
              { id: 'ALL' as InboxFilter, label: `All (${sortedReports.length})` },
            ].map((tab) => {
              const active = inboxFilter === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => handleFilterChange(tab.id)}
                  aria-pressed={active}
                  className={`px-2.5 py-1 rounded-md font-medium transition-colors whitespace-nowrap ${
                    active
                      ? 'bg-slate-900 text-white'
                      : tab.isUrgent
                      ? 'text-red-700 hover:bg-red-50'
                      : 'text-slate-600 hover:text-slate-900 hover:bg-slate-100'
                  }`}
                >
                  {tab.label}
                </button>
              );
            })}
          </div>
        </div>

        {loading && reports.length === 0 ? (
          <div className="p-5 space-y-4" aria-label="Loading distress reports">
            {[1, 2, 3].map((n) => (
              <div key={n} className="space-y-2 py-2 animate-pulse">
                <div className="h-3.5 w-40 bg-slate-200 rounded" />
                <div className="h-4 w-full bg-slate-100 rounded" />
              </div>
            ))}
          </div>
        ) : reportGroups.length === 0 ? (
          <div className="p-8 text-center space-y-2 text-xs text-slate-500">
            <div>No reports in this view.</div>
            {inboxFilter !== 'ALL' && (
              <button
                type="button"
                onClick={() => handleFilterChange('ALL')}
                className="text-sky-700 hover:text-sky-900 font-semibold underline"
              >
                View all reports ({sortedReports.length})
              </button>
            )}
          </div>
        ) : (
          <>
            <div className="divide-y divide-slate-100">
              {visibleGroups.map((group) => {
                const isGroupExpanded = Boolean(expandedDuplicateGroups[group.key]);
                const totalInGroup = 1 + group.siblings.length;
                const matchedIdsText = [group.lead.id, ...group.siblings.map((s) => s.id)]
                  .map((id) => `#${id}`)
                  .join(', ');

                return (
                  <div key={group.key}>
                    {renderReportRow(group.lead, false)}

                    {group.siblings.length > 0 && (
                      <div className="px-5 pb-3 -mt-1 flex items-center justify-between gap-2 text-xs">
                        <button
                          type="button"
                          onClick={() => toggleDuplicateGroup(group.key)}
                          aria-expanded={isGroupExpanded}
                          className="inline-flex items-center gap-1.5 text-amber-800 bg-amber-50 hover:bg-amber-100/80 px-2.5 py-1 rounded-md font-medium transition-colors"
                        >
                          <span>
                            Possible duplicate · {totalInGroup} matching reports ({matchedIdsText})
                          </span>
                          <ChevronDown
                            className={`w-3.5 h-3.5 transition-transform ${
                              isGroupExpanded ? 'rotate-180' : ''
                            }`}
                            aria-hidden="true"
                          />
                        </button>
                      </div>
                    )}

                    {group.siblings.length > 0 && isGroupExpanded && (
                      <div>{group.siblings.map((sib) => renderReportRow(sib, true))}</div>
                    )}
                  </div>
                );
              })}
            </div>

            {reportGroups.length > visibleLimit && (
              <div className="px-5 py-3 border-t border-slate-100 text-center">
                <button
                  type="button"
                  onClick={() => setVisibleLimit((prev) => prev + 5)}
                  className="text-xs font-semibold text-sky-700 hover:text-sky-900"
                >
                  Show more ({reportGroups.length - visibleLimit} remaining)
                </button>
              </div>
            )}
          </>
        )}
      </section>

      {/* ── Slide-Over Intelligence Drawer ──────────────────────────────── */}
      <SideDrawer
        isOpen={intelDrawerOpen}
        onClose={() => setIntelDrawerOpen(false)}
        title="Intelligence"
        subtitle="Plain-language insights from live reports, NLP and stock records"
        width="lg"
      >
        <div className="space-y-4">
          {/* Sector filter defaulting to All sectors */}
          <div className="flex items-center justify-between gap-3 pb-3 border-b border-slate-200/80">
            <label htmlFor="drawer-sector-select" className="text-xs font-medium text-slate-600">
              Sector
            </label>
            <div className="flex items-center gap-2">
              {intelLoading && (
                <Loader2 className="w-3.5 h-3.5 animate-spin text-slate-400" aria-hidden="true" />
              )}
              <select
                id="drawer-sector-select"
                value={intelSector}
                onChange={(e) => setIntelSector(e.target.value)}
                className="px-2.5 py-1.5 bg-white border border-slate-200 rounded-md text-xs text-slate-800 font-medium"
              >
                <option value="">All sectors</option>
                {intelSectors.map((sec) => (
                  <option key={sec} value={sec}>
                    {sec}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {intelError && (
            <InlineErrorAlert
              message={intelError}
              onRetry={() => void loadIntelligence(intelSector)}
              disabled={intelLoading}
            />
          )}

          {/* Dropdown sections (only first one open by default; plain sentences, no stat boxes) */}
          <div className="bg-white rounded-lg border border-slate-200/80 divide-y divide-slate-100 text-sm">
            {/* 1. What needs action first, and why (OPEN BY DEFAULT) */}
            <div>
              <button
                type="button"
                onClick={() => toggleDrawerSection('action')}
                aria-expanded={openDrawerSection === 'action'}
                className="w-full px-4 py-3.5 flex items-center justify-between gap-2 text-left hover:bg-slate-50/60 transition-colors"
              >
                <span className="text-xs font-semibold text-slate-900">
                  What needs action first
                </span>
                <span className="inline-flex items-center gap-2 text-xs text-slate-500 font-mono tabular-nums">
                  <span>{priorityItems.length}</span>
                  <ChevronDown
                    className={`w-4 h-4 transition-transform ${
                      openDrawerSection === 'action' ? 'rotate-180' : ''
                    }`}
                    aria-hidden="true"
                  />
                </span>
              </button>

              {openDrawerSection === 'action' && (
                <div className="px-4 pb-4 space-y-3 text-xs leading-relaxed text-slate-700">
                  {intelLoading && !intelData ? (
                    <p className="text-slate-500">Checking priority reports…</p>
                  ) : priorityItems.length === 0 ? (
                    <p className="text-slate-500">No open reports currently require action.</p>
                  ) : (
                    <ul className="space-y-3">
                      {priorityItems.slice(0, 5).map((item, idx) => {
                        const rep = reportById.get(item.report_id);
                        const place = rep ? formatReportLocation(rep) : `Report #${item.report_id}`;
                        const needs = rep ? parseNeedsList(rep.need_type) : [];
                        const whyParts: string[] = [];
                        if (rep?.severity) {
                          whyParts.push(`${rep.severity.toLowerCase()} severity`);
                        }
                        if (rep?.is_trapped) {
                          whyParts.push('people are reported trapped');
                        }
                        if (rep?.people_affected) {
                          whyParts.push(`${rep.people_affected} people affected`);
                        }
                        if (needs.length > 0) {
                          whyParts.push(`requests ${needs.join(' and ')}`);
                        }

                        return (
                          <li key={item.report_id} className="space-y-1">
                            <p>
                              <span className="font-semibold text-slate-900">
                                {idx + 1}. {place} (#{item.report_id})
                              </span>{' '}
                              <span
                                className={
                                  item.priority === 'CRITICAL'
                                    ? 'text-red-700 font-semibold'
                                    : 'text-slate-700 font-medium'
                                }
                              >
                                is {item.priority.toLowerCase()} priority ({Math.round(item.score)}/100)
                              </span>
                              {whyParts.length > 0
                                ? ` because it has ${whyParts.join(', ')}.`
                                : ` — ${item.rationale}.`}
                            </p>
                            <div className="flex items-center gap-3">
                              <button
                                type="button"
                                onClick={() => revealReportInList(item.report_id)}
                                className="text-sky-700 hover:text-sky-900 font-medium"
                              >
                                Select in list
                              </button>
                              {rep && (
                                <button
                                  type="button"
                                  onClick={() => {
                                    setIntelDrawerOpen(false);
                                    handleJumpToReportLocation(rep);
                                  }}
                                  className="text-slate-600 hover:text-slate-900 font-medium"
                                >
                                  Open on map
                                </button>
                              )}
                            </div>
                          </li>
                        );
                      })}
                    </ul>
                  )}
                </div>
              )}
            </div>

            {/* 2. Duplicate reports: which places and which messages match */}
            <div>
              <button
                type="button"
                onClick={() => toggleDrawerSection('duplicates')}
                aria-expanded={openDrawerSection === 'duplicates'}
                className="w-full px-4 py-3.5 flex items-center justify-between gap-2 text-left hover:bg-slate-50/60 transition-colors"
              >
                <span className="text-xs font-semibold text-slate-900">
                  Duplicate reports
                </span>
                <span className="inline-flex items-center gap-2 text-xs text-slate-500 font-mono tabular-nums">
                  <span>{drawerDuplicateInsights.length}</span>
                  <ChevronDown
                    className={`w-4 h-4 transition-transform ${
                      openDrawerSection === 'duplicates' ? 'rotate-180' : ''
                    }`}
                    aria-hidden="true"
                  />
                </span>
              </button>

              {openDrawerSection === 'duplicates' && (
                <div className="px-4 pb-4 space-y-3 text-xs leading-relaxed text-slate-700">
                  {intelLoading && !intelData ? (
                    <p className="text-slate-500">Checking for matching reports…</p>
                  ) : !intelData || reports.length < 2 ? (
                    <p className="text-slate-500">Not enough data to check for duplicates.</p>
                  ) : drawerDuplicateInsights.length === 0 ? (
                    <p className="text-slate-500">No duplicate report groups found.</p>
                  ) : (
                    <ul className="space-y-3">
                      {drawerDuplicateInsights.map((d) => (
                        <li key={d.key} className="space-y-1">
                          <p>
                            <span className="font-semibold text-slate-900">
                              {d.ids.length} reports in {d.placesText}
                            </span>{' '}
                            ({d.ids.map((id) => `#${id}`).join(', ')}) closely match at{' '}
                            {d.scorePct}% similarity.{' '}
                            {d.messages.length === 1
                              ? `They share the exact message: “${d.messages[0]}”.`
                              : d.messages.length > 1
                              ? `Matched messages include ${d.messages
                                  .slice(0, 2)
                                  .map((m) => `“${m}”`)
                                  .join(' and ')}.`
                              : null}{' '}
                            <span className="text-slate-500">
                              ({d.reason}. Kept separately — never deleted or merged automatically.)
                            </span>
                          </p>
                          <button
                            type="button"
                            onClick={() => revealReportInList(d.targetId)}
                            className="text-sky-700 hover:text-sky-900 font-medium"
                          >
                            Show grouped reports
                          </button>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              )}
            </div>

            {/* 3. Message analysis of the selected report */}
            <div>
              <button
                type="button"
                onClick={() => toggleDrawerSection('analysis')}
                aria-expanded={openDrawerSection === 'analysis'}
                className="w-full px-4 py-3.5 flex items-center justify-between gap-2 text-left hover:bg-slate-50/60 transition-colors"
              >
                <span className="text-xs font-semibold text-slate-900">
                  Message analysis
                </span>
                <span className="inline-flex items-center gap-2 text-xs text-slate-500 font-mono tabular-nums">
                  <span>{selectedReport ? `#${selectedReport.id}` : '—'}</span>
                  <ChevronDown
                    className={`w-4 h-4 transition-transform ${
                      openDrawerSection === 'analysis' ? 'rotate-180' : ''
                    }`}
                    aria-hidden="true"
                  />
                </span>
              </button>

              {openDrawerSection === 'analysis' && (
                <div className="px-4 pb-4 space-y-2.5 text-xs leading-relaxed text-slate-700">
                  {!selectedReport ? (
                    <p className="text-slate-500">
                      Select a report from the list to inspect its automated extraction.
                    </p>
                  ) : (
                    <>
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-slate-900">
                          Report #{selectedReport.id} ({selectedReport.source})
                        </span>
                        <span
                          className={
                            ['VERIFIED', 'RESOLVED', 'REJECTED'].includes(selectedReport.status)
                              ? 'text-slate-600 font-medium'
                              : 'text-amber-700 font-semibold'
                          }
                        >
                          {['VERIFIED', 'RESOLVED', 'REJECTED'].includes(selectedReport.status)
                            ? 'Reviewed'
                            : 'Needs review'}
                        </span>
                      </div>

                      <p className="text-slate-600 italic font-bangla">
                        “{selectedReport.raw_message}”
                      </p>

                      <p>
                        The NLP model places this report in{' '}
                        <strong className="font-medium text-slate-900">
                          {formatReportLocation(selectedReport)}
                        </strong>{' '}
                        at{' '}
                        <strong
                          className={`font-medium ${
                            selectedReport.severity === 'CRITICAL' ? 'text-red-700' : 'text-slate-900'
                          }`}
                        >
                          {selectedReport.severity || 'Not enough data'}
                        </strong>{' '}
                        severity, affecting{' '}
                        <strong className="font-medium text-slate-900">
                          {selectedReport.people_affected != null
                            ? `${selectedReport.people_affected} people`
                            : 'an unspecified number of people'}
                          {selectedReport.households_affected != null
                            ? ` (${selectedReport.households_affected} households)`
                            : ''}
                        </strong>
                        . Needed relief identified by the model and text rules:{' '}
                        <strong className="font-medium text-slate-900">
                          {selectedReport.need_type || 'Not enough data'}
                        </strong>
                        .
                        {selectedReport.is_trapped
                          ? ' Text rules also detected a trapped-resident cue.'
                          : ''}
                      </p>

                      <p className="text-slate-500">
                        Needs review before dispatch — location, people counts, and severity come
                        from the NLP model, while aid needs and trapped cues combine the model with
                        text rules.
                      </p>
                    </>
                  )}
                </div>
              )}
            </div>

            {/* 4. Areas where relief is still missing */}
            <div>
              <button
                type="button"
                onClick={() => toggleDrawerSection('missing')}
                aria-expanded={openDrawerSection === 'missing'}
                className="w-full px-4 py-3.5 flex items-center justify-between gap-2 text-left hover:bg-slate-50/60 transition-colors"
              >
                <span className="text-xs font-semibold text-slate-900">
                  Areas where relief is still missing
                </span>
                <span className="inline-flex items-center gap-2 text-xs font-mono tabular-nums">
                  <span
                    className={
                      (intelData?.forecast?.sectors_in_shortfall ?? 0) > 0
                        ? 'text-red-700 font-semibold'
                        : 'text-slate-500'
                    }
                  >
                    {missingReliefInsights.sectorsMissing.length}
                  </span>
                  <ChevronDown
                    className={`w-4 h-4 text-slate-500 transition-transform ${
                      openDrawerSection === 'missing' ? 'rotate-180' : ''
                    }`}
                    aria-hidden="true"
                  />
                </span>
              </button>

              {openDrawerSection === 'missing' && (
                <div className="px-4 pb-4 space-y-3 text-xs leading-relaxed text-slate-700">
                  {intelLoading && !intelData ? (
                    <p className="text-slate-500">Checking stock coverage and deliveries…</p>
                  ) : missingReliefInsights.sectorsMissing.length === 0 &&
                    missingReliefInsights.awaitingDispatch.length === 0 ? (
                    <p className="text-slate-500">
                      All checked areas currently have local stock and no pending shortfall.
                    </p>
                  ) : (
                    <>
                      <ul className="space-y-2.5">
                        {missingReliefInsights.sectorsMissing.map((row) => {
                          const pct = Math.min(100, Math.max(0, Math.round(row.coverage_ratio * 100)));
                          if (row.projected_shortfall > 0) {
                            return (
                              <li key={row.upazila}>
                                <strong className="font-semibold text-red-700">{row.upazila}</strong>{' '}
                                is missing relief supplies: {row.required_quantity} units are needed
                                and {row.delivered_quantity} have been delivered, leaving{' '}
                                {row.projected_shortfall} units short of local provider stock ({pct}%
                                covered locally).
                              </li>
                            );
                          }
                          return (
                            <li key={row.upazila}>
                              <strong className="font-semibold text-slate-900">{row.upazila}</strong>{' '}
                              still needs {row.required_quantity} units delivered (0 delivered so
                              far), though local providers hold enough stock to dispatch.
                            </li>
                          );
                        })}
                      </ul>

                      {missingReliefInsights.awaitingDispatch.length > 0 && (
                        <p className="text-slate-600 pt-1 border-t border-slate-100">
                          Verified requests still awaiting dispatch:{' '}
                          {missingReliefInsights.awaitingDispatch
                            .slice(0, 4)
                            .map(
                              (item) =>
                                `${item.area} (#${item.report.id}${
                                  item.needs.length ? ` needing ${item.needs.join(', ')}` : ''
                                })`
                            )
                            .join('; ')}
                          .
                        </p>
                      )}
                    </>
                  )}

                  <div>
                    <button
                      type="button"
                      onClick={() => {
                        setIntelDrawerOpen(false);
                        navigate('/operations');
                      }}
                      className="text-sky-700 hover:text-sky-900 font-medium"
                    >
                      Manage dispatch on Operations →
                    </button>
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      </SideDrawer>

      {/* ── Report Detail Modal (/reports/:id) ─────────────────────────── */}
      <Modal
        isOpen={inspectedReportId !== null}
        onClose={closeReportModal}
        title={inspectedReport ? `Community Report #${inspectedReport.id}` : `Report #${inspectedReportId ?? ''}`}
        subtitle={
          inspectedReport
            ? `${formatReportLocation(inspectedReport)} · ${inspectedReport.source}`
            : 'Loading live report record'
        }
      >
        {inspectedLoading && (
          <div className="py-6 flex items-center justify-center gap-2 text-xs text-slate-600">
            <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" />
            <span>Loading report details…</span>
          </div>
        )}

        {inspectedError && (
          <InlineErrorAlert
            message={inspectedError}
            onRetry={() => inspectedReportId && void openReportDetail(inspectedReportId)}
          />
        )}

        {!inspectedLoading && inspectedReport && (
          <div className="space-y-4 text-xs">
            <div className="flex flex-wrap items-center gap-2">
              <StatusBadge status={inspectedReport.status} size="sm" />
              <StatusBadge status={inspectedReport.severity} size="sm" />
              {inspectedReport.is_trapped && (
                <span className="text-xs font-semibold text-red-700">TRAPPED</span>
              )}
              <span className="text-xs text-slate-500 font-mono tabular-nums ml-auto">
                {formatTimeAgo(inspectedReport.created_at)} · {formatDate(inspectedReport.created_at)}
              </span>
            </div>

            <div className="p-3 bg-slate-50 border border-slate-200 rounded text-sm text-slate-900 leading-relaxed font-bangla">
              “{inspectedReport.raw_message}”
            </div>

            <div className="grid grid-cols-2 gap-3 bg-white border border-slate-200 rounded p-3">
              <div>
                <span className="text-xs text-slate-500 block">Households</span>
                <strong className="font-mono tabular-nums text-sm text-slate-900">
                  {inspectedReport.households_affected ?? 'Not enough data'}
                </strong>
              </div>
              <div>
                <span className="text-xs text-slate-500 block">People</span>
                <strong className="font-mono tabular-nums text-sm text-slate-900">
                  {inspectedReport.people_affected ?? 'Not enough data'}
                </strong>
              </div>
              <div>
                <span className="text-xs text-slate-500 block">Needs</span>
                <strong className="text-slate-900">{inspectedReport.need_type || 'Not enough data'}</strong>
              </div>
              <div>
                <span className="text-xs text-slate-500 block">Sender Phone</span>
                <strong className="font-mono tabular-nums text-slate-900">
                  {inspectedReport.sender_phone || 'Protected'}
                </strong>
              </div>
            </div>

            <div className="flex flex-wrap justify-end gap-2 pt-3 border-t border-slate-200">
              <button
                type="button"
                onClick={closeReportModal}
                className="min-h-[34px] px-3 py-1.5 border border-slate-300 bg-white hover:bg-slate-50 text-slate-800 rounded text-xs font-semibold"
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
                className="min-h-[34px] px-3.5 py-1.5 bg-slate-900 hover:bg-slate-800 text-white rounded text-xs font-semibold inline-flex items-center gap-1.5"
              >
                <MapPin className="w-3.5 h-3.5 text-red-400" aria-hidden="true" />
                <span>View on map</span>
              </button>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
};
