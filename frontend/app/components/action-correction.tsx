"use client";

import { useState } from "react";
import type { FormEvent } from "react";
import { useWorkspace } from "../ui/workspace-context";
import { UnitOptions } from "../ui/primitives";
import { localTime } from "../lib/format";

type Props = { preview: Record<string, unknown>; onSave: (preview: Record<string, unknown>) => Promise<void>; busy: boolean };
const labels: Record<string, string> = {
    name: "Nombre",
    ingredient_name: "Nombre del insumo",
    quantity: "Cantidad",
    units: "Unidades",
    base_unit: "Unidad base",
    unit: "Unidad",
    unit_price: "Precio cobrado por unidad (Bs)",
    sale_price: "Precio habitual (Bs)",
    total_price: "Precio total (Bs)",
    amount: "Importe (Bs)",
    category: "Categoría",
    yield_units: "Porciones",
    preparation: "Preparación",
    supplier_note: "Proveedor o nota",
    purchased_at: "Fecha de compra",
    period_start: "Desde",
    period_end: "Hasta",
    cost_type: "Tipo de gasto",
    periodicity: "Frecuencia",
};

// Update only a preview; saving these fields does not confirm its business action.
export function ActionCorrection({ preview, onSave, busy }: Props) {
    const [values, setValues] = useState(preview);
    const [error, setError] = useState("");
    async function save(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        setError("");
        try {
            await onSave(values);
        } catch (caught) {
            setError(caught instanceof Error ? caught.message : "No se pudo corregir la vista previa.");
        }
    }
    return (
        <details className="correction-panel">
            <summary>Corregir datos antes de confirmar</summary>
            <form className="form-stack" onSubmit={save}>
                <CorrectionFields values={values} onChange={setValues} />
                {error && (
                    <p className="error-box" role="alert">
                        {error}
                    </p>
                )}
                <p className="footnote">Guarda la corrección, revisa la vista previa y después confirma la operación.</p>
                <button type="submit" className="button subtle" disabled={busy}>
                    Guardar corrección
                </button>
            </form>
        </details>
    );
}
function CorrectionFields({ values, onChange }: { values: Record<string, unknown>; onChange: (values: Record<string, unknown>) => void }) {
    const { catalog } = useWorkspace();
    function change(key: string, value: unknown) {
        onChange({ ...values, [key]: value });
    }
    function selectIngredient(id: string) {
        const ingredient = catalog.ingredients.find((item) => item.id === id);
        onChange({
            ...values,
            ingredient_id: id,
            ...(values.ingredient_name !== undefined ? { ingredient_name: ingredient?.name ?? values.ingredient_name } : {}),
        });
    }
    return (
        <div className="correction-fields">
            {Object.entries(values)
                .filter(
                    ([key]) =>
                        ![
                            "photo_id",
                            "photo_name",
                            "photo_content_type",
                            "ingredient_name",
                            "affected_products",
                            "warning",
                            "unit_cost",
                            "total_cost",
                            "missing_prices",
                        ].includes(key),
                )
                .map(([key, value]) => {
                    if (key === "is_active")
                        return (
                            <label key={key}>
                                Estado
                                <select value={String(value)} onChange={(event) => change(key, event.target.value === "true")}>
                                    <option value="true">Activo</option>
                                    <option value="false">Archivado</option>
                                </select>
                            </label>
                        );
                    if (Array.isArray(value))
                        return (
                            <div key={key}>
                                {value.map((item, index) =>
                                    typeof item === "object" && item !== null ? (
                                        <fieldset key={index}>
                                            <legend>Elemento {index + 1}</legend>
                                            <CorrectionFields
                                                values={item as Record<string, unknown>}
                                                onChange={(updated) =>
                                                    change(
                                                        key,
                                                        value.map((row, position) => (position === index ? updated : row)),
                                                    )
                                                }
                                            />
                                        </fieldset>
                                    ) : null,
                                )}
                            </div>
                        );
                    if (key === "product_id" || key === "ingredient_id")
                        return (
                            <label key={key}>
                                {key === "product_id" ? "Producto" : "Insumo"}
                                <select
                                    value={String(value ?? "")}
                                    onChange={(event) => (key === "ingredient_id" ? selectIngredient(event.target.value) : change(key, event.target.value))}
                                >
                                    {key === "ingredient_id" && !catalog.ingredients.some((item) => item.id === value) && (
                                        <option value={String(value)}>{String(values.ingredient_name ?? "Insumo archivado")}</option>
                                    )}
                                    {(key === "product_id" ? catalog.products : catalog.ingredients).map((item) => (
                                        <option value={item.id} key={item.id}>
                                            {item.name}
                                        </option>
                                    ))}
                                </select>
                            </label>
                        );
                    if (["unit", "base_unit", "cost_type", "periodicity"].includes(key))
                        return <CorrectionChoice key={key} field={key} value={value} onChange={(updated) => change(key, updated)} />;
                    return <CorrectionInput key={key} field={key} value={value} onChange={(updated) => change(key, updated)} />;
                })}
        </div>
    );
}
function CorrectionInput({ field, value, onChange }: { field: string; value: unknown; onChange: (value: string | null) => void }) {
    const numeric = ["quantity", "units", "yield_units", "unit_price", "sale_price", "total_price", "amount"].includes(field);
    const date = field === "period_start" || field === "period_end";
    const dateTime = field === "purchased_at";
    return (
        <label>
            {labels[field] ?? field.replaceAll("_", " ")}
            {field === "preparation" ? (
                <textarea value={String(value ?? "")} onChange={(event) => onChange(event.target.value)} />
            ) : (
                <input
                    type={numeric ? "number" : date ? "date" : dateTime ? "datetime-local" : "text"}
                    step={numeric ? "0.001" : undefined}
                    min={numeric ? "0" : undefined}
                    value={dateTime && value ? localTime(String(value)) : String(value ?? "")}
                    onChange={(event) => onChange(dateTime && event.target.value ? new Date(event.target.value).toISOString() : event.target.value || null)}
                />
            )}
        </label>
    );
}

function CorrectionChoice({ field, value, onChange }: { field: string; value: unknown; onChange: (value: string) => void }) {
    const unit = field === "unit" || field === "base_unit";
    const options =
        field === "cost_type"
            ? [
                  ["fixed", "Fijo"],
                  ["variable", "Variable"],
              ]
            : [
                  ["one_time", "Una vez"],
                  ["weekly", "Semanal"],
                  ["monthly", "Mensual"],
                  ["yearly", "Anual"],
              ];
    return (
        <label>
            {labels[field]}
            <select value={String(value ?? (unit ? "unit" : ""))} onChange={(event) => onChange(event.target.value)}>
                {unit ? (
                    <UnitOptions />
                ) : (
                    options.map(([id, label]) => (
                        <option key={id} value={id}>
                            {label}
                        </option>
                    ))
                )}
            </select>
        </label>
    );
}
