export interface LogicNode {
  text: string;
  kind: 'cond' | 'effect' | 'tooltip' | 'group' | 'event' | 'hidden' | 'dlc' | 'info' | 'raw';
  event_id?: string;
  children?: LogicNode[];
}

export interface CostItem {
  resource: string;
  label: string;
  amount: string;
}

export interface WidgetItem {
  id: string;
  name_zh: string;
  name_en: string;
  desc_zh: string;
  is_default: boolean;
}

export interface RelatedDecisionRef {
  id: string;
  score: number;
  reasons: string[];
}

export interface Decision {
  id: string;
  source: string;
  source_file: string;
  topic_id: string;
  topic_zh: string;
  group_id: string;
  group_name_zh: string;
  group_name_en: string;
  is_major: boolean;
  is_invisible: boolean;
  is_debug: boolean;
  sort_order: number;
  title_zh: string;
  title_en: string;
  desc_zh: string;
  desc_en: string;
  tooltip_zh: string;
  tooltip_en: string;
  confirm_zh: string;
  cost: CostItem[];
  minimum_cost: CostItem[];
  cost_numeric?: number;
  cooldown: string | null;
  widget_items: WidgetItem[];
  is_shown: LogicNode[];
  is_valid: LogicNode[];
  is_valid_showing_failures_only: LogicNode[];
  effect: LogicNode[];
  linked_events: string[];
  direct_linked_events: string[];
  all_linked_events: string[];
  related_decisions: RelatedDecisionRef[];
  dlc_tags: string[];
  entities: Record<string, string[]>;
  picture_ref: string | null;
  image_url?: string | null;
  raw_script: string;
  content_hash: string;
}

export interface EventDescVariant {
  key: string;
  text_zh: string;
  text_en: string;
  condition: LogicNode[];
}

export interface EventOption {
  index: number;
  name_zh: string;
  name_en: string;
  flavor_zh: string;
  trait_badge: string | null;
  skill_badge: string | null;
  trigger: LogicNode[];
  effects: LogicNode[];
  triggered_events: string[];
}

export interface LinkedEvent {
  id: string;
  namespace: string;
  source_file: string;
  type: string;
  type_zh: string;
  is_hidden: boolean;
  theme: string;
  title_zh: string;
  title_en: string;
  descs: EventDescVariant[];
  trigger: LogicNode[];
  immediate: LogicNode[];
  options: EventOption[];
  after: LogicNode[];
  triggered_events: string[];
  direct_decisions: string[];
  referenced_by_decisions: string[];
  raw_script: string;
  content_hash: string;
}

export interface DecisionGroupMeta {
  id: string;
  name_zh: string;
  name_en: string;
  sort_order: number;
  important: boolean;
  count: number;
}

export interface TopicMeta {
  id: string;
  name_zh: string;
  sort_order: number;
  count: number;
}

export interface WikiMeta {
  game_version: string;
  raw_version: string;
  game_dir: string;
  mods: string[];
  built_at: string;
  build_seconds: number;
  stats: {
    decisions_total: number;
    decisions_non_debug: number;
    decisions_with_events: number;
    linked_events_total: number;
    total_game_events_indexed: number;
    loc_zh_keys: number;
    loc_en_keys: number;
    cultures_total?: number;
    traditions_total?: number;
    innovations_total?: number;
    faiths_total?: number;
    tenets_total?: number;
    holy_sites_total?: number;
    traits_total?: number;
    maa_total?: number;
    buildings_total?: number;
    buildings_levels_total?: number;
    legacies_tracks_total?: number;
    legacies_perks_total?: number;
    modifiers_total?: number;
    all_events_total?: number;
  };
  groups: DecisionGroupMeta[];
  topics: TopicMeta[];
  dlc_tags: { name: string; count: number }[];
  event_namespaces: { name: string; count: number }[];
  modules: { id: string; name: string; status: 'active' | 'planned'; count?: number }[];
}

export interface DiffEntry {
  id: string;
  title_zh: string;
  prev_title_zh?: string;
  reasons?: string[];
}

export interface ChangelogData {
  current_version: string;
  previous_version: string | null;
  is_initial_baseline: boolean;
  generated_at: string;
  decisions: {
    added: DiffEntry[];
    modified: DiffEntry[];
    removed: DiffEntry[];
  };
  events: {
    added: DiffEntry[];
    modified: DiffEntry[];
    removed: DiffEntry[];
  };
  snapshots: {
    file: string;
    game_version: string;
    created_at: string;
    decisions_count: number;
    events_count: number;
  }[];
}
