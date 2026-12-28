"use client";

import { createContext, useContext, useEffect, useState } from "react";
import type { ReactNode } from "react";

type Theme = "light" | "dark";
const ThemeContext = createContext<{ theme: Theme; toggle: () => void }>({ theme: "light", toggle: () => undefined });
export const useTheme = () => useContext(ThemeContext);

export function ThemeProvider({ children }: { children: ReactNode }) {
    const [theme, setTheme] = useState<Theme>("light");
    useEffect(() => {
        const saved = localStorage.getItem("pulso_theme") === "dark" ? "dark" : "light";
        setTheme(saved);
        document.documentElement.dataset.theme = saved;
        delete document.documentElement.dataset.appearance;
    }, []);
    function toggle() {
        const next = theme === "light" ? "dark" : "light";
        setTheme(next);
        document.documentElement.dataset.theme = next;
        localStorage.setItem("pulso_theme", next);
    }
    return <ThemeContext.Provider value={{ theme, toggle }}>{children}</ThemeContext.Provider>;
}
