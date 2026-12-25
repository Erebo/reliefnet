/**
 * ReliefNet — normalisation for the intelligence dashboard payload.
 *
 * The dashboard payload drives several `.length` and `.map()` calls during
 * render. A missing field, or a response that is not an object at all (an
 * HTML SPA shell, for example), would throw mid-render and blank the page.
 * Normalising at the boundary keeps every downstream read safe.
 */

import type { IntelligenceDashboard } from '../../api/intelligence';

export const EMPTY_DASHBOARD: IntelligenceDashboard = {
  upazila: null,
  triage: { queue_length: 0, items: [] },
  review: { count: 0, items: [] },
  duplicates: {
    threshold: 0,
    duplicate_pair_count: 0,
    cluster_count: 0,
    pairs: [],
    clusters: [],
  },
  forecast: {
    window_days: 0,
    sectors_analysed: 0,
    total_households_in_need: 0,
    total_required: 0,
    total_available: 0,
    total_shortfall: 0,
    sectors_in_shortfall: 0,
    rows: [],
  },
  recommendations: [],
  coverage: null,
  gaps: [],
  gap_count: 0,
};

export function normaliseDashboard(payload: unknown): IntelligenceDashboard {
  if (!payload || typeof payload !== 'object') {
    return EMPTY_DASHBOARD;
  }
  const raw = payload as Partial<IntelligenceDashboard>;
  return {
    ...EMPTY_DASHBOARD,
    ...raw,
    triage: { ...EMPTY_DASHBOARD.triage, ...(raw.triage ?? {}) },
    review: { ...EMPTY_DASHBOARD.review, ...(raw.review ?? {}) },
    duplicates: { ...EMPTY_DASHBOARD.duplicates, ...(raw.duplicates ?? {}) },
    forecast: { ...EMPTY_DASHBOARD.forecast, ...(raw.forecast ?? {}) },
    recommendations: Array.isArray(raw.recommendations) ? raw.recommendations : [],
    gaps: Array.isArray(raw.gaps) ? raw.gaps : [],
  };
}
