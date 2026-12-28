import { useEffect, useState, useRef } from "react";
import type { Business, Section, Thread } from "../lib/types";
import { useWorkspace } from "./workspace-context";
import { Brand, Notice } from "./primitives";
import { Appearance } from "./appearance";
import { Icon } from "./icons";
import { ChatPage } from "../chat/chat-page";
import { Dashboard } from "../modules/dashboard";
import { IngredientsPage } from "../modules/ingredients";
import { ProductsPage } from "../modules/products";
import { PurchasesPage } from "../modules/purchases";
import { ExpensesPage } from "../modules/expenses";
import { SalesPage } from "../modules/sales";
import { AnalysisPage } from "../modules/analysis";
import { HistoryPage } from "../modules/history";
import { FilesPage } from "../modules/files";
import { UsagePage } from "../modules/usage";
import { AssistantSettings } from "../components/assistant-settings";

const sections: { id: Section; label: string; description: string; group: string }[] = [
    { id: "home", label: "Inicio", description: "Una mirada a tu negocio", group: "TU ESPACIO" },
    { id: "assistant", label: "Asistente", description: "Tu copiloto de negocio", group: "TU ESPACIO" },
    { id: "ingredients", label: "Insumos", description: "Ingredientes y precios de referencia", group: "GESTIÓN DEL NEGOCIO" },
    { id: "products", label: "Productos", description: "Tu catálogo, recetas y costos", group: "GESTIÓN DEL NEGOCIO" },
    { id: "purchases", label: "Compras", description: "Lo que compras cada día", group: "GESTIÓN DEL NEGOCIO" },
    { id: "expenses", label: "Gastos", description: "Gastos fijos y variables", group: "GESTIÓN DEL NEGOCIO" },
    { id: "sales", label: "Ventas", description: "Tus ventas y precios cobrados", group: "GESTIÓN DEL NEGOCIO" },
    { id: "analysis", label: "Análisis financiero", description: "Costos, resultados y escenarios", group: "GESTIÓN DEL NEGOCIO" },
    { id: "history", label: "Conversaciones", description: "Retoma tus conversaciones", group: "BIBLIOTECA" },
    { id: "files", label: "Mis archivos", description: "Imágenes y audios de tu negocio", group: "BIBLIOTECA" },
    { id: "usage", label: "Uso de IA", description: "Consumo real del asistente", group: "BIBLIOTECA" },
    { id: "settings", label: "Configuración", description: "Instrucciones de tu negocio", group: "PREFERENCIAS" },
];
type Props = { businesses: Business[]; selectBusiness: (id: string) => void; addBusiness: () => void; logout: () => void };
export function WorkspaceShell(props: Props) {
    const { error } = useWorkspace();
    const [section, setSection] = useState<Section>("assistant");
    const [collapsed, setCollapsed] = useState(false);
    const [mobile, setMobile] = useState(false);
    const [selected, setSelected] = useState<Thread | undefined>();
    const [reset, setReset] = useState(0);
    function navigate(value: Section) {
        setSection(value);
        setMobile(false);
    }
    function open(thread: Thread) {
        setSelected(thread);
        setReset((value) => value + 1);
        navigate("assistant");
    }
    function newChat() {
        setSelected(undefined);
        setReset((value) => value + 1);
        navigate("assistant");
    }
    useEffect(() => {
        const close = (event: KeyboardEvent) => {
            if (event.key === "Escape") setMobile(false);
        };
        document.addEventListener("keydown", close);
        return () => document.removeEventListener("keydown", close);
    }, []);

    useEffect(() => {
        const media = matchMedia("(min-width: 721px)");
        const update = () => {
            if (media.matches) setMobile(false);
            else setCollapsed(false);
        };
        media.addEventListener("change", update);
        return () => media.removeEventListener("change", update);
    }, []);
    return (
        <div className={`workspace ${collapsed ? "collapsed" : ""} ${mobile ? "mobile-open" : ""}`}>
            <a className="skip-link" href="#main-content">
                Ir al contenido
            </a>
            {mobile && <button className="nav-overlay" aria-label="Cerrar navegación" onClick={() => setMobile(false)} />}
            <Sidebar
                collapsed={collapsed}
                setCollapsed={setCollapsed}
                setMobile={setMobile}
                mobile={mobile}
                section={section}
                navigate={navigate}
                newChat={newChat}
                props={props}
            />
            <div className="workspace-main" inert={mobile}>
                <Topbar section={section} mobile={mobile} setMobile={setMobile} navigate={navigate} />
                <main id="main-content" className={section === "assistant" ? "main-content chat-main" : "main-content"}>
                    <Notice error={error} />
                    <div className="chat-host" hidden={section !== "assistant"}>
                        <ChatPage selected={selected} reset={reset} onNew={newChat} />
                    </div>
                    <ModuleView section={section} navigate={navigate} open={open} />
                </main>
            </div>
        </div>
    );
}
function ModuleView({ section, navigate, open }: { section: Section; navigate: (section: Section) => void; open: (thread: Thread) => void }) {
    const { api, session, business } = useWorkspace();
    switch (section) {
        case "home":
            return <Dashboard navigate={navigate} />;
        case "ingredients":
            return <IngredientsPage />;
        case "products":
            return <ProductsPage />;
        case "purchases":
            return <PurchasesPage />;
        case "expenses":
            return <ExpensesPage />;
        case "sales":
            return <SalesPage />;
        case "analysis":
            return <AnalysisPage />;
        case "history":
            return <HistoryPage open={open} />;
        case "files":
            return <FilesPage open={open} onChat={() => navigate("assistant")} />;
        case "usage":
            return <UsagePage />;
        case "settings":
            return (
                <div className="page-content settings-page">
                    <span className="eyebrow">A TU MANERA. CON LÍMITES CLAROS.</span>
                    <h1>Un asistente que conoce tu estilo.</h1>
                    <p>Describe {business.name} y cómo quieres que te ayude el asistente.</p>
                    <div className="panel">
                        <AssistantSettings businessId={api.businessId} token={session.access_token} />
                    </div>
                </div>
            );
        default:
            return null;
    }
}

