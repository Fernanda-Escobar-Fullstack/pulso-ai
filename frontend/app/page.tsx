"use client";

import { useMemo, useState } from "react";
import { Api } from "./lib/api";
import type { Business, Session } from "./lib/types";
import { useSession } from "./hooks/use-session";
import { useResource } from "./hooks/use-resource";
import { AuthPage } from "./modules/auth";
import { Onboarding } from "./modules/onboarding";
import { WorkspaceProvider } from "./ui/workspace-context";
import { WorkspaceShell } from "./ui/workspace-shell";
import { Brand, Notice, Skeleton } from "./ui/primitives";

export default function Home() {
    const auth = useSession();
    if (auth.loading)
        return (
            <main className="boot-screen">
                <Brand />
                <Skeleton />
            </main>
        );
    if (!auth.session) return <AuthPage onLogin={auth.login} />;
    return <BusinessGate session={auth.session} logout={() => void auth.logout()} />;
}
function BusinessGate({ session, logout }: { session: Session; logout: () => void }) {
    const api = useMemo(() => new Api(session.access_token), [session.access_token]);
    const businesses = useResource<Business[]>(api, "/businesses", []);
    const [selected, setSelected] = useState("");
    const [creating, setCreating] = useState(false);
    const active = businesses.data.find((item) => item.id === selected) ?? businesses.data[0];
    if (businesses.loading)
        return (
            <main className="boot-screen">
                <Brand />
                <Skeleton />
            </main>
        );
    if (businesses.error)
        return (
            <main className="boot-screen">
                <Brand />
                <Notice error={businesses.error} />
                <button className="button primary" onClick={businesses.refresh}>
                    Volver a intentar
                </button>
                <button className="button subtle" onClick={logout}>
                    Cerrar sesión
                </button>
            </main>
        );
    if (!active || creating)
        return (
            <Onboarding
                api={api}
                logout={logout}
                onCancel={active ? () => setCreating(false) : undefined}
                onCreated={(business) => {
                    businesses.setData([...businesses.data, business]);
                    setSelected(business.id);
                    setCreating(false);
                }}
            />
        );
    return (
        <WorkspaceProvider key={`${session.user.id}:${active.id}`} business={active} session={session}>
            <WorkspaceShell businesses={businesses.data} selectBusiness={setSelected} addBusiness={() => setCreating(true)} logout={logout} />
        </WorkspaceProvider>
    );
}
