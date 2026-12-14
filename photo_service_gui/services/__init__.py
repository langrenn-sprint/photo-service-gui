"""Package for application services."""

from importlib import import_module
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .foto_service import FotoService
    from .google_cloud_storage_adapter import GoogleCloudStorageAdapter
    from .live_stream_service import LiveStreamService

__all__ = [
    "FotoService",
    "GoogleCloudStorageAdapter",
    "LiveStreamService",
]

_SERVICE_MODULES = {
    "FotoService": "foto_service",
    "GoogleCloudStorageAdapter": "google_cloud_storage_adapter",
    "LiveStreamService": "live_stream_service",
}


def __getattr__(name: str) -> object:
    """Load service exports lazily to avoid adapter/service import cycles."""
    module_name = _SERVICE_MODULES.get(name)
    if module_name is None:
        raise AttributeError(name)

    service = getattr(import_module(f".{module_name}", __name__), name)
    globals()[name] = service
    return service
