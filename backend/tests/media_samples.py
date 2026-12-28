"""Build small valid media fixtures without private images."""

from io import BytesIO

from PIL import Image


def png_image() -> bytes:
    """Return a valid two-by-two PNG."""

    output = BytesIO()
    Image.new("RGB", (2, 2), "white").save(output, format="PNG")
    return output.getvalue()
