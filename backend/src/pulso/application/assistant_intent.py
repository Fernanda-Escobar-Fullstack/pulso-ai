"""Keep transaction evidence separate from model-selected actions."""

import re

from pulso.application.assistant_guardrails import AssistantGuardrails


def has_sale_intent(message: str, transcription: str | None = None) -> bool:
    """A product photo alone never proves a sale took place."""
    text = AssistantGuardrails.normalize(f"{message} {transcription or ''}")
    if transcription and not AssistantGuardrails().check_output(transcription).allowed:
        return False
    if re.search(r"^(cuant[oa]s?|como|que|cual|cuando|donde|por que)\b", text):
        return False
    if re.search(r"\b(consultar|saber|decirme|mostrar)\b", text) and not re.search(
        r"\b(registra\w*|anota\w*|guarda\w*)\b", text
    ):
        return False
    if re.search(r"\b(no|sin)\s+(regist\w*|guard\w*|anot\w*|vend\w*)", text):
        return False
    if re.search(
        r"\b(si vendiera|si vendo|supongamos|hipotetic|cuantas vendi|cuanto vendi)\b",
        text,
    ):
        return False
    return bool(
        re.search(
            r"\b(vendi|vendimos|se vendieron|se vendio|ventas? realizadas?|registra\w* .*ventas?|anota\w* .*ventas?|guarda\w* .*ventas?|registra\w* .*comandas?)\b",
            text,
        )
    )
