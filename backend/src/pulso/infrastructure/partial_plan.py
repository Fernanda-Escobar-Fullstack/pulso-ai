"""Read only the public message field from an incomplete JSON answer."""

import json
import re


def answer_prefix(document: str) -> str:
    """Never expose action plans, JSON fields, or hidden model content."""
    status = re.search(r'"status"\s*:\s*"(answer|action)"', document)
    if status is None:
        return ""
    match = re.search(r'"message"\s*:\s*"', document)
    if match is None:
        return ""
    value = document[match.end() :]
    escaped = False
    for index, character in enumerate(value):
        if character == '"' and not escaped:
            value = value[:index]
            break
        escaped = character == "\\" and not escaped
    # A provider chunk may end in the middle of an escape or Unicode sequence.
    for trim in range(min(12, len(value)) + 1):
        candidate = value[: len(value) - trim] if trim else value
        try:
            decoded = json.loads('"' + candidate + '"')
            if not isinstance(decoded, str):
                return ""
            action_progress = "Estoy revisando los datos para preparar la confirmación."
            if status[1] == "action" and not action_progress.startswith(decoded):
                return ""
            return decoded
        except ValueError:
            continue
    return ""
