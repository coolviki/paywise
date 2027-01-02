import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { AlertTriangle, ArrowLeft, Check, ExternalLink, HelpCircle, Lock, MapPin, Minus } from 'lucide-react';
import { Loading } from '../components/common/Loading';
import { loungeService } from '../services/loungeService';
import { locationService } from '../services/locationService';
import { AirportSummary, LoungeAccessItem, LoungeCardResult, LoungeMyCards, LoungeStatus } from '../types';

const SECTIONS: { status: LoungeStatus; title: string }[] = [
  { status: 'eligible', title: 'Free now' },
  { status: 'conditional', title: 'Depends on your spend' },
  { status: 'unknown', title: 'Needs a check' },
  { status: 'not_offered', title: 'No lounge access' },
];

const CHIP: Record<LoungeStatus, { label: string; className: string; Icon: typeof Check }> = {
  eligible: { label: 'Free', className: 'bg-green-100 text-green-800 dark:bg-green-900/40 dark:text-green-300', Icon: Check },
  conditional: { label: 'Spend-based', className: 'bg-amber-100 text-amber-900 dark:bg-amber-900/40 dark:text-amber-200', Icon: Lock },
  unknown: { label: 'Check', className: 'bg-slate-200 text-slate-800 dark:bg-slate-700 dark:text-slate-200', Icon: HelpCircle },
  not_offered: { label: 'None', className: 'bg-gray-200 text-gray-700 dark:bg-gray-700 dark:text-gray-300', Icon: Minus },
};

const SUMMARY_LABELS: Record<LoungeStatus, string> = {
  eligible: 'Free now',
  conditional: 'Depends on spend',
  unknown: 'Need a check',
  not_offered: 'No lounge access',
};

function formatDate(iso: string | null): string | null {
  if (!iso) return null;
  return new Date(`${iso}T00:00:00`).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' });
}

