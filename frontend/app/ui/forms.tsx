import { useState } from "react";
import type { FormEvent, InputHTMLAttributes, ReactNode } from "react";
import { useTask } from "../hooks/use-resource";
import { useWorkspace } from "./workspace-context";
import { Modal, Notice, UnitOptions } from "./primitives";
import { Icon } from "./icons";
import type { Line } from "../lib/types";

export function Field({ label, ...props }: InputHTMLAttributes<HTMLInputElement> & { label: string }) {
    return (
        <label>
            {label}
            <input {...props} />
        </label>
    );
}
export function UnitField({ name = "unit", value = "kg", label = "Unidad" }: { name?: string; value?: string; label?: string }) {
    return (
        <label>
            {label}
            <select name={name} defaultValue={value}>
                <UnitOptions />
            </select>
        </label>
    );
}
export function FormModal({
    title,
    children,
    onSave,
    onClose,
    submit = "Guardar",
    wide = false,
}: {
    title: string;
    children: ReactNode;
    onSave: (data: FormData) => Promise<void>;
    onClose: () => void;
    submit?: string;
    wide?: boolean;
}) {
    const task = useTask();
    const { refresh, notify } = useWorkspace();
    const [review, setReview] = useState<{ data: FormData; rows: { label: string; value: string }[] } | null>(null);
    function save(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        const form = event.currentTarget;
        const rows = Array.from(form.querySelectorAll<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>("input, select, textarea"))
            .filter((field) => field.type !== "hidden")
            .map((field) => ({
                label: field.getAttribute("aria-label") || field.closest("label")?.firstChild?.textContent?.trim() || field.name || "Dato",
                value: field instanceof HTMLSelectElement ? field.selectedOptions[0]?.textContent || field.value : field.value,
            }));
        setReview({ data: new FormData(form), rows });
    }
    function confirm() {
        if (!review) return;
        void task.run(async () => {
            await onSave(review.data);
            refresh();
            notify("Información guardada correctamente.");
            onClose();
        });
    }
    return (
        <Modal title={title} onClose={onClose} wide={wide}>
            <form className="form-stack" onSubmit={save}>
                <div hidden={!!review}>{children}</div>
                {review && <FormReview rows={review.rows} />}
                <Notice error={task.error} />
                <footer className="modal-footer">
                    <button className="button subtle" type="button" onClick={onClose}>
                        Cancelar
                    </button>
                    {review ? (
                        <>
                            <button className="button subtle" type="button" disabled={task.busy} onClick={() => setReview(null)}>
                                Corregir
                            </button>
                            <button className="button primary" type="button" disabled={task.busy} onClick={confirm}>
                                {task.busy ? "Guardando…" : "Confirmar y guardar"}
                            </button>
                        </>
                    ) : (
                        <button className="button primary" disabled={task.busy}>
                            Revisar · {submit}
                        </button>
                    )}
                </footer>
            </form>
        </Modal>
    );
}
export function DeleteDialog({
    title,
    description,
    onDelete,
    onClose,
}: {
    title: string;
    description: string;
    onDelete: () => Promise<void>;
    onClose: () => void;
}) {
    const task = useTask();
    const { refresh, notify } = useWorkspace();
    return (
        <Modal title={title} onClose={onClose}>
            <p>{description}</p>
            <Notice error={task.error} />
            <div className="button-row">
                <button
                    className="button danger"
                    disabled={task.busy}
                    onClick={() =>
                        void task.run(async () => {
                            await onDelete();
                            refresh();
                            notify("Operación completada.");
                            onClose();
                        })
                    }
                >
                    Confirmar
                </button>
                <button className="button subtle" onClick={onClose}>
                    Cancelar
                </button>
            </div>
        </Modal>
    );
}
// Share line editing while leaving every financial calculation on the backend.
export function LineEditor({
    lines,
    setLines,
    options,
    mode,
}: {
    lines: Line[];
    setLines: (lines: Line[]) => void;
    options: { id: string; name: string; sale_price?: string | null; base_unit?: string }[];
    mode: "recipe" | "purchase" | "sale";
}) {
    function update(index: number, field: keyof Line, value: string) {
        setLines(lines.map((line, position) => (position === index ? { ...line, [field]: value } : line)));
    }
    function select(index: number, id: string) {
        const option = options.find((item) => item.id === id);
        setLines(
            lines.map((line, position) =>
                position === index
                    ? { ...line, itemId: id, price: mode === "sale" ? (option?.sale_price ?? "") : line.price, unit: option?.base_unit ?? line.unit }
                    : line,
            ),
        );
    }
    return (
        <div className="line-editor">
            {lines.map((line, index) => (
                <LineFields
                    key={index}
                    line={line}
                    index={index}
                    mode={mode}
                    options={options}
                    update={update}
                    select={select}
                    canRemove={lines.length > 1}
                    onRemove={() => setLines(lines.filter((_, position) => position !== index))}
                />
            ))}
            <button className="button subtle" type="button" onClick={() => setLines([...lines, { itemId: "", quantity: "1", unit: "kg", price: "" }])}>
                <Icon name="plus" size={16} />
                Añadir {mode === "sale" ? "producto" : "insumo"}
            </button>
        </div>
    );
}

function LineFields({
    line,
    index,
    mode,
    options,
    update,
    select,
    canRemove,
    onRemove,
}: {
    line: Line;
    index: number;
    mode: "recipe" | "purchase" | "sale";
    options: Parameters<typeof LineEditor>[0]["options"];
    update: (index: number, field: keyof Line, value: string) => void;
    select: (index: number, id: string) => void;
    canRemove: boolean;
    onRemove: () => void;
}) {
    return (
        <div className="line-fields" key={index}>
            <label>
                {mode === "sale" ? "Producto" : "Insumo"}
                <select value={line.itemId} required onChange={(event) => select(index, event.target.value)}>
                    <option value="">Selecciona…</option>
                    {options.map((option) => (
                        <option key={option.id} value={option.id}>
                            {option.name}
                        </option>
                    ))}
                </select>
            </label>
            <label>
                Cantidad
                <input
                    type="number"
                    min="0.001"
                    step="0.001"
                    value={line.quantity}
                    onChange={(event) => update(index, "quantity", event.target.value)}
                    required
                />
            </label>
            {mode !== "sale" && (
                <label>
                    Unidad
                    <select value={line.unit} onChange={(event) => update(index, "unit", event.target.value)}>
                        <UnitOptions />
                    </select>
                </label>
            )}
            {mode !== "recipe" && (
                <label>
                    {mode === "sale" ? "Precio cobrado / unidad (Bs)" : "Precio total (Bs)"}
                    <input
                        type="number"
                        min="0"
                        step="0.01"
                        value={line.price}
                        onChange={(event) => update(index, "price", event.target.value)}
                        placeholder={mode === "sale" ? "Indica un precio" : "0.00"}
                        required
                    />
                </label>
            )}
            {canRemove && (
                <button type="button" className="icon-button danger" onClick={onRemove} aria-label={`Quitar línea ${index + 1}`}>
                    <Icon name="close" size={17} />
                </button>
            )}
        </div>
    );
}

function FormReview({ rows }: { rows: { label: string; value: string }[] }) {
    return (
        <section className="form-stack">
            <h3>Revisa antes de guardar</h3>
            <dl className="data-fields">
                {rows.map((row, index) => (
                    <div key={index}>
                        <dt>{row.label}</dt>
                        <dd>{row.value || "Sin especificar"}</dd>
                    </div>
                ))}
            </dl>
            <p>Estos datos se guardarán al confirmar. Puedes volver y corregirlos.</p>
        </section>
    );
}
