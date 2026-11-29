import type { LogicNode } from './types';

export interface CultureTraditionRef {
  id: string;
  name_zh: string;
  dlc: string | null;
  fallback: string | null;
}

export interface CultureItem {
  id: string;
  source_file: string;
  name_zh: string;
  name_en: string;
  ethos_id: string;
  ethos_zh: string;
  heritage_id: string;
  heritage_zh: string;
  language_id: string;
  language_zh: string;
  martial_zh: string;
  traditions: CultureTraditionRef[];
  related_decisions: string[];
  raw_script: string;
}

export interface TraditionItem {
  id: string;
  source_file: string;
  category: string;
  category_zh: string;
  category_order?: number;
  name_zh: string;
  name_en: string;
  desc_zh: string;
  desc_en: string;
  parameters: string[];
  modifiers: string[];
  can_pick: LogicNode[];
  used_by_cultures: string[];
  image_url?: string | null;
  raw_script: string;
}

export interface InnovationItem {
  id: string;
  source_file: string;
  name_zh: string;
  name_en: string;
  desc_zh: string;
  desc_en: string;
  era_id: string;
  era_zh: string;
  era_order: number;
  group_id: string;
  group_zh: string;
  region_zh: string;
  unlocks: string[];
  modifiers: string[];
  potential: LogicNode[];
  image_url?: string | null;
  raw_script: string;
}

export interface CulturesPayload {
  cultures: CultureItem[];
  traditions: TraditionItem[];
  innovations: InnovationItem[];
  heritages: { name: string; count: number }[];
  tradition_categories: { name: string; count: number }[];
  eras: { name: string; count: number }[];
}

export interface FaithItem {
  id: string;
  source_file: string;
  name_zh: string;
  name_en: string;
  desc_zh: string;
  desc_en: string;
  religion_id: string;
  religion_zh: string;
  family_id: string;
  family_zh: string;
  family_order?: number;
  tenets: { id: string; name_zh: string }[];
  holy_sites: { id: string; name_zh: string; eminent: boolean }[];
  doctrines_zh: string[];
  related_decisions: string[];
  image_url?: string | null;
  raw_script: string;
}

export interface TenetItem {
  id: string;
  source_file: string;
  name_zh: string;
  name_en: string;
  desc_zh: string;
  desc_en: string;
  parameters: string[];
  modifiers: string[];
  can_pick: LogicNode[];
  used_by_faiths: string[];
  image_url?: string | null;
  raw_script: string;
}

export interface HolySiteItem {
  id: string;
  source_file: string;
  is_dynamic?: boolean;
  name_zh: string;
  name_en: string;
  county_id: string;
  county_zh: string;
  barony_zh: string;
  faith_modifiers: string[];
  faith_scaled_modifiers?: string[];
  holder_modifiers: string[];
  county_scaled_modifiers?: string[];
  parameters: string[];
  used_by_faiths: string[];
  raw_script: string;
}

export interface ReligionsPayload {
  faiths: FaithItem[];
  tenets: TenetItem[];
  holy_sites: HolySiteItem[];
  families: { name: string; count: number }[];
  religions: { name: string; count: number }[];
}

export interface TraitTrack {
  id: string;
  name_zh: string;
  tiers: { xp: string; modifiers: string[] }[];
}

export interface TraitItem {
  id: string;
  source_file: string;
  category: string;
  category_zh: string;
  category_order?: number;
  group: string | null;
  level: number | null;
  name_zh: string;
  name_en: string;
  desc_zh: string;
  desc_en: string;
  ruler_designer_cost: number | null;
  is_genetic: boolean;
  is_good: boolean;
  modifiers: string[];
  opposites: { id: string; name_zh: string }[];
  tracks: TraitTrack[];
  related_decisions: string[];
  image_url?: string | null;
  raw_script: string;
}

export interface TraitsPayload {
  traits: TraitItem[];
  categories: { name: string; count: number }[];
}
