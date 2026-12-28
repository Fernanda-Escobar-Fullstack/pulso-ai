import { useEffect, useRef, useState } from "react";
import { errorText } from "../lib/api";

// Use the format selected by the actual browser and stop all microphone tracks.
export function useRecording(onFile: (file: File) => void) {
    const onFileRef = useRef(onFile);
    useEffect(() => {
        onFileRef.current = onFile;
    }, [onFile]);
    const recorder = useRef<MediaRecorder | null>(null);
    const stream = useRef<MediaStream | null>(null);
    const chunks = useRef<Blob[]>([]);
    const [recording, setRecording] = useState(false);
    const [seconds, setSeconds] = useState(0);
    const [error, setError] = useState("");
    useEffect(() => {
        if (!recording) return;
        const started = Date.now();
        const timer = setInterval(() => setSeconds(Math.floor((Date.now() - started) / 1000)), 250);
        return () => clearInterval(timer);
    }, [recording]);
    useEffect(
        () => () => {
            if (recorder.current) recorder.current.onstop = null;
            if (recorder.current?.state === "recording") recorder.current.stop();
            stream.current?.getTracks().forEach((track) => track.stop());
        },
        [],
    );
    async function start() {
        setError("");
        setSeconds(0);
        chunks.current = [];
        try {
            if (!navigator.mediaDevices || typeof MediaRecorder === "undefined")
                throw new Error("Este navegador no admite la grabación. Puedes adjuntar un audio.");
            stream.current = await navigator.mediaDevices.getUserMedia({ audio: true });
            const mime = ["audio/webm;codecs=opus", "audio/mp4", "audio/ogg;codecs=opus", "audio/webm"].find((type) => MediaRecorder.isTypeSupported(type));
            if (!mime) throw new Error("No se encontró un formato de audio compatible.");
            const instance = new MediaRecorder(stream.current, { mimeType: mime });
            recorder.current = instance;
            instance.ondataavailable = (event) => {
                if (event.data.size) chunks.current.push(event.data);
            };
            instance.onstop = () => {
                const type = instance.mimeType.split(";", 1)[0];
                const extension = type === "audio/mp4" ? "m4a" : type === "audio/ogg" ? "ogg" : "webm";
                const blob = new Blob(chunks.current, { type });
                stream.current?.getTracks().forEach((track) => track.stop());
                setRecording(false);
                if (blob.size) onFileRef.current(new File([blob], `Nota de voz.${extension}`, { type }));
            };
            instance.onerror = () => {
                stream.current?.getTracks().forEach((track) => track.stop());
                setRecording(false);
                setError("La grabación se interrumpió. Intenta nuevamente.");
            };
            instance.start();
            setRecording(true);
        } catch (caught) {
            stream.current?.getTracks().forEach((track) => track.stop());
            setError(
                caught instanceof DOMException && caught.name === "NotAllowedError"
                    ? "Permite el acceso al micrófono para grabar tu nota de voz."
                    : errorText(caught),
            );
        }
    }
    function stop() {
        if (recorder.current?.state === "recording") recorder.current.stop();
    }
    return { recording, seconds, error, start, stop };
}