function SidebarAccount({ props }: { props: Props }) {
    const { business, session } = useWorkspace();
    return (
        <div className="sidebar-bottom">
            <label className="business-selector">
                <span className="sr-only">Negocio activo</span>
                <Icon name="home" size={18} />
                <select value={business.id} onChange={(event) => props.selectBusiness(event.target.value)}>
                    {props.businesses.map((item) => (
                        <option key={item.id} value={item.id}>
                            {item.name}
                        </option>
                    ))}
                </select>
            </label>
            <button className="link add-business" onClick={props.addBusiness}>
                <Icon name="plus" size={14} />
                <span>Añadir negocio</span>
            </button>
            <div className="sidebar-user">
                <span className="avatar">{(session.user.display_name || session.user.email).slice(0, 2).toUpperCase()}</span>
                <div>
                    <strong>{session.user.display_name || session.user.email.split("@")[0]}</strong>
                    <small>Tu espacio de trabajo</small>
                </div>
                <button className="icon-button" onClick={props.logout} aria-label="Cerrar sesión" title="Cerrar sesión">
                    <Icon name="logout" size={18} />
                </button>
            </div>
        </div>
    );
}

function Navigation({ section, collapsed, navigate }: { section: Section; collapsed: boolean; navigate: (section: Section) => void }) {
    return (
        <nav>
            {sections.map((item, index) => (
                <div key={item.id}>
                    {sections[index - 1]?.group !== item.group && <span className="nav-group">{item.group}</span>}
                    <button
                        title={collapsed ? item.label : undefined}
                        className={`nav-item ${section === item.id ? "active" : ""}`}
                        aria-label={item.label}
                        aria-current={section === item.id ? "page" : undefined}
                        onClick={() => navigate(item.id)}
                    >
                        <Icon name={item.id} size={20} />
                        <span>{item.label}</span>
                        {item.id === "assistant" && <span className="ai-badge">IA</span>}
                    </button>
                </div>
            ))}
        </nav>
    );
}

function useSidebarFocus(sidebar: import("react").RefObject<HTMLElement | null>, mobile: boolean) {
    useEffect(() => {
        if (!mobile) return;
        const previous = document.activeElement;
        const controls = () =>
            Array.from(sidebar.current?.querySelectorAll<HTMLElement>("button,select,a,input") ?? []).filter((item) => item.getClientRects().length > 0);
        controls()[0]?.focus();
        const trap = (event: KeyboardEvent) => {
            if (event.key !== "Tab") return;
            const items = controls();
            const first = items[0];
            const last = items.at(-1);
            if (event.shiftKey && document.activeElement === first) {
                event.preventDefault();
                last?.focus();
            }
            if (!event.shiftKey && document.activeElement === last) {
                event.preventDefault();
                first?.focus();
            }
        };
        document.addEventListener("keydown", trap);
        return () => {
            document.removeEventListener("keydown", trap);
            if (previous instanceof HTMLElement) previous.focus();
        };
    }, [mobile]);
}

function Sidebar({
    collapsed,
    setCollapsed,
    setMobile,
    mobile,
    section,
    navigate,
    newChat,
    props,
}: {
    collapsed: boolean;
    setCollapsed: (value: boolean) => void;
    setMobile: (value: boolean) => void;
    mobile: boolean;
    section: Section;
    navigate: (section: Section) => void;
    newChat: () => void;
    props: Props;
}) {
    const sidebar = useRef<HTMLElement>(null);
    useSidebarFocus(sidebar, mobile);
    return (
        <aside ref={sidebar} className="sidebar" aria-label="Navegación principal">
            <div className="sidebar-brand">
                <Brand />
                <button
                    className="icon-button collapse-control"
                    onClick={() => setCollapsed(!collapsed)}
                    aria-label={collapsed ? "Expandir menú" : "Contraer menú"}
                    aria-expanded={!collapsed}
                >
                    <Icon name="menu" size={18} />
                </button>
                <button className="icon-button mobile-close" onClick={() => setMobile(false)} aria-label="Cerrar menú">
                    <Icon name="close" />
                </button>
            </div>
            <button className="new-chat" onClick={newChat}>
                <Icon name="plus" size={18} />
                <span>Nueva conversación</span>
            </button>
            <Navigation section={section} collapsed={collapsed} navigate={navigate} />
            <SidebarAccount props={props} />
        </aside>
    );
}

function Topbar({
    section,
    mobile,
    setMobile,
    navigate,
}: {
    section: Section;
    mobile: boolean;
    setMobile: (value: boolean) => void;
    navigate: (section: Section) => void;
}) {
    const { business } = useWorkspace();
    const current = sections.find((item) => item.id === section)!;
    return (
        <header className="topbar">
            <button className="icon-button mobile-menu" onClick={() => setMobile(true)} aria-label="Abrir menú" aria-expanded={mobile}>
                <Icon name="menu" />
            </button>
            <span className="section-icon">
                <Icon name={section} size={25} />
            </span>
            <div className="topbar-title">
                <h1>{current.label}</h1>
                <p>{current.description}</p>
            </div>
            <div className="topbar-right">
                <span>{business.name}</span>
                <Appearance />
                <button className="icon-button" aria-label="Configurar asistente" onClick={() => navigate("settings")}>
                    <Icon name="settings" />
                </button>
            </div>
        </header>
    );
}
