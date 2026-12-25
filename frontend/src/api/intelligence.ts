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
  rationale: string;
  signals: TriageSignal[];
}

export interface TriageQueue {
  queue_length: number;
  items: TriageItem[];
}

export interface CategoryNeed {
  category: string;
  households: number;
  required_quantity: number;
  reported_by: number;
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
  recommended_action: string;
}

export interface IntelligenceDashboard {
  upazila: string | null;
  triage: TriageQueue;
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
