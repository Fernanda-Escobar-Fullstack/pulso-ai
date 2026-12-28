import { useState } from "react";
import type { StoredFile, Thread } from "../lib/types";
import { dateTime } from "../lib/format";
import { useResource, useTask } from "../hooks/use-resource";
import { useWorkspace } from "../ui/workspace-context";
import { Empty, Modal, Notice, PageTitle, Skeleton } from "../ui/primitives";
import { PrivateMedia } from "../chat/media";
import { Icon } from "../ui/icons";

export function FilesPage({ open, onChat }: { open: (thread: Thread) => void; onChat: () => void }) {
    const { api, refresh } = useWorkspace();
    const result = useResource<StoredFile[]>(api, `${api.root}/files`, []);
    const [search, setSearch] = useState("");
    const [type, setType] = useState("all");
    const [deleting, setDeleting] = useState<StoredFile | null>(null);
    const task = useTask();
    const files = result.data.filter(
        (file) => file.name.toLocaleLowerCase().includes(search.toLocaleLowerCase()) && (type === "all" || file.content_type.startsWith(type)),
    );
    function remove() {
        if (deleting)
            void task.run(async () => {
                await api.remove(`${api.root}/files/${deleting.id}`);
                setDeleting(null);
                result.refresh();
                refresh();
            }, "Archivo eliminado. Los registros de negocio se conservaron.");
    }
    function showThread(id: string) {
        void task.run(async () => open(await readThread(api, id)), "");
    }
    return (
        <div className="page-content">
            <PageTitle
                title="Tus archivos, en su lugar."
                description="Una biblioteca privada de las imágenes y audios de tu negocio."
                action={
                    <button className="button primary" onClick={onChat}>
                        <Icon name="plus" size={18} />
                        Adjuntar en el asistente
                    </button>
                }
            />
            <div className="filter-row">
                <div className="search-box">
                    <Icon name="search" />
                    <input aria-label="Buscar archivos" placeholder="Buscar por nombre…" value={search} onChange={(event) => setSearch(event.target.value)} />
                </div>
                <select aria-label="Tipo de archivo" value={type} onChange={(event) => setType(event.target.value)}>
                    <option value="all">Todos los archivos</option>
                    <option value="image/">Imágenes</option>
                    <option value="audio/">Audios</option>
                </select>
            </div>
            <Notice error={result.error || task.error} notice={task.notice} />
            {result.loading ? (
                <Skeleton />
            ) : files.length ? (
                <div className="file-grid">
                    {files.map((file) => (
                        <LibraryCard key={file.id} file={file} setDeleting={setDeleting} showThread={showThread} />
                    ))}
                </div>
            ) : (
                <Empty icon="files" title={search || type !== "all" ? "No hay archivos con ese filtro" : "Un espacio para tus archivos"}>
                    <p>Las fotos y notas de voz que envíes a Pulso se guardarán aquí de forma privada.</p>
                </Empty>
            )}
            {deleting && (
                <Modal title="¿Eliminar este archivo?" onClose={() => setDeleting(null)}>
                    <p>
                        Se eliminará <strong>{deleting.name}</strong> de la biblioteca y dejará de estar disponible en sus mensajes o como foto de producto. No
                        se eliminarán compras, ventas ni registros financieros.
                    </p>
                    <Notice error={task.error} />
                    <div className="button-row">
                        <button className="button danger" disabled={task.busy} onClick={remove}>
                            Eliminar archivo
                        </button>
                        <button className="button subtle" onClick={() => setDeleting(null)}>
                            Conservar archivo
                        </button>
                    </div>
                </Modal>
            )}
        </div>
    );
}

function LibraryCard({ file, setDeleting, showThread }: { file: StoredFile; setDeleting: (file: StoredFile) => void; showThread: (id: string) => void }) {
    return (
        <article className="panel library-card" key={file.id}>
            <PrivateMedia asset={file} />
            <div className="library-caption">
                <span>{dateTime(file.created_at)}</span>
                <button className="icon-button danger" onClick={() => setDeleting(file)} aria-label={`Eliminar ${file.name}`}>
                    <Icon name="trash" size={17} />
                </button>
            </div>
            {file.thread_id && (
                <button className="link file-thread" onClick={() => showThread(file.thread_id!)}>
                    <Icon name="assistant" size={15} />
                    {file.conversation_title ?? "Ver conversación"}
                </button>
            )}
        </article>
    );
}

async function readThread(api: import("../lib/api").Api, id: string): Promise<Thread> {
    const threads = await api.get<Thread[]>(`${api.root}/assistant/history`);
    const thread = threads.find((item) => item.id === id);
    if (!thread) throw new Error("La conversación no está disponible.");
    return thread;
}
