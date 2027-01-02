export interface User {
  id: string;
  email: string;
  name: string;
  profile_picture?: string;
  auth_provider: string;
  created_at: string;
  last_login?: string;
  is_admin?: boolean;
}

export interface Bank {
  id: string;
  name: string;
  code: string;
  logo_url?: string;
  is_active: boolean;
}

export interface Card {
  id: string;
  bank_id: string;
  name: string;
  card_type: 'credit' | 'debit';
  card_network?: 'visa' | 'mastercard' | 'rupay' | 'amex' | 'diners';
  annual_fee?: number;
  reward_type?: 'cashback' | 'points' | 'miles';
  base_reward_rate?: number;
  is_active: boolean;
  bank?: Bank;
}

export interface PaymentMethod {
  id: string;
  user_id: string;
  bank_id?: string;
  card_id?: string;
  payment_type: 'credit_card' | 'debit_card' | 'upi' | 'wallet';
  last_four_digits?: string;
  nickname?: string;
  is_active: boolean;
  created_at: string;
  bank?: Bank;
  card?: Card;
}

export interface MerchantLocation {
  id: string;
  address?: string;
  city?: string;
  distance_km?: number;
  has_offer: boolean;
}

export interface Merchant {
  id: string;
  name: string;
  category?: string;
  logo_url?: string;
  is_chain: boolean;
  locations: MerchantLocation[];
  offer_count: number;
}

export interface Offer {
  id: string;
  card_id?: string;
  card_name?: string;
  bank_name?: string;
  title: string;
  description?: string;
  discount_type: 'percentage' | 'flat' | 'cashback' | 'points';
  discount_value: number;
  min_transaction?: number;
  max_discount?: number;
  valid_until?: string;
}

export interface CardRecommendation {
  card_id: string;
  card_name: string;
  bank_name: string;
  estimated_savings: string;
  reason: string;
  offers: string[];  // List of offer descriptions from LLM
  source_url?: string;  // Link to bank's T&C page
}

export interface Recommendation {
  place_name: string;
  place_category?: string;
  best_option: CardRecommendation;
  alternatives: CardRecommendation[];
  ai_insight?: string;
}

export interface AuthState {
  user: User | null;
  token: string | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  error: string | null;
}

export interface CardsState {
  banks: Bank[];
  paymentMethods: PaymentMethod[];
  isLoading: boolean;
  error: string | null;
}

// Admin Types
export interface BrandKeyword {
  id: string;
  keyword: string;
  created_at: string;
}

export interface Brand {
  id: string;
  name: string;
  code: string;
  description?: string;
  is_active: boolean;
  created_at: string;
  keywords: BrandKeyword[];
}

export interface BrandListItem {
  id: string;
  name: string;
  code: string;
  description?: string;
  is_active: boolean;
  keyword_count: number;
}

export interface EcosystemBenefit {
  id: string;
  card_id: string;
  card_name: string;
  bank_name: string;
  brand_id: string;
  brand_name: string;
  benefit_rate: number;
  benefit_type: string;
  description?: string;
  is_active: boolean;
  created_at: string;
}

export interface CardSimple {
  id: string;
  name: string;
  bank_name: string;
}

export interface BankSimple {
  id: string;
  name: string;
  code: string;
}

export interface CardFull {
  id: string;
  bank_id: string;
  bank_name: string;
  name: string;
  card_type: string;
  card_network?: string;
  annual_fee?: number;
  reward_type?: string;
  base_reward_rate?: number;
  terms_url?: string;
  is_active: boolean;
  created_at?: string;
}

// Scraper Types
export interface PendingChange {
  id: string;
  card_id?: string;
  card_name?: string;
  brand_id?: string;
  brand_name?: string;
  benefit_rate?: number;
  benefit_type?: string;
  description?: string;
  source_url?: string;
  change_type: 'new' | 'update' | 'delete';
  old_values?: {
    benefit_rate?: number;
    benefit_type?: string;
    description?: string;
  };
  status: 'pending' | 'approved' | 'rejected';
  scraped_at: string;
  reviewed_at?: string;
}

export interface ScraperStatus {
  is_running: boolean;
  current_bank?: string;
  last_run?: string;
  last_result?: 'success' | 'partial' | 'failed';
  benefits_found: number;
  campaigns_found: number;
  pending_created: number;
  pending_campaigns_created: number;
  brands_created: number;
  cards_created: number;
  errors: string[];
  latest_run?: ScraperRunDetail | null;
}

export interface ScraperBankSummary {
  bank: string;
  product_pages?: number;
  pages: number;
  ok: number;
  not_found: number;
  blocked: number;
  failed: number;
  unchanged: number;
  proposed: number;
  rejected: number;
  cards_without_page: string[];
  check_by_hand: string | null;
}

