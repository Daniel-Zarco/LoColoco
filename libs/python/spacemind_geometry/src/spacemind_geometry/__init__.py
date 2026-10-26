from spacemind_geometry.circulation import CirculationMetrics, evaluate_circulation
from spacemind_geometry.models import (
    FixedObstacle,
    GeometryConfig,
    GeometryReport,
    GeometryViolation,
    RoomMetrics,
)
from spacemind_geometry.shapes import (
    clearance_zones,
    door_access_zone,
    effective_clearance,
    furniture_footprint,
    room_polygon,
    window_access_zone,
)
from spacemind_geometry.validator import CHECKED_RULES, validate_plan_geometry

__version__ = "0.1.0"

__all__ = [
    "CHECKED_RULES",
    "CirculationMetrics",
    "FixedObstacle",
    "GeometryConfig",
    "GeometryReport",
    "GeometryViolation",
    "RoomMetrics",
    "__version__",
    "clearance_zones",
    "door_access_zone",
    "effective_clearance",
    "evaluate_circulation",
    "furniture_footprint",
    "room_polygon",
    "validate_plan_geometry",
    "window_access_zone",
]
