import React, { useCallback, useEffect, useState } from 'react';
import { ExternalLink, RefreshCw } from 'lucide-react';
import { loungeService, LoungeRuleInput } from '../../services/loungeService';
import { LoungeCardResult, LoungeCoverageItem, LoungeProgram, LoungeRule } from '../../types';
import { LoungeVisits } from './LoungeVisits';

const STATE_STYLES: Record<LoungeCoverageItem['state'], string> = {
  not_checked: 'bg-red-100 text-red-800 dark:bg-red-900/40 dark:text-red-300',
  needs_check: 'bg-amber-100 text-amber-900 dark:bg-amber-900/40 dark:text-amber-200',
  conflicting: 'bg-amber-100 text-amber-900 dark:bg-amber-900/40 dark:text-amber-200',
  review_overdue: 'bg-amber-100 text-amber-900 dark:bg-amber-900/40 dark:text-amber-200',
  checked: 'bg-green-100 text-green-800 dark:bg-green-900/40 dark:text-green-300',
};
const STATE_LABELS: Record<LoungeCoverageItem['state'], string> = {
  not_checked: 'Not checked',
  needs_check: 'Needs a check',
  conflicting: 'Sources conflict',
  review_overdue: 'Review overdue',
  checked: 'Checked',
};

const inputClass =
  'w-full h-10 rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-700 px-3 text-sm text-gray-900 dark:text-white';

interface FormState {
  program_id: string;
  scope: string;
  visits: string; // '' = unlimited
  period: string;
  spend_amount: string;
  spend_window: string;
  spend_months: string;
  spend_offset_day: string;
  guest_visits: string;
  guest_note: string;
  effective_from: string;
  effective_to: string;
  confidence: string;
  needs_check: boolean;
  source_url: string;
  source_excerpt: string;
  review_due: string;
  notes: string;
}

const EMPTY_FORM: FormState = {
  program_id: '', scope: 'domestic_airport', visits: '', period: 'quarter', spend_amount: '',
  spend_window: 'previous_period', spend_months: '', spend_offset_day: '', guest_visits: '', guest_note: '',
  effective_from: '', effective_to: '', confidence: 'official_verified', needs_check: false,
  source_url: '', source_excerpt: '', review_due: '', notes: '',
};

// For a new version: keep the entitlement, blank the dates and evidence (they're new)
function fromRule(rule: LoungeRule): FormState {
  const spend = rule.spend_condition;
  return {
    program_id: rule.program_id ?? '', scope: rule.scope, visits: rule.visits === null ? '' : String(rule.visits),
    period: rule.period ?? '', spend_amount: spend ? String(spend.amount) : '',
    spend_window: spend?.window ?? 'previous_period', spend_months: spend?.months ? String(spend.months) : '',
    spend_offset_day: spend?.offset_day ? String(spend.offset_day) : '',
    guest_visits: rule.guest_visits === null ? '' : String(rule.guest_visits), guest_note: rule.guest_note ?? '',
    effective_from: '', effective_to: '', confidence: rule.confidence, needs_check: rule.needs_check,
    source_url: '', source_excerpt: '', review_due: '', notes: rule.notes ?? '',
  };
}

// For editing in place: everything as stored
function editableRule(rule: LoungeRule): FormState {
  return {
    ...fromRule(rule),
    effective_from: rule.effective_from ?? '', effective_to: rule.effective_to ?? '',
    source_url: rule.source_url, source_excerpt: rule.source_excerpt, review_due: rule.review_due ?? '',
  };
}

function toInput(f: FormState): LoungeRuleInput {
  const num = (v: string) => (v.trim() === '' ? null : Number(v));
  return {
    program_id: f.program_id || null,
    scope: f.scope as LoungeRule['scope'],
    visits: num(f.visits),
    period: f.period || null,
    spend_condition: f.spend_amount
      ? {
          amount: Number(f.spend_amount),
          window: f.spend_window,
          ...(f.spend_months ? { months: Number(f.spend_months) } : {}),
          ...(f.spend_offset_day ? { offset_day: Number(f.spend_offset_day) } : {}),
        }
      : null,
    guest_visits: num(f.guest_visits),
    guest_note: f.guest_note || null,
    effective_from: f.effective_from || null,
    effective_to: f.effective_to || null,
    confidence: f.confidence,
    needs_check: f.needs_check,
    source_url: f.source_url,
    source_excerpt: f.source_excerpt,
    review_due: f.review_due || null,
    notes: f.notes || null,
  };
}