export interface ScraperPageDetail {
  bank: string;
  card_name: string | null;
  url: string;
  outcome: 'ok' | 'not_found' | 'blocked' | 'robots_disallowed' | 'error' | 'timeout';
  http_status: number | null;
  changed: boolean | null;
  proposed: number | null;
  rejected: number | null;
  error: string | null;
}

export interface ScraperRunDetail {
  id: string;
  status: 'running' | 'completed' | 'failed';
  bank: string | null;
  started_at: string;
  finished_at: string | null;
  banks: Record<string, ScraperBankSummary>;
  pages: ScraperPageDetail[];
}

export interface DuplicateCardGroup {
  normalized_name: string;
  bank_code: string;
  cards: {
    id: string;
    name: string;
    bank_name: string;
    card_type: string;
    card_network?: string;
    annual_fee?: number;
    is_active: boolean;
  }[];
}

export interface DuplicateCardsResponse {
  duplicate_groups: DuplicateCardGroup[];
  total_groups: number;
  total_duplicates: number;
}

export interface PendingBrand {
  id: string;
  name: string;
  code: string;
  description?: string;
  keywords: string[];
  source_url?: string;
  source_bank?: string;
  status: 'pending' | 'approved' | 'rejected';
  scraped_at: string;
  reviewed_at?: string;
}

export interface PendingCard {
  id: string;
  bank_id: string;
  bank_name: string;
  existing_card_id?: string;
  name: string;
  card_type: string;
  card_network?: string;
  annual_fee?: number;
  reward_type?: string;
  base_reward_rate?: number;
  terms_url?: string;
  change_type: 'new' | 'update';
  old_values?: Record<string, any>;
  source_url?: string;
  source_bank?: string;
  status: 'pending' | 'approved' | 'rejected';
  scraped_at: string;
  reviewed_at?: string;
}

// Campaign Types
export interface Campaign {
  id: string;
  card_id: string;
  card_name: string;
  bank_name: string;
  brand_id: string;
  brand_name: string;
  benefit_rate: number;
  benefit_type: string;
  description?: string;
  terms_url?: string;
  start_date: string;
  end_date: string;
  is_active: boolean;
  is_currently_active: boolean;
  created_at?: string;
}

export interface PendingCampaign {
  id: string;
  card_id: string;
  card_name: string;
  brand_id: string;
  brand_name: string;
  benefit_rate: number;
  benefit_type: string;
  description?: string;
  terms_url?: string;
  start_date: string;
  end_date: string;
  source_url?: string;
  change_type: 'new' | 'update' | 'delete';
  existing_campaign_id?: string;
  status: 'pending' | 'approved' | 'rejected';
  scraped_at: string;
  reviewed_at?: string;
}

// Restaurant Offers Types (from Swiggy Dineout, Zomato Pay, EazyDiner, etc.)
export type RestaurantOfferPlatform =
  | 'swiggy_dineout'
  | 'zomato_pay'
  | 'eazydiner'
  | 'district'
  | 'unknown';

export interface RestaurantOffer {
  platform: RestaurantOfferPlatform;
  platform_display_name: string;
  offer_type: 'pre-booked' | 'walk-in' | 'bank_offer' | 'coupon' | 'general';
  discount_text: string;
  discount_percentage?: number;
  max_discount?: number;
  min_order?: number;
  bank_name?: string;
  card_type?: string;
  conditions?: string;
  coupon_code?: string;
  valid_days?: string;
  source_url?: string;
  platform_url?: string;  // Link to restaurant on platform
  app_link?: string;      // Deep link to app
}

export interface RestaurantOffersState {
  offers: RestaurantOffer[];
  isLoading: boolean;
  isStreaming: boolean;
  summary?: string;
  error?: string;
}

// Claude connector (MCP) personal API keys
export interface McpKey {
  id: string;
  name: string;
  key_prefix: string;
  created_at: string;
  last_used_at?: string | null;
}

export interface McpKeyCreated extends McpKey {
  api_key: string; // shown only once
}

// Lounge access
export type LoungeStatus = 'eligible' | 'conditional' | 'unknown' | 'not_offered';
export type LoungeScope = 'domestic_airport' | 'international_airport' | 'railway';

export interface LoungeSpend {
  amount: number;
  window_start: string | null;
  window_end: string | null;
  excludes: string[];
  text: string;
}

export interface LoungeAccessItem {
  scope: LoungeScope;
  scope_label: string;
  status: LoungeStatus;
  program: string | null;
  program_name: string | null;
  access_method: string | null;
  how_to_use: string[];
  visits: number | null;
  period: string | null;
  visits_label: string | null;
  guest_visits: number | null;
  guest_note: string | null;
  notes: string | null;
  confidence: string;
  effective_from: string | null;
  verified_at: string | null;
  source_url: string;
  spend?: LoungeSpend;
}

