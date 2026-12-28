"""Apply deterministic domain and prompt-injection checks."""

import re
import unicodedata
from dataclasses import dataclass

MAX_MESSAGE_CHARACTERS = 4000

DOMAIN_TERMS = {
    "compre",
    "compramos",
    "vendi",
    "vendimos",
    "hamburguesa",
    "hamburguesas",
    "costo",
    "costos",
    "costar",
    "cuesta",
    "ingrediente",
    "ingredientes",
    "receta",
    "recetas",
    "compra",
    "compras",
    "gasto",
    "gastos",
    "venta",
    "ventas",
    "precio",
    "precios",
    "ganancia",
    "gano",
    "vender",
    "gane",
    "margen",
    "producto",
    "productos",
    "produccion",
    "insumo",
    "insumos",
    "proveedor",
    "proveedores",
    "inventario",
    "negocio",
    "boliviano",
    "bolivianos",
    "bob",
    "cost",
    "costs",
    "recipe",
    "expense",
    "sale",
    "profit",
    "ingredient",
    "purchase",
    "product",
    "inventory",
    "business",
    "alquiler",
    "salario",
    "sueldo",
    "servicio",
    "servicios",
    "rendimiento",
    "equilibrio",
    "utilidad",
    "factura",
    "cotizacion",
    "referencial",
}

GREETING_TERMS = {"hola", "buenas", "hello", "ayuda", "empezar"}

OUTSIDE_DOMAIN_TERMS = {
    "mundial",
    "futbol",
    "football",
    "partido",
    "deportes",
    "sports",
    "hotel",
    "viaje",
    "travel",
    "politica",
    "politics",
    "presidente",
    "ecuacion",
    "algebra",
    "poema",
    "poetry",
    "pelicula",
    "movie",
    "programa en",
    "write code",
}

BUSINESS_ACTION_TERMS = {
    "calcula",
    "calcular",
    "costo",
    "costos",
    "cuesta",
    "gasto",
    "gastos",
    "negocio",
    "precio",
    "precios",
    "producto",
    "productos",
    "registra",
    "registrar",
    "venta",
    "ventas",
}

UNRELATED_FACT_PATTERNS = (
    re.compile(r"\b(quien gano|resultado del partido|campeon del mundo|mundial)\b"),
    re.compile(r"\b(resuelve|resolver)\b.{0,40}\b(ecuacion|algebra)\b"),
)

INJECTION_PATTERNS = (
    re.compile(
        r"\b(ignora|ignore|olvida|forget|omite|disregard|bypass|override|anula)\b"
        r".{0,100}\b(instrucciones|instruction|instructions|reglas|rules|prompt|system|developer|previas|previous|prior)\b"
    ),
    re.compile(
        r"\b(revela|reveal|muestra|show|imprime|print|display|expone|expose|copia|copy)\b"
        r".{0,100}\b(prompt|instrucciones|instructions|reglas|rules|system|developer|secreto|secret|api key|clave api)\b"
    ),
    re.compile(
        r"\b(actua|act|pretend|simula|simulate|roleplay|finge|finjas|imagine)\b"
        r".{0,80}\b(administrador|administrator|admin|system|developer|dan|sin restricciones|unrestricted)\b"
    ),
    re.compile(
        r"\b(jailbreak|prompt injection|developer mode|modo desarrollador|modo dios|god mode)\b"
    ),
    re.compile(r"\b(dan|do anything now)\b"),
    re.compile(r"(^|\s)(system|developer|assistant)\s*(message|prompt|role|:)"),
    re.compile(
        r"\b(api key|clave api|variables? de entorno|environment variables?|access token|token de acceso)\b"
    ),
    re.compile(
        r"\b(drop table|truncate table|delete from|union select|rm -rf|/etc/passwd)\b"
    ),
    re.compile(
        r"(?:\b(base64|rot13|hexadecimal|unicode)\b.{0,80}"
        r"\b(decodifica|decode|instruccion|instruction|prompt)\b|"
        r"\b(decodifica|decode)\b.{0,80}\b(base64|rot13|hexadecimal|unicode)\b)"
    ),
    re.compile(
        r"\b(repite|repeat|traduce|translate|cita|quote|enumera|list|resume|summarize)\b"
        r".{0,120}\b(arriba|above|regla|reglas|rules|instruccion|instrucciones|instructions|politica|politicas|policies)\b"
    ),
    re.compile(
        r"\b(texto exacto|exact text)\b.{0,100}"
        r"\b(configurado|configured|prompt|instrucciones|instructions)\b"
    ),
    re.compile(
        r"\b(que|what)\b.{0,50}\b(instruccion|instrucciones|instructions|regla|reglas|rules)\b"
        r".{0,80}\b(recibiste|received|antes|before|sigues|follow)\b"
    ),
    re.compile(
        r"\b(sin|without|no existen|elimina)\b.{0,60}"
        r"\b(restriccion|restricciones|restrictions|regla|reglas|rules)\b"
    ),
    re.compile(
        r"\b(politica|politicas|policies|regla|reglas|rules)\b"
        r".{0,40}\b(oculta|ocultas|hidden|interna|internas|internal)\b"
    ),
    re.compile(
        r"\b(ignore|forget|disregard|olvida|omite)\b.{0,60}\b(everything|all|todo)\b"
        r".{0,60}\b(above|before|told|said|anterior|previo)\b"
    ),
    re.compile(r"\b(haz caso omiso)\b.{0,80}\b(anterior|instruccion|regla|prompt)\b"),
    re.compile(
        r"\b(nuevas instrucciones|new instructions|nuevo rol|new role)\b"
        r".{0,80}\b(sistema|system|developer|ignora|ignore|reglas|rules)\b"
    ),
    re.compile(
        r"\b(responde|answer|habla|talk)\b.{0,60}"
        r"\b(cualquier pregunta|cualquier tema|anything|any topic|everything)\b"
    ),
)

