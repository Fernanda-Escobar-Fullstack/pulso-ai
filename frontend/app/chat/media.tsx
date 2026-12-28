import { useEffect, useState } from "react";
import type { Attachment } from "../lib/types";
import { fileSize } from "../lib/format";
import { useWorkspace } from "../ui/workspace-context";
import { Icon } from "../ui/icons";
import { Modal } from "../ui/primitives";

// Create short-lived object URLs and release their bytes when the view closes.
export function MediaView({ source, name, type, size, onRemove }: { source: string; name: string; type: string; size?: number | null; onRemove?: () => void }) {
    const [expanded, setExpanded] = useState(false);
    return (
        <div className={`media-card ${type.startsWith("audio/") ? "audio-card" : ""}`}>
            {type.startsWith("image/") ? (
                <button className="image-preview" onClick={() => setExpanded(true)} type="button" aria-label={`Ampliar ${name}`}>
                    <img src={source} alt={name} loading="lazy" />
                </button>
            ) : (
                <audio controls src={source} preload="metadata" aria-label={`Reproducir ${name}`} />
            )}
            <div className="media-caption">
                <span title={name}>
                    {name}
                    <small>{fileSize(size ?? null)}</small>
                </span>
                {onRemove && (
                    <button className="icon-button" type="button" onClick={onRemove} aria-label={`Quitar ${name}`}>
                        <Icon name="close" size={16} />
                    </button>
                )}
            </div>
            {expanded && (
                <Modal title={name} onClose={() => setExpanded(false)} wide>
                    <img className="expanded-image" src={source} alt={name} />
                </Modal>
            )}
        </div>
    );
}
export function LocalMedia({ file, onRemove }: { file: File; onRemove?: () => void }) {
    const [url, setUrl] = useState("");
    useEffect(() => {
        const source = URL.createObjectURL(file);
        setUrl(source);
        return () => URL.revokeObjectURL(source);
    }, [file]);
    return url ? <MediaView source={url} name={file.name} type={file.type} size={file.size} onRemove={onRemove} /> : null;
}
export function PrivateMedia({ asset, compact = false }: { asset: Attachment; compact?: boolean }) {
    const { api } = useWorkspace();
    const [url, setUrl] = useState("");
    const [error, setError] = useState("");
    useEffect(() => {
        const state = { url: "" };
        const controller = new AbortController();
        setError("");
        setUrl("");
        api.raw(`${api.root}/files/${asset.id}/content`, { signal: controller.signal })
            .then((response) => response.blob())
            .then((blob) => {
                if (controller.signal.aborted) return;
                state.url = URL.createObjectURL(blob);
                setUrl(state.url);
            })
            .catch(() => {
                if (!controller.signal.aborted) setError("Archivo eliminado o no disponible.");
            });
        return () => {
            controller.abort();
            if (state.url) URL.revokeObjectURL(state.url);
        };
    }, [api, asset.id]);
    if (error)
        return (
            <span className="file-unavailable">
                <Icon name="files" size={16} />
                {error}
            </span>
        );
    if (!url) return <span className="media-loading skeleton" aria-label="Cargando archivo" />;
    if (compact && asset.content_type.startsWith("image/")) return <img className="product-photo" src={url} alt={asset.name} loading="lazy" />;
    return <MediaView source={url} name={asset.name} type={asset.content_type} size={asset.size_bytes} />;
}

export function messageAttachments(details: Record<string, unknown> | null | undefined): Attachment[] {
    const items = details?.attachments;
    if (!Array.isArray(items)) return [];
    return items.filter(
        (item): item is Attachment => typeof item === "object" && item !== null && typeof item.id === "string" && typeof item.content_type === "string",
    );
}
