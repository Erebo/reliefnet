/**
 * ReliefNet: the About page's account of its AI.
 *
 * The scores were measured once, on data/nlp/messages/test.jsonl. If the model
 * is retrained, measure again and update them here and in the README.
 */

import React from 'react';
import { Cpu, Hand, Sparkles } from 'lucide-react';

/** Percent of the 210 test messages read exactly right. */
const ACCURACY = [
  { label: 'Place', hint: 'the right area', model: 99, rules: 39 },
  { label: 'Headcount', hint: 'families or people', model: 94, rules: 92 },
  { label: 'Needs', hint: 'every need, none extra', model: 80, rules: 58 },
  { label: 'Severity', hint: 'critical to low', model: 80, rules: 64 },
];

/** F1 on the same messages, as a score out of 100. */
const NEEDS = [
  { label: 'Clean water', score: 97 },
  { label: 'Medicine', score: 95 },
  { label: 'Food', score: 91 },
  { label: 'Boat rescue', score: 85 },
  { label: 'Shelter', score: 73 },
];

const FACTS = [
  { label: 'Base model', value: 'BanglishBERT', note: 'by BUET CSE NLP, fine-tuned here' },
  { label: 'Trained on', value: '801', note: 'written messages, plus thousands assembled from phrases' },
  { label: 'Tested on', value: '210', note: 'messages kept out of training' },
  { label: 'Places it knows', value: '5,102', note: 'districts, upazilas and unions' },
];

const USES = [
  {
    icon: Cpu,
    color: 'bg-sky-600',
    title: 'Our own model reads each message',
    tag: 'BanglishBERT · runs on this server',
    text: 'Finds the place, headcount, needs and danger in Bangla, English or Bangla typed in English letters. If it is not running, keyword rules take over.',
  },
  {
    icon: Sparkles,
    color: 'bg-indigo-600',
    title: 'Gemini ranks what is urgent',
    tag: 'Google Gemini · optional online service',
    text: 'Reads open reports in Intelligence and explains why each is urgent. Phone numbers are removed first. If it is busy, a scoring formula is used.',
  },
  {
    icon: Hand,
    color: 'bg-emerald-600',
    title: 'People make the decisions',
    tag: 'Staff',
    text: 'AI never verifies a report, reserves stock or sends relief. Duplicates, stock and gaps are worked out by fixed rules, not AI.',
  },
];

const Bar: React.FC<{ value: number; color: string }> = ({ value, color }) => (
  <span className="flex items-center gap-2">
    <span className="flex-1 h-2.5" aria-hidden="true">
      <span className={`block h-full rounded-r ${color}`} style={{ width: `${value}%` }} />
    </span>
    <span className="w-9 text-right text-xs font-semibold text-slate-900 tabular-nums">{value}%</span>
  </span>
);

const Key: React.FC<{ color: string; children: React.ReactNode }> = ({ color, children }) => (
  <span className="inline-flex items-center gap-1.5">
    <span className={`w-2.5 h-2.5 rounded-sm ${color}`} aria-hidden="true" />
    {children}
  </span>
);

export const AiSection: React.FC = () => (
  <section className="bg-white border border-slate-200 rounded-2xl p-6 shadow-sm space-y-6">
    <div className="space-y-2">
      <div className="flex items-center gap-2">
        <Sparkles className="w-4 h-4 text-indigo-600" />
        <h2 className="text-xs font-bold text-slate-600 uppercase tracking-widest">AI &amp; Trained Model</h2>
      </div>
      <p className="text-xs text-slate-600 leading-relaxed">
        AI turns distress messages into reports and suggests what to look at first.
      </p>
    </div>

    <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
      {USES.map(({ icon: Icon, color, title, tag, text }) => (
        <div key={title} className="p-4 rounded-xl border border-slate-200 bg-slate-50/50">
          <div className={`w-8 h-8 rounded-lg ${color} text-white flex items-center justify-center mb-3`}>
            <Icon className="w-4 h-4" aria-hidden="true" />
          </div>
          <h3 className="text-xs font-bold text-slate-900">{title}</h3>
          <p className="text-[11px] text-slate-500 font-medium mt-0.5">{tag}</p>
          <p className="text-xs text-slate-600 leading-relaxed mt-2">{text}</p>
        </div>
      ))}
    </div>

    <dl className="grid grid-cols-2 lg:grid-cols-4 gap-px bg-slate-200 border border-slate-200 rounded-xl overflow-hidden">
      {FACTS.map((f) => (
        <div key={f.label} className="bg-white p-4">
          <dt className="text-[11px] text-slate-500 font-medium">{f.label}</dt>
          <dd>
            <span className="block text-lg font-bold text-slate-900 tracking-tight mt-0.5">{f.value}</span>
            <span className="block text-[11px] text-slate-500 leading-snug mt-0.5">{f.note}</span>
          </dd>
        </div>
      ))}
    </dl>

    <div className="grid grid-cols-1 lg:grid-cols-5 gap-x-10 gap-y-6">
      <div className="lg:col-span-3 space-y-4">
        <div>
          <h3 className="text-xs font-bold text-slate-900">Messages read exactly right</h3>
          <p className="flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-slate-600 mt-1.5">
            <Key color="bg-[#257de0]">Our trained model</Key>
            <Key color="bg-slate-300">Keyword rules, without AI</Key>
          </p>
        </div>
        <ul className="space-y-3.5">
          {ACCURACY.map((a) => (
            <li key={a.label} className="grid grid-cols-[7.5rem_1fr] items-center gap-3">
              <span>
                <span className="block text-xs font-semibold text-slate-900">{a.label}</span>
                <span className="block text-[11px] text-slate-500 leading-tight">{a.hint}</span>
              </span>
              <span className="space-y-0.5">
                <span className="sr-only">Trained model, then keyword rules:</span>
                <Bar value={a.model} color="bg-[#257de0]" />
                <Bar value={a.rules} color="bg-slate-300" />
              </span>
            </li>
          ))}
        </ul>
      </div>

      <div className="lg:col-span-2 space-y-4">
        <div>
          <h3 className="text-xs font-bold text-slate-900">How well it spots each need</h3>
          <p className="text-[11px] text-slate-600 mt-1.5">
            F1 score, which counts both missed and invented needs. 100% is perfect.
          </p>
        </div>
        <ul className="space-y-3">
          {NEEDS.map((n) => (
            <li key={n.label} className="grid grid-cols-[5.5rem_1fr] items-center gap-3">
              <span className="text-xs text-slate-700">{n.label}</span>
              <Bar value={n.score} color="bg-[#257de0]" />
            </li>
          ))}
        </ul>
      </div>
    </div>
  </section>
);
