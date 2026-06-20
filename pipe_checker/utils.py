import json
import os
from typing import Any
from .models import PipeSegment, PipeSystem


def save_json(data: Any, filepath: str) -> None:
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, default=serialize_object)


def load_json(filepath: str) -> Any:
    with open(filepath, "r", encoding="utf-8") as f:
        return json.load(f)


def serialize_object(obj: Any) -> Any:
    if isinstance(obj, PipeSegment):
        return {
            "element_id": obj.element_id,
            "system": obj.system.value,
            "floor": obj.floor,
            "grid_axis": obj.grid_axis,
            "start_point": list(obj.start_point),
            "end_point": list(obj.end_point),
            "width": obj.width,
            "height": obj.height,
            "diameter": obj.diameter,
            "bottom_elevation": obj.bottom_elevation,
            "top_elevation": obj.top_elevation,
            "has_access_panel": obj.has_access_panel,
            "remarks": obj.remarks,
        }
    if hasattr(obj, "value"):
        return obj.value
    raise TypeError(f"Object of type {obj.__class__.__name__} is not JSON serializable")


def parse_pipe_system(system_str: str) -> PipeSystem:
    system_map = {
        "暖通_风管": PipeSystem.HVAC_AIR,
        "风管": PipeSystem.HVAC_AIR,
        "HVAC": PipeSystem.HVAC_AIR,
        "电气_桥架": PipeSystem.ELECTRIC_CABLE,
        "桥架": PipeSystem.ELECTRIC_CABLE,
        "ELECTRIC": PipeSystem.ELECTRIC_CABLE,
        "给排水_水管": PipeSystem.PLUMBING_WATER,
        "给排水": PipeSystem.PLUMBING_WATER,
        "PLUMBING": PipeSystem.PLUMBING_WATER,
        "消防_喷淋": PipeSystem.FIRE_SPRINKLER,
        "喷淋": PipeSystem.FIRE_SPRINKLER,
        "SPRINKLER": PipeSystem.FIRE_SPRINKLER,
        "消防_消火栓": PipeSystem.FIRE_HYDRANT,
        "消火栓": PipeSystem.FIRE_HYDRANT,
        "HYDRANT": PipeSystem.FIRE_HYDRANT,
    }
    return system_map.get(system_str, PipeSystem.HVAC_AIR)


def parse_float(value: str, default: float = 0.0) -> float:
    try:
        return float(value)
    except (ValueError, TypeError):
        return default


def parse_point(point_str: str) -> tuple:
    try:
        parts = [float(p.strip()) for p in point_str.split(",")]
        if len(parts) == 3:
            return (parts[0], parts[1], parts[2])
    except (ValueError, AttributeError):
        pass
    return (0.0, 0.0, 0.0)


def format_elevation(elevation: float) -> str:
    return f"{elevation:.2f}m"


def get_system_display_name(system: PipeSystem) -> str:
    return system.value
