import { useEffect, useRef, useId } from "react";
import type { ReactNode } from "react";
import { Icon } from "./icons";

export function Brand({ small = false }: { small?: boolean }) {
    return (
        <div className={`brand ${small ? "small" : ""}`}>
            <img src="/pulso-logo.png" alt="" />
            <strong>
                Pulso
            </strong>
        </div>
    );
}
export function Notice({ error, notice }: { error?: string; notice?: string }) {
    return (
        <>
            {error && (
                <div className="alert error" role="alert">
                    {error}
                </div>
            )}
            {notice && (
                <div className="alert success" role="status">
                    <Icon name="check" size={18} />
                    {notice}
                </div>
            )}
        </>
    );
}
export function Empty({ icon = "files", title, children }: { icon?: string; title: string; children?: ReactNode }) {
    return (
        <div className="empty">
            <span className="empty-icon">
                <Icon name={icon} size={28} />
            </span>
            <h3>{title}</h3>
            <div>{children}</div>
        </div>
    );
}
export function Skeleton() {
    return (
        <div className="skeleton-grid" aria-label="Cargando datos" role="status">
            {[1, 2, 3].map((item) => (
                <div className="skeleton" key={item} />
            ))}
        </div>
    );
}
export function PageTitle({ title, description, action }: { title: string; description: string; action?: ReactNode }) {
    return (
        <div className="page-title">
            <div>
                <h1>{title}</h1>
                <p>{description}</p>
            </div>
            {action}
        </div>
    );
}
export function Metric({ label, value, note, icon = "analysis" }: { label: string; value: string; note: string; icon?: string }) {
    return (
        <article className="metric">
            <span className="metric-icon">
                <Icon name={icon} />
            </span>
            <div>
                <span className="metric-label">{label}</span>
                <strong>{value}</strong>
                <small>{note}</small>
            </div>
        </article>
    );
}
// Use the browser dialog for focus trapping, Escape, and focus restoration.
export function Modal({ title, children, onClose, wide = false }: { title: string; children: ReactNode; onClose: () => void; wide?: boolean }) {
    const titleId = useId();
    const ref = useRef<HTMLDialogElement>(null);
    useEffect(() => {
        const dialog = ref.current;
        dialog?.showModal();
        return () => dialog?.close();
    }, []);
    return (
        <dialog
            ref={ref}
            className={`modal ${wide ? "wide" : ""}`}
            onCancel={onClose}
            onClick={(event) => {
                if (event.target === event.currentTarget) onClose();
            }}
            aria-labelledby={titleId}
        >
            <header>
                <h2 id={titleId}>{title}</h2>
                <button className="icon-button" type="button" onClick={onClose} aria-label="Cerrar ventana">
                    <Icon name="close" />
                </button>
            </header>
            {children}
        </dialog>
    );
}
export function UnitOptions() {
    return (
        <>
            {[
                ["kg", "Kilogramo (kg)"],
                ["g", "Gramo (g)"],
                ["l", "Litro (L)"],
                ["ml", "Mililitro (ml)"],
                ["unit", "Unidad"],
            ].map(([value, label]) => (
                <option key={value} value={value}>
                    {label}
                </option>
            ))}
        </>
    );
}
