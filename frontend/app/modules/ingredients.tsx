import { useState } from "react";
import type { Ingredient } from "../lib/types";
import { unitName } from "../lib/format";
import { useWorkspace } from "../ui/workspace-context";
import { Empty, Notice, PageTitle, Skeleton, UnitOptions } from "../ui/primitives";
import { Field, FormModal } from "../ui/forms";
import { IngredientLifecycle, ArchivedIngredients } from "./ingredient-lifecycle";

export function IngredientsPage() {
    const { catalog, loading, error } = useWorkspace();
    const [search, setSearch] = useState("");
    const [editing, setEditing] = useState<Ingredient | "new" | null>(null);
    const [archiving, setArchiving] = useState<Ingredient | null>(null);
    const items = catalog.ingredients.filter((item) => item.name.toLocaleLowerCase().includes(search.toLocaleLowerCase()));
    return (
        <div className="page-content">
            <PageTitle
                title="Insumos"
                description="Precios vigentes por unidad base."
                action={
                    <button className="button primary" onClick={() => setEditing("new")}>
                        Añadir insumo
                    </button>
                }
            />
            <input
                className="search-box"
                aria-label="Buscar insumos"
                placeholder="Buscar insumos"
                value={search}
                onChange={(event) => setSearch(event.target.value)}
            />
            <Notice error={error} />
            {loading ? (
                <Skeleton />
            ) : items.length ? (
                <IngredientsTable items={items} edit={setEditing} archive={setArchiving} />
            ) : (
                <Empty icon="ingredients" title="Sin insumos">
                    <p>Añade un insumo y su precio vigente.</p>
                </Empty>
            )}
            {editing && <IngredientForm item={editing} onClose={() => setEditing(null)} />}
            <ArchivedIngredients />
            {archiving && <IngredientLifecycle ingredient={archiving} active={false} onClose={() => setArchiving(null)} />}
        </div>
    );
}

function IngredientForm({ item, onClose }: { item: Ingredient | "new"; onClose: () => void }) {
    const { api } = useWorkspace();
    const isNew = item === "new";
    const [unit, setUnit] = useState(isNew ? "kg" : item.base_unit);
    const [price, setPrice] = useState(isNew ? "" : (item.current_unit_price ?? ""));
    async function save(data: FormData) {
        await api.save(
            `${api.root}/ingredients${isNew ? "" : `/${item.id}`}`,
            {
                name: data.get("name"),
                base_unit: unit,
                unit_price: price,
            },
            isNew ? "POST" : "PATCH",
        );
    }
    return (
        <FormModal title={isNew ? "Añadir insumo" : "Editar insumo"} onClose={onClose} onSave={save}>
            <Field label="Nombre" name="name" defaultValue={isNew ? "" : item.name} maxLength={160} required />
            <label>
                Unidad base
                <select
                    name="base_unit"
                    value={unit}
                    onChange={(event) => {
                        setUnit(event.target.value);
                        setPrice("");
                    }}
                >
                    <UnitOptions />
                </select>
            </label>
            <Field
                label={`Precio vigente por ${unitName(unit)} (Bs)`}
                name="unit_price"
                type="number"
                min="0"
                step="0.000001"
                value={price}
                onChange={(event) => setPrice(event.target.value)}
                required
            />
            <p className="footnote">El nuevo precio se aplicará a los costos actuales. Las compras y ventas anteriores se conservan.</p>
        </FormModal>
    );
}
function IngredientsTable({ items, edit, archive }: { items: Ingredient[]; edit: (item: Ingredient) => void; archive: (item: Ingredient) => void }) {
    return (
        <div className="panel table-scroll">
            <table>
                <thead>
                    <tr>
                        <th>Insumo</th>
                        <th>Unidad base</th>
                        <th>Precio vigente</th>
                        <th>Acciones</th>
                    </tr>
                </thead>
                <tbody>
                    {items.map((item) => (
                        <tr key={item.id}>
                            <td>
                                <strong>{item.name}</strong>
                            </td>
                            <td>{unitName(item.base_unit)}</td>
                            <td>
                                {item.current_unit_price == null
                                    ? "Sin precio registrado"
                                    : `Bs ${Number(item.current_unit_price).toLocaleString("es-BO", { minimumFractionDigits: 2, maximumFractionDigits: 6 })} / ${unitName(item.base_unit)}`}
                            </td>
                            <td>
                                <div className="row-actions">
                                    <button className="button subtle compact" onClick={() => edit(item)}>
                                        Editar
                                    </button>
                                    <button className="button subtle compact" onClick={() => archive(item)}>
                                        Desactivar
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
