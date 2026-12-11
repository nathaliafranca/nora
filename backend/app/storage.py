"""Original files live here, separate from the vector database.

Files get a generated name (never the user's file name), which prevents path traversal
("../../etc/passwd") and name collisions. Swapping this class for an S3/R2 version later
does not change the rest of the code.
"""

import uuid
from pathlib import Path


class LocalFileStorage:
    def __init__(self, root: str) -> None:
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def save(self, data: bytes, extension: str) -> str:
        name = f"{uuid.uuid4().hex}{extension}"
        (self.root / name).write_bytes(data)
        return name

    def read(self, name: str) -> bytes:
        path = (self.root / name).resolve()
        if path.parent != self.root:
            raise ValueError("Invalid file reference")
        return path.read_bytes()
