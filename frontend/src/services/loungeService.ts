import api from './api';
import {
  AirportLounges,
  AirportSummary,
  DirectoryAirport,
  DirectoryLounge,
  LoungeCardResult,
  LoungeCoverageItem,
  LoungeMyCards,
  LoungeProgram,
  LoungeReport,
  LoungeRule,
  LoungeVisit,
  LoungeVisitOutcome,
  PendingLoungeReport,
} from '../types';

export type LoungeRuleInput = Omit<
  LoungeRule,
  'id' | 'card_id' | 'status' | 'verified_at' | 'seed_key' | 'unlock_model' | 'lounge_set'
> & { unlock_model?: string; lounge_set?: string | null };

export interface LoungeReportInput {
  card_id: string;
  outcome: LoungeVisitOutcome;
  visited_on: string;
  notes: string | null;
}

export const loungeService = {
  async myCards(travelDate?: string): Promise<LoungeMyCards> {
    const res = await api.get<LoungeMyCards>('/lounge/my-cards', {
      params: travelDate ? { travel_date: travelDate } : undefined,
    });
    return res.data;
  },

  async nearbyAirports(lat: number, lng: number): Promise<AirportSummary[]> {
    const res = await api.get<{ airports: AirportSummary[] }>('/lounge/airports/nearby', { params: { lat, lng } });
    return res.data.airports;
  },

  async searchAirports(q: string): Promise<AirportSummary[]> {
    const res = await api.get<{ airports: AirportSummary[] }>('/lounge/airports/search', { params: { q } });
    return res.data.airports;
  },

  async airport(
    iata: string,
    opts: { side?: string; terminal?: string | null; travelDate?: string } = {},
  ): Promise<AirportLounges> {
    const res = await api.get<AirportLounges>(`/lounge/airports/${iata}`, {
      params: {
        side: opts.side,
        ...(opts.terminal ? { terminal: opts.terminal } : {}),
        ...(opts.travelDate ? { travel_date: opts.travelDate } : {}),
      },
    });
    return res.data;
  },

  async addReport(report: LoungeReportInput & { lounge_id: string }): Promise<LoungeReport> {
    const res = await api.post<LoungeReport>('/lounge/reports', report);
    return res.data;
  },

  async editReport(reportId: string, report: LoungeReportInput): Promise<LoungeReport> {
    const res = await api.put<LoungeReport>(`/lounge/reports/${reportId}`, report);
    return res.data;
  },

  async deleteReport(reportId: string): Promise<void> {
    await api.delete(`/lounge/reports/${reportId}`);
  },

  // Admin
  async pendingReports(): Promise<PendingLoungeReport[]> {
    const res = await api.get<PendingLoungeReport[]>('/admin/lounge/reports');
    return res.data;
  },

  async approveReport(reportId: string, revision: number, notes: string | null): Promise<LoungeVisit> {
    const res = await api.post<LoungeVisit>(`/admin/lounge/reports/${reportId}/approve`, { revision, notes });
    return res.data;
  },

  async rejectReport(reportId: string, revision: number): Promise<void> {
    await api.post(`/admin/lounge/reports/${reportId}/reject`, { revision });
  },

  async coverage(includeUnheld = false): Promise<LoungeCoverageItem[]> {
    const res = await api.get<LoungeCoverageItem[]>('/admin/lounge/coverage', {
      params: { include_unheld: includeUnheld },
    });
    return res.data;
  },

  async programs(): Promise<LoungeProgram[]> {
    const res = await api.get<LoungeProgram[]>('/admin/lounge/programs');
    return res.data;
  },

  async rules(cardId: string): Promise<LoungeRule[]> {
    const res = await api.get<LoungeRule[]>('/admin/lounge/rules', {
      params: { card_id: cardId, include_retired: true },
    });
    return res.data;
  },

  async createRule(cardId: string, rule: LoungeRuleInput): Promise<LoungeRule> {
    const res = await api.post<LoungeRule>('/admin/lounge/rules', { ...rule, card_id: cardId });
    return res.data;
  },

  async updateRule(ruleId: string, rule: LoungeRuleInput): Promise<LoungeRule> {
    const res = await api.put<LoungeRule>(`/admin/lounge/rules/${ruleId}`, rule);
    return res.data;
  },

  async supersedeRule(ruleId: string, rule: LoungeRuleInput): Promise<LoungeRule> {
    const res = await api.post<LoungeRule>(`/admin/lounge/rules/${ruleId}/supersede`, rule);
    return res.data;
  },

  async verifyRule(ruleId: string): Promise<LoungeRule> {
    const res = await api.post<LoungeRule>(`/admin/lounge/rules/${ruleId}/verify`);
    return res.data;
  },

  async retireRule(ruleId: string): Promise<void> {
    await api.delete(`/admin/lounge/rules/${ruleId}`);
  },

  async preview(cardId: string): Promise<LoungeCardResult> {
    const res = await api.get<LoungeCardResult>(`/admin/lounge/cards/${cardId}/preview`);
    return res.data;
  },

  async directory(): Promise<DirectoryAirport[]> {
    const res = await api.get<DirectoryAirport[]>('/admin/lounge/airports');
    return res.data;
  },

  async addLounge(lounge: { iata: string; terminal: string; side: string; name: string; operator?: string }): Promise<DirectoryLounge> {
    const res = await api.post<DirectoryLounge>('/admin/lounge/lounges', lounge);
    return res.data;
  },

  async visits(): Promise<LoungeVisit[]> {
    const res = await api.get<LoungeVisit[]>('/admin/lounge/visits');
    return res.data;
  },

  async addVisit(visit: {
    lounge_id: string; card_id: string; outcome: LoungeVisitOutcome; visited_on: string; notes?: string;
  }): Promise<LoungeVisit> {
    const res = await api.post<LoungeVisit>('/admin/lounge/visits', visit);
    return res.data;
  },

  async deleteVisit(visitId: string): Promise<void> {
    await api.delete(`/admin/lounge/visits/${visitId}`);
  },
};
