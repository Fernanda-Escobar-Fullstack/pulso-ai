import type { PendingAction } from "../lib/types";
import { useWorkspace } from "../ui/workspace-context";
import { money, quantity, unitName } from "../lib/format";
import { ActionCorrection } from "../components/action-correction";
import { PrivateMedia } from "./media";
import { Icon } from "../ui/icons";

const labels: Record<string, string> = {
    photo_name: "Imagen",
    sold_at: "Fecha de venta",
    name: "Nombre",
    is_active: "Estado solicitado",
    affected_products: "Productos afectados",
    warning: "Aviso",
    expense_id: "Gasto",
    markup_percent: "Recargo sobre el costo (%)",
    gross_margin_percent: "Margen bruto (%)",
    unit_cost: "Costo por unidad",
    total_cost: "Costo total",
    production_cost: "Costo de producción",
    gross_profit: "Ganancia bruta",
    scenarios: "Escenarios",
    missing_prices: "Precios pendientes",
    product_id: "Producto",
    ingredient_id: "Insumo",
    ingredient_name: "Insumo",
    ingredient: "Insumo",
    product: "Producto",
    items: "Detalle",
    lines: "Detalle",
    quantity: "Cantidad",
    unit: "Unidad",
    units: "Unidades",
    total_price: "Precio total",
    sale_price: "Precio nuevo",
    unit_price: "Precio cobrado",
    base_unit: "Unidad base",
    amount: "Importe",
    category: "Categoría",
    cost_type: "Tipo de gasto",
    periodicity: "Frecuencia",
    period_start: "Desde",
    period_end: "Hasta",
    purchased_at: "Fecha de compra",
    supplier_note: "Proveedor / nota",
    preparation: "Preparación",
    yield_units: "Rendimiento",
};
export function DataFields({ values }: { values: Record<string, unknown> }) {
    const { catalog } = useWorkspace();
    function display(key: string, value: unknown): string {
        if (key === "is_active") return value ? "Activo" : "Archivado";
        if (value == null) return "Sin especificar";
        if (key === "expense_id") return catalog.expenses.find((item) => item.id === value)?.category ?? "Gasto seleccionado";
        if (key === "product_id") return catalog.products.find((item) => item.id === value)?.name ?? String(value);
        if (key === "ingredient_id")
            return catalog.ingredients.find((item) => item.id === value)?.name ?? String(values.ingredient_name ?? "Insumo seleccionado");
        if (["sale_price", "unit_price", "total_price", "amount", "price", "gross_profit", "unit_cost", "total_cost", "production_cost"].includes(key))
            return money(String(value));
        if (["unit", "base_unit"].includes(key)) return unitName(String(value));
        if (["quantity", "units", "yield_units"].includes(key)) return quantity(String(value));
        return (
            { fixed: "Fijo", variable: "Variable", monthly: "Mensual", one_time: "Una vez", weekly: "Semanal", yearly: "Anual" }[String(value)] ?? String(value)
        );
    }
    return (
        <dl className="data-fields">
            {Object.entries(values)
                .filter(
                    ([key]) =>
                        !["photo_id", "photo_content_type", "attachments", "transcripcion"].includes(key) &&
                        !(key === "ingredient_name" && values.ingredient_id !== undefined),
                )
                .map(([key, value]) => (
                    <div key={key} className={Array.isArray(value) ? "nested-fields" : ""}>
                        <dt>{labels[key] ?? key.replaceAll("_", " ")}</dt>
                        <dd>
                            {Array.isArray(value)
                                ? value.map((item, index) =>
                                      typeof item === "object" && item ? (
                                          <DataFields key={index} values={item as Record<string, unknown>} />
                                      ) : (
                                          <span key={index}>{String(item)}</span>
                                      ),
                                  )
                                : display(key, value)}
                        </dd>
                    </div>
                ))}
        </dl>
    );
}
const titles: Record<string, string> = {
    create_product_with_recipe: "Crear producto y receta",
    rename_ingredient: "Corregir nombre del insumo",
    rename_product: "Corregir nombre del producto",
    update_expense: "Corregir gasto",
    set_product_photo: "Actualizar imagen del producto",
    set_ingredient_active: "Cambiar disponibilidad del insumo",
    set_product_price: "Actualizar precio de venta",
    create_sale: "Registrar venta",
    create_ingredient: "Añadir insumo",
    create_ingredient_with_price: "Añadir insumo y precio",
    record_ingredient_price: "Registrar nuevo precio",
    create_product: "Crear producto",
    create_recipe: "Guardar receta",
    create_purchase: "Registrar compra",
    create_expense: "Registrar gasto",
};
export function ActionCard({
    action,
    busy,
    onResolve,
    onCorrect,
}: {
    action: PendingAction;
    busy: boolean;
    onResolve: (action: PendingAction, decision: "confirm" | "cancel") => Promise<void>;
    onCorrect: (action: PendingAction, preview: Record<string, unknown>) => Promise<void>;
}) {
    const { catalog } = useWorkspace();
    const product = catalog.products.find((item) => item.id === action.preview.product_id);
    return (
        <section className="action-card">
            <header>
                <span className="action-symbol">
                    <Icon name="check" size={18} />
                </span>
                <div>
                    <strong>{titles[action.action_type] ?? "Revisar operación"}</strong>
                    <small>Pendiente de tu confirmación</small>
                </div>
            </header>
            {action.action_type === "set_product_price" && (
                <p className="old-price">
                    Precio habitual actual: <strong>{money(product?.sale_price)}</strong>
                </p>
            )}
            {typeof action.preview.photo_id === "string" && (
                <PrivateMedia
                    asset={{
                        id: action.preview.photo_id,
                        name: String(action.preview.photo_name ?? "Imagen seleccionada"),
                        content_type: String(action.preview.photo_content_type ?? "image/jpeg"),
                        size_bytes: null,
                    }}
                />
            )}
            <DataFields values={action.preview} />
            <p className="safety-note">Se guardará únicamente esta operación. Revisa los datos antes de continuar.</p>
            <div className="button-row">
                <button className="button primary" disabled={busy} onClick={() => void onResolve(action, "confirm")}>
                    <Icon name="check" size={16} />
                    Confirmar
                </button>
                <button className="button subtle" disabled={busy} onClick={() => void onResolve(action, "cancel")}>
                    Cancelar
                </button>
            </div>
            <ActionCorrection key={JSON.stringify(action.preview)} preview={action.preview} busy={busy} onSave={(preview) => onCorrect(action, preview)} />
        </section>
    );
}
