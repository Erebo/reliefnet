/**
 * ReliefNet: the numbers and charts at the top and side of the Intelligence dashboard.
 *
 * Everything here comes from `metrics` in /intelligence/dashboard. A figure
 * the records cannot support is shown as not available.
 */

import React, { useState } from 'react';

import type { OperationalMetrics } from '../../api/intelligence';

const BLUE = 'bg-[#257de0]';

const SEVERITIES = [
  { key: 'CRITICAL', label: 'Critical', color: 'bg-red-600' },
  { key: 'SEVERE', label: 'Severe', color: 'bg-amber-500' },
  { key: 'HIGH', label: 'High', color: 'bg-amber-400' },
  { key: 'MODERATE', label: 'Moderate', color: 'bg-slate-400' },
  { key: 'LOW', label: 'Low', color: 'bg-slate-300' },
];

const PROGRESS: { key: keyof OperationalMetrics['progress']; label: string }[] = [
  { key: 'to_verify', label: 'Waiting to be verified' },
  { key: 'verified', label: 'Verified, no relief yet' },
  { key: 'being_served', label: 'Relief assigned' },
  { key: 'resolved', label: 'Resolved' },
  { key: 'rejected', label: 'Rejected' },
];

const count = (n: number) => n.toLocaleString('en-GB');
const plural = (n: number, one: string, many = `${one}s`) => `${count(n)} ${n === 1 ? one : many}`;

function duration(minutes: number): string {
  if (minutes < 60) return `${minutes}m`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return minutes % 60 ? `${hours}h ${minutes % 60}m` : `${hours}h`;
  return hours % 24 ? `${Math.floor(hours / 24)}d ${hours % 24}h` : `${hours / 24}d`;
}

const Tile: React.FC<{ label: string; value: string; note: string; alert?: boolean }> = ({ label, value, note, alert }) => (
  <div className="bg-white px-4 py-3 min-w-0">
    <dt className="text-xs text-slate-600">{label}</dt>
    <dd>
      <span className="block text-2xl font-semibold text-slate-900 leading-tight mt-0.5">{value}</span>
      <span className={`block text-xs mt-0.5 ${alert ? 'text-red-700 font-medium' : 'text-slate-500'}`}>{note}</span>
    </dd>
  </div>
);

export const MetricTiles: React.FC<{ m: OperationalMetrics }> = ({ m }) => (
  <dl className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-px bg-slate-200/80 border border-slate-200/80 rounded-lg overflow-hidden">
    <Tile
      label="Reports waiting for relief"
      value={count(m.waiting)}
      note={`${count(m.urgent)} critical or severe`}
      alert={m.urgent > 0}
    />
    <Tile
      label="People waiting"
      value={count(m.people_waiting)}
      note={m.without_headcount ? `${plural(m.without_headcount, 'report')} without a number` : 'Every report gives a number'}
    />
    <Tile
      label="Waiting to be verified"
      value={count(m.to_verify)}
      note={`of ${plural(m.waiting, 'waiting report')}`}
    />
    <Tile
      label="Longest wait"
      value={m.oldest ? duration(m.oldest.minutes) : '–'}
      note={m.oldest ? `Report #${m.oldest.report_id}` : 'Nothing is waiting'}
    />
    <Tile
      label="Areas short of stock"
      value={count(m.areas_short)}
      note={m.areas_planned ? `of ${plural(m.areas_planned, 'area')} with open reports` : 'No area has open reports'}
      alert={m.areas_short > 0}
    />
    <Tile
      label="People reached"
      value={count(m.people_reached)}
      note={`${plural(m.deliveries, 'delivery', 'deliveries')}, ${count(m.under_way)} under way`}
    />
  </dl>
);

const Card: React.FC<{ title: string; note?: string; children: React.ReactNode }> = ({ title, note, children }) => (
  <section className="bg-white rounded-lg border border-slate-200/80 p-4 space-y-3 text-xs">
    <header>
      <h4 className="font-semibold text-slate-900">{title}</h4>
      {note && <p className="text-slate-500 mt-0.5">{note}</p>}
    </header>
    {children}
  </section>
);

const Bars: React.FC<{ rows: { label: string; value: number; color: string }[] }> = ({ rows }) => {
  const max = Math.max(1, ...rows.map((r) => r.value));
  return (
    <ul className="space-y-2">
      {rows.map((r) => (
        <li key={r.label} className="grid grid-cols-[9.5rem_1fr] items-center gap-3">
          <span className="text-slate-600">{r.label}</span>
          <span className="flex items-center gap-2">
            {r.value > 0 && (
              <span
                className={`h-3 rounded-r ${r.color}`}
                style={{ width: `calc((100% - 2.5rem) * ${r.value / max})`, minWidth: 3 }}
                aria-hidden="true"
              />
            )}
            <span className="font-medium text-slate-900 tabular-nums">{count(r.value)}</span>
          </span>
        </li>
      ))}
    </ul>
  );
};

