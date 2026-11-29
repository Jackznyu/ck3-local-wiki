import type { LogicNode } from './types';

export interface MaaItem {
  id: string;
  source_file: string;
  source_tag: string;
  type: string;
  type_zh: string;
  type_order: number;
  name_zh: string;
  name_en: string;
  desc_zh: string;
  desc_en: string;
  damage: number;
  toughness: number;
  pursuit: number;
  screen: number;
  siege_value: number;
  siege_tier: number;
  stack: number;
  max_regiments: number | null;
  buy_cost: string;
  low_maint: string;
  high_maint: string;
  counters: string[];
  terrain_bonuses: string[];
  can_recruit: LogicNode[];
  image_url?: string | null;
  raw_script: string;
}

export interface MaaPayload {
  maa: MaaItem[];
  types: { name: string; count: number }[];
}

export interface BuildingTier {
  id: string;
  level: number;
  name_zh: string;
  cost: string;
  district_level_req?: number | null;
  modifiers: string[];
}

export interface BuildingLine {
  id: string;
  source_file: string;
  category_id: string;
  category_zh: string;
  category_order: number;
  districts?: string[];
  name_zh: string;
  name_en: string;
  desc_zh: string;
  max_level: number;
  tiers: BuildingTier[];
  can_construct: LogicNode[];
  image_url?: string | null;
  raw_script: string;
}

export interface BuildingsPayload {
  buildings: BuildingLine[];
  raw_levels_total: number;
  categories: { name: string; count: number }[];
  districts?: { name: string; count: number }[];
}

export interface LegacyPerk {
  id: string;
  tier: number;
  name_zh: string;
  name_en: string;
  desc_zh: string;
  modifiers: string[];
  effects: string[];
  raw_script: string;
}

export interface LegacyTrack {
  id: string;
  source_file: string;
  order: number;
  name_zh: string;
  name_en: string;
  desc_zh: string;
  desc_en: string;
  is_shown: LogicNode[];
  image_url?: string | null;
  perks: LegacyPerk[];
  raw_script: string;
}

export interface LegaciesPayload {
  tracks: LegacyTrack[];
  perks_total: number;
}

export interface AllEventIndexRow {
  id: string;
  ns: string;
  t_zh: string;
  t_en: string;
  type_zh: string;
  hidden: boolean;
  opts: number;
  decs: number;
  file: string;
}

export interface AllEventsIndexPayload {
  total: number;
  namespaces: { name: string; count: number }[];
  events: AllEventIndexRow[];
}

export interface ModifierItem {
  id: string;
  source_file: string;
  name_zh: string;
  name_en: string;
  desc_zh: string;
  desc_en: string;
  icon: string;
  polarity: 'positive' | 'negative' | 'mixed' | 'neutral';
  image_url?: string | null;
  stats: string[];
  scopes: string[];
  scopes_zh: string[];
  is_permanent?: boolean;
  durations?: string[];
  source_decisions: string[];
  source_events: string[];
  raw_script: string;
}

export interface ModifiersPayload {
  modifiers: ModifierItem[];
  permanent_count?: number;
  scopes: { name: string; count: number }[];
}
