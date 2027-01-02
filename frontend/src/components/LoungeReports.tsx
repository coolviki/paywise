import React, { useState } from 'react';
import { MessageSquarePlus, Pencil, Trash2 } from 'lucide-react';
import { loungeService } from '../services/loungeService';
import { AirportLounge, LoungeReport, LoungeVisitOutcome, SavedCard } from '../types';

const OUTCOMES: { value: LoungeVisitOutcome; label: string }[] = [
  { value: 'let_in_free', label: 'Let in free' },
  { value: 'refused', label: 'Refused' },
  { value: 'charged', label: 'Charged' },
];

const STATUS_TEXT: Record<LoungeReport['status'], string> = {
  pending: 'Only you can see this. PayWise is reviewing it.',
  approved: 'Approved. Others with this card see the result, without your name.',
  rejected: "Only you can see this. It isn't shared with others.",
};

const inputClass =
  'mt-1 w-full h-11 rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-700 px-3 text-sm text-gray-900 dark:text-white';

const today = () => new Date().toLocaleDateString('en-CA'); // YYYY-MM-DD, local time

function errorText(err: unknown): string {
  const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
  return typeof detail === 'string' ? detail : "Couldn't save. Please try again.";
}

function ReportForm({ loungeId, cards, report, onDone, onCancel }: {
  loungeId: string;
  cards: SavedCard[];
  report?: LoungeReport;
  onDone: () => Promise<void>;
  onCancel: () => void;
}) {
  const [cardId, setCardId] = useState(report?.card_id ?? (cards.length === 1 ? cards[0].card_id : ''));
  const [outcome, setOutcome] = useState<LoungeVisitOutcome | ''>(report?.outcome ?? '');
  const [visitedOn, setVisitedOn] = useState(report?.visited_on ?? today());
  const [notes, setNotes] = useState(report?.notes ?? '');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // A reported card may have been removed from the wallet since
  const options = report && !cards.some((c) => c.card_id === report.card_id)
    ? [{ card_id: report.card_id, card_name: report.card_name }, ...cards]
    : cards;

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!outcome) {
      setError('Choose what happened.');
      return;
    }
    setSaving(true);
    setError(null);
    const values = { card_id: cardId, outcome, visited_on: visitedOn, notes: notes.trim() || null };
    try {
      if (report) await loungeService.editReport(report.id, values);
      else await loungeService.addReport({ ...values, lounge_id: loungeId });
      await onDone();
    } catch (err) {
      setError(errorText(err));
      setSaving(false);
    }
  };

  return (
    <form onSubmit={submit} className="space-y-3 rounded-xl bg-gray-50 dark:bg-gray-700/40 p-3">
      <label className="block text-xs text-gray-600 dark:text-gray-300">Card you used
        <select className={inputClass} required value={cardId} onChange={(e) => setCardId(e.target.value)}>
          <option value="">Choose…</option>
          {options.map((c) => <option key={c.card_id} value={c.card_id}>{c.card_name}</option>)}
        </select>
      </label>
      <div className="grid grid-cols-3 gap-2" role="group" aria-label="What happened">
        {OUTCOMES.map((o) => (
          <button
            key={o.value}
            type="button"
            aria-pressed={outcome === o.value}
            onClick={() => setOutcome(o.value)}
            className={`min-h-[2.75rem] rounded-lg border px-1 text-sm font-medium ${outcome === o.value ? 'border-primary-500 bg-primary-500 text-white' : 'border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-700 text-gray-800 dark:text-gray-200'}`}
          >
            {o.label}
          </button>
        ))}
      </div>
      <label className="block text-xs text-gray-600 dark:text-gray-300">Date
        <input className={inputClass} type="date" required max={today()} value={visitedOn} onChange={(e) => setVisitedOn(e.target.value)} />
      </label>
      <label className="block text-xs text-gray-600 dark:text-gray-300">Note (optional)
        <input className={inputClass} maxLength={500} placeholder="e.g. charged ₹2, refunded later" value={notes} onChange={(e) => setNotes(e.target.value)} />
      </label>
      <p className="text-xs text-gray-500 dark:text-gray-400">
        {report?.status === 'approved'
          ? 'If you change this, others stop seeing it until PayWise approves it again.'
          : 'Only you see this until PayWise approves it. Others never see who reported it.'}
      </p>
      {error && <p role="alert" className="text-sm text-red-700 dark:text-red-300">{error}</p>}
      <div className="flex gap-2">
        <button type="submit" disabled={saving} className="h-11 px-4 rounded-lg bg-primary-500 text-white text-sm font-semibold disabled:opacity-60">
          {saving ? 'Saving…' : report ? 'Save changes' : 'Send report'}
        </button>
        <button type="button" onClick={onCancel} disabled={saving} className="h-11 px-4 rounded-lg text-sm font-medium text-gray-700 dark:text-gray-300">
          Cancel
        </button>
      </div>
    </form>
  );
}

