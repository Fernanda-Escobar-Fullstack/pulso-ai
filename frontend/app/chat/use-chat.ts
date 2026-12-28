import type { Dispatch, SetStateAction, RefObject } from "react";
import type { Api } from "../lib/api";
import { useEffect, useRef, useState } from "react";
import { consumeEvents } from "../stream-events";
import { errorText } from "../lib/api";
import type { Message, PendingAction, Reply, Thread } from "../lib/types";
import { useWorkspace } from "../ui/workspace-context";

export function useChat(selected: Thread | undefined, reset: number) {
    const { api, refresh } = useWorkspace();
    const [messages, setMessages] = useState<Message[]>([]);
    const [threadId, setThreadId] = useState<string | null>(null);
    const [busy, setBusy] = useState(false);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState("");
    const controller = useRef<AbortController | null>(null);
    useEffect(() => {
        const request = new AbortController();
        controller.current?.abort();
        setError("");
        if (selected || reset > 0) {
            setMessages(selected?.messages ?? []);
            setThreadId(selected?.id ?? null);
            setLoading(false);
            return;
        }
        api.get<Thread[]>(`${api.root}/assistant/history`, request.signal)
            .then((threads) => {
                if (request.signal.aborted) return;
                const recent = threads[0];
                setMessages(recent?.messages ?? []);
                setThreadId(recent?.id ?? null);
            })
            .catch((caught: unknown) => {
                if (!request.signal.aborted) setError(errorText(caught));
            })
            .finally(() => {
                if (!request.signal.aborted) setLoading(false);
            });
        return () => request.abort();
    }, [api, selected, reset]);
    useEffect(() => () => controller.current?.abort(), []);
    function applyReply(reply: Reply, id: string) {
        setThreadId(reply.thread_id);
        setMessages((items) => items.map((item) => replyMessage(item, id, reply)));
    }
    async function resolve(action: PendingAction, decision: "confirm" | "cancel") {
        setBusy(true);
        setError("");
        try {
            const result = await api.request<{ message?: string }>(`${api.root}/assistant/actions/${action.id}/${decision}`, { method: "POST" });
            setMessages((items) => [
                ...items.map((item) => (item.pending_action?.id === action.id ? { ...item, pending_action: null } : item)),
                { id: crypto.randomUUID(), role: "assistant", text: result.message ?? "Acción cancelada. No se modificaron los registros." },
            ]);
            refresh();
        } catch (caught) {
            setError(errorText(caught));
        } finally {
            setBusy(false);
        }
    }
    async function correct(action: PendingAction, preview: Record<string, unknown>) {
        setBusy(true);
        try {
            const pending = await api.save<PendingAction>(`${api.root}/assistant/actions/${action.id}`, { preview }, "PATCH");
            setMessages((items) => items.map((item) => (item.pending_action?.id === action.id ? { ...item, pending_action: pending } : item)));
        } finally {
            setBusy(false);
        }
    }
    return {
        messages,
        busy,
        loading,
        error,
        send: (text: string, files: File[], mode: string) =>
            sendMessage({ api, refresh, busy, setBusy, setError, setMessages, controller, selected, threadId, setThreadId, applyReply }, text, files, mode),
        resolve,
        correct,
        stop: () => controller.current?.abort(),
    };
}

type SendContext = {
    api: Api;
    refresh: () => void;
    busy: boolean;
    setBusy: (value: boolean) => void;
    setError: (value: string) => void;
    setMessages: Dispatch<SetStateAction<Message[]>>;
    controller: RefObject<AbortController | null>;
    selected: Thread | undefined;
    threadId: string | null;
    setThreadId: (value: string) => void;
    applyReply: (reply: Reply, id: string) => void;
};
async function sendMessage(context: SendContext, text: string, files: File[], mode: string): Promise<boolean> {
    const { api, refresh, busy, setBusy, setError, setMessages, controller, selected, threadId, setThreadId, applyReply } = context;
    if (busy) return false;
    setBusy(true);
    setError("");
    const id = crypto.randomUUID();
    setMessages((items) => [...items, { id: crypto.randomUUID(), role: "user", text: text.trim(), localFiles: files }, { id, role: "assistant", text: "", progressive: mode === "stream" }]);
    const request = new AbortController();
    controller.current = request;
    const body = new FormData();
    body.set("message", text);
    body.set("tab", selected?.tab ?? "general");
    body.set("response_mode", mode);
    if (threadId) body.set("thread_id", threadId);
    files.forEach((file) => body.append("files", file));
    try {
        const response = await api.raw(`${api.root}/assistant/messages`, { method: "POST", body, signal: request.signal });
        if (response.headers.get("content-type")?.includes("text/event-stream")) {
            await consumeEvents(response, ({ event, data }) => {
                const value = data as { thread_id?: string; text?: string; message?: string };
                if (event === "error") throw new Error(value.message ?? "La respuesta se interrumpió.");
                if (value.thread_id) setThreadId(value.thread_id);
                if (event === "result") applyReply(data as Reply, id);
                if (event === "chunk" && value.text)
                    setMessages((items) => items.map((item) => (item.id === id ? { ...item, text: item.text + value.text } : item)));
            });
        } else {
            applyReply((await response.json()) as Reply, id);
        }
        return true;
    } catch (caught) {
        const text = caught instanceof Error && caught.name === "AbortError" ? "Respuesta detenida." : errorText(caught);
        setError(text);
        setMessages((items) => items.map((item) => (item.id === id ? { ...item, text: item.text ? `${item.text}\n\n_${text}_` : text } : item)));
        return false;
    } finally {
        setBusy(false);
        refresh();
    }
}

function replyMessage(item: Message, id: string, reply: Reply): Message {
    if (item.id !== id) return item;
    return {
        ...item,
        text: reply.text,
        pending_action: reply.pending_action,
        details: { ...reply.extracted_data, ...(reply.transcription ? { transcripcion: reply.transcription } : {}) },
    };
}
