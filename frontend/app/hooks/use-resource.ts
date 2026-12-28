import { useCallback, useEffect, useState, useRef } from "react";
import { Api, errorText } from "../lib/api";

// Cancel stale requests when the business or view changes.
export function useResource<T>(api: Api, path: string, initial: T) {
    const [data, setData] = useState<T>(initial);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState("");
    const [version, setVersion] = useState(0);
    const refresh = useCallback(() => setVersion((value) => value + 1), []);
    useEffect(() => {
        const controller = new AbortController();
        setLoading(true);
        setError("");
        api.get<T>(path, controller.signal)
            .then((value) => {
                if (!controller.signal.aborted) setData(value);
            })
            .catch((caught: unknown) => {
                if (!controller.signal.aborted) setError(errorText(caught));
            })
            .finally(() => {
                if (!controller.signal.aborted) setLoading(false);
            });
        return () => controller.abort();
    }, [api, path, version]);
    return { data, setData, loading, error, refresh };
}

export function useTask() {
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState("");
    const [notice, setNotice] = useState("");
    const inFlight = useRef(false);
    async function run(task: () => Promise<void>, message = "Cambios guardados correctamente.") {
        if (inFlight.current) return;
        inFlight.current = true;
        setBusy(true);
        setError("");
        setNotice("");
        try {
            await task();
            setNotice(message);
        } catch (caught) {
            setError(errorText(caught));
        } finally {
            inFlight.current = false;
            setBusy(false);
        }
    }
    return { busy, error, notice, run, setError };
}
