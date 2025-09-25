from .start import router as start_router
from .media import router as media_router
from .common import router as common_router

__all__ = ["start_router", "media_router", "common_router"]