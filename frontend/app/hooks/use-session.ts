import { useEffect, useState } from "react";
import { Api } from "../lib/api";
import type { Session, User } from "../lib/types";

// Restore only a server-validated bearer session, never a saved password.
export function useSession() {
    const [session, setSession] = useState<Session | null>(null);
    const [loading, setLoading] = useState(true);
    useEffect(() => {
        const token = sessionStorage.getItem("pulso_token");
        const controller = new AbortController();
        if (!token) {
            setLoading(false);
            return;
        }
        new Api(token)
            .get<User>("/auth/me", controller.signal)
            .then((user) => setSession({ access_token: token, user }))
            .catch(() => {
                if (!controller.signal.aborted) sessionStorage.removeItem("pulso_token");
            })
            .finally(() => {
                if (!controller.signal.aborted) setLoading(false);
            });
        return () => controller.abort();
    }, []);
    function login(value: Session) {
        sessionStorage.setItem("pulso_token", value.access_token);
        setSession(value);
    }
    async function logout() {
        if (session) await new Api(session.access_token).request("/auth/logout", { method: "POST" }).catch(() => undefined);
        sessionStorage.removeItem("pulso_token");
        setSession(null);
    }
    return { session, loading, login, logout };
}
