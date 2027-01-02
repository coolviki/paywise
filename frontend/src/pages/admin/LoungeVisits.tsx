import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Trash2 } from 'lucide-react';
import { loungeService } from '../../services/loungeService';
import { DirectoryAirport, LoungeCoverageItem, LoungeVisit, LoungeVisitOutcome } from '../../types';
import { LoungeReportQueue } from './LoungeReportQueue';

const inputClass =
  'w-full h-10 rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-700 px-3 text-sm text-gray-900 dark:text-white';

const NEW_LOUNGE = '__new__';

const OUTCOMES: { value: LoungeVisitOutcome; label: string; help: string }[] = [
  { value: 'let_in_free', label: 'Let in free', help: 'Holders see this card as confirmed at this lounge' },
  { value: 'refused', label: 'Refused', help: 'Holders see "not confirmed here" with your note' },
  { value: 'charged', label: 'Charged', help: 'Got in, but had to pay. Treated like a refusal' },
];

const OUTCOME_STYLES: Record<LoungeVisitOutcome, string> = {
  let_in_free: 'bg-green-100 text-green-800 dark:bg-green-900/40 dark:text-green-300',
  refused: 'bg-red-100 text-red-800 dark:bg-red-900/40 dark:text-red-300',
  charged: 'bg-amber-100 text-amber-900 dark:bg-amber-900/40 dark:text-amber-200',
};

function today(): string {
  return new Date().toLocaleDateString('en-CA'); // YYYY-MM-DD, local time
}

function errorText(err: unknown): string {
  const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) return detail.map((d) => d.msg ?? JSON.stringify(d)).join('; ');
  return 'Something went wrong';
}

interface FormState {
  iata: string;
  side: 'domestic' | 'international';
  lounge_id: string;
  new_terminal: string;
  new_name: string;
  new_operator: string;
  card_id: string;
  outcome: LoungeVisitOutcome;
  visited_on: string;
  notes: string;
}

const emptyForm = (): FormState => ({
  iata: '', side: 'domestic', lounge_id: '', new_terminal: '', new_name: '', new_operator: '',
  card_id: '', outcome: 'let_in_free', visited_on: today(), notes: '',
});

