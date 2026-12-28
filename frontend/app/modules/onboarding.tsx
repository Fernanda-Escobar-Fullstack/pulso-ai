import type { FormEvent } from "react";
import { Api } from "../lib/api";
import type { Business } from "../lib/types";
import { useTask } from "../hooks/use-resource";
import { Brand, Notice } from "../ui/primitives";
import { Icon } from "../ui/icons";

export function Onboarding({
    api,
    onCreated,
    logout,
    onCancel,
}: {
    api: Api;
    onCreated: (business: Business) => void;
    logout: () => void;
    onCancel?: () => void;
}) {
    const task = useTask();
    function submit(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        const data = new FormData(event.currentTarget);
        void task.run(
            async () =>
                onCreated(
                    await api.save<Business>("/businesses", {
                        name: data.get("name"),
                        business_type: data.get("type"),
                        currency: "BOB",
                        preferences: { language: "es" },
                    }),
                ),
            "",
        );
    }
    return (
        <main className="onboarding">
            <Brand />
            <section className="onboarding-card">
                <span className="step-label">TU PRIMER PASO</span>
                <h1>
                    Hagamos espacio
                    <br />
                    para tu negocio.
                </h1>
                <p>Cuéntanos lo básico. Después podrás empezar a registrar tus productos y conversar con Pulso.</p>
                <form className="form-stack" onSubmit={submit}>
                    <label>
                        Nombre del negocio
                        <input name="name" placeholder="Por ejemplo, Café de la esquina" minLength={2} maxLength={160} required autoFocus />
                    </label>
                    <label>
                        Tipo de negocio
                        <select name="type">
                            <option value="cafe">Cafetería</option>
                            <option value="bakery">Panadería y pastelería</option>
                            <option value="restaurant">Restaurante</option>
                            <option value="food_business">Otro negocio gastronómico</option>
                        </select>
                    </label>
                    <Notice error={task.error} />
                    <button className="button primary" disabled={task.busy}>
                        {task.busy ? "Creando tu espacio…" : "Crear mi espacio"}
                        <Icon name="arrow" />
                    </button>
                </form>
            </section>
            {onCancel && (
                <button className="button subtle" onClick={onCancel}>
                    Volver a mis negocios
                </button>
            )}
            <button className="link muted" onClick={logout}>
                Cerrar sesión
            </button>
        </main>
    );
}
