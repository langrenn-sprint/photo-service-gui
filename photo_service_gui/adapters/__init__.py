"""Package for all adapters."""

from .albums_adapter import AlbumsAdapter
from .competition_format_adapter import CompetitionFormatAdapter
from .config_adapter import ConfigAdapter
from .events_adapter import EventsAdapter
from .ids import require_id
from .live_stream_adapter import LiveStreamAdapter
from .photos_adapter import PhotosAdapter
from .photos_file_adapter import PhotosFileAdapter
from .service_instance_adapter import ServiceInstanceAdapter
from .status_adapter import StatusAdapter
from .user_adapter import UserAdapter

__all__ = [
    "AlbumsAdapter",
    "CompetitionFormatAdapter",
    "ConfigAdapter",
    "EventsAdapter",
    "LiveStreamAdapter",
    "PhotosAdapter",
    "PhotosFileAdapter",
    "ServiceInstanceAdapter",
    "StatusAdapter",
    "UserAdapter",
    "require_id",
]
