/**
 * ReliefNet — Product Intelligence types.
 *
 * Mirrors the payloads returned by the backend /intelligence endpoints.
 */

export interface TriageSignal {
  label: string;
  points: number;
  detail: string;
}

export interface TriageItem {
  report_id: number;
  score: number;
  priority: 'CRITICAL' | 'HIGH' | 'MEDIUM' | 'LOW';
  /** The LLM's reason when `source` is LLM. */
  rationale: string;
  signals: TriageSignal[];
  source?: 'LLM' | 'RULES';
  /** Saved details that neither the message nor staff back up. They do not affect the score. */
  unconfirmed?: string[];
}

export type AiStatus = 'off' | 'ready' | 'working' | 'unavailable';

/** How long to wait before asking for the LLM's answer again; null when there is nothing to wait for. */
export function aiRetryDelay(status?: AiStatus): number | null {
  if (status === 'working') return 4000;
  return status === 'unavailable' ? 30000 : null;
}

export interface TriageQueue {
  queue_length: number;
  ai?: { status: AiStatus; model: string | null; ranked: number };
  items: TriageItem[];
}

export interface CategoryNeed {
  category: string;
  households: number;
  required_quantity: number;
  reported_by: number;
}

/** An assignment the provider can fulfil in full, ready to submit. */
export interface DispatchPlan {
  report_ids: number[];
  open_report_count: number;
  allocation: { category: string; item_name: string; quantity: number; unit: string }[];
  target_households: number;
  target_people: number;
  priority: string;
  destination_division: string;
  destination_district: string;
  destination_upazila: string;
  destination_lat: number | null;
  destination_lon: number | null;
}

export interface ReportAnalysis {
  report_id: number;
  parser: 'LLM' | 'MODEL' | 'RULES';
  ai_status: AiStatus;
  model?: string | null;
  /** The words in the message each field was taken from (LLM only). */
  /** Whether the saved record agrees with the message, per detail. */
  matches: Record<'location' | 'needs' | 'severity' | 'people', boolean>;
  quotes?: { location: string | null; needs: string | null; people: string | null };
  /** Fields the message does not state ("location", "needs", "people"). */
  missing_fields: string[];
  extracted: {
    division: string | null;
    district: string | null;
    upazila: string | null;
    latitude: number | null;
    longitude: number | null;
    location_confidence: string | null;
    need_type: string | null;
    severity: string;
    people_affected: number | null;
    households_affected: number | null;
    is_trapped: boolean;
  };
}

export interface ProviderMatch {
  provider_id: number;
  provider_name: string;
  provider_type: string;
  phone: string;
  rank: number;
  score: number;
  in_operating_area: boolean;
  matched_categories: string[];
  shortfall: Record<string, number>;
  reasoning: string;
  /** Only returned by /intelligence/recommendations. */
  is_demo_data?: boolean;
  plan?: DispatchPlan | null;
}

export interface CoverageSummary {
  upazila: string;
  total_required: number;
  total_available: number;
  unmet_categories: {
    category: string;
    required: number;
    available: number;
    shortfall: number;
  }[];
  fully_covered: boolean;
}

export interface ResourceRecommendation {
  upazila: string;
  requirements: CategoryNeed[];
  providers: ProviderMatch[];
  coverage: CoverageSummary;
}

export interface DuplicatePair {
  report_a_id: number;
  report_b_id: number;
  score: number;
  is_duplicate: boolean;
  reason: string;
  distance_meters: number | null;
  shared_terms: string[];
}

export interface DuplicateCluster {
  cluster_id: number;
  report_ids: number[];
  max_score: number;
  representative_report_id: number;
  reason: string;
}

export interface DuplicateReport {
  threshold: number;
  duplicate_pair_count: number;
  cluster_count: number;
  pairs: DuplicatePair[];
  clusters: DuplicateCluster[];
}

export interface ForecastRow {
  upazila: string;
  households_in_need: number;
  people_in_need: number;
  open_reports: number;
  delivered_quantity: number;
  required_quantity: number;
  outstanding_quantity?: number;
  /** Reports counted here but adding no quantity, as they give no number of people. */
  reports_without_headcount?: number;
  /** Households from saved records that neither the message nor staff back up. */
  unconfirmed_households?: number;
  available_capacity: number;
  coverage_ratio: number;
  projected_shortfall: number;
  trend: 'SHORTFALL' | 'STEADY' | 'COVERED';
  detail: string;
  category_breakdown: {
    category: string;
    required: number;
    available: number;
    shortfall: number;
  }[];
}

export interface ForecastSummary {
  window_days: number;
  sectors_analysed: number;
  total_households_in_need: number;
  total_required: number;
  total_available: number;
  total_shortfall: number;
  sectors_in_shortfall: number;
  rows: ForecastRow[];
}

export interface GapAlert {
  id: string;
  gap_type: string;
  severity: string;
  title: string;
  district: string | null;
  upazila: string | null;
  report_count: number;
  verified_households_affected: number;
  assigned_providers_count: number;
  delivered_food_packages: number;
  description: string;
  recommended_action: string;
  action_type: string;
}

/** Counts and times from saved reports, assignments and deliveries. */
export interface OperationalMetrics {
  waiting: number;
  urgent: number;
  people_waiting: number;
  without_headcount: number;
  to_verify: number;
  without_location: number;
  oldest: { report_id: number; minutes: number } | null;
  areas_short: number;
  areas_planned: number;
  under_way: number;
  deliveries: number;
  people_reached: number;
  /** Medians; null when there is nothing to measure. */
  minutes_to_assign: number | null;
  minutes_to_deliver: number | null;
  severity: Record<string, number>;
  progress: Record<'to_verify' | 'verified' | 'being_served' | 'resolved' | 'rejected', number>;
  received: { bucket_hours: number; buckets: { start: string; count: number }[] };
  stock: { category: string; required: number; free: number }[];
  areas: {
    upazila: string;
    waiting: number;
    urgent: number;
    people: number;
    oldest_minutes: number;
    short_of_stock: boolean;
  }[];
}

export interface IntelligenceDashboard {
  metrics?: OperationalMetrics;
  generated_at?: string;
  provider_count?: number;
  upazila: string | null;
  triage: TriageQueue;
  /** Open reports whose saved record and message still disagree, most urgent first. */
  review: { count: number; items: { report_id: number; issues: string[] }[] };
  duplicates: DuplicateReport;
  forecast: ForecastSummary;
  recommendations: {
    upazila: string;
    requirements: CategoryNeed[];
    providers: ProviderMatch[];
  }[];
  coverage: CoverageSummary | null;
  gaps: GapAlert[];
  gap_count: number;
}
