import { useState } from "react";
import type { FormEvent } from "react";
import { Api } from "../lib/api";
import type { Session } from "../lib/types";
import { useTask } from "../hooks/use-resource";
import { Brand, Notice } from "../ui/primitives";
import { Icon } from "../ui/icons";

// Keep login and registration on the existing authenticated API.
export function AuthPage({ onLogin }: { onLogin: (session: Session) => void }) {
    const [register, setRegister] = useState(false);
    const [visible, setVisible] = useState(false);
    const task = useTask();
    function submit(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        const data = new FormData(event.currentTarget);
        const password = String(data.get("password"));
        if (register && password !== data.get("confirmation")) {
            task.setError("Las contraseñas no coinciden.");
            return;
        }
        void task.run(async () => {
            const api = new Api("");
            const email = String(data.get("email")).trim();
            if (register) await api.save("/auth/register", { email, password, display_name: String(data.get("name")).trim() });
            const session = await api.save<Session>("/auth/login", { email, password });
            onLogin(session);
        }, "");
    }
    return (
        <main className="auth-page">
            <AuthStory />
            <section className="auth-main">
                <div className="auth-form">
                    <div className="mobile-brand">
                        <Brand />
                    </div>
                    <h2>{register ? "Un buen comienzo." : "Qué bueno verte."}</h2>
                    <p>{register ? "Crea tu cuenta y dale espacio a tu negocio." : "Ingresa a tu espacio de trabajo."}</p>
                    <AuthForm register={register} visible={visible} setVisible={setVisible} task={task} submit={submit} />
                    <p className="auth-switch">
                        {register ? "¿Ya tienes una cuenta?" : "¿Primera vez por aquí?"}{" "}
                        <button
                            className="link"
                            onClick={() => {
                                setRegister(!register);
                                task.setError("");
                            }}
                        >
                            {register ? "Inicia sesión" : "Crea tu cuenta"}
                        </button>
                    </p>
                    <div className="auth-security">
                        <Icon name="check" size={15} />
                        Tu información, en tu espacio privado.
                    </div>
                </div>
            </section>
        </main>
    );
}

function AuthStory({}: {}) {
    return (
        <section className="auth-story">
            <Brand />
            <div>
                <h1>
                    Tu negocio tiene
                    <br />
                    un nuevo <em>pulso.</em>
                </h1>
                <p>
                    Un espacio para entender tus números,
                    <br />
                    organizar tu día y crecer a tu ritmo.
                </p>
                <div className="story-points">
                    {[
                        ["assistant", "Habla con tu negocio", "Texto, imágenes y notas de voz."],
                        ["analysis", "Conoce tus números", "Costos y resultados con datos reales."],
                        ["check", "Tú tienes el control", "Cada cambio importante pasa por ti."],
                    ].map(([icon, title, text]) => (
                        <div key={title}>
                            <Icon name={icon} />
                            <span>
                                <strong>{title}</strong>
                                <small>{text}</small>
                            </span>
                        </div>
                    ))}
                </div>
            </div>
            <span className="story-footer">Hecho para los negocios que alimentan nuestro día.</span>
        </section>
    );
}

function AuthForm({
    register,
    visible,
    setVisible,
    task,
    submit,
}: {
    register: boolean;
    visible: boolean;
    setVisible: (value: boolean) => void;
    task: ReturnType<typeof useTask>;
    submit: (event: FormEvent<HTMLFormElement>) => void;
}) {
    return (
        <form onSubmit={submit} className="form-stack">
            {register && (
                <label>
                    Tu nombre
                    <input name="name" autoComplete="name" placeholder="¿Cómo te llamas?" maxLength={120} required />
                </label>
            )}
            <label>
                Correo electrónico
                <input name="email" type="email" autoComplete="email" placeholder="nombre@ejemplo.com" required />
            </label>
            <label>
                Contraseña
                <div className="password-input">
                    <input
                        name="password"
                        type={visible ? "text" : "password"}
                        autoComplete={register ? "new-password" : "current-password"}
                        minLength={12}
                        maxLength={128}
                        placeholder="Al menos 12 caracteres"
                        required
                    />
                    <button
                        type="button"
                        aria-label={visible ? "Ocultar contraseña" : "Mostrar contraseña"}
                        aria-pressed={visible}
                        onClick={() => setVisible(!visible)}
                    >
                        <Icon name="eye" />
                    </button>
                </div>
            </label>
            {register && (
                <label>
                    Confirma tu contraseña
                    <input name="confirmation" type={visible ? "text" : "password"} autoComplete="new-password" minLength={12} required />
                </label>
            )}
            <Notice error={task.error} />
            <button className="button primary" disabled={task.busy}>
                {task.busy ? "Un momento…" : register ? "Crear mi cuenta" : "Iniciar sesión"}
            </button>
        </form>
    );
}
