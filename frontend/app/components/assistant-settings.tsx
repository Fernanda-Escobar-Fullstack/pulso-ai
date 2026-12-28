"use client";

import { FormEvent, useEffect, useState } from "react";

type Settings = {
    model_id: string;
    system_prompt: string;
};

type Props = { businessId: string; token: string };

// Read only safe error messages from the API.
async function readResponse(response: Response): Promise<unknown> {
    const data: unknown = await response.json();
    if (!response.ok) {
        const error = data as { error?: { message?: string }; detail?: unknown };
        throw new Error(error.error?.message ?? "No se pudo actualizar. Revisa los valores y tus permisos de propietario.");
    }
    return data;
}

// Keep owner settings separate from the conversation form.
export function AssistantSettings({ businessId, token }: Props) {
    const [settings, setSettings] = useState<Settings | null>(null);
    const [error, setError] = useState("");
    const [notice, setNotice] = useState("");
    const [busy, setBusy] = useState(false);
    const root = `/api/v1/businesses/${businessId}/admin/assistant`;

    useEffect(() => {
        const controller = new AbortController();
        setSettings(null);
        setError("");
        setNotice("");
        const options = { headers: { Authorization: `Bearer ${token}` }, signal: controller.signal };
        fetch(`${root}/settings`, options)
            .then(readResponse)
            .then((values) => setSettings(values as Settings))
            .catch((caught: unknown) => {
                if (!controller.signal.aborted) setError(caught instanceof Error ? caught.message : "No se pudo cargar la configuración.");
            });
        return () => controller.abort();
    }, [root, token]);

    async function save(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        if (!settings) return;
        setBusy(true);
        setError("");
        setNotice("");
        try {
            const response = await fetch(`${root}/settings`, {
                method: "PATCH",
                headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
                body: JSON.stringify({ system_prompt: settings.system_prompt }),
            });
            setSettings((await readResponse(response)) as Settings);
            setNotice("Configuración del asistente actualizada.");
        } catch (caught) {
            setError(caught instanceof Error ? caught.message : "No se pudo guardar la configuración.");
        } finally {
            setBusy(false);
        }
    }

    return (
        <section className="manual-section">
            <h3>Configuración del asistente</h3>
            <p>Describe tu negocio y cómo quieres que te ayude Pulso.</p>
            {error && (
                <p className="error-box" role="alert">
                    {error}
                </p>
            )}
            {notice && (
                <p className="result-box" role="status">
                    {notice}
                </p>
            )}
            {settings && <SettingsForm settings={settings} setSettings={setSettings} save={save} busy={busy} />}
        </section>
    );
}

// Show only supported editable fields and the active model.
function SettingsForm({
    settings,
    setSettings,
    save,
    busy,
}: {
    settings: Settings;
    setSettings: (settings: Settings) => void;
    save: (event: FormEvent<HTMLFormElement>) => Promise<void>;
    busy: boolean;
}) {
    return (
        <form className="form-stack" onSubmit={save}>
            <label>
                Modelo
                <input value={settings.model_id} readOnly />
            </label>
            <label>
                Instrucciones de tu negocio
                <textarea
                    placeholder="Somos una hamburguesería. Responde en español y pregunta cuando falten datos."
                    value={settings.system_prompt}
                    maxLength={4000}
                    required
                    onChange={(event) => setSettings({ ...settings, system_prompt: event.target.value })}
                />
            </label>
            <button className="primary-button" disabled={busy}>
                {busy ? "Guardando..." : "Guardar configuración"}
            </button>
        </form>
    );
}
