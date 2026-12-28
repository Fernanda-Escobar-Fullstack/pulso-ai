import type { ReactNode } from "react";

// Render a small safe Markdown subset using React text nodes, never raw HTML.
function inline(text: string): ReactNode {
    return text.split(/(\*\*[^*]+\*\*|`[^`]+`|\[[^\]]+\]\([^)]+\))/g).map((part, index) => {
        if (part.startsWith("**")) return <strong key={index}>{part.slice(2, -2)}</strong>;
        if (part.startsWith("`")) return <code key={index}>{part.slice(1, -1)}</code>;
        const link = part.match(/^\[([^\]]+)\]\(([^)]+)\)$/);
        if (link)
            return /^https?:\/\//i.test(link[2]) ? (
                <a key={index} href={link[2]} target="_blank" rel="noopener noreferrer">
                    {link[1]}
                </a>
            ) : (
                <span key={index}>{link[1]}</span>
            );
        return part;
    });
}
function Paragraph({ text }: { text: string }) {
    const lines = text.trim().split("\n");
    if (lines.length > 1 && /^\|?\s*:?-{3,}/.test(lines[1])) {
        const cells = (line: string) => line.replace(/^\||\|$/g, "").split("|");
        return (
            <div className="table-scroll">
                <table>
                    <thead>
                        <tr>
                            {cells(lines[0]).map((cell, index) => (
                                <th key={index}>{inline(cell)}</th>
                            ))}
                        </tr>
                    </thead>
                    <tbody>
                        {lines.slice(2).map((line, index) => (
                            <tr key={index}>
                                {cells(line).map((cell, position) => (
                                    <td key={position}>{inline(cell)}</td>
                                ))}
                            </tr>
                        ))}
                    </tbody>
                </table>
            </div>
        );
    }
    if (lines.every((line) => /^\s*[-*]\s+/.test(line)))
        return (
            <ul>
                {lines.map((line, index) => (
                    <li key={index}>{inline(line.replace(/^\s*[-*]\s+/, ""))}</li>
                ))}
            </ul>
        );
    if (lines.every((line) => /^\s*\d+[.)]\s+/.test(line)))
        return (
            <ol>
                {lines.map((line, index) => (
                    <li key={index}>{inline(line.replace(/^\s*\d+[.)]\s+/, ""))}</li>
                ))}
            </ol>
        );
    if (/^#{1,4}\s/.test(text)) return <h3>{inline(text.replace(/^#{1,4}\s+/, ""))}</h3>;
    return (
        <p>
            {lines.map((line, index) => (
                <span key={index}>
                    {index > 0 && <br />}
                    {inline(line)}
                </span>
            ))}
        </p>
    );
}
export function Markdown({ text }: { text: string }) {
    return (
        <div className="markdown">
            {text
                .split(/(```[\s\S]*?```)/g)
                .filter(Boolean)
                .map((part, index) =>
                    part.startsWith("```") ? (
                        <pre key={index}>
                            <code>{part.replace(/^```[^\n]*\n?/, "").replace(/```$/, "")}</code>
                        </pre>
                    ) : (
                        part.split(/\n\s*\n/).map((block, position) => <Paragraph key={`${index}-${position}`} text={block} />)
                    ),
                )}
        </div>
    );
}
