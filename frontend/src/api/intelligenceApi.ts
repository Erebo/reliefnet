/**
 * ReliefNet — Product Intelligence API client.
 *
 * Thin wrappers over the backend /intelligence endpoints so pages can pull
 * the whole decision-support surface from one place.
 */

import { apiClient } from './client';
import type {
  DuplicateReport,
  ForecastSummary,
  IntelligenceDashboard,
  ReportAnalysis,
  ResourceRecommendation,
  TriageQueue,
} from './intelligence';

export const intelligenceApi = {
  triage(limit = 25): Promise<{ data: TriageQueue }> {
    return apiClient.get('/intelligence/triage', { params: { limit } });
  },

  recommendations(upazila: string, limit = 5): Promise<{ data: ResourceRecommendation }> {
    return apiClient.get('/intelligence/recommendations', {
      params: { upazila, limit },
    });
  },

  analyze(reportId: number): Promise<{ data: ReportAnalysis }> {
    return apiClient.get(`/intelligence/analyze/${reportId}`);
  },

  duplicates(upazila?: string, threshold?: number): Promise<{ data: DuplicateReport }> {
    return apiClient.get('/intelligence/duplicates', {
      params: { upazila, threshold },
    });
  },

  forecast(windowDays = 30): Promise<{ data: ForecastSummary }> {
    return apiClient.get('/intelligence/forecast', { params: { window_days: windowDays } });
  },

  dashboard(upazila?: string, limit = 10): Promise<{ data: IntelligenceDashboard }> {
    return apiClient.get('/intelligence/dashboard', {
      params: { upazila, limit },
    });
  },
};

export type {
  DuplicateReport,
  ForecastSummary,
  IntelligenceDashboard,
  ResourceRecommendation,
  TriageQueue,
};