const zone = { timeZone: 'Asia/Dhaka' } as const;
const dayOf = (d: Date) => d.toLocaleDateString('en-GB', { ...zone, day: 'numeric', month: 'short' });
const hourOf = (d: Date) => d.toLocaleTimeString('en-GB', { ...zone, hour: '2-digit', minute: '2-digit' });

const Received: React.FC<{ data: OperationalMetrics['received'] }> = ({ data }) => {
  const [at, setAt] = useState<number | null>(null);
  const { buckets, bucket_hours: hours } = data;
  const max = Math.max(1, ...buckets.map((b) => b.count));
  const total = buckets.reduce((n, b) => n + b.count, 0);
  const daily = hours >= 24;
  const name = (start: string) => {
    const from = new Date(start);
    if (daily) return dayOf(from);
    return `${dayOf(from)}, ${hourOf(from)} to ${hourOf(new Date(from.getTime() + hours * 3600_000))}`;
  };
  const shown = at === null ? null : buckets[at];
  return (
    <Card
      title="Reports received"
      note={`${plural(total, 'report')} in the last ${daily ? `${buckets.length} days` : `${buckets.length * hours} hours`}, ${
        daily ? 'by day' : `every ${hours} hours`
      }`}
    >
      {total === 0 ? (
        <p className="text-slate-500">No report has come in during this time.</p>
      ) : (
        <div>
          <div className="flex gap-2">
            <div className="h-28 flex flex-col justify-between text-right text-slate-500 tabular-nums leading-none" aria-hidden="true">
              <span>{count(max)}</span>
              <span>0</span>
            </div>
            <div className="relative flex-1 h-28 border-t border-b border-t-slate-100 border-b-slate-300">
              <ul className="flex h-full" onMouseLeave={() => setAt(null)}>
                {buckets.map((b, i) => (
                  <li
                    key={b.start}
                    tabIndex={0}
                    aria-label={`${name(b.start)}: ${plural(b.count, 'report')}`}
                    onMouseEnter={() => setAt(i)}
                    onFocus={() => setAt(i)}
                    onBlur={() => setAt(null)}
                    className="flex-1 h-full flex items-end justify-center px-px outline-none focus-visible:bg-slate-100 hover:bg-slate-50"
                  >
                    {b.count > 0 && (
                      <span
                        className={`w-full max-w-[24px] rounded-t ${BLUE} ${at === i ? 'opacity-80' : ''}`}
                        style={{ height: `${(b.count / max) * 100}%`, minHeight: 3 }}
                      />
                    )}
                  </li>
                ))}
              </ul>
              {shown && at !== null && (
                <div
                  className="absolute bottom-full mb-1 px-2 py-1 rounded-md bg-white border border-slate-200 shadow-md whitespace-nowrap pointer-events-none z-10"
                  style={at < buckets.length / 2 ? { left: `${(at / buckets.length) * 100}%` } : { right: `${(1 - (at + 1) / buckets.length) * 100}%` }}
                >
                  <span className="font-semibold text-slate-900">{plural(shown.count, 'report')}</span>
                  <span className="text-slate-500"> · {name(shown.start)}</span>
                </div>
              )}
            </div>
          </div>
          <div className="flex justify-between text-slate-500 mt-1.5 pl-5" aria-hidden="true">
            {[0, Math.floor(buckets.length / 2), buckets.length - 1].map((i) => {
              const d = new Date(buckets[i].start);
              return <span key={i}>{daily ? dayOf(d) : `${dayOf(d)}, ${hourOf(d)}`}</span>;
            })}
          </div>
        </div>
      )}
    </Card>
  );
};

