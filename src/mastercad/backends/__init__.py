"""CAD backends (CadQuery — any OS; SolidWorks — Windows COM)."""
from mastercad.backends.base import Backend, BuildResult, FeatureError, get_backend

__all__ = ["Backend", "BuildResult", "FeatureError", "get_backend"]
