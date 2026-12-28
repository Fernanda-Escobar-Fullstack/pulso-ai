import { useState } from "react";
import type { Expense } from "../lib/types";
import { money, day } from "../lib/format";
import { useWorkspace } from "../ui/workspace-context";
import { Empty, Notice, PageTitle, Skeleton } from "../ui/primitives";
import { Field, FormModal, DeleteDialog } from "../ui/forms";
import { Icon } from "../ui/icons";

const frequency = (value: string) => ({ one_time: "Una vez", weekly: "Semanal", monthly: "Mensual", yearly: "Anual" })[value] ?? value;
export function ExpensesPage() {
    const { api, catalog, loading, error } = useWorkspace();
    const [type, setType] = useState("all");
    const [editing, setEditing] = useState<Expense | "new" | null>(null);
    const [deleting, setDeleting] = useState<Expense | null>(null);
    const rows = catalog.expenses.filter((item) => type === "all" || item.cost_type === type);
    return (
        <div className="page-content">
            <PageTitle
                title="Cada gasto, en perspectiva."
                description="Distingue lo fijo de lo variable y conserva el control de tus períodos."
                action={
                    <button className="button primary" onClick={() => setEditing("new")}>
                        <Icon name="plus" size={18} />
                        Añadir gasto
                    </button>
                }
            />
            <div className="filter-row">
                <div className="segmented">
                    {[
                        ["all", "Todos"],
                        ["fixed", "Fijos"],
                        ["variable", "Variables"],
                    ].map(([value, label]) => (
                        <button key={value} aria-pressed={type === value} className={type === value ? "selected" : ""} onClick={() => setType(value)}>
                            {label}
                        </button>
                    ))}
                </div>
                <p className="muted">Las compras de ingredientes se registran en Compras.</p>
            </div>
            <Notice error={error} />
            {loading ? (
                <Skeleton />
            ) : rows.length ? (
                <ExpensesTable rows={rows} setEditing={setEditing} setDeleting={setDeleting} />
            ) : (
                <Empty icon="expenses" title="Un lugar para cada gasto">
                    <p>Registra alquiler, salarios y gastos diarios para completar el análisis de tu negocio.</p>
                </Empty>
            )}
            {editing && <ExpenseForm item={editing} onClose={() => setEditing(null)} />}
            {deleting && (
                <DeleteDialog
                    title="¿Eliminar este gasto?"
                    description={`Se eliminará el gasto ${deleting.category} de ${money(deleting.amount)}. Los resultados del período cambiarán al retirar este registro.`}
                    onClose={() => setDeleting(null)}
                    onDelete={() => api.remove(`${api.root}/expenses/${deleting.id}`).then(() => undefined)}
                />
            )}
        </div>
    );
}
function ExpenseForm({ item, onClose }: { item: Expense | "new"; onClose: () => void }) {
    const { api } = useWorkspace();
    const value = item === "new" ? null : item;
    async function save(data: FormData) {
        await api.save(
            `${api.root}/expenses${value ? `/${value.id}` : ""}`,
            {
                category: data.get("category"),
                amount: data.get("amount"),
                cost_type: data.get("type"),
                periodicity: data.get("frequency"),
                period_start: data.get("start"),
                period_end: data.get("end"),
            },
            value ? "PATCH" : "POST",
        );
    }
    return (
        <FormModal title={value ? "Editar gasto" : "Añadir gasto"} onSave={save} onClose={onClose}>
            <Field name="category" label="Nombre o categoría" defaultValue={value?.category ?? ""} required maxLength={80} />
            <div className="form-grid">
                <Field name="amount" label="Importe (Bs)" type="number" min="0" step="0.01" defaultValue={value?.amount ?? ""} required />
                <label>
                    Tipo
                    <select name="type" defaultValue={value?.cost_type ?? "fixed"}>
                        <option value="fixed">Fijo</option>
                        <option value="variable">Variable</option>
                    </select>
                </label>
                <label>
                    Frecuencia
                    <select name="frequency" defaultValue={value?.periodicity ?? "monthly"}>
                        <option value="one_time">Una vez</option>
                        <option value="weekly">Semanal</option>
                        <option value="monthly">Mensual</option>
                        <option value="yearly">Anual</option>
                    </select>
                </label>
                <Field name="start" label="Inicio del período" type="date" defaultValue={value?.period_start ?? day()} required />
                <Field name="end" label="Fin del período" type="date" defaultValue={value?.period_end ?? day()} required />
            </div>
            <p className="footnote">Introduce el importe que corresponde al período indicado. No repitas aquí una compra de ingredientes.</p>
        </FormModal>
    );
}

function ExpensesTable({ rows, setEditing, setDeleting }: { rows: Expense[]; setEditing: (item: Expense) => void; setDeleting: (item: Expense) => void }) {
    return (
        <div className="panel table-scroll">
            <table>
                <thead>
                    <tr>
                        <th>Gasto</th>
                        <th>Importe</th>
                        <th>Tipo</th>
                        <th>Frecuencia</th>
                        <th>Período</th>
                        <th>Acciones</th>
                    </tr>
                </thead>
                <tbody>
                    {rows.map((item) => (
                        <tr key={item.id}>
                            <td>
                                <strong>{item.category}</strong>
                            </td>
                            <td className="money-cell">{money(item.amount)}</td>
                            <td>
                                <span className="badge">{item.cost_type === "fixed" ? "Fijo" : "Variable"}</span>
                            </td>
                            <td>{frequency(item.periodicity)}</td>
                            <td>
                                {item.period_start} → {item.period_end}
                            </td>
                            <td>
                                <div className="row-actions">
                                    <button className="button subtle compact" onClick={() => setEditing(item)}>
                                        Editar
                                    </button>
                                    <button className="icon-button danger" aria-label={`Eliminar gasto ${item.category}`} onClick={() => setDeleting(item)}>
                                        <Icon name="trash" size={17} />
                                    </button>
                                </div>
                            </td>
                        </tr>
                    ))}
                </tbody>
            </table>
        </div>
    );
}
