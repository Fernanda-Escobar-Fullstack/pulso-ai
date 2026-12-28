// Send credentials only to the same-origin backend proxy.
export class Api {
    private readonly writes = new Map<string, Promise<Response>>();
    private readonly preparing = new Map<string, Promise<{ key: string; id: string }>>();
    private readonly confirmations = new Map<string, string>();
    private readonly receipts = new WeakMap<Response, { key: string; id: string }>();
    readonly token: string;
    readonly businessId: string;
    constructor(token: string, businessId = "") {
        this.token = token;
        this.businessId = businessId;
    }
    get root() {
        return this.businessId ? `/businesses/${this.businessId}` : "";
    }
    async request<T>(path: string, options: RequestInit = {}): Promise<T> {
        const response = await this.raw(path, options);
        const value: unknown = response.status === 204 ? null : await response.json();
        const receipt = this.receipts.get(response);
        if (receipt) {
            this.confirmations.delete(receipt.key);
            sessionStorage.removeItem(receipt.key);
        }
        return value as T;
    }
    async raw(path: string, options: RequestInit = {}): Promise<Response> {
        if (!needsConfirmation(path, options.method)) return this.performRaw(path, options);
        const key = `${options.method}:${path}:${String(options.body ?? "")}`;
        const current = this.writes.get(key);
        if (current) return this.cloneReceipt(await current);
        const pending = this.performRaw(path, options);
        this.writes.set(key, pending);
        try {
            return this.cloneReceipt(await pending);
        } finally {
            this.writes.delete(key);
        }
    }
    private cloneReceipt(response: Response): Response {
        const copy = response.clone();
        const receipt = this.receipts.get(response);
        if (receipt) this.receipts.set(copy, receipt);
        return copy;
    }
    private async performRaw(path: string, options: RequestInit): Promise<Response> {
        const headers = new Headers(options.headers);
        if (this.token) headers.set("Authorization", `Bearer ${this.token}`);
        const receipt = await this.confirmation(path, options);
        if (receipt) headers.set("X-Pulso-Confirmation", receipt.id);
        const response = await fetch(`/api/v1${path}`, { ...options, headers, cache: "no-store" });
        if (!response.ok) {
            const data: unknown = await response.json().catch(() => null);
            const error = data as { error?: { message?: string }; detail?: unknown } | null;
            if (receipt && response.status === 409 && error?.error?.message?.includes("expir")) {
                this.confirmations.delete(receipt.key);
                sessionStorage.removeItem(receipt.key);
            }
            if (response.status === 401)
                throw new Error(path === "/auth/login" ? "Correo o contraseña incorrectos. Revisa tus datos." : "Tu sesión expiró. Vuelve a iniciar sesión.");
            if (response.status === 403) throw new Error("Tu rol no permite realizar esta acción en este negocio.");
            if (response.status === 409 && error?.error?.message?.includes("email")) throw new Error("Ya existe una cuenta con ese correo electrónico.");
            throw new Error(error?.error?.message ?? "No se pudo completar la operación. Revisa los datos e intenta nuevamente.");
        }
        if (receipt) this.receipts.set(response, receipt);
        return response;
    }
    private async confirmation(path: string, options: RequestInit): Promise<{ key: string; id: string } | null> {
        const method = (options.method ?? "GET").toUpperCase();
        const clean = path.split("?")[0];
        if (!needsConfirmation(path, method)) return null;
        const body = typeof options.body === "string" ? options.body : "{}";
        const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(`${this.token}:${method}:${clean}:${body}`));
        const key = "pulso_confirmation:" + Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, "0")).join("");
        const saved = this.confirmations.get(key) ?? sessionStorage.getItem(key);
        if (saved) return { key, id: saved };
        const root = clean.split("/").slice(0, 3).join("/");
        const inFlight = this.preparing.get(key);
        if (inFlight) return inFlight;
        const preparing = this.save<{ confirmation_id: string }>(`${root}/manual-actions/preview`, { method, path: clean, payload: JSON.parse(body) })
            .then((prepared) => {
                this.confirmations.set(key, prepared.confirmation_id);
                sessionStorage.setItem(key, prepared.confirmation_id);
                return { key, id: prepared.confirmation_id };
            })
            .finally(() => this.preparing.delete(key));
        this.preparing.set(key, preparing);
        return preparing;
    }
    get<T>(path: string, signal?: AbortSignal) {
        return this.request<T>(path, { signal });
    }
    save<T>(path: string, data: unknown, method = "POST") {
        return this.request<T>(path, { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });
    }
    remove(path: string) {
        return this.request<null>(path, { method: "DELETE" });
    }
}
export function errorText(error: unknown): string {
    if (!(error instanceof Error)) return "No se pudo completar la operación.";
    if (/failed to fetch|fetch failed|load failed|networkerror/i.test(error.message))
        return "No pudimos conectar con el servidor. Tu mensaje se conserva; intenta nuevamente.";
    return error.message;
}

function needsConfirmation(path: string, method = "GET"): boolean {
    const clean = path.split("?")[0];
    const protectedPath =
        /^\/businesses\/[^/]+\/(ingredients(?:\/[^/]+(?:\/prices)?)?|ingredient-registrations|purchases(?:\/[^/]+)?|expenses(?:\/[^/]+)?|products(?:\/[^/]+(?:\/recipes(?:\/[^/]+)?)?)?|sales(?:\/[^/]+)?)$/;
    return ["POST", "PATCH", "PUT", "DELETE"].includes(method.toUpperCase()) && protectedPath.test(clean) && !clean.endsWith("/sales/quote");
}