function errorText(err: unknown): string {
  const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) return detail.map((d) => d.msg ?? JSON.stringify(d)).join('; ');
  return 'Something went wrong';
}

function describeRule(rule: LoungeRule, programs: LoungeProgram[]): string {
  const program = programs.find((p) => p.id === rule.program_id)?.name;
  const visits = rule.visits === null ? 'Unlimited' : rule.visits === 0 ? 'No access' : `${rule.visits} per ${rule.period}`;
  const spend = rule.spend_condition ? ` · needs ₹${rule.spend_condition.amount.toLocaleString('en-IN')} (${rule.spend_condition.window})` : '';
  return `${rule.scope.replace('_airport', '')} · ${visits}${spend}${program ? ` · ${program}` : ''}`;
}

export function LoungeTab() {
  const [coverage, setCoverage] = useState<LoungeCoverageItem[]>([]);
  const [includeUnheld, setIncludeUnheld] = useState(false);
  const [programs, setPrograms] = useState<LoungeProgram[]>([]);
  const [selected, setSelected] = useState<LoungeCoverageItem | null>(null);
  const [rules, setRules] = useState<LoungeRule[]>([]);
  const [preview, setPreview] = useState<LoungeCardResult | null>(null);
  const [form, setForm] = useState<FormState | null>(null);
  const [supersedeOf, setSupersedeOf] = useState<LoungeRule | null>(null);
  const [editing, setEditing] = useState<LoungeRule | null>(null);
  const [message, setMessage] = useState<{ kind: 'ok' | 'error'; text: string } | null>(null);
  const [view, setView] = useState<'rules' | 'visits'>('rules');

  const loadCoverage = useCallback(async () => {
    setCoverage(await loungeService.coverage(includeUnheld));
  }, [includeUnheld]);

  const loadCard = useCallback(async (cardId: string) => {
    const [r, p] = await Promise.all([loungeService.rules(cardId), loungeService.preview(cardId)]);
    setRules(r);
    setPreview(p);
  }, []);

  useEffect(() => {
    loadCoverage().catch((e) => setMessage({ kind: 'error', text: errorText(e) }));
  }, [loadCoverage]);

  useEffect(() => {
    loungeService.programs().then(setPrograms).catch(() => setPrograms([]));
  }, []);

  const select = async (item: LoungeCoverageItem) => {
    setSelected(item);
    setRules([]);
    setPreview(null);
    setForm(null);
    setSupersedeOf(null);
    setEditing(null);
    setMessage(null);
    await loadCard(item.card_id);
  };

  const act = async (fn: () => Promise<unknown>, ok: string) => {
    if (!selected) return;
    try {
      await fn();
      setMessage({ kind: 'ok', text: ok });
      setForm(null);
      setSupersedeOf(null);
      setEditing(null);
      await Promise.all([loadCard(selected.card_id), loadCoverage()]);
    } catch (e) {
      setMessage({ kind: 'error', text: errorText(e) });
    }
  };

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!form || !selected) return;
    const input = toInput(form);
    if (editing) {
      act(() => loungeService.updateRule(editing.id, input), 'Rule updated.');
    } else if (supersedeOf) {
      act(() => loungeService.supersedeRule(supersedeOf.id, input), 'New version saved; the old one now ends on its start date.');
    } else {
      act(() => loungeService.createRule(selected.card_id, input), 'Rule added.');
    }
  };

  // From a visit's rule hint: jump to that card's rules
  const openCard = async (cardId: string) => {
    setView('rules');
    const item = coverage.find((c) => c.card_id === cardId)
      ?? (await loungeService.coverage(true)).find((c) => c.card_id === cardId);
    if (item) await select(item);
  };

  const set = (key: keyof FormState) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) =>
    setForm((f) => f && { ...f, [key]: e.target.type === 'checkbox' ? (e.target as HTMLInputElement).checked : e.target.value });

  const viewButton = (v: typeof view, label: string) => (
    <button
      type="button"
      onClick={() => setView(v)}
      aria-pressed={view === v}
      className={`h-9 px-4 rounded-lg text-sm font-medium ${view === v ? 'bg-primary-500 text-white' : 'bg-white dark:bg-gray-800 border border-gray-300 dark:border-gray-600 text-gray-700 dark:text-gray-200'}`}
    >
      {label}
    </button>
  );

  return (
    <div className="space-y-4">
      <div className="flex gap-2">
        {viewButton('rules', 'Card rules')}
        {viewButton('visits', 'Airport visits')}
      </div>
      {view === 'visits' ? <LoungeVisits onOpenCard={openCard} /> : (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)]">
      {/* Coverage */}
      <section className="bg-white dark:bg-gray-800 rounded-xl shadow-sm border border-gray-100 dark:border-gray-700">
        <div className="flex flex-wrap items-center justify-between gap-3 p-4 border-b border-gray-100 dark:border-gray-700">
          <div>
            <h2 className="font-semibold text-gray-900 dark:text-white">Lounge coverage</h2>
            <p className="text-xs text-gray-500 dark:text-gray-400">Cards ranked by how many users hold them. Rules are shared by every holder.</p>
          </div>
          <div className="flex items-center gap-3">
            <label className="flex items-center gap-2 text-xs text-gray-600 dark:text-gray-400">
              <input type="checkbox" checked={includeUnheld} onChange={(e) => setIncludeUnheld(e.target.checked)} />
              Include cards nobody holds
            </label>
            <button onClick={() => loadCoverage()} aria-label="Refresh" className="p-2 rounded-lg hover:bg-gray-100 dark:hover:bg-gray-700">
              <RefreshCw className="w-4 h-4" />
            </button>
          </div>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-left text-xs text-gray-500 dark:text-gray-400">
              <tr>
                <th className="px-4 py-2 font-medium">Card</th>
                <th className="px-2 py-2 font-medium">Holders</th>
                <th className="px-2 py-2 font-medium">State</th>
              </tr>
            </thead>
            <tbody>
              {coverage.map((item) => (
                <tr
                  key={item.card_id}
                  className={`border-t border-gray-100 dark:border-gray-700 hover:bg-gray-50 dark:hover:bg-gray-700/50 ${
                    selected?.card_id === item.card_id ? 'bg-primary-50 dark:bg-primary-900/20' : ''
                  }`}
                >
                  <td className="px-4 py-2">
                    <button type="button" className="text-left w-full" onClick={() => select(item)}>
                      <div className="font-medium text-gray-900 dark:text-white">{item.card_name}</div>
                      <div className="text-xs text-gray-500 dark:text-gray-400">
                        {item.bank} · {item.network ?? 'network?'} · {item.rules} rule{item.rules === 1 ? '' : 's'}
                      </div>
                    </button>
                  </td>
                  <td className="px-2 py-2 text-gray-700 dark:text-gray-300">{item.holders}</td>
                  <td className="px-2 py-2">
                    <span className={`rounded-full px-2 py-0.5 text-xs font-medium whitespace-nowrap ${STATE_STYLES[item.state]}`}>
                      {STATE_LABELS[item.state]}
                    </span>
                  </td>
                </tr>
              ))}
              {coverage.length === 0 && (
                <tr>
                  <td colSpan={3} className="px-4 py-6 text-center text-gray-500">No cards to show.</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>

      {/* Selected card */}
      <section className="space-y-4">
        {message && (
          <div className={`rounded-lg p-3 text-sm ${message.kind === 'ok' ? 'bg-green-50 text-green-800' : 'bg-red-50 text-red-800'}`}>
            {message.text}
          </div>
        )}
        {!selected && <p className="text-sm text-gray-500">Select a card to see and edit its lounge rules.</p>}

        {selected && (
          <>
            <div className="bg-white dark:bg-gray-800 rounded-xl shadow-sm border border-gray-100 dark:border-gray-700 p-4 space-y-2">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <h2 className="font-semibold text-gray-900 dark:text-white">{selected.card_name}</h2>
                  <p className="text-xs text-gray-500">{selected.bank} · {selected.holders} holder{selected.holders === 1 ? '' : 's'}</p>
                </div>
                <button
                  onClick={() => { setForm({ ...EMPTY_FORM }); setSupersedeOf(null); setEditing(null); }}
                  className="h-9 px-3 rounded-lg bg-primary-500 text-white text-sm font-medium"
                >
                  Add rule
                </button>
              </div>
              {preview && (
                <p className="text-sm text-gray-700 dark:text-gray-300">
                  <span className="font-medium">Users see:</span> {preview.status} · {preview.headline}
                </p>
              )}
            </div>

            {rules.map((rule) => (
              <div key={rule.id} className={`bg-white dark:bg-gray-800 rounded-xl border p-4 space-y-2 ${rule.status === 'active' ? 'border-gray-200 dark:border-gray-700' : 'border-dashed border-gray-300 dark:border-gray-600 opacity-75'}`}>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-medium text-sm text-gray-900 dark:text-white capitalize">{describeRule(rule, programs)}</span>
                  <span className="text-xs text-gray-500">
                    {rule.status} · {rule.effective_from ?? 'always'} → {rule.effective_to ?? 'open'}
                  </span>
                </div>
                <blockquote className="text-xs bg-gray-50 dark:bg-gray-700/50 rounded p-2 text-gray-700 dark:text-gray-300">
                  "{rule.source_excerpt}"
                </blockquote>
                <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-gray-500 dark:text-gray-400">
                  <span>{rule.confidence}{rule.needs_check ? ' · needs check' : ''}</span>
                  <span>verified {rule.verified_at?.slice(0, 10) ?? 'never'} · review by {rule.review_due ?? '—'}</span>
                  <a href={rule.source_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-primary-600 hover:underline">
                    source <ExternalLink className="w-3 h-3" />
                  </a>
                </div>
                {rule.notes && <p className="text-xs text-gray-600 dark:text-gray-400">{rule.notes}</p>}
                {rule.status === 'active' && (
                  <div className="flex flex-wrap gap-2 pt-1">
                    <button onClick={() => act(() => loungeService.verifyRule(rule.id), 'Marked as verified.')} className="h-8 px-3 rounded-lg border border-gray-300 dark:border-gray-600 text-xs font-medium">
                      Still correct
                    </button>
                    <button onClick={() => { setForm(editableRule(rule)); setEditing(rule); setSupersedeOf(null); }} className="h-8 px-3 rounded-lg border border-gray-300 dark:border-gray-600 text-xs font-medium">
                      Edit
                    </button>
                    <button onClick={() => { setForm(fromRule(rule)); setSupersedeOf(rule); setEditing(null); }} className="h-8 px-3 rounded-lg border border-gray-300 dark:border-gray-600 text-xs font-medium">
                      Bank changed it…
                    </button>
                    <button
                      onClick={() => window.confirm('Retire this rule? It stays in the history but stops applying.') &&
                        act(() => loungeService.retireRule(rule.id), 'Rule retired.')}
                      className="h-8 px-3 rounded-lg border border-red-200 text-red-700 text-xs font-medium"
                    >
                      Retire
                    </button>
                  </div>
                )}
              </div>
            ))}

            {form && (
              <form onSubmit={submit} className="bg-white dark:bg-gray-800 rounded-xl shadow-sm border border-primary-200 dark:border-primary-800 p-4 space-y-3">
                <h3 className="font-semibold text-gray-900 dark:text-white">
                  {editing
                    ? 'Edit rule (to fix a mistake; if the bank changed the benefit, use "Bank changed it…")'
                    : supersedeOf ? 'New version (the current one ends when this starts)' : 'New rule'}
                </h3>
                <div className="grid gap-3 sm:grid-cols-2">
                  <label className="text-xs text-gray-600 dark:text-gray-400">Programme
                    <select className={inputClass} value={form.program_id} onChange={set('program_id')}>
                      <option value="">None (no access / unknown)</option>
                      {programs.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
                    </select>
                  </label>
                  <label className="text-xs text-gray-600 dark:text-gray-400">Scope
                    <select className={inputClass} value={form.scope} onChange={set('scope')} disabled={!!supersedeOf || !!editing}>
                      <option value="domestic_airport">Domestic airport</option>
                      <option value="international_airport">International airport</option>
                      <option value="railway">Railway</option>
                    </select>
                  </label>
                  <label className="text-xs text-gray-600 dark:text-gray-400">Visits (blank = unlimited, 0 = no access)
                    <input className={inputClass} type="number" min={0} value={form.visits} onChange={set('visits')} />
                  </label>
                  <label className="text-xs text-gray-600 dark:text-gray-400">Per
                    <select className={inputClass} value={form.period} onChange={set('period')}>
                      <option value="">—</option>
                      <option value="month">Month</option>
                      <option value="quarter">Quarter</option>
                      <option value="year">Year</option>
                      <option value="card_year">Card year</option>
                      <option value="lifetime">In total</option>
                    </select>
                  </label>
                  <label className="text-xs text-gray-600 dark:text-gray-400">Spend needed (₹, blank = none)
                    <input className={inputClass} type="number" min={1} value={form.spend_amount} onChange={set('spend_amount')} />
                  </label>
                  <label className="text-xs text-gray-600 dark:text-gray-400">Spend window
                    <select className={inputClass} value={form.spend_window} onChange={set('spend_window')}>
                      <option value="previous_period">Previous period</option>
                      <option value="current_period">Current period</option>
                      <option value="rolling_months">Rolling months</option>
                      <option value="previous_calendar_months">Previous calendar months</option>
                    </select>
                  </label>
                  <label className="text-xs text-gray-600 dark:text-gray-400">Months (rolling / calendar)
                    <input className={inputClass} type="number" min={1} max={12} value={form.spend_months} onChange={set('spend_months')} />
                  </label>
                  <label className="text-xs text-gray-600 dark:text-gray-400">Window starts on day (e.g. 26 for ICICI)
                    <input className={inputClass} type="number" min={2} max={28} value={form.spend_offset_day} onChange={set('spend_offset_day')} />
                  </label>
                  <label className="text-xs text-gray-600 dark:text-gray-400">Guest visits
                    <input className={inputClass} type="number" min={0} value={form.guest_visits} onChange={set('guest_visits')} />
                  </label>
                  <label className="text-xs text-gray-600 dark:text-gray-400">Guest note
                    <input className={inputClass} value={form.guest_note} onChange={set('guest_note')} />
                  </label>
                  <label className="text-xs text-gray-600 dark:text-gray-400">Effective from{supersedeOf ? ' (required)' : ''}
                    <input className={inputClass} type="date" value={form.effective_from} onChange={set('effective_from')} required={!!supersedeOf} />
                  </label>
                  <label className="text-xs text-gray-600 dark:text-gray-400">Effective to
                    <input className={inputClass} type="date" value={form.effective_to} onChange={set('effective_to')} />
                  </label>
                  <label className="text-xs text-gray-600 dark:text-gray-400">Confidence
                    <select className={inputClass} value={form.confidence} onChange={set('confidence')}>
                      <option value="official_verified">Official, verified</option>
                      <option value="official_unverified">Official, not re-checked</option>
                      <option value="official_conflicting">Official sources conflict</option>
                      <option value="secondary_only">Third-party only</option>
                    </select>
                  </label>
                  <label className="text-xs text-gray-600 dark:text-gray-400">Review by
                    <input className={inputClass} type="date" value={form.review_due} onChange={set('review_due')} />
                  </label>
                </div>
                <label className="flex items-center gap-2 text-sm text-gray-700 dark:text-gray-300">
                  <input type="checkbox" checked={form.needs_check} onChange={set('needs_check')} />
                  Needs a check (users see "unknown" with the note below)
                </label>
                <label className="block text-xs text-gray-600 dark:text-gray-400">Source URL (the bank's own page or PDF)
                  <input className={inputClass} type="url" required value={form.source_url} onChange={set('source_url')} />
                </label>
                <label className="block text-xs text-gray-600 dark:text-gray-400">Quote from the source, word for word
                  <textarea className={`${inputClass} h-20 py-2`} required minLength={10} value={form.source_excerpt} onChange={set('source_excerpt')} />
                </label>
                <label className="block text-xs text-gray-600 dark:text-gray-400">Note shown to users (optional)
                  <input className={inputClass} value={form.notes} onChange={set('notes')} />
                </label>
                <div className="flex gap-2">
                  <button type="submit" className="h-10 px-4 rounded-lg bg-primary-500 text-white text-sm font-medium">Save</button>
                  <button type="button" onClick={() => { setForm(null); setSupersedeOf(null); setEditing(null); }} className="h-10 px-4 rounded-lg border border-gray-300 dark:border-gray-600 text-sm">
                    Cancel
                  </button>
                </div>
              </form>
            )}
          </>
        )}
      </section>
    </div>
      )}
    </div>
  );
}
