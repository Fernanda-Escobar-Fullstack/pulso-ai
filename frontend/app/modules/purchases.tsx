import { useState } from "react";
import type { Line, Purchase } from "../lib/types";
import { dateOnly, money, quantity, unitName } from "../lib/format";
import { useWorkspace } from "../ui/workspace-context";
import { Empty, Notice, PageTitle, Skeleton } from "../ui/primitives";
import { Field, FormModal, LineEditor, DeleteDialog } from "../ui/forms";
import { Icon } from "../ui/icons";

export function PurchasesPage() {
    const { api, catalog, loading, error } = useWorkspace();
    const [editing, setEditing] = useState<Purchase | "new" | null>(null);
    const [deleting, setDeleting] = useState<Purchase | null>(null);
    return (
        <div className="page-content">
            <PageTitle
                title="Compras"
                description="Compras por fecha."
                action={
                    <button className="button primary" onClick={() => setEditing("new")}>
                        <Icon name="plus" size={18} />
                        Registrar compra
                    </button>
                }
            />
            <Notice error={error} />
            {loading ? (
                <Skeleton />
            ) : catalog.purchases.length ? (
                <div className="record-stack">
                    {catalog.purchases.map((purchase) => (
                        <PurchaseCard key={purchase.id} purchase={purchase} setEditing={setEditing} setDeleting={setDeleting} />
                    ))}
                </div>
            ) : (
                <Empty icon="purchases" title="Tus compras, sin perder el detalle">
                    <p>Registra una compra real. Los precios de referencia de Insumos se mantienen separados.</p>
                </Empty>
            )}
            {editing && <PurchaseForm item={editing} onClose={() => setEditing(null)} />}
            {deleting && (
                <DeleteDialog
                    title="¿Eliminar esta compra?"
                    description="Se retirará este registro de compra y sus líneas. Las ventas y sus costos históricos se conservarán."
                    onClose={() => setDeleting(null)}
                    onDelete={() => api.remove(`${api.root}/purchases/${deleting.id}`).then(() => undefined)}
                />
            )}
        </div>
    );
}
function PurchaseForm({ item, onClose }: { item: Purchase | "new"; onClose: () => void }) {
    const { api, catalog } = useWorkspace();
    const value = item === "new" ? null : item;
    const [lines, setLines] = useState<Line[]>(
        value?.lines.map((line) => ({ itemId: line.ingredient_id, quantity: line.quantity, unit: line.unit, price: line.total_price })) ?? [
            { itemId: "", quantity: "", unit: "kg", price: "" },
        ],
    );
    async function save(data: FormData) {
        await api.save(
            `${api.root}/purchases${value ? `/${value.id}` : ""}`,
            {
                purchased_at: new Date(`${data.get("date")}T12:00:00-04:00`).toISOString(),
                supplier_note: value?.supplier_note ?? null,
                lines: lines.map((line) => ({ ingredient_id: line.itemId, quantity: line.quantity, unit: line.unit, total_price: line.price })),
            },
            value ? "PATCH" : "POST",
        );
    }
    return (
        <FormModal title={value ? "Editar compra" : "Registrar compra"} onSave={save} onClose={onClose} wide>
            <div className="form-grid">
                <Field label="Fecha" name="date" type="date" defaultValue={value?.purchased_at.slice(0, 10) ?? ""} required />
            </div>
            <LineEditor lines={lines} setLines={setLines} options={catalog.ingredients} mode="purchase" />
            <p className="footnote">El precio total es el importe pagado por toda la cantidad de cada línea.</p>
        </FormModal>
    );
}

function PurchaseCard({
    purchase,
    setEditing,
    setDeleting,
}: {
    purchase: Purchase;
    setEditing: (item: Purchase) => void;
    setDeleting: (item: Purchase) => void;
}) {
    return (
        <article className="panel purchase-card" key={purchase.id}>
            <header>
                <h3>{dateOnly(purchase.purchased_at)}</h3>
                <div className="row-actions">
                    <button className="button subtle compact" onClick={() => setEditing(purchase)}>
                        Editar
                    </button>
                    <button className="icon-button danger" onClick={() => setDeleting(purchase)} aria-label="Eliminar compra">
                        <Icon name="trash" size={17} />
                    </button>
                </div>
            </header>
            <div className="table-scroll">
                <table>
                    <thead>
                        <tr>
                            <th>Insumo</th>
                            <th>Cantidad</th>
                            <th>Precio unitario</th>
                            <th>Precio total</th>
                        </tr>
                    </thead>
                    <tbody>
                        {purchase.lines.map((line) => (
                            <tr key={line.ingredient_id}>
                                <td>{line.ingredient_name}</td>
                                <td>
                                    {quantity(line.quantity)} {unitName(line.unit)}
                                </td>
                                <td>
                                    {money(line.unit_price)} / {unitName(line.base_unit)}
                                </td>
                                <td>{money(line.total_price)}</td>
                            </tr>
                        ))}
                    </tbody>
                </table>
            </div>
            <footer className="sale-total">
                <span>Total</span>
                <strong>{money(purchase.total_amount)}</strong>
            </footer>
        </article>
    );
}
