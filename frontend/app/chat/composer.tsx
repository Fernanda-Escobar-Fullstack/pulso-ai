import { useRef, useState, useEffect } from "react";
import type { FormEvent, ChangeEvent } from "react";
import { validateFiles } from "../lib/files";
import { Icon } from "../ui/icons";
import { Notice } from "../ui/primitives";
import { LocalMedia } from "./media";
import { useRecording } from "./use-recording";

type Props = { busy: boolean; onSend: (message: string, files: File[], mode: string) => Promise<boolean>; onStop: () => void };
// Keep unsent text and attachments after a failed request.
export function Composer({ busy, onSend, onStop }: Props) {
    const [text, setText] = useState("");
    const [files, setFiles] = useState<File[]>([]);
    const [mode, setMode] = useState("stream");
    const [error, setError] = useState("");
    useEffect(() => {
        setMode(localStorage.getItem("pulso_response_mode") === "complete" ? "complete" : "stream");
    }, []);
    function changeMode(value: string) {
        setMode(value);
        localStorage.setItem("pulso_response_mode", value);
    }
    const input = useRef<HTMLInputElement>(null);
    const recording = useRecording((file) => addFiles([file]));
    function addFiles(items: File[]) {
        const next = [...files, ...items];
        const issue = validateFiles(next);
        if (issue) {
            setError(issue);
            return;
        }
        setError("");
        setFiles(next);
    }
    async function submit(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        if (busy || recording.recording || (!text.trim() && !files.length)) return;
        if (await onSend(text, files, mode)) {
            setText("");
            setFiles([]);
        }
    }
    function select(event: ChangeEvent<HTMLInputElement>) {
        addFiles(Array.from(event.target.files ?? []));
        event.target.value = "";
    }
    return (
        <div className="composer-wrap">
            <Notice error={error || recording.error} />
            <form className="composer" onSubmit={submit}>
                <input type="file" ref={input} accept="image/png,image/jpeg,image/webp,audio/*" multiple hidden onChange={select} />
                {files.length > 0 && (
                    <div className="attachment-row">
                        {files.map((file, index) => (
                            <LocalMedia
                                key={`${file.name}-${index}`}
                                file={file}
                                onRemove={() => setFiles(files.filter((_, position) => position !== index))}
                            />
                        ))}
                    </div>
                )}
                {recording.recording ? <RecordingStrip seconds={recording.seconds} stop={recording.stop} /> : <MessageInput text={text} setText={setText} />}
                <ComposerTools
                    busy={busy}
                    canSend={!recording.recording && (!!text.trim() || !!files.length)}
                    count={files.length}
                    mode={mode}
                    setMode={changeMode}
                    onAttach={() => input.current?.click()}
                    onRecord={() => (recording.recording ? recording.stop() : void recording.start())}
                    recording={recording.recording}
                    onStop={onStop}
                />
            </form>
            <p className="composer-note">Pulso prepara. Tú decides. Revisa los datos antes de confirmar.</p>
        </div>
    );
}
function MessageInput({ text, setText }: { text: string; setText: (text: string) => void }) {
    const ref = useRef<HTMLTextAreaElement>(null);
    useEffect(() => {
        if (ref.current) {
            ref.current.style.height = "auto";
            ref.current.style.height = `${Math.min(ref.current.scrollHeight, 220)}px`;
        }
    }, [text]);
    return (
        <textarea
            ref={ref}
            aria-label="Mensaje para Pulso"
            placeholder="Pregúntale a Pulso o cuéntale qué pasó en tu negocio…"
            value={text}
            rows={1}
            maxLength={4000}
            onChange={(event) => setText(event.target.value)}
            onKeyDown={(event) => {
                if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
                    event.preventDefault();
                    event.currentTarget.form?.requestSubmit();
                }
            }}
        />
    );
}
function RecordingStrip({ seconds, stop }: { seconds: number; stop: () => void }) {
    return (
        <div className="recording-strip" role="status">
            <span className="recording-dot" />
            <span>
                Grabando {Math.floor(seconds / 60)}:{String(seconds % 60).padStart(2, "0")}
            </span>
            <div className="recording-bars">
                {[1, 2, 3, 4, 5, 6, 7].map((value) => (
                    <i key={value} />
                ))}
            </div>
            <button type="button" className="button subtle" onClick={stop}>
                Terminar grabación
            </button>
        </div>
    );
}
type ToolsProps = {
    busy: boolean;
    canSend: boolean;
    count: number;
    mode: string;
    setMode: (mode: string) => void;
    onAttach: () => void;
    onRecord: () => void;
    recording: boolean;
    onStop: () => void;
};
function ComposerTools({ busy, canSend, count, mode, setMode, onAttach, onRecord, recording, onStop }: ToolsProps) {
    return (
        <div className="composer-tools">
            <div>
                <button type="button" className="icon-button" onClick={onAttach} aria-label="Adjuntar imagen o audio" disabled={busy || recording}>
                    <Icon name="paperclip" />
                </button>
                <button
                    type="button"
                    className={`icon-button ${recording ? "active" : ""}`}
                    onClick={onRecord}
                    disabled={busy}
                    aria-label={recording ? "Detener grabación" : "Grabar nota de voz"}
                >
                    <Icon name={recording ? "stop" : "mic"} />
                </button>
                {count > 0 && (
                    <span className="composer-hint">
                        {count} adjunto{count === 1 ? "" : "s"}
                    </span>
                )}
            </div>
            <div>
                <div className="segmented" aria-label="Modo de respuesta">
                    {[
                        ["complete", "Completa"],
                        ["stream", "Progresiva"],
                    ].map(([value, label]) => (
                        <button
                            type="button"
                            key={value}
                            className={mode === value ? "selected" : ""}
                            aria-pressed={mode === value}
                            onClick={() => setMode(value)}
                        >
                            {label}
                        </button>
                    ))}
                </div>
                <button
                    className="send-button"
                    type={busy ? "button" : "submit"}
                    aria-label={busy ? "Detener respuesta" : "Enviar mensaje"}
                    disabled={!busy && !canSend}
                    onClick={busy ? onStop : undefined}
                >
                    <Icon name={busy ? "stop" : "send"} size={20} />
                </button>
            </div>
        </div>
    );
}
