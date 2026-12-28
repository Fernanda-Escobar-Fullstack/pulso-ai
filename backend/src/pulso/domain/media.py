"""Normalize browser MIME types and check media signatures."""

import warnings
from io import BytesIO

from PIL import Image, UnidentifiedImageError

from pulso.domain.exceptions import InvalidBusinessData


def normalize_media_type(value: str) -> str:
    """Ignore codec parameters and accept common audio aliases."""

    media_type = value.split(";", 1)[0].strip().casefold()
    return {
        "audio/x-wav": "audio/wav",
        "audio/mp3": "audio/mpeg",
        "audio/x-m4a": "audio/mp4",
    }.get(media_type, media_type)


def matches_file_signature(content_type: str, data: bytes) -> bool:
    """Check common media signatures instead of trusting the MIME header alone."""

    if content_type == "image/png":
        return data.startswith(b"\x89PNG\r\n\x1a\n")
    if content_type == "image/jpeg":
        return data.startswith(b"\xff\xd8\xff")
    if content_type == "image/webp":
        return len(data) >= 12 and data.startswith(b"RIFF") and data[8:12] == b"WEBP"
    if content_type in {"audio/wav", "audio/x-wav"}:
        return len(data) >= 12 and data.startswith(b"RIFF") and data[8:12] == b"WAVE"
    if content_type == "audio/ogg":
        return data.startswith(b"OggS")
    if content_type in {"audio/mp4"}:
        return len(data) >= 12 and data[4:8] == b"ftyp"
    if content_type == "audio/webm":
        return data.startswith(b"\x1aE\xdf\xa3")
    if content_type == "audio/mpeg":
        return data.startswith(b"ID3") or data.startswith(
            (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2")
        )
    return False


def validate_image(content_type: str, data: bytes) -> None:
    """Reject damaged images and large decoded pixel counts before model use."""

    formats = {"image/png": "PNG", "image/jpeg": "JPEG", "image/webp": "WEBP"}
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(data)) as image:
                if image.format != formats.get(content_type):
                    raise InvalidBusinessData(
                        "El formato de la foto no coincide con su contenido"
                    )
                if (
                    image.width * image.height > 25_000_000
                    or image.width < 1
                    or image.height < 1
                ):
                    raise InvalidBusinessData(
                        "La foto supera el máximo de 25 millones de píxeles"
                    )
                image.verify()
            with Image.open(BytesIO(data)) as image:
                image.load()
    except (
        UnidentifiedImageError,
        OSError,
        ValueError,
        SyntaxError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ) as error:
        raise InvalidBusinessData(
            "No pude leer la imagen. Envía una foto válida en PNG, JPEG o WebP"
        ) from error