/** "Did your card work here?" plus the user's own reports for one lounge. */
export function LoungeReports({ lounge, cards, onChanged }: {
  lounge: AirportLounge;
  cards: SavedCard[];
  onChanged: () => Promise<void>;
}) {
  const [editing, setEditing] = useState<string | null>(null); // a report id, or 'new'
  const [error, setError] = useState<string | null>(null);

  const done = async () => {
    await onChanged();
    setEditing(null);
  };

  const remove = async (report: LoungeReport) => {
    const shared = report.status === 'approved' ? ' Others will stop seeing it too.' : '';
    if (!window.confirm(`Delete your report for ${report.card_name}?${shared}`)) return;
    setError(null);
    try {
      await loungeService.deleteReport(report.id);
      await onChanged();
    } catch {
      setError("Couldn't delete. Please try again.");
    }
  };

  if (cards.length === 0 && lounge.my_reports.length === 0) return null;

  return (
    <div className="border-t border-gray-100 dark:border-gray-700 p-4 space-y-3">
      {lounge.my_reports.map((r) => editing === r.id ? (
        <ReportForm key={r.id} loungeId={lounge.id} cards={cards} report={r} onDone={done} onCancel={() => setEditing(null)} />
      ) : (
        <div key={r.id} className="flex items-start gap-1">
          <div className="flex-1 min-w-0">
            <p className="text-sm text-gray-900 dark:text-white">
              <span className="font-medium">Your report: {r.outcome_label.toLowerCase()}</span> with {r.card_name}, {new Date(`${r.visited_on}T00:00`).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })}
            </p>
            {r.notes && <p className="text-sm text-gray-600 dark:text-gray-300 break-words">"{r.notes}"</p>}
            <p className="text-xs text-gray-500 dark:text-gray-400">{STATUS_TEXT[r.status]}</p>
          </div>
          <button onClick={() => setEditing(r.id)} aria-label="Edit your report" className="p-3 rounded-lg text-gray-600 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-gray-700">
            <Pencil className="w-4 h-4" />
          </button>
          <button onClick={() => remove(r)} aria-label="Delete your report" className="p-3 rounded-lg text-red-700 dark:text-red-300 hover:bg-red-50 dark:hover:bg-red-900/30">
            <Trash2 className="w-4 h-4" />
          </button>
        </div>
      ))}
      {error && <p role="alert" className="text-sm text-red-700 dark:text-red-300">{error}</p>}
      {editing === 'new' ? (
        <ReportForm loungeId={lounge.id} cards={cards} onDone={done} onCancel={() => setEditing(null)} />
      ) : cards.length > 0 && (
        <button onClick={() => setEditing('new')} className="inline-flex items-center gap-2 h-11 text-sm font-semibold text-primary-600 dark:text-primary-400">
          <MessageSquarePlus className="w-4 h-4" aria-hidden="true" />
          Did your card work here?
        </button>
      )}
    </div>
  );
}