export function LoungeVisits({ onOpenCard }: { onOpenCard: (cardId: string) => void }) {
  const [airports, setAirports] = useState<DirectoryAirport[]>([]);
  const [cards, setCards] = useState<LoungeCoverageItem[]>([]);
  const [visits, setVisits] = useState<LoungeVisit[]>([]);
  const [form, setForm] = useState<FormState>(emptyForm);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<{ kind: 'ok' | 'error'; text: string; hint?: string | null; cardId?: string } | null>(null);

  const loadVisits = useCallback(async () => setVisits(await loungeService.visits()), []);

  useEffect(() => {
    Promise.all([loungeService.directory(), loungeService.coverage(true), loungeService.visits()])
      .then(([a, c, v]) => {
        setAirports(a);
        setCards([...c].sort((x, y) => x.card_name.localeCompare(y.card_name)));
        setVisits(v);
      })
      .catch((e) => setMessage({ kind: 'error', text: errorText(e) }));
  }, []);

  const airport = airports.find((a) => a.iata === form.iata);
  const lounges = useMemo(
    () => (airport?.lounges ?? []).filter((l) => l.side === form.side),
    [airport, form.side],
  );

  const set = (key: keyof FormState) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) =>
    setForm((f) => {
      const next = { ...f, [key]: e.target.value };
      if (key === 'iata' || key === 'side') next.lounge_id = '';
      return next;
    });

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setMessage(null);
    try {
      let loungeId = form.lounge_id;
      if (loungeId === NEW_LOUNGE) {
        const added = await loungeService.addLounge({
          iata: form.iata, terminal: form.new_terminal, side: form.side, name: form.new_name,
          operator: form.new_operator || undefined,
        });
        loungeId = added.id;
        setAirports(await loungeService.directory());
      }
      const saved = await loungeService.addVisit({
        lounge_id: loungeId, card_id: form.card_id, outcome: form.outcome, visited_on: form.visited_on,
        notes: form.notes || undefined,
      });
      setMessage({
        kind: 'ok',
        text: `Saved: ${saved.outcome_label.toLowerCase()} at ${saved.lounge.name} (${saved.airport.iata} ${saved.lounge.terminal}) with ${saved.card_name}.`,
        hint: saved.rule_hint, cardId: saved.card_id,
      });
      // Keep the airport and date for the next card used on the same trip
      setForm((f) => ({ ...emptyForm(), iata: f.iata, side: f.side, lounge_id: loungeId, visited_on: f.visited_on }));
      await loadVisits();
    } catch (err) {
      setMessage({ kind: 'error', text: errorText(err) });
    } finally {
      setSaving(false);
    }
  };

  const remove = async (visit: LoungeVisit) => {
    if (!window.confirm(`Delete this visit? ${visit.card_name} at ${visit.lounge.name} goes back to what the official lists say.`)) return;
    try {
      await loungeService.deleteVisit(visit.id);
      await loadVisits();
    } catch (err) {
      setMessage({ kind: 'error', text: errorText(err) });
    }
  };

  return (
    <div className="space-y-6">
    <LoungeReportQueue onApproved={loadVisits} onOpenCard={onOpenCard} />
    <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)]">
      <form onSubmit={submit} className="bg-white dark:bg-gray-800 rounded-xl shadow-sm border border-gray-100 dark:border-gray-700 p-4 space-y-3 self-start">
        <div>
          <h2 className="font-semibold text-gray-900 dark:text-white">Record an airport visit</h2>
          <p className="text-xs text-gray-500 dark:text-gray-400">
            What happened when you used a card at a lounge. The latest visit for a card and lounge beats the
            official lists, for every holder of that card.
          </p>
        </div>

        {message && (
          <div className={`rounded-lg p-3 text-sm space-y-1 ${message.kind === 'ok' ? 'bg-green-50 text-green-800 dark:bg-green-900/30 dark:text-green-200' : 'bg-red-50 text-red-800 dark:bg-red-900/30 dark:text-red-200'}`}>
            <p>{message.text}</p>
            {message.hint && (
              <p className="text-amber-900 dark:text-amber-200">
                {message.hint}{' '}
                {message.cardId && (
                  <button type="button" onClick={() => onOpenCard(message.cardId!)} className="font-medium underline">
                    Open card rules
                  </button>
                )}
              </p>
            )}
          </div>
        )}

        <div className="grid gap-3 sm:grid-cols-2">
          <label className="text-xs text-gray-600 dark:text-gray-400">Airport
            <select className={inputClass} aria-label="Airport" required value={form.iata} onChange={set('iata')}>
              <option value="">Choose…</option>
              {airports.map((a) => <option key={a.iata} value={a.iata}>{a.city} ({a.iata})</option>)}
            </select>
          </label>
          <label className="text-xs text-gray-600 dark:text-gray-400">Lounge type
            <select className={inputClass} aria-label="Lounge type" value={form.side} onChange={set('side')}>
              <option value="domestic">Domestic departures</option>
              <option value="international">International departures</option>
            </select>
          </label>
        </div>

        <label className="block text-xs text-gray-600 dark:text-gray-400">Lounge
          <select className={inputClass} aria-label="Lounge" required value={form.lounge_id} onChange={set('lounge_id')} disabled={!form.iata}>
            <option value="">{form.iata ? 'Choose…' : 'Choose an airport first'}</option>
            {lounges.map((l) => (
              <option key={l.id} value={l.id}>{l.terminal} · {l.name}{l.operator ? ` (${l.operator})` : ''}</option>
            ))}
            {form.iata && <option value={NEW_LOUNGE}>Not listed: add it…</option>}
          </select>
        </label>

        {form.lounge_id === NEW_LOUNGE && (
          <div className="grid gap-3 sm:grid-cols-3 rounded-lg bg-gray-50 dark:bg-gray-700/40 p-3">
            <label className="text-xs text-gray-600 dark:text-gray-400">Terminal
              <input className={inputClass} required placeholder="T1" value={form.new_terminal} onChange={set('new_terminal')} />
            </label>
            <label className="text-xs text-gray-600 dark:text-gray-400">Name
              <input className={inputClass} required minLength={2} placeholder="Encalm Lounge" value={form.new_name} onChange={set('new_name')} />
            </label>
            <label className="text-xs text-gray-600 dark:text-gray-400">Operator (optional)
              <input className={inputClass} placeholder="Encalm" value={form.new_operator} onChange={set('new_operator')} />
            </label>
          </div>
        )}

        <label className="block text-xs text-gray-600 dark:text-gray-400">Card used
          <select className={inputClass} aria-label="Card used" required value={form.card_id} onChange={set('card_id')}>
            <option value="">Choose…</option>
            {cards.map((c) => <option key={c.card_id} value={c.card_id}>{c.card_name}{c.bank ? ` · ${c.bank}` : ''}</option>)}
          </select>
        </label>

        <fieldset className="space-y-1">
          <legend className="text-xs text-gray-600 dark:text-gray-400">What happened</legend>
          <div className="grid gap-2 sm:grid-cols-3">
            {OUTCOMES.map((o) => (
              <label
                key={o.value}
                className={`rounded-lg border p-2 text-sm cursor-pointer ${form.outcome === o.value ? 'border-primary-500 bg-primary-50 dark:bg-primary-900/20' : 'border-gray-200 dark:border-gray-600'}`}
              >
                <input type="radio" name="outcome" value={o.value} checked={form.outcome === o.value} onChange={set('outcome')} className="mr-2" />
                <span className="font-medium text-gray-900 dark:text-white">{o.label}</span>
                <span className="block text-xs text-gray-500 dark:text-gray-400">{o.help}</span>
              </label>
            ))}
          </div>
        </fieldset>

        <div className="grid gap-3 sm:grid-cols-[10rem_minmax(0,1fr)]">
          <label className="text-xs text-gray-600 dark:text-gray-400">Date
            <input className={inputClass} type="date" required max={today()} value={form.visited_on} onChange={set('visited_on')} />
          </label>
          <label className="text-xs text-gray-600 dark:text-gray-400">Note (shown to holders)
            <input className={inputClass} maxLength={1000} placeholder='e.g. "₹2 swipe, refunded" or "needed ₹50k spend last quarter"' value={form.notes} onChange={set('notes')} />
          </label>
        </div>

        <button type="submit" disabled={saving} className="h-10 px-4 rounded-lg bg-primary-500 text-white text-sm font-medium disabled:opacity-60">
          {saving ? 'Saving…' : 'Save visit'}
        </button>
      </form>

      <section className="bg-white dark:bg-gray-800 rounded-xl shadow-sm border border-gray-100 dark:border-gray-700 self-start">
        <div className="p-4 border-b border-gray-100 dark:border-gray-700">
          <h2 className="font-semibold text-gray-900 dark:text-white">Recorded visits</h2>
          <p className="text-xs text-gray-500 dark:text-gray-400">Newest first. Delete one to fall back to the official lists.</p>
        </div>
        <ul>
          {visits.map((v) => (
            <li key={v.id} className="flex items-start gap-3 px-4 py-3 border-t border-gray-100 dark:border-gray-700 first:border-t-0">
              <div className="flex-1 min-w-0 space-y-0.5">
                <div className="flex flex-wrap items-center gap-2">
                  <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${OUTCOME_STYLES[v.outcome]}`}>{v.outcome_label}</span>
                  <span className="text-sm font-medium text-gray-900 dark:text-white">{v.card_name}</span>
                </div>
                <p className="text-xs text-gray-600 dark:text-gray-300">
                  {v.lounge.name} · {v.airport.iata} {v.lounge.terminal} · {v.lounge.side} · {v.visited_on}
                </p>
                {v.notes && <p className="text-xs text-gray-500 dark:text-gray-400">"{v.notes}"</p>}
              </div>
              <button onClick={() => remove(v)} aria-label="Delete visit" className="p-2 rounded-lg text-red-700 hover:bg-red-50 dark:text-red-300 dark:hover:bg-red-900/30">
                <Trash2 className="w-4 h-4" />
              </button>
            </li>
          ))}
          {visits.length === 0 && <li className="px-4 py-6 text-center text-sm text-gray-500">No visits recorded yet.</li>}
        </ul>
      </section>
    </div>
    </div>
  );
}