const Stock: React.FC<{ m: OperationalMetrics }> = ({ m }) => (
  <Card title="Stock against need" note="How much of local providers' free stock the open reports would use">
    {m.stock.length === 0 ? (
      <p className="text-slate-500">No quantity can be estimated from the open reports yet.</p>
    ) : (
      <ul className="space-y-3">
        {m.stock.map((s) => {
          const short = s.free < s.required;
          const used = short ? 100 : (s.required / s.free) * 100;
          return (
            <li key={s.category} className="space-y-1">
              <div className="flex justify-between gap-3">
                <span className="text-slate-900 font-medium">
                  {s.category.charAt(0) + s.category.slice(1).toLowerCase()}
                </span>
                <span className="text-slate-600 tabular-nums">
                  {count(s.required)} needed, {count(s.free)} free
                </span>
              </div>
              <div className="flex items-center gap-3">
                <span className={`flex-1 h-2 rounded-full overflow-hidden ${short ? 'bg-red-100' : 'bg-slate-100'}`} aria-hidden="true">
                  <span
                    className={`block h-full rounded-full ${short ? 'bg-red-600' : BLUE}`}
                    style={{ width: `${used}%`, minWidth: 4 }}
                  />
                </span>
                <span className={`w-24 text-right ${short ? 'text-red-700 font-medium' : 'text-slate-500'}`}>
                  {short ? `${count(s.required - s.free)} short` : used < 1 ? 'Under 1%' : `${Math.round(used)}%`}
                </span>
              </div>
            </li>
          );
        })}
      </ul>
    )}
    {m.without_headcount > 0 && (
      <p className="text-slate-500">
        {plural(m.without_headcount, 'report')} without a number of people {m.without_headcount === 1 ? 'is' : 'are'} not in the need.
      </p>
    )}
  </Card>
);

const Areas: React.FC<{ m: OperationalMetrics; sector: string; onSelect: (area: string) => void }> = ({ m, sector, onSelect }) => (
  <Card title="Areas" note={sector ? undefined : 'Choose one to see only its numbers'}>
    {m.areas.length === 0 ? (
      <p className="text-slate-500">No area has reports waiting.</p>
    ) : (
      <table className="w-full text-left">
        <thead className="text-slate-500">
          <tr>
            <th className="pb-1.5 font-medium">Area</th>
            <th className="pb-1.5 font-medium text-right">Reports</th>
            <th className="pb-1.5 font-medium text-right">Urgent</th>
            <th className="pb-1.5 font-medium text-right">People</th>
            <th className="pb-1.5 font-medium text-right">Longest wait</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100 tabular-nums text-slate-900">
          {m.areas.map((a) => (
            <tr key={a.upazila}>
              <td className="py-1.5">
                {sector ? (
                  a.upazila
                ) : (
                  <button type="button" onClick={() => onSelect(a.upazila)} className="text-sky-700 hover:text-sky-900 font-medium">
                    {a.upazila}
                  </button>
                )}
                {a.short_of_stock && <span className="block text-red-700">Short of stock</span>}
              </td>
              <td className="py-1.5 text-right">{count(a.waiting)}</td>
              <td className={`py-1.5 text-right ${a.urgent ? 'text-red-700 font-medium' : ''}`}>{count(a.urgent)}</td>
              <td className="py-1.5 text-right">{a.people ? count(a.people) : '–'}</td>
              <td className="py-1.5 text-right">{duration(a.oldest_minutes)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    )}
    {m.without_location > 0 && (
      <p className="text-slate-500">
        {plural(m.without_location, 'waiting report')} {m.without_location === 1 ? 'has' : 'have'} no area.
      </p>
    )}
    {sector && (
      <button type="button" onClick={() => onSelect('')} className="text-sky-700 hover:text-sky-900 font-medium">
        Show all areas
      </button>
    )}
  </Card>
);

export const MetricCharts: React.FC<{
  m: OperationalMetrics;
  sector: string;
  onSelectSector: (area: string) => void;
}> = ({ m, sector, onSelectSector }) => (
  <>
    <Received data={m.received} />
    <Card title="Waiting reports by severity">
      <Bars
        rows={SEVERITIES.filter((s) => s.key !== 'HIGH' || m.severity.HIGH > 0).map((s) => ({
          label: s.label,
          value: m.severity[s.key] ?? 0,
          color: s.color,
        }))}
      />
    </Card>
    <Areas m={m} sector={sector} onSelect={onSelectSector} />
    <Stock m={m} />
    <Card title="Where reports stand">
      <Bars rows={PROGRESS.map((p) => ({ label: p.label, value: m.progress[p.key], color: BLUE }))} />
      <dl className="grid grid-cols-2 gap-3 pt-3 border-t border-slate-100">
        <div>
          <dt className="text-slate-500">Report to assignment</dt>
          <dd className="font-medium text-slate-900">
            {m.minutes_to_assign === null ? 'No report assigned yet' : `${duration(m.minutes_to_assign)}, typically`}
          </dd>
        </div>
        <div>
          <dt className="text-slate-500">Assignment to delivery</dt>
          <dd className="font-medium text-slate-900">
            {m.minutes_to_deliver === null ? 'Nothing delivered yet' : `${duration(m.minutes_to_deliver)}, typically`}
          </dd>
        </div>
      </dl>
    </Card>
  </>
);
