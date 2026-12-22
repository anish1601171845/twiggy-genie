export type Diet = "veg" | "jain" | "eggetarian" | "nonveg";

export interface ApiErrorBody {
  error: { code: string; message: string; metadata?: Record<string, unknown>; recovery?: string };
}

export interface Dish {
  dish_id: string;
  name: string;
  price: number;
  diet: string;
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  allergen_information_status: string;
  prep_time_minutes: number;
  rating: number | null;
  available: boolean;
  eta_minutes?: number;
  estimated_total_for_one?: number;
  why?: string[];
  eligible?: boolean;
  ineligible_reason?: { code: string; reason: string } | null;
}

export interface RestaurantResult {
  restaurant_id: string;
  name: string;
  city: string;
  cuisine: string;
  rating: number | null;
  is_open_now: boolean;
  hours: string;
  delivery_fee: number;
  distance_km: number;
  eta_minutes: number;
  eta_source: string;
  matching_dishes: Dish[];
  matching_dish_count: number;
  untrusted_description: string;
  description_flagged: boolean;
}

export interface SearchResponse {
  city: string | null;
  results: RestaurantResult[];
  total: number;
  excluded: Record<string, number>;
  constraints: Record<string, unknown>;
}

export interface CartItem {
  item_id: string;
  dish_id: string;
  name: string;
  quantity: number;
  unit_price: number;
  line_total: number;
  diet: string;
  spice_level: number;
  allergens: string[];
  allergen_information_status: string;
}

export interface Bill {
  subtotal: number;
  delivery_fee: number;
  platform_fee: number;
  tax: number;
  total: number;
}

export interface Cart {
  cart_id: string;
  cart_version: number;
  restaurant: { restaurant_id: string; name: string; city: string } | null;
  items: CartItem[];
  item_count: number;
  bill: Bill;
  total: number;
  eta: { total_minutes: number; distance_km: number; prep_minutes: number; travel_minutes: number; source: string } | null;
  constraints: { diet: string; allergens: string[]; budget_paise: number | null; max_eta_minutes: number | null };
  budget_remaining: number | null;
  validation: { ok: boolean; problems: { code: string; reason?: string; dish_id?: string }[] };
}

export interface Preview {
  confirmation_id: string;
  cart_version: number;
  total: number;
  currency: string;
  expires_at: string;
  requires_confirmation: boolean;
  requires_high_value_confirmation: boolean;
  cart: Cart;
  delivery_address: { line1: string; city: string; is_demo_city_centre: boolean } | null;
  estimated_delivery_minutes: number | null;
}

export interface Order {
  order_id: string;
  status: string;
  restaurant: { restaurant_id: string; name: string };
  items: { dish_id: string; name: string; quantity: number; unit_price: number; line_total: number }[];
  bill: Bill & { currency: string };
  total: number;
  eta_minutes: number;
  placed_at: string;
  status_message?: string;
  eta_remaining_minutes?: number;
  cancellable?: boolean;
  history?: { status: string; message: string; at: string }[];
  cancel_reason?: string | null;
}

export interface Profile {
  user_id: string;
  email: string | null;
  name: string;
  city: string | null;
  diet: Diet;
  allergens: string[];
  default_budget: number | null;
  spice_preference: string | null;
  language: string;
  profile_revision: number;
  addresses: { address_id: string; label: string; line1: string; city: string; is_default: boolean; is_demo_location: boolean }[];
}

export interface ChatMessage {
  role: "user" | "assistant";
  content: string;
  trace?: TraceStep[];
  cards?: Record<string, unknown>[];
  pending?: PendingConfirmation | null;
  streaming?: boolean;
}

export interface TraceStep {
  tool: string;
  label: string;
  status: "running" | "ok" | "error";
  summary?: string;
  duration_ms?: number;
  arguments?: Record<string, unknown>;
}

export interface PendingConfirmation {
  confirmation_id: string;
  total: number;
  expires_at: string;
  requires_high_value: boolean;
  high_value_prompted?: boolean;
}