function StatusChip({ status }: { status: LoungeStatus }) {
  const { label, className, Icon } = CHIP[status];
  return (
    <span className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-semibold whitespace-nowrap ${className}`}>
      <Icon className="w-3 h-3" aria-hidden="true" />
      {label}
    </span>
  );
}

function AccessLine({ item }: { item: LoungeAccessItem }) {
  const scope = item.scope_label.charAt(0).toUpperCase() + item.scope_label.slice(1);
  return (
    <li className="text-sm text-gray-700 dark:text-gray-300">
      <span className="font-medium">{scope}:</span>{' '}
      {item.visits_label ?? (item.status === 'not_offered' ? 'none' : 'not confirmed')}
      {item.program_name && item.status !== 'not_offered' && (
        <span className="text-gray-500 dark:text-gray-400"> · {item.program_name}</span>
      )}
      {item.guest_note && (
        <div className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">{item.guest_note}</div>
      )}
    </li>
  );
}

function LoungeCard({ card }: { card: LoungeCardResult }) {
  const usable = card.access.filter((a) => a.status === 'eligible' || a.status === 'conditional');
  const howTo = usable.find((a) => a.how_to_use.length)?.how_to_use ?? [];
  const source = card.access[0];
  const verified = formatDate(source?.verified_at ?? null);

  return (
    <article className="bg-white dark:bg-gray-800 rounded-2xl p-4 shadow-sm border border-gray-100 dark:border-gray-700 space-y-3">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h3 className="font-semibold text-gray-900 dark:text-white">{card.card_name}</h3>
          <p className="text-xs text-gray-500 dark:text-gray-400">
            {[card.bank, card.network && card.network.charAt(0).toUpperCase() + card.network.slice(1)]
              .filter(Boolean)
              .join(' · ')}
          </p>
        </div>
        <StatusChip status={card.status} />
      </div>

      <p className="text-sm text-gray-900 dark:text-gray-100">{card.headline}</p>

      {card.status !== 'not_offered' && card.access.length > 0 && (
        <ul className="space-y-1">
          {card.access.map((a) => (
            <AccessLine key={a.scope} item={a} />
          ))}
        </ul>
      )}

      {howTo.length > 0 && (
        <details className="text-sm">
          <summary className="cursor-pointer font-medium text-primary-600 dark:text-primary-400 py-1">
            How to get in
          </summary>
          <ol className="list-decimal pl-5 mt-1 space-y-1 text-gray-700 dark:text-gray-300">
            {howTo.map((step) => (
              <li key={step}>{step}</li>
            ))}
          </ol>
        </details>
      )}

      {card.warnings.map((w) => (
        <p key={w} className="flex gap-2 text-xs text-amber-800 dark:text-amber-300">
          <AlertTriangle className="w-3.5 h-3.5 flex-shrink-0 mt-0.5" aria-hidden="true" />
          {w}
        </p>
      ))}

      {source && (
        <p className="text-xs text-gray-500 dark:text-gray-400 flex flex-wrap items-center gap-x-2">
          {verified && <span>Verified {verified}</span>}
          <a
            href={source.source_url}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1 text-primary-600 dark:text-primary-400 hover:underline"
          >
            {source.confidence === 'secondary_only' ? 'Source' : "Bank's terms"}{' '}
            <ExternalLink className="w-3 h-3" aria-hidden="true" />
          </a>
        </p>
      )}
    </article>
  );
}

function AirportFinder() {
  const navigate = useNavigate();
  const [query, setQuery] = useState('');
  const [results, setResults] = useState<AirportSummary[]>([]);
  const [status, setStatus] = useState<string | null>(null);

  useEffect(() => {
    if (query.trim().length < 2) {
      setResults([]);
      return;
    }
    const id = setTimeout(() => {
      loungeService.searchAirports(query.trim()).then(setResults).catch(() => setResults([]));
    }, 250);
    return () => clearTimeout(id);
  }, [query]);

  const nearMe = async () => {
    setStatus('Finding the nearest airport…');
    try {
      const { latitude, longitude } = await locationService.getCurrentPosition();
      const airports = await loungeService.nearbyAirports(latitude, longitude);
      if (airports.length) {
        navigate(`/lounge/airport/${airports[0].iata}`);
      } else {
        setStatus('No airport with lounge data within 150 km. Search for one instead.');
      }
    } catch {
      setStatus("Couldn't get your location. Search for the airport instead.");
    }
  };

  return (
    <section className="bg-primary-500 text-white rounded-2xl p-4 space-y-3">
      <h2 className="text-lg font-bold flex items-center gap-2">
        <MapPin className="w-5 h-5" aria-hidden="true" /> Flying soon?
      </h2>
      <p className="text-sm">See the lounges at your airport and which of your cards get you in.</p>
      <button onClick={nearMe} className="w-full h-11 rounded-xl bg-white text-primary-700 font-semibold">
        Find lounges near me
      </button>
      {status && <p className="text-xs text-primary-50">{status}</p>}
      <label htmlFor="airport-search" className="block text-xs font-medium text-primary-50">Or search an airport</label>
      <input
        id="airport-search"
        type="search"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        placeholder="Delhi, BLR, Kempegowda…"
        className="w-full h-11 rounded-xl px-3 text-sm text-gray-900 bg-white"
      />
      {results.length > 0 && (
        <ul className="bg-white rounded-xl text-gray-900 divide-y divide-gray-100">
          {results.map((a) => (
            <li key={a.iata}>
              <button onClick={() => navigate(`/lounge/airport/${a.iata}`)} className="w-full text-left px-3 py-2.5">
                <span className="font-medium">{a.city}</span>{' '}
                <span className="text-gray-500 text-sm">{a.iata} · {a.name}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

export function LoungeAccess() {
  const navigate = useNavigate();
  const [travelDate, setTravelDate] = useState('');
  const [data, setData] = useState<LoungeMyCards | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setError(null);
    loungeService
      .myCards(travelDate || undefined)
      .then((result) => !cancelled && setData(result))
      .catch(() => !cancelled && setError("Couldn't load lounge access. Please try again."));
    return () => {
      cancelled = true;
    };
  }, [travelDate]);

  return (
    <div className="min-h-screen bg-gray-50 dark:bg-gray-900 pb-20">
      <div className="sticky top-0 bg-white dark:bg-gray-800 border-b border-gray-100 dark:border-gray-700 z-10">
        <div className="flex items-center gap-3 p-4">
          <button
            onClick={() => navigate('/')}
            aria-label="Back to home"
            className="p-2 hover:bg-gray-100 dark:hover:bg-gray-700 rounded-lg"
          >
            <ArrowLeft className="w-5 h-5" />
          </button>
          <h1 className="text-lg font-semibold text-gray-900 dark:text-white">Lounge access</h1>
        </div>
      </div>

      <div className="p-4 space-y-6 max-w-2xl mx-auto">
        <AirportFinder />

        <div className="flex items-center justify-between gap-3">
          <label htmlFor="travel-date" className="text-sm text-gray-600 dark:text-gray-400">
            Travelling on
          </label>
          <input
            id="travel-date"
            type="date"
            value={travelDate}
            onChange={(e) => setTravelDate(e.target.value)}
            className="h-11 rounded-xl border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-800 px-3 text-sm text-gray-900 dark:text-white"
          />
        </div>

        {error && <p className="text-sm text-red-600">{error}</p>}
        {!data && !error && <Loading text="Checking your cards..." />}

        {data && data.cards.length === 0 && (
          <div className="text-center py-10 space-y-3">
            <p className="text-gray-600 dark:text-gray-400">Add your cards to see which ones get you into a lounge.</p>
            <button
              onClick={() => navigate('/cards')}
              className="h-11 px-5 rounded-xl bg-primary-500 text-white font-medium"
            >
              Add cards
            </button>
          </div>
        )}

        {data && data.cards.length > 0 && (
          <>
            <section aria-label="Summary" className="grid grid-cols-2 gap-3">
              {SECTIONS.map(({ status }) => (
                <div key={status} className="bg-white dark:bg-gray-800 rounded-2xl p-3 border border-gray-100 dark:border-gray-700">
                  <div className="text-2xl font-bold text-gray-900 dark:text-white">{data.summary[status]}</div>
                  <div className="text-xs font-medium text-gray-600 dark:text-gray-400">{SUMMARY_LABELS[status]}</div>
                </div>
              ))}
            </section>

            {SECTIONS.map(({ status, title }) => {
              const cards = data.cards.filter((c) => c.status === status);
              if (!cards.length) return null;
              return (
                <section key={status} className="space-y-3">
                  <h2 className="text-base font-semibold text-gray-900 dark:text-white">
                    {title} ({cards.length})
                  </h2>
                  {cards.map((card) => (
                    <LoungeCard key={card.card_id} card={card} />
                  ))}
                </section>
              );
            })}

            <p className="text-xs text-gray-500 dark:text-gray-400">
              Rules come from each bank's own terms and are checked by PayWise. Banks change lounge benefits
              often, so confirm with your bank before you travel.
            </p>
          </>
        )}
      </div>
    </div>
  );
}
