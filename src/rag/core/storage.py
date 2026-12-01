"""The port for storing uploaded files (blobs) by key."""

from typing import BinaryIO, Protocol


class BlobStoreError(Exception):
    """The store failed (unreachable, refused, timed out). Maps to 503."""


class BlobStore(Protocol):
    async def put(self, key: str, data: BinaryIO, *, content_type: str) -> None:
        """Store `data` under `key`, replacing anything already there."""
        ...

    async def get(self, key: str) -> bytes:
        """The stored bytes. Raises BlobStoreError if the key is missing or the store fails."""
        ...

    async def delete(self, key: str) -> None:
        """Remove `key`. Deleting a missing key is not an error."""
        ...
