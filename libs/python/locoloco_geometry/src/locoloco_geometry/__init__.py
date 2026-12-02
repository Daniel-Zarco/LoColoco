from locoloco_geometry.circulation import CirculationMetrics, evaluate_circulation
from locoloco_geometry.models import (
    FixedObstacle,
    GeometryConfig,
    GeometryReport,
    GeometryViolation,
    RoomMetrics,
)
from locoloco_geometry.shapes import (
    clearance_zones,
    door_access_zone,
    door_swing_zone,
    effective_clearance,
    furniture_footprint,
    opening_access_zone,
    passage_access_zone,
    room_polygon,
    use_space_sharing_compatible,
    use_space_zones,
    window_access_zone,
)
from locoloco_geometry.validator import CHECKED_RULES, validate_plan_geometry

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
    "door_swing_zone",
    "effective_clearance",
    "evaluate_circulation",
    "furniture_footprint",
    "opening_access_zone",
    "passage_access_zone",
    "room_polygon",
    "use_space_sharing_compatible",
    "use_space_zones",
    "validate_plan_geometry",
    "window_access_zone",
]
