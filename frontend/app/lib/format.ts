export const money = (value: string | number | null | undefined) =>
    value == null ? "No disponible" : new Intl.NumberFormat("es-BO", { style: "currency", currency: "BOB", maximumFractionDigits: 2 }).format(Number(value));
export const quantity = (value: string | number | null | undefined) =>
    value == null ? "—" : new Intl.NumberFormat("es-BO", { maximumFractionDigits: 3 }).format(Number(value));
export const dateTime = (value: string) => new Intl.DateTimeFormat("es-BO", { dateStyle: "medium", timeStyle: "short" }).format(new Date(value));
export const day = (date = new Date()) => `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
export const monthStart = () => day(new Date(new Date().getFullYear(), new Date().getMonth(), 1));
export const localTime = (value = new Date().toISOString()) => {
    const date = new Date(value);
    return `${day(date)}T${String(date.getHours()).padStart(2, "0")}:${String(date.getMinutes()).padStart(2, "0")}`;
};
export const unitName = (unit: string) => ({ unit: "unidad", unidades: "unidad", unidad: "unidad", kg: "kg", g: "g", l: "L", ml: "ml" })[unit] ?? unit;
export const fileSize = (bytes: number | null) =>
    bytes == null ? "Tamaño no registrado" : bytes < 1048576 ? `${Math.ceil(bytes / 1024)} KB` : `${(bytes / 1048576).toFixed(1)} MB`;
export const threadTitle = (messages: { role: string; text: string }[]) =>
    messages.find((item) => item.role === "user")?.text.slice(0, 75) || "Nueva conversación";

export const dateOnly = (value: string) =>
    new Intl.DateTimeFormat("es-BO", { dateStyle: "medium", timeZone: "UTC" }).format(new Date(`${value.slice(0, 10)}T12:00:00Z`));
