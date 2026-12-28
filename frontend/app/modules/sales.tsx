import { useEffect, useState } from "react";
import type { Line, Sale } from "../lib/types";
import { dateOnly, money, quantity } from "../lib/format";
import { errorText } from "../lib/api";
import { useWorkspace } from "../ui/workspace-context";
import { Empty, Notice, PageTitle, Skeleton } from "../ui/primitives";
import { Field, FormModal, LineEditor, DeleteDialog } from "../ui/forms";
import { Icon } from "../ui/icons";

export function SalesPage() {
    const { api, catalog, loading, error } = useWorkspace();
    const [editing, setEditing] = useState<Sale | "new" | null>(null);
    const [plannedDate, setPlannedDate] = useState("");
    const [canceling, setCanceling] = useState<Sale | null>(null);
    return (
        <div className="page-content">
            <PageTitle
                title="Ventas"
                description="Productos vendidos, cantidades y precios cobrados."
                action={
                    <button
                        className="button primary"
                        onClick={() => {
                            setPlannedDate("");
                            setEditing("new");
                        }}
                    >
                        <Icon name="plus" size={18} />
                        Registrar venta
                    </button>
                }
            />
            <Notice error={error} />
            <SalesSchedule
                onPrepare={(date) => {
                    setPlannedDate(date);
                    setEditing("new");
                }}
            />
            {loading ? (
                <Skeleton />
            ) : catalog.sales.length ? (
                <SalesTable sales={catalog.sales} setEditing={setEditing} setCanceling={setCanceling} />
            ) : (
                <Empty icon="sales" title="Empecemos con tu primera venta">
                    <p>Selecciona un producto y Pulso recuperará su precio habitual. También puedes indicar un precio especial.</p>
                </Empty>
            )}
            {editing && <SaleForm item={editing} initialDate={plannedDate} onClose={() => setEditing(null)} />}
            {canceling && (
                <DeleteDialog
                    title="¿Anular esta venta?"
                    description={`Se anulará la venta de ${money(canceling.total_income)}. Permanecerá en el historial y dejará de contar como ingreso activo.`}
                    onClose={() => setCanceling(null)}
                    onDelete={() => api.remove(`${api.root}/sales/${canceling.id}`).then(() => undefined)}
                />
            )}
        </div>
    );
}
function useSaleQuote(lines: Line[], date: string) {
    const { api } = useWorkspace();
    const [quote, setQuote] = useState<string | null>(null);
    const [error, setError] = useState("");
    useEffect(() => {
        const controller = new AbortController();
        setQuote(null);
        setError("");
        if (!date || lines.some((line) => !line.itemId || !line.quantity || line.price === "")) return;
        const timer = setTimeout(() => {
            api.request<{ total_income: string }>(`${api.root}/sales/quote`, {
                method: "POST",
                signal: controller.signal,
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    sold_at: new Date(`${date}T12:00:00-04:00`).toISOString(),
                    lines: lines.map((line) => ({ product_id: line.itemId, units: line.quantity, unit_price: line.price })),
                }),
            })
                .then((data) => {
                    if (!controller.signal.aborted) setQuote(data.total_income);
                })
                .catch((caught: unknown) => {
                    if (!controller.signal.aborted) setError(errorText(caught));
                });
        }, 250);
        return () => {
            clearTimeout(timer);
            controller.abort();
        };
    }, [api, lines, date]);
    return { quote, error };
}
function SaleForm({ item, initialDate, onClose }: { item: Sale | "new"; initialDate: string; onClose: () => void }) {
    const { api, catalog } = useWorkspace();
    const value = item === "new" ? null : item;
    const [date, setDate] = useState(value?.sold_at.slice(0, 10) ?? initialDate);
    const [lines, setLines] = useState<Line[]>(
        value?.lines.map((line) => ({ itemId: line.product_id, quantity: line.units, unit: "unit", price: line.unit_price })) ?? [
            { itemId: "", quantity: "", unit: "unit", price: "" },
        ],
    );
    const total = useSaleQuote(lines, date);
    async function save(data: FormData) {
        if (total.quote == null) throw new Error("Completa las cantidades y precios para calcular el total.");
        await api.save(
            `${api.root}/sales${value ? `/${value.id}` : ""}`,
            {
                sold_at: new Date(`${data.get("date")}T12:00:00-04:00`).toISOString(),
                lines: lines.map((line) => ({ product_id: line.itemId, units: line.quantity, unit_price: line.price })),
            },
            value ? "PATCH" : "POST",
        );
    }
    return (
        <FormModal title={value ? "Editar venta" : "Registrar venta"} onClose={onClose} onSave={save} wide>
            <Field label="Fecha" name="date" type="date" value={date} onChange={(event) => setDate(event.target.value)} required />
            <LineEditor lines={lines} setLines={setLines} options={catalog.products} mode="sale" />
            <div className="sale-total">
                <span>Total de la venta</span>
                <strong>{money(total.quote)}</strong>
            </div>
            <Notice error={total.error} />
            <p className="footnote">
                El precio se carga al seleccionar el producto. Si no tiene uno, debes indicarlo. Un precio especial solo aplica a esta venta y no cambia el
                precio habitual.
            </p>
        </FormModal>
    );
}

