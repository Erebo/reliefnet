/**
 * ReliefNet — Intelligence dashboard.
 *
 * Live numbers, and decisions an operator can act on without leaving it: verify
 * or triage a report, reject duplicates, re-check how a message was parsed,
 * and dispatch a recommended provider. Every action goes through the same
 * API as the rest of the app, then `onChanged` reloads the page's data.
 *
 * Sample records are included.
 * Anything a message did not state is shown as not stated.
 */

import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Loader2, RefreshCw } from 'lucide-react';

import { apiClient } from '../../api/client';
import { aiRetryDelay } from '../../api/intelligence';
import { intelligenceApi } from '../../api/intelligenceApi';
import type {
  DispatchPlan,
  ForecastRow,
  GapAlert,
  IntelligenceDashboard,
  ProviderMatch,
  ReportAnalysis,
  ResourceRecommendation,
} from '../../api/intelligence';
import { InlineErrorAlert } from '../../components/ui/InlineErrorAlert';
import { useAuth } from '../../context/AuthContext';
import { MetricCharts, MetricTiles } from './IntelligenceMetrics';
import { formatReportLocation, isReportPending } from '../../lib/reports';
import { formatDate, getApiErrorMessage } from '../../lib/utils';
import type { CommunityReport, ReliefAssignment } from '../../types';

type Section = 'action' | 'duplicates' | 'analysis' | 'relief';

const LINK = 'text-sky-700 hover:text-sky-900 font-medium disabled:opacity-50';
const PRIMARY =
  'px-2.5 py-1 rounded-md bg-navy hover:bg-navy-dark text-white font-semibold disabled:opacity-50';
const PAGE_SIZE = 5;

interface IntelligencePanelProps {
  data: IntelligenceDashboard | null;
  loading: boolean;
  error: string | null;
  sector: string;
  sectors: string[];
  onSectorChange: (sector: string) => void;
  reportById: Map<number, CommunityReport>;
  onShowInList: (id: number) => void;
  onOpenMap: (report: CommunityReport) => void;
  /** Reload everything on the page after a change. */
  onChanged: () => Promise<void>;
}

const TabPanel: React.FC<{ id: Section; open: boolean; children: React.ReactNode }> = ({ id, open, children }) =>
  open ? (
    <div
      role="tabpanel"
      id={`intel-panel-${id}`}
      aria-labelledby={`intel-tab-${id}`}
      className="p-4 space-y-3 text-xs leading-relaxed text-slate-700"
    >
      {children}
    </div>
  ) : null;

