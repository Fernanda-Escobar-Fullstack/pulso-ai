"""Store uploaded assistant files in a private local directory."""

from pathlib import Path
from uuid import UUID, uuid4


class LocalMediaStorage:
    """Write private development files using opaque generated names."""

    def __init__(self, root: Path) -> None:
        """Receive the private root configured for this environment."""

        self._root = root

    def save(self, *, business_id: UUID, name: str, data: bytes) -> str:
        """Save bytes without trusting the uploaded file name as a path."""

        suffix = Path(name).suffix.lower()[:12]
        storage_key = f"{business_id}/{uuid4().hex}{suffix}"
        destination = self._root / storage_key
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(data)
        return storage_key
