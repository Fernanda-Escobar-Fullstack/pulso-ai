import { createContext, useContext, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import { Api, errorText } from "../lib/api";
import type { Business, Catalog, Session } from "../lib/types";

const emptyCatalog: Catalog = { ingredients: [], products: [], purchases: [], expenses: [], sales: [] };
type WorkspaceValue = {
    api: Api;
    business: Business;
    session: Session;
    catalog: Catalog;
    loading: boolean;
    error: string;
    refresh: () => void;
    notify: (message: string) => void;
};
const Context = createContext<WorkspaceValue | null>(null);
export function WorkspaceProvider({ session, business, children }: { session: Session; business: Business; children: ReactNode }) {
    const api = useMemo(() => new Api(session.access_token, business.id), [session.access_token, business.id]);
    const [catalog, setCatalog] = useState<Catalog>(emptyCatalog);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState("");
    const [notice, setNotice] = useState("");
    useEffect(() => {
        if (notice) {
            const timer = setTimeout(() => setNotice(""), 4500);
            return () => clearTimeout(timer);
        }
    }, [notice]);
    const [version, setVersion] = useState(0);
    useEffect(() => {
        const controller = new AbortController();
        setLoading(true);
        setError("");
        Promise.all([
            api.get<Catalog["ingredients"]>(`${api.root}/ingredients`, controller.signal),
            api.get<Catalog["products"]>(`${api.root}/products`, controller.signal),
            api.get<Catalog["purchases"]>(`${api.root}/purchases`, controller.signal),
            api.get<Catalog["expenses"]>(`${api.root}/expenses`, controller.signal),
            api.get<Catalog["sales"]>(`${api.root}/sales`, controller.signal),
        ])
            .then(([ingredients, products, purchases, expenses, sales]) => {
                if (!controller.signal.aborted) setCatalog({ ingredients, products, purchases, expenses, sales });
            })
            .catch((caught: unknown) => {
                if (!controller.signal.aborted) setError(errorText(caught));
            })
            .finally(() => {
                if (!controller.signal.aborted) setLoading(false);
            });
        return () => controller.abort();
    }, [api, version]);
    return (
        <Context.Provider value={{ api, session, business, catalog, loading, error, refresh: () => setVersion((value) => value + 1), notify: setNotice }}>
            {children}
            {notice && (
                <div className="toast" role="status">
                    {notice}
                    <button className="icon-button" aria-label="Cerrar notificación" onClick={() => setNotice("")}>
                        ×
                    </button>
                </div>
            )}
        </Context.Provider>
    );
}
export function useWorkspace() {
    const value = useContext(Context);
    if (!value) throw new Error("Workspace is required");
    return value;
}
