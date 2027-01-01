import api from './api';
import {
  LoungeCardResult,
  LoungeCoverageItem,
  LoungeMyCards,
  LoungeProgram,
  LoungeRule,
} from '../types';

export type LoungeRuleInput = Omit<
  LoungeRule,
  'id' | 'card_id' | 'status' | 'verified_at' | 'seed_key' | 'unlock_model' | 'lounge_set'
> & { unlock_model?: string; lounge_set?: string | null };

export const loungeService = {
  async myCards(travelDate?: string): Promise<LoungeMyCards> {
    const res = await api.get<LoungeMyCards>('/lounge/my-cards', {
      params: travelDate ? { travel_date: travelDate } : undefined,
    });
    return res.data;
  },

  // Admin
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
};
