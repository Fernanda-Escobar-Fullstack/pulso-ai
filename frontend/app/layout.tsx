import type { Metadata } from "next";
import type { ReactNode } from "react";

import "./styles.css";
import { ThemeProvider } from "./ui/theme";

export const metadata: Metadata = {
    title: "Pulso",
    description: "Tu asistente para administrar y entender tu negocio gastronómico.",
};

export default function RootLayout({ children }: Readonly<{ children: ReactNode }>) {
    return (
        <html lang="es">
            <body>
                <svg width="0" height="0" aria-hidden="true" focusable="false" style={{ position: "absolute" }}>
                    <defs>
                        <filter id="pulso-dark-logo" colorInterpolationFilters="sRGB">
                            <feColorMatrix type="matrix" values="0 0 0 0 1  -1 1 0 0 1  -1 0 1 0 1  0 0 0 1 0" />
                        </filter>
                    </defs>
                </svg>
                <ThemeProvider>{children}</ThemeProvider>
            </body>
        </html>
    );
}
