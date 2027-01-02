import { useEffect, useState } from 'react';
import { loungeService } from '../../services/loungeService';
import { PendingLoungeReport } from '../../types';

function errorText(err: unknown): string {
  const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
  return typeof detail === 'string' ? detail : 'Something went wrong';
}

/** Users' lounge reports waiting for approval. Who sent them is never sent to the browser. */
export function LoungeReportQueue({ onApproved, onOpenCard }: {
  onApproved: () => Promise<void>;
  onOpenCard: (cardId: string) => void;
}) {
  const [reports, setReports] = useState<PendingLoungeReport[]>([]);
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState<string | null>(null);
  const [message, setMessage] = useState<{ error: boolean; text: string; hint?: string | null; cardId?: string } | null>(null);

  const load = async () => {
    const pending = await loungeService.pendingReports();
    setReports(pending);
    setNotes(Object.fromEntries(pending.map((r) => [r.id, r.notes ?? ''])));
  };

  useEffect(() => {
    load().catch((e) => setMessage({ error: true, text: errorText(e) }));
  }, []);

  const review = async (report: PendingLoungeReport, approve: boolean) => {
    setBusy(report.id);
    setMessage(null);
    try {
      if (approve) {
        const visit = await loungeService.approveReport(report.id, report.revision, notes[report.id]?.trim() || null);
        setMessage({ error: false, text: `Approved. Everyone with ${report.card_name} now sees it.`, hint: visit.rule_hint, cardId: report.card_id });
        await onApproved();
      } else {
        await loungeService.rejectReport(report.id, report.revision);
        setMessage({ error: false, text: 'Rejected. Only the person who sent it still sees it.' });
      }
    } catch (err) {
      setMessage({ error: true, text: errorText(err) });
    }
    await load().catch(() => undefined);
    setBusy(null);
  };

  return (
    <section className="bg-white dark:bg-gray-800 rounded-xl shadow-sm border border-gray-100 dark:border-gray-700">
      <div className="p-4">
        <h2 className="font-semibold text-gray-900 dark:text-white">Reports from users ({reports.length})</h2>
        <p className="text-xs text-gray-500 dark:text-gray-400">
          Approving shows the result and the note to everyone with that card. Remove anything personal from the note first.
        </p>
        {message && (
          <p role="status" className={`mt-2 text-sm ${message.error ? 'text-red-700 dark:text-red-300' : 'text-green-800 dark:text-green-300'}`}>
            {message.text}
            {message.hint && (
              <span className="block text-amber-900 dark:text-amber-200">
                {message.hint}{' '}
                <button type="button" onClick={() => onOpenCard(message.cardId!)} className="font-medium underline">Open card rules</button>
              </span>
            )}
          </p>
        )}
      </div>
      <ul>
        {reports.map((r) => (
          <li key={r.id} className="border-t border-gray-100 dark:border-gray-700 p-4 space-y-2">
            <p className="text-sm text-gray-900 dark:text-white">
              <span className="font-semibold">{r.outcome_label}</span> with {r.card_name}
            </p>
            <p className="text-xs text-gray-600 dark:text-gray-300">
              {r.lounge.name} · {r.airport.iata} {r.lounge.terminal} · {r.lounge.side} · {r.visited_on}
            </p>
            <label className="block text-xs text-gray-600 dark:text-gray-400">Note others will see
              <input
                maxLength={500}
                placeholder="No note"
                value={notes[r.id] ?? ''}
                onChange={(e) => setNotes((n) => ({ ...n, [r.id]: e.target.value }))}
                className="mt-1 w-full h-10 rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-700 px-3 text-sm text-gray-900 dark:text-white"
              />
            </label>
            <div className="flex gap-2">
              <button onClick={() => review(r, true)} disabled={busy !== null} className="h-10 px-4 rounded-lg bg-primary-500 text-white text-sm font-medium disabled:opacity-60">Approve</button>
              <button onClick={() => review(r, false)} disabled={busy !== null} className="h-10 px-4 rounded-lg border border-gray-300 dark:border-gray-600 text-sm font-medium text-gray-800 dark:text-gray-200 disabled:opacity-60">Reject</button>
            </div>
          </li>
        ))}
        {reports.length === 0 && <li className="border-t border-gray-100 dark:border-gray-700 p-4 text-sm text-gray-500">Nothing to review.</li>}
      </ul>
    </section>
  );
}
