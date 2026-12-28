export type User = { id: string; email: string; display_name: string | null };
export type Session = { access_token: string; user: User };
export type Business = {
    id: string;
    name: string;
    currency: string;
    business_type: string;
    preferences?: { sales_plan_dates?: string[]; hidden_archived_ingredient_ids?: string[] };
};
export type Ingredient = { id: string; name: string; base_unit: string; current_unit_price?: string | null };
export type PricePoint = { unit_price: string; base_unit: string; purchased_at: string; variation_percent: string | null };
export type Recipe = {
    id: string;
    version_number: number;
    yield_units: string;
    preparation: string;
    total_cost: string | null;
    unit_cost: string | null;
    missing_prices: string[];
    items: {
        ingredient_id: string;
        ingredient_name: string;
        quantity: string;
        unit: string;
        cost: string | null;
        unit_price?: string | null;
        base_unit?: string | null;
    }[];
};
export type Product = {
    id: string;
    name: string;
    photo_id: string | null;
    recipe: Recipe | null;
    sale_price: string | null;
    gross_profit: string | null;
    gross_margin_percent: string | null;
};
export type Expense = {
    id: string;
    category: string;
    cost_type: "fixed" | "variable";
    periodicity: string;
    amount: string;
    period_start: string;
    period_end: string;
};
export type SaleLine = { product_id: string; product_name: string; units: string; unit_price: string; unit_cost: string; revenue: string };
export type Sale = { id: string; sold_at: string; status: string; total_income: string; lines: SaleLine[] };
export type Purchase = {
    total_amount?: string;
    id: string;
    purchased_at: string;
    supplier_note: string | null;
    lines: { ingredient_id: string; ingredient_name: string; quantity: string; unit: string; total_price: string; unit_price: string; base_unit: string }[];
};
export type Summary = { income: string; variable_costs: string; fixed_costs: string; profit: string };
export type PendingAction = { id: string; action_type: string; preview: Record<string, unknown>; status: string };
export type Attachment = { id: string; name: string; content_type: string; size_bytes: number | null };
export type Message = {
    progressive?: boolean;
    id: string;
    role: "user" | "assistant";
    text: string;
    pending_action?: PendingAction | null;
    details?: Record<string, unknown> | null;
    localFiles?: File[];
};
export type Thread = { id: string; tab: string; created_at: string; messages: Message[] };
export type Reply = {
    thread_id: string;
    text: string;
    transcription: string | null;
    extracted_data: Record<string, unknown> | null;
    pending_action: PendingAction | null;
};
export type StoredFile = Attachment & { created_at: string; thread_id: string | null; conversation_title: string | null };
export type UsageEntry = {
    id: string;
    created_at: string;
    model_id: string;
    status: string;
    input_tokens: number | null;
    output_tokens: number | null;
    total_tokens: number | null;
};
export type Usage = {
    successful_requests: number;
    failed_requests: number;
    interrupted_requests: number;
    requests_by_date: { label: string; requests: number }[];
    requests_by_model: { label: string; requests: number }[];
    local_requests_last_minute: number;
    local_input_tokens_last_minute: number | null;
    rate_limits_url: string;
    model_id: string;
    provider: string;
    requests: number;
    measured_requests: number;
    input_tokens: number | null;
    output_tokens: number | null;
    total_tokens: number | null;
    estimated_cost: null;
    latest_status: string | null;
    entries: UsageEntry[];
};
export type Section =
    | "home"
    | "assistant"
    | "ingredients"
    | "products"
    | "purchases"
    | "expenses"
    | "sales"
    | "analysis"
    | "history"
    | "files"
    | "usage"
    | "settings";
export type Catalog = { ingredients: Ingredient[]; products: Product[]; purchases: Purchase[]; expenses: Expense[]; sales: Sale[] };
export type Line = { itemId: string; quantity: string; unit: string; price: string };
