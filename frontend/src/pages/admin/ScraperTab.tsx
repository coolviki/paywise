import React, { useState, useEffect } from 'react';
import { Bot, Play, RefreshCw, CheckCircle, XCircle, AlertCircle, Clock, Copy, Trash2, Merge } from 'lucide-react';
import { Button } from '../../components/common/Button';
import { Card } from '../../components/common/Card';
import { ScraperStatus, DuplicateCardsResponse, ScraperRunDetail } from '../../types';
import * as adminService from '../../services/adminService';

export function ScraperTab() {
  const [status, setStatus] = useState<ScraperStatus | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [runningBank, setRunningBank] = useState<string | null>(null);
  const [duplicates, setDuplicates] = useState<DuplicateCardsResponse | null>(null);
  const [isLoadingDuplicates, setIsLoadingDuplicates] = useState(false);
  const [isDeduping, setIsDeduping] = useState(false);

  useEffect(() => {
    loadStatus();
    // Poll status every 3 seconds while scraper is running
    const interval = setInterval(() => {
      if (status?.is_running) {
        loadStatus();
      }
    }, 3000);
    return () => clearInterval(interval);
  }, [status?.is_running]);

  const loadStatus = async () => {
    try {
      const data = await adminService.getScraperStatus();
      setStatus(data);
    } catch (err) {
      console.error('Failed to load scraper status:', err);
    } finally {
      setIsLoading(false);
    }
  };

  const handleRunScraper = async (bank?: string) => {
    try {
      setRunningBank(bank || 'all');
      await adminService.runScraper(bank);
      // Start polling for status
      setTimeout(loadStatus, 1000);
    } catch (err: any) {
      alert(err.response?.data?.detail || 'Failed to start scraper');
    } finally {
      setRunningBank(null);
    }
  };

  const loadDuplicates = async () => {
    setIsLoadingDuplicates(true);
    try {
      const data = await adminService.findDuplicateCards();
      setDuplicates(data);
    } catch (err) {
      console.error('Failed to load duplicates:', err);
    } finally {
      setIsLoadingDuplicates(false);
    }
  };

  const handleAutoDedupe = async () => {
    if (!confirm('This will automatically merge duplicate cards, keeping the shorter-named version. Continue?')) {
      return;
    }
    setIsDeduping(true);
    try {
      const result = await adminService.autoDedupeCards();
      alert(`Auto-deduplication complete: ${result.cards_merged} cards merged`);
      loadDuplicates();
    } catch (err: any) {
      alert(err.response?.data?.detail || 'Failed to dedupe cards');
    } finally {
      setIsDeduping(false);
    }
  };

  const handleMergeGroup = async (keepCardId: string, duplicateIds: string[]) => {
    try {
      await adminService.mergeCards(keepCardId, duplicateIds);
      alert('Cards merged successfully');
      loadDuplicates();
    } catch (err: any) {
      alert(err.response?.data?.detail || 'Failed to merge cards');
    }
  };

  const formatDate = (dateStr?: string) => {
    if (!dateStr) return 'Never';
    return new Date(dateStr).toLocaleString();
  };

  const getStatusIcon = (result?: string) => {
    switch (result) {
      case 'success':
        return <CheckCircle className="w-5 h-5 text-green-500" />;
      case 'partial':
        return <AlertCircle className="w-5 h-5 text-yellow-500" />;
      case 'failed':
        return <XCircle className="w-5 h-5 text-red-500" />;
      default:
        return <Clock className="w-5 h-5 text-gray-400" />;
    }
  };

  if (isLoading) {
    return <div className="text-center py-8 text-gray-500">Loading scraper status...</div>;
  }

  return (
    <div className="space-y-6">
      {/* Status Card */}
      <Card className="p-6">
        <div className="flex items-center justify-between mb-6">
          <div className="flex items-center gap-3">
            <Bot className="w-8 h-8 text-primary-600" />
            <div>
              <h2 className="text-lg font-semibold text-gray-900 dark:text-white">
                Web Scraper
              </h2>
              <p className="text-sm text-gray-500 dark:text-gray-400">
                Fetch card benefits from bank websites
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            {status?.is_running ? (
              <span className="flex items-center gap-2 px-3 py-1 bg-blue-100 dark:bg-blue-900 text-blue-700 dark:text-blue-300 rounded-full text-sm">
                <RefreshCw className="w-4 h-4 animate-spin" />
                Running {status.current_bank?.toUpperCase() || ''}...
              </span>
            ) : (
              <span className="flex items-center gap-2 px-3 py-1 bg-gray-100 dark:bg-gray-700 text-gray-600 dark:text-gray-300 rounded-full text-sm">
                {getStatusIcon(status?.last_result)}
                {status?.last_result ? status.last_result.charAt(0).toUpperCase() + status.last_result.slice(1) : 'Idle'}
              </span>
            )}
          </div>
        </div>

        {/* Last Run Info */}
        <div className="grid grid-cols-3 md:grid-cols-6 gap-4 mb-6 p-4 bg-gray-50 dark:bg-gray-800 rounded-lg">
          <div>
            <p className="text-sm text-gray-500 dark:text-gray-400">Last Run</p>
            <p className="font-medium text-gray-900 dark:text-white text-sm">
              {formatDate(status?.last_run)}
            </p>
          </div>
          <div>
            <p className="text-sm text-gray-500 dark:text-gray-400">Benefits</p>
            <p className="font-medium text-gray-900 dark:text-white">
              {status?.benefits_found || 0}
            </p>
          </div>
          <div>
            <p className="text-sm text-gray-500 dark:text-gray-400">Campaigns</p>
            <p className="font-medium text-blue-600 dark:text-blue-400">
              {status?.campaigns_found || 0}
            </p>
          </div>
          <div>
            <p className="text-sm text-gray-500 dark:text-gray-400">Pending Benefits</p>
            <p className="font-medium text-green-600 dark:text-green-400">
              {status?.pending_created || 0}
            </p>
          </div>
          <div>
            <p className="text-sm text-gray-500 dark:text-gray-400">Pending Campaigns</p>
            <p className="font-medium text-orange-600 dark:text-orange-400">
              {status?.pending_campaigns_created || 0}
            </p>
          </div>
          <div>
            <p className="text-sm text-gray-500 dark:text-gray-400">New Brands/Cards</p>
            <p className="font-medium text-purple-600 dark:text-purple-400">
              {status?.brands_created || 0} / {status?.cards_created || 0}
            </p>
          </div>
        </div>

        {/* Errors */}
        {status?.errors && status.errors.length > 0 && (
          <div className="mb-6 p-4 bg-red-50 dark:bg-red-900/20 rounded-lg">
            <h3 className="text-sm font-medium text-red-800 dark:text-red-300 mb-2">
              Errors ({status.errors.length})
            </h3>
            <ul className="text-sm text-red-600 dark:text-red-400 space-y-1">
              {status.errors.map((error, i) => (
                <li key={i}>{error}</li>
              ))}
            </ul>
          </div>
        )}

        {/* Action Buttons */}
        <div className="flex flex-wrap gap-3">
          <Button
            onClick={() => handleRunScraper()}
            disabled={status?.is_running || runningBank !== null}
            leftIcon={<Play className="w-4 h-4" />}
          >
            {runningBank === 'all' ? 'Starting...' : 'Scrape All Banks'}
          </Button>
          <Button
            variant="outline"
            onClick={() => handleRunScraper('hdfc')}
            disabled={status?.is_running || runningBank !== null}
          >
            {runningBank === 'hdfc' ? 'Starting...' : 'HDFC'}
          </Button>
          <Button
            variant="outline"
            onClick={() => handleRunScraper('icici')}
            disabled={status?.is_running || runningBank !== null}
          >
            {runningBank === 'icici' ? 'Starting...' : 'ICICI'}
          </Button>
          <Button
            variant="outline"
            onClick={() => handleRunScraper('sbi')}
            disabled={status?.is_running || runningBank !== null}
          >
            {runningBank === 'sbi' ? 'Starting...' : 'SBI'}
          </Button>
          <Button
            variant="outline"
            onClick={() => handleRunScraper('axis')}
            disabled={status?.is_running || runningBank !== null}
          >
            {runningBank === 'axis' ? 'Starting...' : 'Axis'}
          </Button>
          <Button
            variant="outline"
            onClick={() => handleRunScraper('kotak')}
            disabled={status?.is_running || runningBank !== null}
          >
            {runningBank === 'kotak' ? 'Starting...' : 'Kotak'}
          </Button>
          <Button
            variant="outline"
            onClick={() => handleRunScraper('idfc')}
            disabled={status?.is_running || runningBank !== null}
          >
            {runningBank === 'idfc' ? 'Starting...' : 'IDFC'}
          </Button>
          <Button
            variant="outline"
            onClick={() => handleRunScraper('amex')}
            disabled={status?.is_running || runningBank !== null}
          >
            {runningBank === 'amex' ? 'Starting...' : 'Amex'}
          </Button>
          <Button
            variant="outline"
            onClick={() => handleRunScraper('rbl')}
            disabled={status?.is_running || runningBank !== null}
          >
            {runningBank === 'rbl' ? 'Starting...' : 'RBL'}
          </Button>
          <Button
            variant="outline"
            onClick={() => handleRunScraper('indusind')}
            disabled={status?.is_running || runningBank !== null}
          >
            {runningBank === 'indusind' ? 'Starting...' : 'IndusInd'}
          </Button>
          <Button
            variant="outline"
            onClick={() => handleRunScraper('yes')}
            disabled={status?.is_running || runningBank !== null}
          >
            {runningBank === 'yes' ? 'Starting...' : 'Yes Bank'}
          </Button>
          <Button
            variant="outline"
            onClick={() => handleRunScraper('au')}
            disabled={status?.is_running || runningBank !== null}
          >
            {runningBank === 'au' ? 'Starting...' : 'AU Bank'}
          </Button>
          <Button
            variant="outline"
            onClick={() => handleRunScraper('federal')}
            disabled={status?.is_running || runningBank !== null}
          >
            {runningBank === 'federal' ? 'Starting...' : 'Federal'}
          </Button>
          <Button
            variant="outline"
            onClick={() => handleRunScraper('bob')}
            disabled={status?.is_running || runningBank !== null}
          >
            {runningBank === 'bob' ? 'Starting...' : 'BOB'}
          </Button>
          <Button
            variant="outline"
            onClick={() => handleRunScraper('sc')}
            disabled={status?.is_running || runningBank !== null}
          >
            {runningBank === 'sc' ? 'Starting...' : 'StanChart'}
          </Button>
          <Button
            variant="outline"
            onClick={() => handleRunScraper('hsbc')}
            disabled={status?.is_running || runningBank !== null}
          >
            {runningBank === 'hsbc' ? 'Starting...' : 'HSBC'}
          </Button>
          <Button
            variant="ghost"
            onClick={loadStatus}
            leftIcon={<RefreshCw className="w-4 h-4" />}
          >
            Refresh Status
          </Button>
        </div>
      </Card>

      {status?.latest_run && <LatestRun run={status.latest_run} />}

      {/* Bank Cards */}
      <div className="grid gap-4 md:grid-cols-3 lg:grid-cols-4">
        <BankCard
          name="HDFC Bank"
          logo="https://upload.wikimedia.org/wikipedia/commons/2/28/HDFC_Bank_Logo.svg"
          description="Infinia, Regalia, Diners Club, Tata Neu, Swiggy"
          cardsTracked={18}
        />
        <BankCard
          name="ICICI Bank"
          logo="https://upload.wikimedia.org/wikipedia/commons/1/12/ICICI_Bank_Logo.svg"
          description="Amazon Pay, Emeralde, Sapphiro, MakeMyTrip"
          cardsTracked={12}
        />
        <BankCard
          name="SBI Card"
          logo="https://upload.wikimedia.org/wikipedia/commons/c/cc/SBI_Card_Logo.svg"
          description="ELITE, SimplyCLICK, Ola Money, BPCL"
          cardsTracked={15}
        />
        <BankCard
          name="Axis Bank"
          logo="https://upload.wikimedia.org/wikipedia/commons/1/1a/Axis_Bank_logo.svg"
          description="Magnus, Flipkart, Ace, Airtel, Vistara"
          cardsTracked={13}
        />
        <BankCard
          name="Kotak Mahindra"
          logo="https://upload.wikimedia.org/wikipedia/commons/5/5a/Kotak_Mahindra_Bank_logo.svg"
          description="Privy League, White Reserve, PVR, IndiGo"
          cardsTracked={9}
        />
        <BankCard
          name="IDFC First"
          logo="https://upload.wikimedia.org/wikipedia/commons/a/a1/IDFC_First_Bank_logo.svg"
          description="FIRST Wealth, Select, WOW, SWYP"
          cardsTracked={8}
        />
        <BankCard
          name="American Express"
          logo="https://upload.wikimedia.org/wikipedia/commons/f/fa/American_Express_logo_%282018%29.svg"
          description="Platinum, Gold, SmartEarn, Membership Rewards"
          cardsTracked={7}
        />
        <BankCard
          name="RBL Bank"
          logo="https://upload.wikimedia.org/wikipedia/commons/5/5a/RBL_Bank_Logo.svg"
          description="World Safari, Zomato Edition, ShopRite, Popcorn"
          cardsTracked={9}
        />
        <BankCard
          name="IndusInd Bank"
          logo="https://upload.wikimedia.org/wikipedia/commons/5/5b/IndusInd_Bank_logo.svg"
          description="Pioneer Heritage, Legend, InterMiles, British Airways"
          cardsTracked={9}
        />
        <BankCard
          name="Yes Bank"
          logo="https://upload.wikimedia.org/wikipedia/commons/8/8f/Yes_Bank_Logo.svg"
          description="YES FIRST Exclusive, Preferred, PREMIA, Marquee"
          cardsTracked={6}
        />
        <BankCard
          name="AU Small Finance"
          logo="https://upload.wikimedia.org/wikipedia/commons/0/0a/AU_Small_Finance_Bank_logo.svg"
          description="LIT, Altura, Vetta, Zenith (customizable rewards)"
          cardsTracked={6}
        />
        <BankCard
          name="Federal Bank"
          logo="https://upload.wikimedia.org/wikipedia/commons/7/7e/Federal_Bank_logo.svg"
          description="Celesta, Imperio, Signet, Aster"
          cardsTracked={5}
        />
        <BankCard
          name="Bank of Baroda"
          logo="https://upload.wikimedia.org/wikipedia/commons/0/0b/Bank_of_Baroda_logo.svg"
          description="Eterna, Premier, Prime, Select"
          cardsTracked={5}
        />
        <BankCard
          name="Standard Chartered"
          logo="https://upload.wikimedia.org/wikipedia/commons/a/ab/Standard_Chartered.svg"
          description="Ultimate, DigiSmart, EaseMyTrip, Platinum"
          cardsTracked={5}
        />
        <BankCard
          name="HSBC"
          logo="https://upload.wikimedia.org/wikipedia/commons/a/aa/HSBC_logo.svg"
          description="Cashback, Smart Value, TravelOne, Live+"
          cardsTracked={6}
        />
      </div>

      {/* How It Works */}
      <Card className="p-6">
        <h3 className="text-lg font-semibold text-gray-900 dark:text-white mb-4">
          How It Works
        </h3>
        <ol className="space-y-3 text-sm text-gray-600 dark:text-gray-300">
          <li className="flex items-start gap-3">
            <span className="flex-shrink-0 w-6 h-6 flex items-center justify-center bg-primary-100 dark:bg-primary-900 text-primary-600 dark:text-primary-400 rounded-full text-xs font-medium">
              1
            </span>
            <span>
              <strong>Scrape:</strong> The scraper visits bank websites and extracts card benefit
              information (cashback rates, partner brands, campaigns, etc.)
            </span>
          </li>
          <li className="flex items-start gap-3">
            <span className="flex-shrink-0 w-6 h-6 flex items-center justify-center bg-primary-100 dark:bg-primary-900 text-primary-600 dark:text-primary-400 rounded-full text-xs font-medium">
              2
            </span>
            <span>
              <strong>Match:</strong> Scraped data is matched to existing cards and brands in the
              database using fuzzy matching
            </span>
          </li>
          <li className="flex items-start gap-3">
            <span className="flex-shrink-0 w-6 h-6 flex items-center justify-center bg-primary-100 dark:bg-primary-900 text-primary-600 dark:text-primary-400 rounded-full text-xs font-medium">
              3
            </span>
            <span>
              <strong>Review:</strong> New and updated benefits are added to the Pending tab for
              your review before going live
            </span>
          </li>
          <li className="flex items-start gap-3">
            <span className="flex-shrink-0 w-6 h-6 flex items-center justify-center bg-primary-100 dark:bg-primary-900 text-primary-600 dark:text-primary-400 rounded-full text-xs font-medium">
              4
            </span>
            <span>
              <strong>Approve:</strong> Approve individual changes or bulk approve all pending
              changes to update the production database
            </span>
          </li>
        </ol>
      </Card>

      {/* Duplicate Cards Cleanup */}
      <Card className="p-6">
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-3">
            <Copy className="w-6 h-6 text-yellow-600" />
            <div>
              <h3 className="text-lg font-semibold text-gray-900 dark:text-white">
                Duplicate Cards
              </h3>
              <p className="text-sm text-gray-500 dark:text-gray-400">
                Find and merge duplicate cards (e.g., "ICICI Coral" vs "ICICI Coral Credit Card")
              </p>
            </div>
          </div>
          <div className="flex gap-2">
            <Button
              variant="outline"
              onClick={loadDuplicates}
              disabled={isLoadingDuplicates}
              leftIcon={<RefreshCw className={`w-4 h-4 ${isLoadingDuplicates ? 'animate-spin' : ''}`} />}
            >
              {isLoadingDuplicates ? 'Scanning...' : 'Find Duplicates'}
            </Button>
            {duplicates && duplicates.total_groups > 0 && (
              <Button
                variant="primary"
                onClick={handleAutoDedupe}
                disabled={isDeduping}
                leftIcon={<Merge className="w-4 h-4" />}
              >
                {isDeduping ? 'Merging...' : 'Auto-Merge All'}
              </Button>
            )}
          </div>
        </div>

        {duplicates && (
          <div className="space-y-4">
            {duplicates.total_groups === 0 ? (
              <div className="text-center py-8 text-green-600 dark:text-green-400">
                <CheckCircle className="w-12 h-12 mx-auto mb-2" />
                <p>No duplicate cards found!</p>
              </div>
            ) : (
              <>
                <div className="p-3 bg-yellow-50 dark:bg-yellow-900/20 rounded-lg text-sm text-yellow-800 dark:text-yellow-200">
                  Found {duplicates.total_groups} duplicate groups with {duplicates.total_duplicates} total cards
                </div>
                <div className="space-y-3 max-h-96 overflow-y-auto">
                  {duplicates.duplicate_groups.map((group, idx) => (
                    <div key={idx} className="border dark:border-gray-700 rounded-lg p-4">
                      <div className="flex items-center justify-between mb-3">
                        <span className="text-sm font-medium text-gray-700 dark:text-gray-300">
                          {group.bank_code.toUpperCase()}: "{group.normalized_name}"
                        </span>
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => {
                            const keepCard = group.cards.reduce((a, b) =>
                              a.name.length <= b.name.length ? a : b
                            );
                            const duplicateIds = group.cards
                              .filter(c => c.id !== keepCard.id)
                              .map(c => c.id);
                            handleMergeGroup(keepCard.id, duplicateIds);
                          }}
                          leftIcon={<Merge className="w-3 h-3" />}
                        >
                          Merge
                        </Button>
                      </div>
                      <div className="space-y-2">
                        {group.cards.map((card, cardIdx) => (
                          <div
                            key={card.id}
                            className={`flex items-center justify-between p-2 rounded ${
                              cardIdx === 0
                                ? 'bg-green-50 dark:bg-green-900/20 border border-green-200 dark:border-green-800'
                                : 'bg-gray-50 dark:bg-gray-800'
                            }`}
                          >
                            <div>
                              <span className="text-sm font-medium text-gray-900 dark:text-white">
                                {card.name}
                              </span>
                              {cardIdx === 0 && (
                                <span className="ml-2 text-xs text-green-600 dark:text-green-400">
                                  (will keep)
                                </span>
                              )}
                            </div>
                            <div className="text-xs text-gray-500 dark:text-gray-400">
                              {card.card_type} · {card.card_network || 'N/A'}
                              {card.annual_fee !== null && ` · ₹${card.annual_fee}`}
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              </>
            )}
          </div>
        )}
      </Card>
    </div>
  );
}

function BankCard({
  name,
  logo,
  description,
  cardsTracked,
}: {
  name: string;
  logo: string;
  description: string;
  cardsTracked: number;
}) {
  return (
    <Card className="p-4">
      <div className="flex items-center gap-3 mb-3">
        <img
          src={logo}
          alt={name}
          className="w-10 h-10 object-contain"
          onError={(e) => {
            (e.target as HTMLImageElement).style.display = 'none';
          }}
        />
        <div>
          <h3 className="font-semibold text-gray-900 dark:text-white">{name}</h3>
          <p className="text-xs text-gray-500 dark:text-gray-400">{cardsTracked} cards tracked</p>
        </div>
      </div>
      <p className="text-sm text-gray-600 dark:text-gray-300">{description}</p>
    </Card>
  );
}

const OUTCOME_STYLE: Record<string, string> = {
  ok: 'bg-green-100 text-green-800 dark:bg-green-900/40 dark:text-green-300',
  not_found: 'bg-red-100 text-red-800 dark:bg-red-900/40 dark:text-red-300',
  blocked: 'bg-red-100 text-red-800 dark:bg-red-900/40 dark:text-red-300',
  robots_disallowed: 'bg-amber-100 text-amber-900 dark:bg-amber-900/40 dark:text-amber-200',
  error: 'bg-red-100 text-red-800 dark:bg-red-900/40 dark:text-red-300',
  timeout: 'bg-red-100 text-red-800 dark:bg-red-900/40 dark:text-red-300',
};

function LatestRun({ run }: { run: ScraperRunDetail }) {
  // Banks we could read first, then the ones to check by hand; alphabetical within each
  const banks = Object.entries(run.banks).sort(
    ([, a], [, b]) => Number(!!a.check_by_hand) - Number(!!b.check_by_hand) || a.bank.localeCompare(b.bank),
  );
  const byHand = banks.filter(([, b]) => b.check_by_hand);
  return (
    <Card className="p-6 space-y-4">
      <div>
        <h2 className="text-lg font-semibold text-gray-900 dark:text-white">Latest run by bank</h2>
        <p className="text-sm text-gray-500 dark:text-gray-400">
          {run.status} · started {new Date(run.started_at).toLocaleString()}. Card pages are found in each bank's
          sitemap; changed pages are read by AI, and only benefits quoted word for word from the page are queued.
        </p>
      </div>

      {byHand.length > 0 && (
        <div className="p-4 bg-amber-50 dark:bg-amber-900/20 rounded-lg">
          <h3 className="text-sm font-medium text-amber-900 dark:text-amber-200 mb-2">
            Check these banks by hand ({byHand.length})
          </h3>
          <ul className="text-sm text-amber-900 dark:text-amber-200 space-y-1">
            {byHand.map(([code, b]) => <li key={code}><b>{b.bank}:</b> {b.check_by_hand}</li>)}
          </ul>
        </div>
      )}

      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="text-left text-xs text-gray-500 dark:text-gray-400">
            <tr>
              <th className="py-2 pr-3 font-medium">Bank</th>
              <th className="py-2 px-2 font-medium">Pages found</th>
              <th className="py-2 px-2 font-medium">Read OK</th>
              <th className="py-2 px-2 font-medium">404 / blocked / failed</th>
              <th className="py-2 px-2 font-medium">Unchanged</th>
              <th className="py-2 px-2 font-medium">Proposed / rejected</th>
              <th className="py-2 px-2 font-medium">Cards with no page</th>
            </tr>
          </thead>
          <tbody>
            {banks.map(([code, b]) => (
              <tr key={code} className="border-t border-gray-100 dark:border-gray-700 text-gray-800 dark:text-gray-200">
                <td className="py-2 pr-3 font-medium">{b.bank}</td>
                <td className="py-2 px-2">{b.check_by_hand && b.product_pages === undefined ? '—' : b.product_pages ?? 0}</td>
                <td className="py-2 px-2">{b.ok} / {b.pages}</td>
                <td className="py-2 px-2">{b.not_found} / {b.blocked} / {b.failed}</td>
                <td className="py-2 px-2">{b.unchanged}</td>
                <td className="py-2 px-2">{b.proposed} / {b.rejected}</td>
                <td className="py-2 px-2" title={b.cards_without_page.join(', ')}>{b.cards_without_page.length}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {banks.filter(([, b]) => b.pages > 0).map(([code, b]) => (
        <details key={code} className="border border-gray-100 dark:border-gray-700 rounded-lg">
          <summary className="cursor-pointer px-4 py-2 text-sm font-medium text-gray-900 dark:text-white">
            {b.bank}: {b.pages} pages
          </summary>
          <ul className="px-4 pb-3 space-y-2">
            {run.pages.filter((p) => p.bank === code).map((p) => (
              <li key={p.url} className="text-sm">
                <div className="flex flex-wrap items-center gap-2">
                  <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${OUTCOME_STYLE[p.outcome] ?? ''}`}>
                    {p.outcome}{p.http_status ? ` ${p.http_status}` : ''}
                  </span>
                  <span className="font-medium text-gray-900 dark:text-white">{p.card_name}</span>
                  {p.changed === false && <span className="text-xs text-gray-500">unchanged</span>}
                  {!!p.proposed && <span className="text-xs text-green-700">{p.proposed} proposed</span>}
                  {!!p.rejected && <span className="text-xs text-red-700">{p.rejected} rejected</span>}
                </div>
                <a href={p.url} target="_blank" rel="noreferrer" className="text-xs text-primary-600 break-all">{p.url}</a>
                {p.error && <p className="text-xs text-gray-600 dark:text-gray-400">{p.error}</p>}
              </li>
            ))}
          </ul>
        </details>
      ))}
    </Card>
  );
}
