import type { CSSProperties } from "react";

const paths: Record<string, string> = {
    home: "m3 10 9-7 9 7v10a1 1 0 0 1-1 1h-6v-7H9v7H4a1 1 0 0 1-1-1Z",
    assistant:
        "M21 11.5a8.4 8.4 0 0 1-.9 3.8 8.5 8.5 0 0 1-7.6 4.7 8.4 8.4 0 0 1-3.8-.9L3 21l1.9-5.7a8.4 8.4 0 0 1-.9-3.8 8.5 8.5 0 0 1 4.7-7.6 8.4 8.4 0 0 1 3.8-.9H13a8.5 8.5 0 0 1 8 8v.5Z M8 11h.01M12 11h.01M16 11h.01",
    ingredients: "M20 3C8 2 2 8 5 16c8 4 16-2 15-13ZM5 20 16 9M8 13l4 1-1-4",
    products: "M7 4a4 4 0 0 1 5-1 4 4 0 0 1 5 1 4 4 0 0 1 3 7l-2 1v8H6v-8l-2-1a4 4 0 0 1 3-7ZM6 16h12",
    expenses: "m12 3 9 5-9 5-9-5 9-5Zm-9 9 9 5 9-5M3 17l9 5 9-5",
    sales: "M4 21v-8h4v8M10 21V7h4v14M16 21V3h4v18",
    analysis: "M21 12a9 9 0 1 1-9-9v9h9ZM15 3.5A9 9 0 0 1 20.5 9H15Z",
    purchases: "M3 3h2l2 13h12l2-9H6M9 21h.01M18 21h.01",
    history: "M3 11a9 9 0 1 1 2.6 7M3 4v7h7M12 7v5l3 2",
    files: "M3 7V4h7l2 3h9v13H3V7ZM3 10h18",
    usage: "m13 2-9 12h7l-1 8 10-13h-7l1-7Z",
    settings: "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8ZM9 3l-1 3-3 1-2 4 2 2v4l4 3 3-1 3 1 4-3v-4l2-2-2-4-3-1-1-3Z",
    plus: "M12 5v14M5 12h14",
    send: "m22 2-7 20-4-9-9-4 20-7ZM11 13 22 2",
    close: "m6 6 12 12M6 18 18 6",
    menu: "M4 6h16M4 12h16M4 18h16",
    image: "M3 3h18v18H3ZM3 16l6-6 5 5 3-3 4 4M16 7h.01",
    paperclip: "M21.44 11.05l-9.19 9.19a6 6 0 0 1-8.49-8.49l10-10a4 4 0 0 1 5.66 5.66l-10.01 10a2 2 0 0 1-2.83-2.83l9.19-9.19",
    mic: "M9 5a3 3 0 0 1 6 0v7a3 3 0 0 1-6 0V5ZM5 10v2a7 7 0 0 0 14 0v-2M12 19v3M8 22h8",
    stop: "M6 6h12v12H6Z",
    search: "M21 21l-6-6M10 3a7 7 0 1 0 0 14 7 7 0 0 0 0-14Z",
    arrow: "M4 12h16m-6-6 6 6-6 6",
    chevron: "m9 5 7 7-7 7",
    check: "m5 12 4 4L19 6",
    trash: "M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7M14 10v7",
    logout: "M9 3H4v18h5M9 12h12m-5-5 5 5-5 5",
    eye: "M2 12s4-7 10-7 10 7 10 7-4 7-10 7-10-7-10-7Zm10-3a3 3 0 1 0 0 6 3 3 0 0 0 0-6Z",
    target: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18Zm0 5a4 4 0 1 0 0 8 4 4 0 0 0 0-8ZM12 12h.01",
    spark: "m12 3 2.5 6.5L21 12l-6.5 2.5L12 21l-2.5-6.5L3 12l6.5-2.5L12 3Z",
};
export function Icon({ name, size = 20, style }: { name: string; size?: number; style?: CSSProperties }) {
    return (
        <svg
            width={size}
            height={size}
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.65"
            strokeLinecap="round"
            strokeLinejoin="round"
            aria-hidden="true"
            style={style}
        >
            <path d={paths[name] ?? paths.files} />
        </svg>
    );
}
