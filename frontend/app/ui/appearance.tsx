import { useTheme } from "./theme";

export function Appearance() {
    const { theme, toggle } = useTheme();
    return (
        <button
            className="button subtle compact"
            aria-label={theme === "dark" ? "Activar modo claro" : "Activar modo oscuro"}
            aria-pressed={theme === "dark"}
            onClick={toggle}
        >
            {theme === "dark" ? "Modo claro" : "Modo oscuro"}
        </button>
    );
}
