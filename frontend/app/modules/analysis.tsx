import { useState } from "react";
import type { FormEvent } from "react";
import type { Summary } from "../lib/types";
import { day, monthStart, money, quantity } from "../lib/format";
import { useResource, useTask } from "../hooks/use-resource";
import { useWorkspace } from "../ui/workspace-context";
import { Metric, Notice, PageTitle, Skeleton } from "../ui/primitives";
import { Field } from "../ui/forms";
import { FinancialBars, PeriodPicker } from "./dashboard";
import { Icon } from "../ui/icons";

type BreakEven = { units: number; sales_amount: string };
export function AnalysisPage() {
    const { api } = useWorkspace();
    const [start, setStart] = useState(monthStart());
    const [end, setEnd] = useState(day());
    const summary = useResource<Summary | null>(api, `${api.root}/finance/summary?period_start=${start}&period_end=${end}`, null);
    return (
        <div className="page-content">
            <PageTitle
                title="Entiende lo que dicen tus números."
                description="Resultados registrados y escenarios calculados por Pulso, con sus supuestos a la vista."
            />
            <div className="section-heading">
                <div>
                    <h2>Resultados del período</h2>
                    <p>Las ventas usan sus precios y costos históricos.</p>
                </div>
                <PeriodPicker start={start} end={end} onStart={setStart} onEnd={setEnd} />
            </div>
            <Notice error={summary.error} />
            {summary.loading ? (
                <Skeleton />
            ) : (
                summary.data && (
                    <>
                        <div className="metric-grid">
                            <Metric label="Ingresos" value={money(summary.data.income)} note="Ventas activas" icon="sales" />
                            <Metric
                                label="Costos y variables"
                                value={money(summary.data.variable_costs)}
                                note="Costo de ventas y otros variables"
                                icon="expenses"
                            />
                            <Metric label="Gastos fijos" value={money(summary.data.fixed_costs)} note="Período seleccionado" icon="home" />
                            <Metric label="Resultado neto registrado" value={money(summary.data.profit)} note="No es una proyección" icon="analysis" />
                        </div>
                        <div className="dashboard-grid">
                            <section className="panel">
                                <h2>Ingresos y costos</h2>
                                <FinancialBars summary={summary.data} />
                                <p className="footnote">
                                    Los importes corresponden a los registros incluidos en el período. Completa los datos faltantes antes de tomar decisiones.
                                </p>
                            </section>
                            <BreakEvenPanel summary={summary.data} />
                        </div>
                    </>
                )
            )}
        </div>
    );
}
function BreakEvenPanel({ summary }: { summary: Summary }) {
    const { api, catalog } = useWorkspace();
    const task = useTask();
    const [result, setResult] = useState<BreakEven | null>(null);
    const [productId, setProductId] = useState("");
    const product = catalog.products.find((item) => item.id === productId);
    function calculate(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        const data = new FormData(event.currentTarget);
        setResult(null);
        void task.run(async () => {
            if (product?.recipe?.unit_cost == null) throw new Error("El producto necesita una receta con costos completos.");
            setResult(
                await api.save<BreakEven>(`${api.root}/finance/break-even`, {
                    fixed_costs: summary.fixed_costs,
                    sale_price: data.get("price"),
                    variable_cost: product.recipe.unit_cost,
                }),
            );
        }, "");
    }
    return (
        <section className="panel">
            <span className="eyebrow">UN ESCENARIO, NO UNA PREDICCIÓN</span>
            <h2>Tu punto de equilibrio</h2>
            <p>Cuántas unidades necesitarías vender para cubrir los gastos fijos del período.</p>
            <form className="form-stack" onSubmit={calculate}>
                <label>
                    Producto
                    <select
                        value={productId}
                        onChange={(event) => {
                            setProductId(event.target.value);
                            setResult(null);
                        }}
                        required
                    >
                        <option value="">Selecciona un producto</option>
                        {catalog.products.map((item) => (
                            <option key={item.id} value={item.id}>
                                {item.name}
                            </option>
                        ))}
                    </select>
                </label>
                <Field
                    key={productId}
                    label="Precio por unidad (Bs)"
                    name="price"
                    type="number"
                    min="0.01"
                    step="0.01"
                    defaultValue={product?.sale_price ?? ""}
                    required
                />
                <Notice error={task.error} />
                <button className="button primary" disabled={task.busy}>
                    <Icon name="target" size={18} />
                    Calcular escenario
                </button>
            </form>
            {result && (
                <div className="break-even-result">
                    <strong>
                        {quantity(result.units)} <small>unidades</small>
                    </strong>
                    <p>Ventas por {money(result.sales_amount)} para cubrir los gastos fijos.</p>
                </div>
            )}
            <p className="footnote">
                Supone que solo vendes el producto seleccionado al precio indicado, con su costo unitario actual de {money(product?.recipe?.unit_cost)}. No
                modifica precios ni registros.
            </p>
        </section>
    );
}
