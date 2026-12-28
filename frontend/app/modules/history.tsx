import { useState } from "react";
import type { Thread } from "../lib/types";
import { dateTime, threadTitle } from "../lib/format";
import { useResource } from "../hooks/use-resource";
import { useWorkspace } from "../ui/workspace-context";
import { Empty, Notice, PageTitle, Skeleton } from "../ui/primitives";
import { Icon } from "../ui/icons";

export function HistoryPage({ open }: { open: (thread: Thread) => void }) {
    const { api } = useWorkspace();
    const [search, setSearch] = useState("");
    const result = useResource<Thread[]>(api, `${api.root}/assistant/history`, []);
    const threads = result.data.filter((thread) => thread.messages.some((message) => message.text.toLocaleLowerCase().includes(search.toLocaleLowerCase())));
    return (
        <div className="page-content">
            <PageTitle title="Cada conversación cuenta." description="Vuelve a tus consultas y continúa donde lo dejaste." />
            <div className="search-box">
                <Icon name="search" />
                <input
                    aria-label="Buscar conversaciones"
                    value={search}
                    placeholder="Buscar en mis conversaciones…"
                    onChange={(event) => setSearch(event.target.value)}
                />
            </div>
            <Notice error={result.error} />
            {result.loading ? (
                <Skeleton />
            ) : threads.length ? (
                <div className="history-list">
                    {threads.map((thread) => (
                        <button key={thread.id} className="history-card" onClick={() => open(thread)}>
                            <span className="history-icon">
                                <Icon name="assistant" />
                            </span>
                            <div>
                                <h3>{threadTitle(thread.messages)}</h3>
                                <p>{thread.messages.at(-1)?.text.slice(0, 120) || "Sin mensajes"}</p>
                                <small>
                                    {dateTime(thread.created_at)} · {thread.messages.length} mensajes
                                </small>
                            </div>
                            <Icon name="arrow" />
                        </button>
                    ))}
                </div>
            ) : (
                <Empty icon="history" title={search ? "No encontramos esa conversación" : "Tu historial empieza con una pregunta"}>
                    <p>Las conversaciones que tengas con Pulso aparecerán aquí, con sus datos y archivos disponibles.</p>
                </Empty>
            )}
        </div>
    );
}
