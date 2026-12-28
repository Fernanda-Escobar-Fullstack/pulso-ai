import { useEffect, useState } from "react";
import type { Ingredient, PendingAction } from "../lib/types";
import { useWorkspace } from "../ui/workspace-context";
import { useResource, useTask } from "../hooks/use-resource";
import { Modal, Notice } from "../ui/primitives";
import { ActionCard } from "../chat/action-card";

export function IngredientLifecycle({ ingredient, active, onClose }: { ingredient: Ingredient; active: boolean; onClose: () => void }) {
    const { api, refresh, notify } = useWorkspace();
    const task = useTask();
    const [action, setAction] = useState<PendingAction | null>(null);
    async function prepare() {
        await task.run(async () =>
            setAction(await api.save<PendingAction>(`${api.root}/ingredient-lifecycle/preview`, { ingredient_id: ingredient.id, is_active: active })),
        );
    }
    return (
        <Modal title={active ? "Reactivar insumo" : "Desactivar insumo"} onClose={onClose}>
            <p>{ingredient.name}. Se conservarán las compras y las ventas históricas.</p>
            <Notice error={task.error} />
            {!action ? (
                <button className="button primary" disabled={task.busy} onClick={() => void prepare()}>
                    Revisar productos afectados
                </button>
            ) : (
                <ActionCard
                    action={action}
                    busy={task.busy}
                    onCorrect={async (current, preview) => {
                        setAction(await api.save<PendingAction>(`${api.root}/assistant/actions/${current.id}`, { preview }, "PATCH"));
                    }}
                    onResolve={async (current, decision) => {
                        await task.run(async () => {
                            await api.request(`${api.root}/assistant/actions/${current.id}/${decision}`, { method: "POST" });
                            refresh();
                            notify(decision === "confirm" ? "Insumo actualizado." : "Operación cancelada.");
                            onClose();
                        });
                    }}
                />
            )}
        </Modal>
    );
}

export function ArchivedIngredients() {
    const { api, catalog, business } = useWorkspace();
    const archived = useResource<Ingredient[]>(api, `${api.root}/ingredient-lifecycle/archived`, []);
    const visible = archived.data.filter((item) => !business.preferences?.hidden_archived_ingredient_ids?.includes(item.id));
    const [selected, setSelected] = useState<Ingredient | null>(null);
    useEffect(() => {
        archived.refresh();
    }, [catalog.ingredients, archived.refresh]);
    return (
        <details className="panel">
            <summary>Insumos archivados · Reactivar un nombre existente</summary>
            <Notice error={archived.error} />
            {visible.map((item) => (
                <div className="button-row" key={item.id}>
                    <span>{item.name}</span>
                    <button className="button subtle" onClick={() => setSelected(item)}>
                        Reactivar
                    </button>
                </div>
            ))}
            {!archived.loading && !visible.length && <p>No hay insumos archivados.</p>}
            {selected && (
                <IngredientLifecycle
                    ingredient={selected}
                    active
                    onClose={() => {
                        setSelected(null);
                        archived.refresh();
                    }}
                />
            )}
        </details>
    );
}