export const IntelligencePanel: React.FC<IntelligencePanelProps> = ({
  data,
  loading,
  error,
  sector,
  sectors,
  onSectorChange,
  reportById,
  onShowInList,
  onOpenMap,
  onChanged,
}) => {
  const navigate = useNavigate();
  const { user } = useAuth();
  const canReview = ['ADMIN', 'OPERATOR', 'VERIFIER'].includes(user?.role ?? '');
  const canDispatch = ['ADMIN', 'OPERATOR'].includes(user?.role ?? '');

  const [section, setSection] = useState<Section>('action');
  const [visible, setVisible] = useState(PAGE_SIZE);
  const [reviewVisible, setReviewVisible] = useState(PAGE_SIZE);
  /** The report open in Message check, and whether it was asked for from the ranking. */
  const [checked, setChecked] = useState<{ id: number; asked: boolean } | null>(null);
  const [planSector, setPlanSector] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  /** Run one change, then reload. `key` identifies the button showing progress. */
  const run = useCallback(
    async (key: string, action: () => Promise<string>) => {
      setBusy(key);
      setActionError(null);
      setNotice(null);
      try {
        setNotice(await action());
        await onChanged();
      } catch (err) {
        setActionError(getApiErrorMessage(err, 'The change could not be saved.'));
      } finally {
        setBusy(null);
      }
    },
    [onChanged]
  );

  const verify = (id: number) =>
    run(`verify-${id}`, async () => {
      await apiClient.patch(`/reports/${id}`, { status: 'VERIFIED' });
      return `Report #${id} verified.`;
    });

  const rejectDuplicate = (id: number, primaryId: number) =>
    run(`duplicate-${id}`, async () => {
      const notes = [reportById.get(id)?.notes, `Duplicate of report #${primaryId}`]
        .filter(Boolean)
        .join('\n');
      await apiClient.patch(`/reports/${id}`, { status: 'REJECTED', notes });
      return `Report #${id} rejected as a duplicate of #${primaryId}.`;
    });

  const openPlan = (upazila: string) => {
    setPlanSector(upazila);
    setSection('relief');
  };

  const changeSector = (next: string) => {
    setVisible(PAGE_SIZE);
    setReviewVisible(PAGE_SIZE);
    setChecked(null);
    onSectorChange(next);
  };

  const triage = data?.triage.items ?? [];
  const review = data?.review.items ?? [];
  const reviewCount = data?.review.count ?? 0;
  // A report opened from the ranking is shown first, even when nothing is wrong with it.
  const asked = checked?.asked ? review.find((i) => i.report_id === checked.id) ?? { report_id: checked.id, issues: [] } : null;
  const reviewShown = [
    ...(asked ? [asked] : []),
    ...review.filter((i) => i.report_id !== asked?.report_id).slice(0, reviewVisible),
  ];
  const clusters = data?.duplicates.clusters ?? [];
  const gaps = data?.gaps ?? [];
  const needRows = data?.forecast.rows ?? [];
  const firstLoad = loading && !data;
  const metrics = data?.metrics;
  const tabs: { id: Section; title: string; badge: number; urgent?: boolean }[] = [
    { id: 'action', title: 'What needs action first', badge: data?.triage.queue_length ?? 0 },
    { id: 'duplicates', title: 'Possible duplicates', badge: clusters.length },
    { id: 'analysis', title: 'Message check', badge: reviewCount },
    {
      id: 'relief',
      title: 'Areas waiting for relief',
      badge: needRows.length,
      urgent: gaps.length > 0 || (data?.forecast.sectors_in_shortfall ?? 0) > 0,
    },
  ];

  const moveTab = (e: React.KeyboardEvent) => {
    const step = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0;
    if (!step) return;
    e.preventDefault();
    const at = tabs.findIndex((t) => t.id === section);
    const next = tabs[(at + step + tabs.length) % tabs.length].id;
    setSection(next);
    document.getElementById(`intel-tab-${next}`)?.focus();
  };

  return (
    <div className="space-y-4 lg:h-full lg:flex lg:flex-col">
      <div className="flex items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <label htmlFor="intel-sector-select" className="text-xs font-medium text-slate-600">
            Area
          </label>
          <select
            id="intel-sector-select"
            value={sector}
            onChange={(e) => changeSector(e.target.value)}
            className="px-2.5 py-1.5 bg-white border border-slate-200 rounded-md text-xs text-slate-800 font-medium"
          >
            <option value="">All areas</option>
            {sectors.map((name) => (
              <option key={name} value={name}>
                {name}
              </option>
            ))}
          </select>
        </div>
        <button
          type="button"
          onClick={() => void onChanged()}
          disabled={loading}
          className="inline-flex items-center gap-1.5 text-xs text-slate-500 hover:text-slate-900 disabled:opacity-60"
        >
          <span>{data?.generated_at ? `Updated ${formatDate(data.generated_at)}` : 'Refresh'}</span>
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} aria-hidden="true" />
        </button>
      </div>

      {error && <InlineErrorAlert message={error} onRetry={() => void onChanged()} disabled={loading} />}
      {actionError && (
        <InlineErrorAlert
          message={actionError}
          onRetry={() => setActionError(null)}
          retryLabel="Dismiss"
        />
      )}
      {notice && (
        <p
          role="status"
          className="px-3 py-2 rounded-md border border-emerald-200 bg-emerald-50 text-xs font-medium text-emerald-800"
        >
          {notice}
        </p>
      )}

      {metrics && <MetricTiles m={metrics} />}

      <div className="grid gap-4 lg:grid-cols-12 lg:flex-1 lg:min-h-0">
      <div className="min-w-0 lg:col-span-5 space-y-4 lg:overflow-y-auto lg:min-h-0">
        {metrics ? (
          <MetricCharts m={metrics} sector={sector} onSelectSector={changeSector} />
        ) : (
          loading && <p className="text-xs text-slate-500">Counting reports, stock and deliveries…</p>
        )}
      </div>

      <div className="min-w-0 lg:col-span-7 bg-white rounded-lg border border-slate-200/80 flex flex-col lg:min-h-0">
        <div role="tablist" aria-label="Decisions" onKeyDown={moveTab} className="flex flex-shrink-0 overflow-x-auto border-b border-slate-200/80 px-2">
          {tabs.map((t) => (
            <button
              key={t.id}
              type="button"
              role="tab"
              id={`intel-tab-${t.id}`}
              aria-selected={section === t.id}
              aria-controls={`intel-panel-${t.id}`}
              tabIndex={section === t.id ? 0 : -1}
              onClick={() => setSection(t.id)}
              className={`px-2.5 py-3 -mb-px border-b-2 text-xs font-semibold whitespace-nowrap transition-colors ${
                section === t.id
                  ? 'border-navy text-slate-900'
                  : 'border-transparent text-slate-500 hover:text-slate-900'
              }`}
            >
              {t.title}{' '}
              <span className={`ml-1 tabular-nums ${t.urgent ? 'text-red-700' : 'font-medium text-slate-500'}`}>{t.badge}</span>
            </button>
          ))}
        </div>
        <div key={section} className="lg:overflow-y-auto lg:min-h-0 lg:flex-1">
        <TabPanel id="action" open={section === 'action'}>
          {firstLoad ? (
            <p className="text-slate-500">Checking priority reports…</p>
          ) : triage.length === 0 ? (
            <p className="text-slate-500">
              No open reports are waiting for a dispatch decision.
            </p>
          ) : (
            <>
              <AiNote ai={data?.triage.ai} total={data?.triage.queue_length ?? 0} />
              <ol className="space-y-3.5">
                {triage.slice(0, visible).map((item, idx) => {
                  const rep = reportById.get(item.report_id);
                  return (
                    <li key={item.report_id} className="space-y-1">
                      <div className="flex items-baseline justify-between gap-3">
                        <span className="font-semibold text-slate-900">
                          {idx + 1}. {rep ? formatReportLocation(rep, 'Location not stated') : 'Report'} (#{item.report_id})
                        </span>
                        <span
                          className={`whitespace-nowrap font-semibold ${
                            item.priority === 'CRITICAL' ? 'text-red-700' : 'text-slate-600'
                          }`}
                        >
                          {item.priority.toLowerCase()} · {Math.round(item.score)}/100
                        </span>
                      </div>
                      {rep && <p className="font-bangla text-slate-600">“{rep.raw_message}”</p>}
                      {item.source === 'LLM' ? (
                        <p className="text-slate-900">{item.rationale}</p>
                      ) : (
                      <details>
                        <summary className="cursor-pointer text-slate-500 hover:text-slate-800">
                          How this was scored
                        </summary>
                        <ul className="mt-1 space-y-0.5 text-slate-600">
                          {item.signals.map((s) => (
                            <li key={s.label} className="flex justify-between gap-3">
                              <span>{s.detail}</span>
                              <span className="tabular-nums">+{s.points}</span>
                            </li>
                          ))}
                        </ul>
                      </details>
                      )}
                      {!!item.unconfirmed?.length && (
                        <p className="text-amber-700">
                          Saved records: {item.unconfirmed.join('; ')}
                        </p>
                      )}
                      <div className="flex flex-wrap items-center gap-3">
                        {canReview && rep && isReportPending(rep) && (
                          <button
                            type="button"
                            disabled={busy !== null}
                            onClick={() => void verify(rep.id)}
                            className={LINK}
                          >
                            {busy === `verify-${rep.id}` ? 'Verifying…' : 'Verify'}
                          </button>
                        )}
                        {rep?.upazila && (
                          <button type="button" onClick={() => openPlan(rep.upazila!)} className={LINK}>
                            Plan relief
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => {
                            setChecked({ id: item.report_id, asked: true });
                            setSection('analysis');
                          }}
                          className={LINK}
                        >
                          Check message
                        </button>
                        <button
                          type="button"
                          onClick={() => onShowInList(item.report_id)}
                          className={LINK}
                        >
                          Show in list
                        </button>
                        {rep && (
                          <button type="button" onClick={() => onOpenMap(rep)} className={LINK}>
                            Map
                          </button>
                        )}
                      </div>
                    </li>
                  );
                })}
              </ol>
              {triage.length > visible && (
                <button
                  type="button"
                  onClick={() => setVisible((n) => n + PAGE_SIZE)}
                  className={LINK}
                >
                  Show more ({triage.length - visible} remaining)
                </button>
              )}
            </>
          )}
        </TabPanel>

        <TabPanel id="duplicates" open={section === 'duplicates'}>
          {firstLoad ? (
            <p className="text-slate-500">Comparing reports…</p>
          ) : clusters.length === 0 ? (
            <p className="text-slate-500">
              No open reports look like the same incident. Location, wording and arrival time are compared.
            </p>
          ) : (
            <ul className="space-y-4">
              {clusters.map((c) => (
                <li key={c.report_ids.join('-')} className="space-y-1.5">
                  <p>
                    <span className="font-semibold text-slate-900">
                      {c.report_ids.length} reports, {Math.round(c.max_score * 100)}% similar.
                    </span>{' '}
                    <span className="text-slate-500">{c.reason}</span>
                  </p>
                  <ul className="space-y-2 border-l-2 border-amber-300 pl-3">
                    {c.report_ids.map((id) => {
                      const rep = reportById.get(id);
                      const isPrimary = id === c.representative_report_id;
                      return (
                        <li key={id}>
                          <p>
                            <span className="font-semibold text-slate-900">#{id}</span>
                            {isPrimary && <span className="text-slate-500"> · first received</span>}
                            {rep && <span className="font-bangla"> “{rep.raw_message}”</span>}
                          </p>
                          <div className="flex gap-3">
                            <button type="button" onClick={() => onShowInList(id)} className={LINK}>
                              Show in list
                            </button>
                            {canReview && !isPrimary && (
                              <button
                                type="button"
                                disabled={busy !== null}
                                onClick={() => void rejectDuplicate(id, c.representative_report_id)}
                                className="text-red-700 hover:text-red-900 font-medium disabled:opacity-50"
                              >
                                {busy === `duplicate-${id}`
                                  ? 'Rejecting…'
                                  : `Reject as duplicate of #${c.representative_report_id}`}
                              </button>
                            )}
                          </div>
                        </li>
                      );
                    })}
                  </ul>
                </li>
              ))}
            </ul>
          )}
        </TabPanel>

        <TabPanel id="analysis" open={section === 'analysis'}>
          {firstLoad ? (
            <p className="text-slate-500">Comparing messages with saved records…</p>
          ) : reviewCount === 0 ? (
            <p className="text-slate-500">Every open report agrees with its message or has been confirmed.</p>
          ) : (
            <p className="text-slate-500">Saved records that do not agree with the message, most urgent first.</p>
          )}
          <ul className="space-y-3">
            {reviewShown.map((item) => {
              const rep = reportById.get(item.report_id);
              if (!rep) return null;
              const open = checked?.id === rep.id;
              return (
                <li key={rep.id} className="space-y-2">
                  <button
                    type="button"
                    aria-expanded={open}
                    onClick={() => setChecked(open ? null : { id: rep.id, asked: false })}
                    className="w-full text-left hover:text-slate-900"
                  >
                    <span className="block font-semibold text-slate-900">
                      {formatReportLocation(rep, 'Location not stated')} (#{rep.id})
                    </span>
                    {item.issues.length > 0 ? (
                      <span className="block text-amber-700">{item.issues.join('; ')}</span>
                    ) : (
                      <span className="block text-emerald-700">Nothing to settle</span>
                    )}
                  </button>
                  {open && (
                    <div className="border-l-2 border-slate-200 pl-3 space-y-3">
                      <MessageCheck
                        report={rep}
                        canEdit={canReview}
                        busy={busy}
                        onApply={(key, label, changes) =>
                          void run(key, async () => {
                            await apiClient.patch(`/reports/${rep.id}`, changes);
                            return `Report #${rep.id}: ${label.toLowerCase()} ${
                              key.startsWith('confirm') ? 'confirmed' : 'updated'
                            }.`;
                          })
                        }
                      />
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
          {review.length > reviewVisible && (
            <button type="button" onClick={() => setReviewVisible((n) => n + PAGE_SIZE)} className={LINK}>
              Show more ({review.length - reviewVisible} remaining)
            </button>
          )}
        </TabPanel>

        <TabPanel id="relief" open={section === 'relief'}>
          {gaps.length > 0 && (
            <ul className="space-y-3">
              {gaps.map((gap) => (
                <GapRow
                  key={gap.id}
                  gap={gap}
                  onPlan={openPlan}
                  onVerify={() => {
                    const rep = [...reportById.values()].find(
                      (r) => r.upazila === gap.upazila && isReportPending(r)
                    );
                    if (rep) onOpenMap(rep);
                    else navigate('/map');
                  }}
                  onOperations={() => navigate('/operations')}
                />
              ))}
            </ul>
          )}
          {firstLoad ? (
            <p className="text-slate-500">Comparing need with stock…</p>
          ) : needRows.length === 0 ? (
            <p className="text-slate-500">
              No area has open reports waiting for relief. Reports without a location are not listed
              here until someone sets one.
            </p>
          ) : (
            <ul className="space-y-4">
              {needRows.map((row) => (
                <SectorRow
                  key={row.upazila}
                  row={row}
                  hasProviders={(data?.provider_count ?? 0) > 0}
                  dataVersion={data?.generated_at}
                  open={planSector === row.upazila}
                  onToggle={() =>
                    setPlanSector((prev) => (prev === row.upazila ? null : row.upazila))
                  }
                  canDispatch={canDispatch}
                  busy={busy}
                  onDispatch={(provider, plan) =>
                    void run(`dispatch-${provider.provider_id}`, async () => {
                      const { allocation, open_report_count: _count, ...destination } = plan;
                      const res = await apiClient.post<ReliefAssignment>('/assignments', {
                        ...destination,
                        provider_id: provider.provider_id,
                        allocated_resources: JSON.stringify(allocation),
                        notes: `Dispatched from Intelligence for reports ${plan.report_ids
                          .map((id) => `#${id}`)
                          .join(', ')}.`,
                      });
                      return `Operation #${res.data.id} created: ${provider.provider_name} to ${row.upazila}.`;
                    })
                  }
                />
              ))}
            </ul>
          )}
          <button type="button" onClick={() => navigate('/operations')} className={LINK}>
            Track dispatches on Operations →
          </button>
          {needRows.length > 0 && (
            <p className="text-slate-500">
              Quantities are planning estimates per household: 1 food pack, 3 units of water, 1 medical or
              hygiene kit per 4, 1 shelter item per 2, 1 boat per 50.
            </p>
          )}
        </TabPanel>
        </div>
      </div>
      </div>
    </div>
  );
};

const AiNote: React.FC<{ ai: IntelligenceDashboard['triage']['ai']; total: number }> = ({ ai, total }) => {
  if (!ai) return null;
  const left = total - ai.ranked;
  return (
    <p className="text-slate-500">
      {ai.status === 'working' ? (
        <span className="inline-flex items-center gap-2">
          <Loader2 className="w-3.5 h-3.5 animate-spin" aria-hidden="true" />
          AI is reading {left} report{left === 1 ? '' : 's'}. Until then, those use the scoring formula.
        </span>
      ) : ai.status === 'unavailable' ? (
        `The AI service is busy, so ${ai.ranked ? `${left} of these use` : 'these use'} the scoring formula. Trying again shortly.`
      ) : ai.ranked > 0 ? (
        `Ranked by AI (${ai.model}). Check the message before acting.`
      ) : (
        'Ranked by the scoring formula.'
      )}
    </p>
  );
};

const GapRow: React.FC<{
  gap: GapAlert;
  onPlan: (upazila: string) => void;
  onVerify: () => void;
  onOperations: () => void;
}> = ({ gap, onPlan, onVerify, onOperations }) => (
  <li className="space-y-1">
    <p className="font-semibold text-red-700">{gap.title}</p>
    <p>{gap.description}</p>
    {gap.action_type === 'ASSIGN_PROVIDER' && gap.upazila ? (
      <button type="button" onClick={() => onPlan(gap.upazila!)} className={LINK}>
        Plan relief
      </button>
    ) : gap.action_type === 'VERIFY_AREA' ? (
      <button type="button" onClick={onVerify} className={LINK}>
        Verify with a local institution on the map
      </button>
    ) : (
      <button type="button" onClick={onOperations} className={LINK}>
        Review on Operations
      </button>
    )}
  </li>
);

const SectorRow: React.FC<{
  row: ForecastRow;
  hasProviders: boolean;
  /** Changes whenever the page data reloads, so an open plan refreshes too. */
  dataVersion?: string;
  open: boolean;
  onToggle: () => void;
  canDispatch: boolean;
  busy: string | null;
  onDispatch: (provider: ProviderMatch, plan: DispatchPlan) => void;
}> = ({ row, hasProviders, dataVersion, open, onToggle, canDispatch, busy, onDispatch }) => {
  const [result, setResult] = useState<ResourceRecommendation | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [confirming, setConfirming] = useState<number | null>(null);
  const missing = row.reports_without_headcount ?? 0;
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (!open) return;
    let cancelled = false;
    setError(null);
    setConfirming(null);
    intelligenceApi
      .recommendations(row.upazila)
      .then((res) => !cancelled && setResult(res.data))
      .catch((err) => {
        if (cancelled) return;
        setResult(null);
        setError(getApiErrorMessage(err, 'Could not load provider recommendations.'));
      });
    return () => {
      cancelled = true;
    };
  }, [open, row.upazila, dataVersion, attempt]);

  return (
    <li className="space-y-2">
      <div>
        <p className="font-semibold text-slate-900">
          {row.upazila}: {row.open_reports} open report{row.open_reports === 1 ? '' : 's'}
          {row.households_in_need > 0 && `, ${row.households_in_need} households`}
        </p>
        {!!row.unconfirmed_households && (
          <p className="text-amber-700">
            {row.unconfirmed_households} of these households come from saved records, not from the messages.
            Confirm them before dispatching.
          </p>
        )}
        {missing > 0 && (
          <p className="text-amber-700">
            {missing} report{missing === 1 ? ' does' : 's do'} not say how many people are affected, so{' '}
            {missing === 1 ? 'it is' : 'they are'} not in the quantities.
          </p>
        )}
        <p>
          {row.required_quantity > 0
            ? `Estimated need: ${row.category_breakdown
                .filter((c) => c.required > 0)
                .map((c) => `${c.required.toLocaleString()} ${c.category.toLowerCase()}`)
                .join(', ')}. `
            : 'No quantity can be estimated yet. '}
          {row.projected_shortfall > 0 ? (
            <span className="font-semibold text-red-700">
              Local providers are short of{' '}
              {row.category_breakdown
                .filter((c) => c.shortfall > 0)
                .map((c) => `${c.shortfall.toLocaleString()} ${c.category.toLowerCase()}`)
                .join(', ')}
              .
            </span>
          ) : (
            row.required_quantity > 0 && 'Local providers have enough stock.'
          )}
        </p>
        <button type="button" onClick={onToggle} aria-expanded={open} className={LINK}>
          {open ? 'Hide providers' : 'Show recommended providers'}
        </button>
      </div>

      {open && (
        <div className="border-l-2 border-slate-200 pl-3 space-y-3">
          {error ? (
            <InlineErrorAlert message={error} onRetry={() => setAttempt((n) => n + 1)} />
          ) : !result ? (
            <p className="inline-flex items-center gap-2 text-slate-500">
              <Loader2 className="w-3.5 h-3.5 animate-spin" aria-hidden="true" /> Ranking providers…
            </p>
          ) : result.providers.length === 0 ? (
            <p className="text-slate-500">
              {hasProviders
                ? 'No registered provider holds stock this area is known to need.'
                : 'No provider is registered yet. Add one, then its stock, on Operations.'}
            </p>
          ) : (
            result.providers.map((p) => {
              const plan = p.plan;
              const cargo = plan?.allocation
                .map((a) => `${a.quantity.toLocaleString()} ${a.unit} ${a.item_name}`)
                .join(', ');
              return (
                <div key={p.provider_id} className="space-y-1">
                  <p className="font-semibold text-slate-900">
                    {p.rank}. {p.provider_name}
                  </p>
                  <p className="text-slate-600">{p.reasoning}.</p>
                  {!plan ? (
                    <p className="text-slate-500">
                      Cannot fully supply any single report here. Split the need manually on Operations.
                    </p>
                  ) : (
                    <>
                      <p>
                        Can fully supply {plan.report_ids.length} of {plan.open_report_count} open
                        report{plan.open_report_count === 1 ? '' : 's'} (
                        {plan.report_ids.map((id) => `#${id}`).join(', ')}): {cargo}.
                      </p>
                      {canDispatch &&
                        (confirming === p.provider_id ? (
                          <div className="flex flex-wrap items-center gap-3">
                            <span className="font-medium text-slate-900">Reserve this stock and assign?</span>
                            <button
                              type="button"
                              disabled={busy !== null}
                              onClick={() => onDispatch(p, plan)}
                              className={PRIMARY}
                            >
                              {busy === `dispatch-${p.provider_id}` ? 'Dispatching…' : 'Confirm dispatch'}
                            </button>
                            <button type="button" onClick={() => setConfirming(null)} className={LINK}>
                              Cancel
                            </button>
                          </div>
                        ) : (
                          <button
                            type="button"
                            disabled={busy !== null}
                            onClick={() => setConfirming(p.provider_id)}
                            className={LINK}
                          >
                            Dispatch
                          </button>
                        ))}
                    </>
                  )}
                </div>
              );
            })
          )}
        </div>
      )}
    </li>
  );
};

const MessageCheck: React.FC<{
  report: CommunityReport;
  canEdit: boolean;
  busy: string | null;
  onApply: (key: string, label: string, changes: Record<string, unknown>) => void;
}> = ({ report, canEdit, busy, onApply }) => {
  const [analysis, setAnalysis] = useState<ReportAnalysis | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let cancelled = false;
    setError(null);
    intelligenceApi
      .analyze(report.id)
      .then((res) => !cancelled && setAnalysis(res.data))
      .catch((err) => !cancelled && setError(getApiErrorMessage(err, 'Could not analyse this message.')));
    return () => {
      cancelled = true;
    };
  }, [report.id, report.updated_at, attempt]);

  useEffect(() => {
    const delay = aiRetryDelay(analysis?.ai_status);
    if (delay === null) return;
    const timer = setTimeout(() => setAttempt((n) => n + 1), delay);
    return () => clearTimeout(timer);
  }, [analysis]);

  const rows = useMemo(() => {
    if (!analysis) return [];
    const x = analysis.extracted;
    const people = (p?: number | null, h?: number | null) =>
      [h ? `${h} households` : null, p ? `${p} people` : null].filter(Boolean).join(', ') || 'Not set';
    return [
      {
        key: 'location',
        label: 'Location',
        saved: [report.upazila, report.district].filter(Boolean).join(', ') || 'Not set',
        read: [x.upazila, x.district].filter(Boolean).join(', ') || 'Not found',
        same: analysis.matches.location,
        current: { upazila: report.upazila, district: report.district },
        changes: {
          division: x.division,
          district: x.district,
          upazila: x.upazila,
          union: null,
          latitude: x.latitude,
          longitude: x.longitude,
          location_confidence: x.location_confidence,
        },
      },
      {
        key: 'needs',
        label: 'Needs',
        saved: report.need_type || 'Not set',
        read: x.need_type || 'Not found',
        same: analysis.matches.needs,
        current: { need_type: report.need_type },
        changes: { need_type: x.need_type },
      },
      {
        key: 'severity',
        label: 'Severity',
        saved: report.severity,
        read: x.severity,
        same: analysis.matches.severity,
        current: { severity: report.severity },
        changes: { severity: x.severity },
      },
      {
        key: 'people',
        label: 'People',
        saved: people(report.people_affected, report.households_affected),
        read: people(x.people_affected, x.households_affected),
        same: analysis.matches.people,
        current: {
          people_affected: report.people_affected,
          households_affected: report.households_affected,
        },
        changes: {
          people_affected: x.people_affected,
          households_affected: x.households_affected,
        },
      },
    ];
  }, [analysis, report]);
  const confirmed = (report.confirmed_fields ?? '').split(',');

  return (
    <>
      <p className="font-bangla text-slate-900">“{report.raw_message}”</p>
      {error ? (
        <InlineErrorAlert message={error} onRetry={() => setAttempt((n) => n + 1)} />
      ) : !analysis ? (
        <p className="inline-flex items-center gap-2 text-slate-500">
          <Loader2 className="w-3.5 h-3.5 animate-spin" aria-hidden="true" /> Reading the message…
        </p>
      ) : (
        <>
          <p className="text-slate-500">
            Read just now by{' '}
            {analysis.parser === 'LLM'
              ? `AI (${analysis.model})`
              : analysis.parser === 'MODEL'
              ? 'the local BanglishBERT model'
              : 'keyword rules only, because the local model is not running'}
            . Compare it with the saved record before changing anything.
            {analysis.ai_status === 'working' && ' The AI is still reading it.'}
            {analysis.ai_status === 'unavailable' && ' The AI service is busy; trying again shortly.'}
          </p>
          <table className="w-full text-left">
            <thead className="text-slate-500">
              <tr>
                <th className="py-1 pr-2 font-medium">Field</th>
                <th className="py-1 pr-2 font-medium">Saved</th>
                <th className="py-1 font-medium">From message</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 align-top">
              {rows.map((row) => {
                const notStated = analysis.missing_fields.includes(row.key);
                return (
                  <tr key={row.key}>
                    <td className="py-1.5 pr-2 text-slate-500">{row.label}</td>
                    <td className="py-1.5 pr-2 text-slate-900">
                      {row.saved}
                      {confirmed.includes(row.key) ? (
                        <span className="block text-emerald-700">Confirmed by staff</span>
                      ) : (
                        canEdit &&
                        row.saved !== 'Not set' &&
                        (notStated || !row.same) && (
                          <button
                            type="button"
                            disabled={busy !== null}
                            onClick={() => onApply(`confirm-${row.key}`, row.label, row.current)}
                            className={`${LINK} block`}
                          >
                            {busy === `confirm-${row.key}` ? 'Saving…' : 'Confirm'}
                          </button>
                        )
                      )}
                    </td>
                    <td className="py-1.5">
                      {notStated ? (
                        <span className="text-slate-500">Not stated</span>
                      ) : row.same ? (
                        <span className="text-emerald-700">Matches</span>
                      ) : (
                        <>
                          <span className="text-amber-700 font-medium">{row.read}</span>
                          {canEdit && (
                            <button
                              type="button"
                              disabled={busy !== null}
                              onClick={() => onApply(`apply-${row.key}`, row.label, row.changes)}
                              className={`${LINK} block`}
                            >
                              {busy === `apply-${row.key}` ? 'Saving…' : 'Use this'}
                            </button>
                          )}
                        </>
                      )}
                      {!notStated && analysis.quotes?.[row.key as keyof typeof analysis.quotes] && (
                        <span className="block font-bangla text-slate-500">
                          “{analysis.quotes[row.key as keyof typeof analysis.quotes]}”
                        </span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <p className="text-slate-500">
            When a message gives only households or only people, the other is worked out at 4 people per
            household.
          </p>
        </>
      )}
    </>
  );
};
