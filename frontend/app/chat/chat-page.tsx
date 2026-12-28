import { useProgressiveText } from "./use-progressive-text";
import { useEffect, useRef } from "react";
import type { Thread } from "../lib/types";
import { useChat } from "./use-chat";
import { ChatMetrics } from "./chat-metrics";
import { Composer } from "./composer";
import { Markdown } from "./markdown";
import { LocalMedia, PrivateMedia, messageAttachments } from "./media";
import { ActionCard, DataFields } from "./action-card";
import { Icon } from "../ui/icons";
import { Notice, Skeleton } from "../ui/primitives";

export function ChatPage({ selected, reset, onNew }: { selected?: Thread; reset: number; onNew: () => void }) {
    const chat = useChat(selected, reset);
    const end = useRef<HTMLDivElement>(null);
    useEffect(() => {
        end.current?.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth", block: "end" });
    }, [chat.messages]);
    const latest = [...chat.messages]
        .reverse()
        .find((item) => item.details && Object.keys(item.details).some((key) => !["attachments", "transcripcion"].includes(key)));
    return (
        <section className="chat-view">
            <ChatMetrics />
            <div className="chat-topline">
                <span>
                    <i className="status-dot" />
                    Tu asistente de negocio
                </span>
                <button className="button subtle compact" onClick={onNew} disabled={chat.busy}>
                    <Icon name="plus" size={16} />
                    Nueva conversación
                </button>
            </div>
            <div className={`chat-columns ${latest ? "with-details" : ""}`}>
                <div className="conversation">
                    <div className="message-list" role="log" aria-label="Conversación con Pulso" aria-busy={chat.busy}>
                        {chat.loading ? (
                            <Skeleton />
                        ) : !chat.messages.length ? (
                            <ChatWelcome onPrompt={(prompt) => void chat.send(prompt, [], "stream")} />
                        ) : (
                            chat.messages.map((message) => <ChatMessageView key={message.id} message={message} chat={chat} />)
                        )}
                        <div ref={end} />
                    </div>
                    <Notice error={chat.error} />
                    <Composer busy={chat.busy} onSend={chat.send} onStop={chat.stop} />
                </div>
                {latest?.details && (
                    <aside className="extraction-panel">
                        <header>
                            <Icon name="spark" />
                            <h3>Datos interpretados</h3>
                        </header>
                        <p>Información de la última respuesta. Comprueba los valores antes de guardarlos.</p>
                        <DataFields values={latest.details} />
                        <span className="private-note">
                            <Icon name="check" size={15} />
                            Solo en tu espacio de trabajo
                        </span>
                    </aside>
                )}
            </div>
        </section>
    );
}
function ChatWelcome({ onPrompt }: { onPrompt: (prompt: string) => void }) {
    return (
        <div className="chat-welcome">
            <span className="welcome-mark">
                <img src="/pulso-logo.png" alt="" />
            </span>
            <span className="eyebrow">MENOS RUIDO. MÁS CLARIDAD.</span>
            <h1>
                Conversemos sobre
                <br />
                tu negocio.
            </h1>
            <p>
                Tus ingredientes, tus ventas, tus decisiones.
                <br />
                Pulso te ayuda a conectar los puntos.
            </p>
            <div className="prompt-grid">
                {[
                    ["products", "Entender mis productos", "¿Qué productos tengo registrados y cuáles necesitan una receta?"],
                    ["analysis", "Revisar mis números", "¿Qué datos necesitas para revisar las ganancias de mi negocio?"],
                    ["ingredients", "Organizar mis insumos", "Ayúdame a organizar los insumos de mi negocio."],
                    ["mic", "Hablar, mostrar, resolver", "¿Cómo puedo registrar una compra enviando una foto o una nota de voz?"],
                ].map(([icon, label, prompt]) => (
                    <button key={label} onClick={() => onPrompt(prompt)}>
                        <Icon name={icon} />
                        <span>{label}</span>
                        <Icon name="arrow" size={15} />
                    </button>
                ))}
            </div>
        </div>
    );
}

function ChatMessageView({ message, chat }: { message: import("../lib/types").Message; chat: ReturnType<typeof useChat> }) {
    const visibleText = useProgressiveText(message.text, message.role === "assistant" && !!message.progressive);
    return (
        <article className={`message ${message.role}`} key={message.id}>
            <div className="message-avatar">{message.role === "assistant" ? <img src="/pulso-logo.png" alt="Pulso" /> : <span>Tú</span>}</div>
            <div className="message-content">
                <span className="message-author">{message.role === "assistant" ? "Pulso" : "Tú"}</span>
                {visibleText ? (
                    <Markdown text={visibleText} />
                ) : (
                    message.role === "assistant" && (
                        <div className="thinking" role="status">
                            <span />
                            <span />
                            <span />
                            <small>Revisando tu solicitud…</small>
                        </div>
                    )
                )}
                <div className="sent-media">
                    {message.localFiles?.map((file, index) => (
                        <LocalMedia key={index} file={file} />
                    ))}
                    {messageAttachments(message.details).map((asset) => (
                        <PrivateMedia key={asset.id} asset={asset} />
                    ))}
                </div>
                {typeof message.details?.transcripcion === "string" && (
                    <details className="transcription">
                        <summary>Transcripción del audio</summary>
                        <p>{message.details.transcripcion}</p>
                    </details>
                )}
                {message.pending_action && visibleText === message.text && <ActionCard action={message.pending_action} busy={chat.busy} onResolve={chat.resolve} onCorrect={chat.correct} />}
            </div>
        </article>
    );
}
