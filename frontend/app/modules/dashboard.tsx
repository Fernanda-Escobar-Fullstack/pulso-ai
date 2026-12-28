import { useState } from "react";
import type { Section, Summary } from "../lib/types";
import { day, monthStart, money } from "../lib/format";
import { useResource } from "../hooks/use-resource";
import { useWorkspace } from "../ui/workspace-context";
import { Empty, Metric, Notice, PageTitle, Skeleton } from "../ui/primitives";
import { Icon } from "../ui/icons";

export function PeriodPicker({ start, end, onStart, onEnd }: { start: string; end: string; onStart: (value: string) => void; onEnd: (value: string) => void }) {
    return (
        <div className="period-picker">
            <label>
                Desde
                <input type="date" value={start} max={end} onChange={(event) => onStart(event.target.value)} required />
            </label>
            <span>—</span>
            <label>
                Hasta
                <input type="date" value={end} min={start} onChange={(event) => onEnd(event.target.value)} required />
            </label>
        </div>
    );
}
export function FinancialBars({ summary }: { summary: Summary }) {
    const rows = [
        ["Ingresos", summary.income],
        ["Costos de ventas y variables", summary.variable_costs],
        ["Gastos fijos", summary.fixed_costs],
        ["Resultado neto", summary.profit],
    ];
    const maximum = Math.max(...rows.map(([, value]) => Math.abs(Number(value))), 1);
    return (
        <div className="financial-bars" aria-label="Comparación de importes del período">
            {rows.map(([label, value], index) => (
                <div className="bar-row" key={label}>
                    <div>
                        <span>{label}</span>
                        <strong>{money(value)}</strong>
                    </div>
                    <div className="bar-track">
                        <span
                            className={index === 0 ? "income-bar" : index === 3 ? "result-bar" : "expense-bar"}
                            style={{ width: `${(Math.abs(Number(value)) / maximum) * 100}%` }}
                        />
                    </div>
                </div>
            ))}
        </div>
    );
}
export function Dashboard({ navigate }: { navigate: (section: Section) => void }) {
    const { api, catalog, business } = useWorkspace();
    const [start, setStart] = useState(monthStart());
    const [end, setEnd] = useState(day());
    const result = useResource<Summary | null>(api, `${api.root}/finance/summary?period_start=${start}&period_end=${end}`, null);
    return (
        <div className="page-content">
            <PageTitle
                title="Una mirada a tu negocio."
                description={`${business.name} · Tus registros, con más claridad.`}
                action={
                    <button className="button primary" onClick={() => navigate("assistant")}>
                        <Icon name="assistant" size={18} />
                        Conversar con Pulso
                    </button>
                }
            />
            <div className="section-heading">
                <div>
                    <h2>Así va tu negocio</h2>
                    <p>Resultados calculados a partir de tus registros.</p>
                </div>
                <PeriodPicker start={start} end={end} onStart={setStart} onEnd={setEnd} />
            </div>
            <Notice error={result.error} />
            {result.loading ? (
                <Skeleton />
            ) : (
                result.data && (
                    <>
                        <div className="metric-grid">
                            <Metric label="Ingresos del período" value={money(result.data.income)} note="Ventas activas registradas" icon="sales" />
                            <Metric
                                label="Costos y gastos variables"
                                value={money(result.data.variable_costs)}
                                note="Incluye costos históricos de ventas"
                                icon="expenses"
                            />
                            <Metric label="Gastos fijos" value={money(result.data.fixed_costs)} note="Gastos del período consultado" icon="home" />
                            <Metric
                                label="Resultado neto registrado"
                                value={money(result.data.profit)}
                                note="Después de los gastos registrados"
                                icon="analysis"
                            />
                        </div>
                        <div className="dashboard-grid">
                            <section className="panel">
                                <div className="panel-heading">
                                    <h2>El panorama, en números</h2>
                                    <span className="badge">BOB</span>
                                </div>
                                <FinancialBars summary={result.data} />
                                <p className="footnote">
                                    Las compras de ingredientes no se descuentan dos veces. Los resultados dependen de que tus registros estén completos.
                                </p>
                            </section>
                            <NextSteps navigate={navigate} />
                        </div>
                    </>
                )
            )}
            <div className="section-heading">
                <div>
                    <h2>Lo que merece tu atención</h2>
                    <p>Sin suposiciones. Solo tus datos actuales.</p>
                </div>
            </div>
            <CatalogStatus catalog={catalog} navigate={navigate} />
        </div>
    );
}

function CatalogStatus({ catalog, navigate }: { catalog: import("../lib/types").Catalog; navigate: (section: Section) => void }) {
    return (
        <div className="dashboard-grid">
            <section className="panel">
                <h3>Tu catálogo</h3>
                <div className="catalog-summary">
                    <span>
                        <strong>{catalog.products.length}</strong>productos
                    </span>
                    <span>
                        <strong>{catalog.ingredients.length}</strong>insumos
                    </span>
                    <span>
                        <strong>{catalog.products.filter((item) => item.recipe?.unit_cost == null).length}</strong>costos incompletos
                    </span>
                </div>
                <button className="link" onClick={() => navigate("products")}>
                    Revisar productos <Icon name="arrow" size={15} />
                </button>
            </section>
            <section className="panel">
                <h3>Alertas de costos</h3>
                {catalog.products.filter((item) => item.gross_profit != null && Number(item.gross_profit) < 0).length ? (
                    catalog.products
                        .filter((item) => item.gross_profit != null && Number(item.gross_profit) < 0)
                        .map((item) => (
                            <p className="cost-alert" key={item.id}>
                                {item.name}: ganancia bruta por unidad {money(item.gross_profit)}. Revisa el costo y el precio habitual.
                            </p>
                        ))
                ) : (
                    <Empty icon="check" title="Sin pérdidas unitarias detectadas">
                        <p>Los productos con costo incompleto necesitan más datos para evaluar su margen.</p>
                    </Empty>
                )}
            </section>
        </div>
    );
}

function NextSteps({ navigate }: { navigate: (section: Section) => void }) {
    return (
        <section className="panel next-steps">
            <span className="eyebrow">UN POCO DE ORDEN, CADA DÍA</span>
            <h2>¿Por dónde empezamos?</h2>
            <p>
                Pulso prepara la información.
                <br />
                Las decisiones siguen siendo tuyas.
            </p>
            {[
                ["ingredients", "Registrar un insumo"],
                ["products", "Ver mis productos"],
                ["sales", "Registrar una venta"],
            ].map(([section, title]) => (
                <button key={section} onClick={() => navigate(section as Section)}>
                    <span>{title}</span>
                    <Icon name="arrow" size={18} />
                </button>
            ))}
        </section>
    );
}