export interface LoungeCardResult {
  card_id: string;
  card_name: string;
  bank: string | null;
  network: string | null;
  checked: boolean;
  status: LoungeStatus;
  headline: string;
  access: LoungeAccessItem[];
  warnings: string[];
}

export interface LoungeMyCards {
  as_of: string;
  travel_date: string;
  summary: Record<LoungeStatus, number>;
  cards: LoungeCardResult[];
}

export interface LoungeProgram {
  id: string;
  code: string;
  name: string;
  access_method: string;
  how_to_use: string | null;
  lounge_finder_url: string | null;
  is_active: boolean;
}

export interface LoungeRule {
  id: string;
  card_id: string;
  program_id: string | null;
  scope: LoungeScope;
  visits: number | null;
  period: string | null;
  spend_condition: { amount: number; window: string; months?: number; offset_day?: number; excludes?: string[] } | null;
  unlock_model: string;
  guest_visits: number | null;
  guest_note: string | null;
  lounge_set: string | null;
  effective_from: string | null;
  effective_to: string | null;
  status: 'active' | 'superseded' | 'retired';
  confidence: string;
  needs_check: boolean;
  source_url: string;
  source_excerpt: string;
  verified_at: string | null;
  review_due: string | null;
  notes: string | null;
  seed_key: string | null;
}

export interface LoungeCoverageItem {
  card_id: string;
  card_name: string;
  bank: string | null;
  network: string | null;
  holders: number;
  rules: number;
  state: 'checked' | 'needs_check' | 'conflicting' | 'review_overdue' | 'not_checked';
  review_due: string | null;
}

export interface AirportSummary {
  iata: string;
  name: string;
  city: string;
  lat: number;
  lng: number;
  distance_km?: number;
  at_airport?: boolean;
}

export type LoungeMatch = 'confirmed' | 'not_confirmed' | 'unknown';

export interface CardAtLounge {
  card_id: string;
  card_name: string;
  bank: string | null;
  status: LoungeStatus;
  match: LoungeMatch;
  headline: string;
  visits_label: string | null;
  how_to_use: string[];
  program_name: string | null;
  spend_text: string | null;
  accepted_via: { source_url: string; excerpt: string; notes: string | null; confidence: string } | null;
  last_visit: LoungeVisitSummary | null;
  warnings: string[];
}

export type LoungeVisitOutcome = 'let_in_free' | 'refused' | 'charged';

export interface LoungeVisitSummary {
  outcome: LoungeVisitOutcome;
  visited_on: string;
  notes: string | null;
  text: string;
}

export interface DirectoryLounge {
  id: string;
  key: string;
  terminal: string;
  side: 'domestic' | 'international';
  name: string;
  operator: string | null;
  status: string;
}

export interface DirectoryAirport {
  iata: string;
  name: string;
  city: string;
  lounges: DirectoryLounge[];
}

export interface LoungeVisit {
  id: string;
  outcome: LoungeVisitOutcome;
  outcome_label: string;
  visited_on: string;
  notes: string | null;
  created_at: string | null;
  card_id: string;
  card_name: string | null;
  lounge: DirectoryLounge;
  airport: { iata: string; city: string };
  rule_hint?: string | null;
}

export interface AirportLounge {
  id: string;
  key: string;
  name: string;
  terminal: string;
  side: 'domestic' | 'international';
  operator: string | null;
  cards: CardAtLounge[];
  counts: Record<LoungeMatch, number>;
  cards_without_access: number;
  my_reports: LoungeReport[];
}

export interface SavedCard {
  card_id: string;
  card_name: string;
}

// The user's own "Did your card work here?" report
export interface LoungeReport {
  id: string;
  card_id: string;
  card_name: string;
  outcome: LoungeVisitOutcome;
  outcome_label: string;
  visited_on: string;
  notes: string | null;
  status: 'pending' | 'approved' | 'rejected';
}

export interface PendingLoungeReport extends LoungeReport {
  revision: number;
  lounge: DirectoryLounge;
  airport: { iata: string; city: string };
}

export interface AirportLounges {
  airport: AirportSummary;
  side: 'domestic' | 'international';
  terminal: string | null;
  terminals: string[];
  travel_date: string;
  lounges: AirportLounge[];
  your_cards: number;
  my_cards: SavedCard[];
}

// Admin: active users (emails arrive already masked)
export interface ActiveUserCard {
  name: string | null;
  bank: string | null;
  type: string;
}

export interface ActiveUser {
  id: string;
  name: string | null;
  email_masked: string;
  is_admin: boolean;
  joined_at: string | null;
  last_login: string | null;
  connector_last_used: string | null;
  last_active: string | null;
  cards: ActiveUserCard[];
}

export interface ActiveUsersResponse {
  days: number;
  total_users: number;
  users: ActiveUser[];
}