function SalesTable({ sales, setEditing, setCanceling }: { sales: Sale[]; setEditing: (item: Sale) => void; setCanceling: (item: Sale) => void }) {
    return (
        <div className="panel table-scroll">
            <table>
                <thead>
                    <tr>
                        <th>Fecha</th>
                        <th>Productos vendidos</th>
                        <th>Ingreso</th>
                        <th>Estado</th>
                        <th>Acciones</th>
                    </tr>
                </thead>
                <tbody>
                    {sales.map((sale) => (
                        <tr key={sale.id}>
                            <td>{dateOnly(sale.sold_at)}</td>
                            <td>
                                {sale.lines.map((line) => (
                                    <div key={line.product_id}>
                                        {line.product_name}{" "}
                                        <small>
                                            · {quantity(line.units)} × {money(line.unit_price)}
                                        </small>
                                    </div>
                                ))}
                            </td>
                            <td className="money-cell">{money(sale.total_income)}</td>
                            <td>
                                <span className={`badge ${sale.status === "active" ? "" : "neutral"}`}>
                                    {sale.status === "active" ? "Registrada" : "Anulada"}
                                </span>
                            </td>
                            <td>
                                {sale.status === "active" && (
                                    <div className="row-actions">
                                        <button className="button subtle compact" onClick={() => setEditing(sale)}>
                                            Editar
                                        </button>
                                        <button className="link danger" onClick={() => setCanceling(sale)}>
                                            Anular
                                        </button>
                                    </div>
                                )}
                            </td>
                        </tr>
                    ))}
                </tbody>
            </table>
        </div>
    );
}

function SalesSchedule({ onPrepare }: { onPrepare: (date: string) => void }) {
    const { business, catalog } = useWorkspace();
    const dates = business.preferences?.sales_plan_dates;
    if (!dates?.length) return null;
    const pending = !catalog.products.length || catalog.products.some((product) => product.sale_price == null);
    return (
        <section className="panel form-stack">
            <h2>Ventas por preparar</h2>
            <p>
                {pending
                    ? "Define los precios de venta de las hamburguesas antes de registrar estas ventas."
                    : "Indica los productos y cantidades vendidos en cada fecha."}
            </p>
            <div className="form-grid">
                {dates.map((date) => (
                    <div key={date}>
                        <strong>{dateOnly(date)}</strong>
                        <button className="button subtle" disabled={pending} onClick={() => onPrepare(date)}>
                            Preparar venta
                        </button>
                    </div>
                ))}
            </div>
        </section>
    );
}
