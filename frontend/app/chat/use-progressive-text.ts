import { useEffect, useRef, useState } from "react";
import { nextVisibleText } from "../lib/progressive-text";

export function useProgressiveText(received: string, progressive: boolean) {
    const current = useRef(progressive ? "" : received);
    const frame = useRef<number | null>(null);
    const [visible, setVisible] = useState(current.current);
    useEffect(() => {
        if (!progressive || window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
            current.current = received;
            setVisible(received);
            return;
        }
        function showNext() {
            current.current = nextVisibleText(current.current, received);
            setVisible(current.current);
            if (current.current !== received) frame.current = requestAnimationFrame(showNext);
        }
        frame.current = requestAnimationFrame(showNext);
        return () => {
            if (frame.current !== null) cancelAnimationFrame(frame.current);
            frame.current = null;
        };
    }, [received, progressive]);
    return visible;
}
