import { useEffect, useState } from 'react';
import { Card } from '../../components/common/Card';
import { ActiveUserCard, ActiveUsersResponse } from '../../types';
import * as adminService from '../../services/adminService';

const ALL = 0; // the API's value for "every user"
const PERIODS = [7, 30, 60, 90, ALL];

const TYPE_LABELS: Record<string, string> = {
  credit_card: 'credit',
  debit_card: 'debit',
  upi: 'UPI',
  wallet: 'wallet',
};
const typeLabel = (type: string) => TYPE_LABELS[type] ?? type;

function formatDate(value?: string | null) {
  return value
    ? new Date(value).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })
    : '—';
}

// "3 credit, 1 debit"
function countByType(cards: ActiveUserCard[]) {
  const counts = new Map<string, number>();
  cards.forEach((c) => counts.set(c.type, (counts.get(c.type) ?? 0) + 1));
  return [...counts].map(([type, n]) => `${n} ${typeLabel(type)}`).join(', ');
}

export function UsersTab() {
  const [days, setDays] = useState(30);
  const [data, setData] = useState<ActiveUsersResponse | null>(null);
  const [error, setError] = useState(false);

  useEffect(() => {
    let current = true;
    setData(null);
    setError(false);
    adminService
      .getActiveUsers(days)
      .then((res) => current && setData(res))
      .catch(() => current && setError(true));
    return () => {
      current = false;
    };
  }, [days]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-lg font-semibold text-gray-900 dark:text-white">{days === ALL ? 'All users' : 'Active users'}</h2>
          <p className="text-sm text-gray-500 dark:text-gray-400">
            {days === ALL
              ? data && `${data.total_users} ${data.total_users === 1 ? 'user' : 'users'}, most recently active first.`
              : `${data ? `${data.users.length} of ${data.total_users} users. ` : ''}Signed in or used the Claude connector in the last ${days} days.`}
          </p>
        </div>
        <select
          aria-label="Show users active in"
          value={days}
          onChange={(e) => setDays(Number(e.target.value))}
          className="h-10 rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-700 px-3 text-sm text-gray-900 dark:text-white"
        >
          {PERIODS.map((d) => (
            <option key={d} value={d}>{d === ALL ? 'All' : `Last ${d} days`}</option>
          ))}
        </select>
      </div>

      {error && <p className="text-sm text-red-600 dark:text-red-400">Couldn't load users. Try again.</p>}
      {!data && !error && <p className="text-sm text-gray-500 dark:text-gray-400">Loading…</p>}
      {data && data.users.length === 0 && (
        <p className="text-sm text-gray-500 dark:text-gray-400">{days === ALL ? 'No users yet.' : 'No active users in this period.'}</p>
      )}

      {data && data.users.length > 0 && (
        <Card className="overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead className="text-gray-500 dark:text-gray-400 border-b border-gray-200 dark:border-gray-700">
              <tr>
                <th className="px-4 py-3 font-medium">User</th>
                <th className="px-4 py-3 font-medium">Cards</th>
                <th className="px-4 py-3 font-medium">Last active</th>
                <th className="px-4 py-3 font-medium">Joined</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100 dark:divide-gray-700 text-gray-700 dark:text-gray-300">
              {data.users.map((user) => (
                <tr key={user.id} className="align-top">
                  <td className="px-4 py-3">
                    <div className="font-medium text-gray-900 dark:text-white">
                      {user.name ?? 'No name'}
                      {user.is_admin && (
                        <span className="ml-2 rounded-full bg-primary-100 px-2 py-0.5 text-xs text-primary-700">Admin</span>
                      )}
                    </div>
                    <div className="text-gray-500 dark:text-gray-400 whitespace-nowrap">{user.email_masked}</div>
                  </td>
                  <td className="px-4 py-3 min-w-[16rem]">
                    {user.cards.length === 0 ? (
                      <span className="text-gray-500 dark:text-gray-400">None saved</span>
                    ) : (
                      <>
                        <div className="font-medium text-gray-900 dark:text-white">{countByType(user.cards)}</div>
                        <ul className="text-gray-500 dark:text-gray-400">
                          {user.cards.map((card, i) => (
                            <li key={i}>{card.name ?? `${card.bank ?? 'Other'} (${typeLabel(card.type)})`}</li>
                          ))}
                        </ul>
                      </>
                    )}
                  </td>
                  <td className="px-4 py-3 whitespace-nowrap">
                    {formatDate(user.last_active)}
                    {user.connector_last_used && (
                      <div className="text-xs text-gray-500 dark:text-gray-400">
                        Claude: {formatDate(user.connector_last_used)}
                      </div>
                    )}
                  </td>
                  <td className="px-4 py-3 whitespace-nowrap">{formatDate(user.joined_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
    </div>
  );
}
