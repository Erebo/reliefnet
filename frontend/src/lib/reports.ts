import type { CommunityReport } from '../types';

export function parseNeedsList(needType?: string | null): string[] {
  if (!needType) return [];
  return needType
    .split(',')
    .map((s) => s.trim())
    .filter(Boolean);
}

export function formatReportLocation(rep: CommunityReport, fallback?: string): string {
  const parts = [rep.locality_details, rep.union, rep.upazila, rep.district].filter(Boolean);
  if (parts.length > 0) return parts.join(', ');
  if (rep.division) return rep.division;
  return fallback || 'Not enough data';
}

export function isReportPending(rep: CommunityReport): boolean {
  return rep.status === 'UNVERIFIED' || rep.status === 'PENDING_VERIFICATION';
}
