import type { Usage } from "../lib/types";
import { dateTime, quantity } from "../lib/format";
import { useResource } from "../hooks/use-resource";
import { useWorkspace } from "../ui/workspace-context";
import { Notice, PageTitle, Skeleton } from "../ui/primitives";

export function UsagePage() {
    const { api } = useWorkspace();
    const result = useResource<Usage | null>(api, `${api.root}/ai-usage`, null);
    return (
        <div className="page-content">
            <PageTitle
                title="Uso de IA"
                description="Consumo registrado de tu negocio."
                action={
                    <button className="button subtle" onClick={result.refresh}>
                        Actualizar
                    </button>
                }
            />
            <Notice error={result.error} />
            {result.loading ? <Skeleton /> : result.data && <UsageSummary usage={result.data} />}
        </div>
    );
}
function UsageSummary({ usage }: { usage: Usage }) {
    const latest = usage.entries[0];
    return (
        <>
            <section className="panel form-stack">
                <h2>Modelo</h2>
                <strong>{usage.model_id}</strong>
                <p>{latest ? `Última solicitud: ${dateTime(latest.created_at)}` : "Sin solicitudes registradas"}</p>
            </section>
            <div className="metric-grid">
                <UsageNumber label="Solicitudes" value={String(usage.requests)} />
                <UsageNumber label="Tokens consumidos" value={quantity(usage.total_tokens)} />
                <UsageNumber label="Completadas" value={String(usage.successful_requests)} />
                <UsageNumber label="Fallidas" value={String(usage.failed_requests)} />
            </div>
            <section className="panel form-stack">
                <h2>Límites</h2>
                <p>Límite disponible: No disponible.</p>
                <a className="link" href="https://aistudio.google.com/rate-limit?timeRange=last-28-days" target="_blank" rel="noopener noreferrer">
                    Ver límites en Google AI Studio
                </a>
                <p>Costo: No disponible.</p>
            </section>
            <details className="panel">
                <summary>Detalle de consumo</summary>
                <p>
                    Entrada: {quantity(usage.input_tokens)} · Salida: {quantity(usage.output_tokens)} · Interrumpidas: {usage.interrupted_requests}
                </p>
                <div className="table-scroll">
                    <table>
                        <thead>
                            <tr>
                                <th>Fecha</th>
                                <th>Tokens</th>
                                <th>Estado</th>
                            </tr>
                        </thead>
                        <tbody>
                            {usage.entries.map((entry) => (
                                <tr key={entry.id}>
                                    <td>{dateTime(entry.created_at)}</td>
                                    <td>{quantity(entry.total_tokens)}</td>
                                    <td>
                                        {{ success: "Completada", error: "Error", quota: "Límite alcanzado", interrupted: "Interrumpida" }[entry.status] ??
                                            "Sin información"}
                                    </td>
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </div>
            </details>
        </>
    );
}
function UsageNumber({ label, value }: { label: string; value: string }) {
    return (
        <article className="metric">
            <div>
                <span className="metric-label">{label}</span>
                <strong>{value}</strong>
            </div>
        </article>
    );
}
