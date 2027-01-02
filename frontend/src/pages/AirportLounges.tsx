import React, { useEffect, useState } from 'react';
import { useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { ArrowLeft, Check, ExternalLink, HelpCircle, Lock } from 'lucide-react';
import { LoungeReports } from '../components/LoungeReports';
import { Loading } from '../components/common/Loading';
import { loungeService } from '../services/loungeService';
import { AirportLounge, AirportLounges as AirportLoungesData, CardAtLounge, SavedCard } from '../types';

function CardLine({ entry, rank, showSteps }: { entry: CardAtLounge; rank: number; showSteps: boolean }) {
  const confirmed = entry.match === 'confirmed';
  const visit = entry.last_visit;
  const turnedAway = visit && visit.outcome !== 'let_in_free';
  const green = 'bg-green-100 text-green-800 dark:bg-green-900/40 dark:text-green-300';
  const chip = confirmed
    ? entry.status === 'conditional'
      ? { text: 'Spend-based', cls: 'bg-amber-100 text-amber-900 dark:bg-amber-900/40 dark:text-amber-200', Icon: Lock }
      : { text: entry.status === 'eligible' ? 'Free' : 'Got in', cls: green, Icon: Check }
    : { text: entry.match === 'unknown' ? 'Check' : 'Not confirmed here', cls: 'bg-slate-200 text-slate-800 dark:bg-slate-700 dark:text-slate-200', Icon: HelpCircle };

  return (
    <li className="py-3 border-t border-gray-100 dark:border-gray-700 first:border-t-0 space-y-2">
      <div className="flex items-start gap-3">
        <span className={`w-7 h-7 flex-shrink-0 rounded-full text-sm font-bold flex items-center justify-center ${rank === 1 && confirmed ? 'bg-primary-500 text-white' : 'bg-gray-100 text-gray-700 dark:bg-gray-700 dark:text-gray-200'}`}>
          {rank}
        </span>
        <div className="flex-1 min-w-0">
          <div className="flex items-start justify-between gap-2">
            <span className="font-medium text-gray-900 dark:text-white">{entry.card_name}</span>
            <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-semibold whitespace-nowrap ${chip.cls}`}>
              <chip.Icon className="w-3 h-3" aria-hidden="true" />
              {chip.text}
            </span>
          </div>
          <p className="text-sm text-gray-700 dark:text-gray-300">{entry.headline}</p>
          {entry.match === 'not_confirmed' && !turnedAway && (
            <p className="text-xs text-gray-500 dark:text-gray-400">
              This card has lounge access, but this lounge isn't on its list. Ask at the desk.
            </p>
          )}
          {visit && (
            <p className={`text-xs ${turnedAway ? 'text-red-700 dark:text-red-300' : 'text-green-700 dark:text-green-300'}`}>
              {visit.text}{visit.notes ? `: ${visit.notes}` : ''}
              {turnedAway && '. Ask at the desk, or try another lounge.'}
            </p>
          )}
        </div>
      </div>
      {showSteps && entry.how_to_use.length > 0 && (
        <ol className="ml-10 list-decimal pl-4 text-sm text-gray-700 dark:text-gray-300 space-y-1">
          {entry.how_to_use.map((step) => <li key={step}>{step}</li>)}
        </ol>
      )}
      {confirmed && entry.accepted_via && (
        <p className="ml-10 text-xs text-gray-500 dark:text-gray-400">
          Listed: "{entry.accepted_via.excerpt}"{' '}
          <a href={entry.accepted_via.source_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-0.5 text-primary-600 dark:text-primary-400 hover:underline">
            source <ExternalLink className="w-3 h-3" aria-hidden="true" />
          </a>
        </p>
      )}
    </li>
  );
}

function LoungeCard({ lounge, cards, onChanged }: { lounge: AirportLounge; cards: SavedCard[]; onChanged: () => Promise<void> }) {
  const confirmed = lounge.cards.filter((c) => c.match === 'confirmed');
  const free = confirmed.filter((c) => c.status === 'eligible').length;
  const summary = confirmed.length
    ? `${confirmed.length} of your cards ${confirmed.length === 1 ? 'is' : 'are'} confirmed here${free ? ` (${free} free now)` : ''}`
    : lounge.cards.length
      ? "None of your cards are on this lounge's list"
      : 'None of your cards get you in here';

  return (
    <article className="bg-white dark:bg-gray-800 rounded-2xl shadow-sm border border-gray-100 dark:border-gray-700">
      <details>
        <summary className="list-none cursor-pointer p-4 space-y-2">
          <div className="flex items-start justify-between gap-3">
            <div>
              <h3 className="font-semibold text-gray-900 dark:text-white">{lounge.name}</h3>
              <p className="text-xs text-gray-500 dark:text-gray-400">
                {lounge.terminal} · {lounge.side === 'domestic' ? 'Domestic' : 'International'} departures
                {lounge.operator ? ` · ${lounge.operator}` : ''}
              </p>
            </div>
            <span className="text-xs font-medium text-primary-600 dark:text-primary-400 whitespace-nowrap">Which card?</span>
          </div>
          <p className={`text-sm font-medium ${confirmed.length ? 'text-green-700 dark:text-green-400' : 'text-gray-600 dark:text-gray-400'}`}>
            {summary}
          </p>
          {lounge.cards.length > 0 && (
            <div className="flex flex-wrap gap-1.5">
              {lounge.cards.slice(0, 4).map((c) => (
                <span key={c.card_id} className={`rounded-full px-2 py-0.5 text-xs ${c.match === 'confirmed' ? 'bg-green-50 text-green-800 dark:bg-green-900/30 dark:text-green-300' : 'bg-gray-100 text-gray-600 dark:bg-gray-700 dark:text-gray-300'}`}>
                  {c.card_name}
                </span>
              ))}
            </div>
          )}
        </summary>
        <div className="px-4 pb-4">
          {lounge.cards.length > 0 ? (
            <ul>
              {lounge.cards.map((entry, i) => (
                <CardLine key={entry.card_id} entry={entry} rank={i + 1} showSteps={i === 0 && entry.match === 'confirmed'} />
              ))}
            </ul>
          ) : (
            <p className="text-sm text-gray-600 dark:text-gray-400">None of your saved cards include access to this lounge.</p>
          )}
          {lounge.cards_without_access > 0 && (
            <p className="mt-2 text-xs text-gray-500 dark:text-gray-400">
              {lounge.cards_without_access} of your other cards don't include lounge access here.
            </p>
          )}
        </div>
      </details>
      <LoungeReports lounge={lounge} cards={cards} onChanged={onChanged} />
    </article>
  );
}

export function AirportLounges() {
  const navigate = useNavigate();
  const { iata = '' } = useParams();
  const [params, setParams] = useSearchParams();
  const side = params.get('side') === 'international' ? 'international' : 'domestic';
  const terminal = params.get('terminal');
  const [data, setData] = useState<AirportLoungesData | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setError(null);
    loungeService
      .airport(iata, { side, terminal })
      .then((r) => !cancelled && setData(r))
      .catch((e) => !cancelled && setError(e?.response?.status === 404 ? "We don't have lounge data for this airport yet." : "Couldn't load lounges. Please try again."));
    return () => {
      cancelled = true;
    };
  }, [iata, side, terminal]);

  // After a report is saved: refresh in place, keeping the page on screen
  const reload = async () => {
    try {
      setData(await loungeService.airport(iata, { side, terminal }));
    } catch {
      setError('Saved, but the page could not refresh. Please reload it.');
    }
  };

  const update = (next: Record<string, string | null>) => {
    const p = new URLSearchParams(params);
    Object.entries(next).forEach(([k, v]) => (v ? p.set(k, v) : p.delete(k)));
    setParams(p, { replace: true });
  };

  return (
    <div className="min-h-screen bg-gray-50 dark:bg-gray-900 pb-20">
      <div className="sticky top-0 bg-white dark:bg-gray-800 border-b border-gray-100 dark:border-gray-700 z-10">
        <div className="flex items-center gap-3 p-4">
          <button onClick={() => navigate('/lounge')} aria-label="Back to lounge access" className="p-2 hover:bg-gray-100 dark:hover:bg-gray-700 rounded-lg">
            <ArrowLeft className="w-5 h-5" />
          </button>
          <h1 className="text-lg font-semibold text-gray-900 dark:text-white">Airport lounges</h1>
        </div>
      </div>

      <div className="p-4 space-y-4 max-w-2xl mx-auto">
        {error && <p className="text-sm text-red-600">{error}</p>}
        {!data && !error && <Loading text="Finding lounges..." />}

        {data && (
          <>
            <section className="bg-white dark:bg-gray-800 rounded-2xl p-4 border border-gray-100 dark:border-gray-700">
              <h2 className="text-lg font-bold text-gray-900 dark:text-white">{data.airport.name}</h2>
              <p className="text-sm text-gray-600 dark:text-gray-400">{data.airport.iata} · {data.airport.city}</p>
            </section>

            <div className="grid grid-cols-2 gap-1 bg-gray-200 dark:bg-gray-700 rounded-xl p-1" role="group" aria-label="Departures">
              {(['domestic', 'international'] as const).map((s) => (
                <button
                  key={s}
                  aria-pressed={side === s}
                  onClick={() => update({ side: s, terminal: null })}
                  className={`h-10 rounded-lg text-sm font-semibold ${side === s ? 'bg-white dark:bg-gray-800 text-gray-900 dark:text-white shadow-sm' : 'text-gray-600 dark:text-gray-300'}`}
                >
                  {s === 'domestic' ? 'Domestic' : 'International'}
                </button>
              ))}
            </div>

            {data.terminals.length > 1 && (
              <div className="flex flex-wrap gap-2" role="group" aria-label="Terminal">
                {[null, ...data.terminals].map((t) => (
                  <button
                    key={t ?? 'all'}
                    aria-pressed={data.terminal === t}
                    onClick={() => update({ terminal: t })}
                    className={`h-11 min-w-[3.5rem] px-4 rounded-xl text-sm font-semibold border ${data.terminal === t ? 'bg-primary-500 border-primary-500 text-white' : 'bg-white dark:bg-gray-800 border-gray-300 dark:border-gray-600 text-gray-800 dark:text-gray-200'}`}
                  >
                    {t ?? 'All'}
                  </button>
                ))}
              </div>
            )}

            {data.lounges.length === 0 && (
              <p className="text-sm text-gray-600 dark:text-gray-400">No lounges on the banks' lists here yet.</p>
            )}
            <div className="space-y-3">
              {data.lounges.map((l) => <LoungeCard key={l.id} lounge={l} cards={data.my_cards} onChanged={reload} />)}
            </div>

            <p className="text-xs text-gray-500 dark:text-gray-400">
              Lounges and the cards they take come from the card networks' and banks' own lounge lists.
              Lounges can turn people away when full, and lists change, so confirm with your bank before you travel.
            </p>
          </>
        )}
      </div>
    </div>
  );
}
