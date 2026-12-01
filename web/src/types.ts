export type CheckStatus = 'cumple' | 'pendiente' | 'no_cumple';
export type OverallStatus = 'cumple' | 'posible_candidato' | 'no_cumple';
export type RouteType = 'ruta_peatonal_real' | 'estimado_grilla';

export interface RequirementCheck {
  key: string;
  label: string;
  status: CheckStatus;
  detail: string;
}

export interface WalkRoute {
  key: string;
  label: string;
  address: string;
  minutes: number;
  meters: number;
  route_type: RouteType;
}

export interface SourceLink {
  source_id: string;
  source_name: string;
  url: string;
  rent_ars: number | null;
  expenses_ars: number | null;
}

export interface PriceChange {
  previous_rent_ars: number | null;
  previous_expenses_ars: number | null;
  previous_total_ars: number | null;
  new_rent_ars: number | null;
  new_expenses_ars: number | null;
  new_total_ars: number | null;
  detected_at: string;
}

export interface Listing {
  canonical_id: string;
  primary_source_id: string;
  primary_source_name: string;
  url: string;
  also_on: SourceLink[];
  title: string;
  address: string;
  normalized_address: string;
  zone_display: string;
  official_barrio: string;
  lat: number | null;
  lon: number | null;
  rent_ars: number | null;
  currency: string;
  expenses_ars: number | null;
  total_ars: number | null;
  ambientes: number | null;
  dormitorios: number | null;
  surface_total_m2: number | null;
  surface_covered_m2: number | null;
  cover_image: string | null;
  overall_status: OverallStatus;
  checks: RequirementCheck[];
  confirmed_items: string[];
  pending_questions: string[];
  rejection_reasons: string[];
  walk_colon: WalkRoute | null;
  walk_palacio: WalkRoute | null;
  walk_secondary: WalkRoute[];
  min_primary_walk_min: number | null;
  within_10min: boolean;
  is_new: boolean;
  first_seen_at: string;
  price_change: PriceChange | null;
  stale_source_warning?: boolean;
  description_excerpt: string;
}

export interface ListingsPayload {
  generated_at: string;
  is_initial_selection: boolean;
  default_max_budget_ars?: number;
  fetch_ceiling_ars?: number;
  counts: {
    total: number;
    cumple: number;
    posible_candidato: number;
    no_cumple: number;
    nuevos_relevantes: number;
    cambios_precio_relevantes: number;
    cerca_10min: number;
  };
  listings: Listing[];
}

export interface SourceStatus {
  source_id: string;
  source_name: string;
  integrated: boolean;
  status: 'ok' | 'partial' | 'blocked' | 'error' | 'not_integrated';
  listings_found: number;
  candidates_kept: number;
  message: string;
  manual_search_url: string;
  checked_at: string;
}

export interface StatusPayload {
  generated_at: string;
  last_successful_check: string | null;
  has_source_failures: boolean;
  is_initial_selection: boolean;
  sources: SourceStatus[];
}

export interface CoupleMarksState {
  favorites: string[];
  discarded: string[];
  maxBudgetArs?: number;
  updatedAt: string;
}

export interface SyncConfig {
  endpointUrl: string;
  pin: string;
}
