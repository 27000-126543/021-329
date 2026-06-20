from dataclasses import dataclass, field
from typing import List, Optional, Dict, Tuple
from enum import Enum


class PipeSystem(str, Enum):
    HVAC_AIR = "暖通_风管"
    ELECTRIC_CABLE = "电气_桥架"
    PLUMBING_WATER = "给排水_水管"
    FIRE_SPRINKLER = "消防_喷淋"
    FIRE_HYDRANT = "消防_消火栓"


class ProjectType(str, Enum):
    COMMERCIAL = "商业综合体"
    HOSPITAL = "医院"
    RESIDENTIAL_BASEMENT = "住宅地下室"


class RiskLevel(str, Enum):
    HIGH = "高风险"
    MEDIUM = "中风险"
    LOW = "低风险"


class IssueType(str, Enum):
    ELEVATION_CONFLICT = "标高冲突"
    CLEAR_HEIGHT_INSUFFICIENT = "净高不足"
    ACCESS_BLOCKED = "检修口遮挡"
    SPACING_TOO_SMALL = "管线间距过小"
    MISSING_DATA = "数据缺失"


class ValidationSeverity(str, Enum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


@dataclass
class ValidationIssue:
    row_number: int
    source_file: str
    missing_fields: List[str]
    inferred_fields: List[str] = field(default_factory=list)
    row_data: Dict = field(default_factory=dict)
    severity: ValidationSeverity = ValidationSeverity.WARNING

    @property
    def is_inferred(self) -> bool:
        return len(self.inferred_fields) > 0 and len(self.missing_fields) > 0

    @property
    def is_fully_missing(self) -> bool:
        return len(self.inferred_fields) == 0 and len(self.missing_fields) > 0

    def __str__(self):
        status = "已推算" if self.is_inferred else "缺失"
        return f"行{self.row_number} ({self.source_file}): [{status}] {', '.join(self.missing_fields)}"


@dataclass
class PipeSegment:
    element_id: str
    system: PipeSystem
    floor: str
    grid_axis: str
    start_point: Tuple[float, float, float]
    end_point: Tuple[float, float, float]
    width: float
    height: float
    diameter: Optional[float]
    bottom_elevation: float
    top_elevation: float
    has_access_panel: bool = False
    remarks: str = ""
    inferred_fields: List[str] = field(default_factory=list)

    @property
    def length(self) -> float:
        return ((self.end_point[0] - self.start_point[0])**2 +
                (self.end_point[1] - self.start_point[1])**2 +
                (self.end_point[2] - self.start_point[2])**2) ** 0.5

    @property
    def center_elevation(self) -> float:
        return (self.bottom_elevation + self.top_elevation) / 2

    def overlaps_horizontally(self, other: "PipeSegment", tolerance: float = 0.1) -> bool:
        self_min_x = min(self.start_point[0], self.end_point[0]) - tolerance
        self_max_x = max(self.start_point[0], self.end_point[0]) + tolerance
        self_min_y = min(self.start_point[1], self.end_point[1]) - tolerance
        self_max_y = max(self.start_point[1], self.end_point[1]) + tolerance

        other_min_x = min(other.start_point[0], other.end_point[0])
        other_max_x = max(other.start_point[0], other.end_point[0])
        other_min_y = min(other.start_point[1], other.end_point[1])
        other_max_y = max(other.start_point[1], other.end_point[1])

        return not (self_max_x < other_min_x or self_min_x > other_max_x or
                    self_max_y < other_min_y or self_min_y > other_max_y)


@dataclass
class CheckRule:
    issue_type: IssueType
    risk_level: RiskLevel
    description: str
    threshold: Dict


@dataclass
class CheckIssue:
    issue_type: IssueType
    risk_level: RiskLevel
    floor: str
    grid_axis: str
    description: str
    involved_elements: List[str]
    systems: List[PipeSystem] = field(default_factory=list)
    suggestion: str = ""
    details: Dict = field(default_factory=dict)
    is_cross_system: bool = False

    @property
    def primary_system(self) -> PipeSystem:
        return self.systems[0] if self.systems else PipeSystem.HVAC_AIR

    @property
    def primary_system_display(self) -> str:
        return self.primary_system.value

    @property
    def all_system_displays(self) -> List[str]:
        return [s.value for s in self.systems]

    @property
    def unique_systems(self) -> List[PipeSystem]:
        seen = set()
        unique = []
        for s in self.systems:
            if s not in seen:
                seen.add(s)
                unique.append(s)
        return unique


@dataclass
class ProjectConfig:
    project_type: ProjectType
    min_clear_height: float
    min_pipe_spacing: float
    elevation_conflict_tolerance: float
    access_panel_clearance: float
    area_classifications: Dict[str, float] = field(default_factory=dict)
