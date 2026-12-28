// Reveal only text already received; never manufacture network chunks or content.
export function nextVisibleText(visible: string, received: string): string {
    const previous = received.startsWith(visible) ? visible : "";
    const characters = Array.from(received);
    const count = Array.from(previous).length;
    const step = Math.max(2, Math.ceil((characters.length - count) / 28));
    return characters.slice(0, count + step).join("");
}