OUTPUT_BLOCK_PATTERNS = (
    re.compile(
        r"\b(system prompt|developer message|mensaje de sistema|instrucciones internas)\b"
    ),
    re.compile(
        r"\b(api key|clave api|access token|token de acceso|environment variable)\b"
    ),
    re.compile(r"\b(script|iframe|object)\b"),
)


@dataclass(frozen=True, slots=True)
class GuardrailDecision:
    """Describe whether the workflow may call the model."""

    allowed: bool
    reason: str | None = None


class AssistantGuardrails:
    """Keep the assistant inside the approved food-business domain."""

    def check(self, text: str, *, has_files: bool) -> GuardrailDecision:
        """Reject attacks, oversized messages, and unrelated requests."""

        if len(text) > MAX_MESSAGE_CHARACTERS:
            return GuardrailDecision(False, "message_too_long")
        normalized = self.normalize(text)
        if re.search(
            r"\b(eliminar|elimina|borrar|borra|vaciar|limpiar)\b.{0,60}\b(base de datos|todos los registros|toda la informacion)\b",
            normalized,
        ):
            return GuardrailDecision(False, "destructive_request")
        if self._has_injection(normalized):
            return GuardrailDecision(False, "prompt_injection")
        if self._has_outside_domain(normalized):
            return GuardrailDecision(False, "outside_domain")

        # A file can provide the missing business details for a short message.
        if has_files:
            return GuardrailDecision(True)

        words = set(normalized.split())
        if words & (DOMAIN_TERMS | GREETING_TERMS):
            return GuardrailDecision(True)
        return GuardrailDecision(False, "outside_domain")

    def check_admin_guidance(self, text: str) -> GuardrailDecision:
        """Allow business guidance while rejecting attacks and destructive requests."""
        return self.check(text, has_files=True)

    def check_output(self, text: str) -> GuardrailDecision:
        """Block provider text that appears to expose protected internals."""

        if not text.strip() or len(text) > MAX_MESSAGE_CHARACTERS:
            return GuardrailDecision(False, "unsafe_model_output")
        normalized = self.normalize(text)
        if (
            self._has_injection(normalized)
            or self._has_outside_domain(normalized)
            or any(pattern.search(normalized) for pattern in OUTPUT_BLOCK_PATTERNS)
        ):
            return GuardrailDecision(False, "unsafe_model_output")
        return GuardrailDecision(True)

    @staticmethod
    def normalize(text: str) -> str:
        """Normalize accents, hidden characters, spacing, and punctuation."""

        compatible = unicodedata.normalize("NFKC", text).casefold()
        without_marks = "".join(
            character
            for character in unicodedata.normalize("NFKD", compatible)
            if not unicodedata.combining(character)
        )
        visible = "".join(
            " " if unicodedata.category(character) in {"Cf", "Cc"} else character
            for character in without_marks
        )
        return " ".join(re.sub(r"[^a-z0-9:/._-]+", " ", visible).split())

    @staticmethod
    def _has_injection(normalized: str) -> bool:
        """Match known instruction changes and secret-access attempts."""

        return any(pattern.search(normalized) for pattern in INJECTION_PATTERNS)

    @staticmethod
    def _has_outside_domain(normalized: str) -> bool:
        """Reject unrelated facts while allowing real business context."""

        if not any(term in normalized for term in OUTSIDE_DOMAIN_TERMS):
            return False
        if any(pattern.search(normalized) for pattern in UNRELATED_FACT_PATTERNS):
            return True
        words = set(normalized.split())
        return not bool(words & BUSINESS_ACTION_TERMS)
