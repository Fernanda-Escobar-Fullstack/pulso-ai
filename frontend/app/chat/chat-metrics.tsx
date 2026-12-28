import { useEffect } from "react";
import type { Summary } from "../lib/types";
import { day, monthStart, money } from "../lib/format";
import { useResource } from "../hooks/use-resource";
import { useWorkspace } from "../ui/workspace-context";
import { Metric } from "../ui/primitives";

export function ChatMetrics() {
    const { api, catalog } = useWorkspace();
    const result = useResource<Summary | null>(api, `${api.root}/finance/summary?period_start=${monthStart()}&period_end=${day()}`, null);
    useEffect(() => {
        result.refresh();
    }, [catalog.sales, catalog.expenses, result.refresh]);
    return (
        <div className="chat-metrics">
            <Metric label="Ingresos este mes" value={money(result.data?.income)} note="Ventas registradas" icon="sales" />
            <Metric label="Costos y variables" value={money(result.data?.variable_costs)} note="Del período actual" icon="expenses" />
            <Metric label="Resultado registrado" value={money(result.data?.profit)} note="Después de gastos registrados" icon="analysis" />
            <Metric label="Productos" value={String(catalog.products.length)} note="En tu catálogo activo" icon="products" />
        </div>
    );
}
