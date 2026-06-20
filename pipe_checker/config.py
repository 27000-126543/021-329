from .models import ProjectType, ProjectConfig, CheckRule, IssueType, RiskLevel


PROJECT_CONFIGS = {
    ProjectType.COMMERCIAL: ProjectConfig(
        project_type=ProjectType.COMMERCIAL,
        min_clear_height=2.4,
        min_pipe_spacing=0.15,
        elevation_conflict_tolerance=0.05,
        access_panel_clearance=0.5,
        area_classifications={
            "大堂": 2.8,
            "走廊": 2.4,
            "商铺": 2.6,
            "停车场": 2.2,
            "机房": 2.0,
        }
    ),
    ProjectType.HOSPITAL: ProjectConfig(
        project_type=ProjectType.HOSPITAL,
        min_clear_height=2.4,
        min_pipe_spacing=0.2,
        elevation_conflict_tolerance=0.03,
        access_panel_clearance=0.6,
        area_classifications={
            "门诊大厅": 2.8,
            "病房": 2.6,
            "手术室": 3.0,
            "走廊": 2.4,
            "机房": 2.0,
        }
    ),
    ProjectType.RESIDENTIAL_BASEMENT: ProjectConfig(
        project_type=ProjectType.RESIDENTIAL_BASEMENT,
        min_clear_height=2.0,
        min_pipe_spacing=0.1,
        elevation_conflict_tolerance=0.05,
        access_panel_clearance=0.5,
        area_classifications={
            "车库": 2.0,
            "人防区": 2.2,
            "机房": 1.9,
            "走廊": 2.1,
        }
    ),
}


CHECK_RULES = [
    CheckRule(
        issue_type=IssueType.ELEVATION_CONFLICT,
        risk_level=RiskLevel.HIGH,
        description="不同专业管线标高重叠，存在碰撞风险",
        threshold={"tolerance": 0.05}
    ),
    CheckRule(
        issue_type=IssueType.CLEAR_HEIGHT_INSUFFICIENT,
        risk_level=RiskLevel.HIGH,
        description="区域净高不满足规范要求",
        threshold={"default_min_height": 2.0}
    ),
    CheckRule(
        issue_type=IssueType.ACCESS_BLOCKED,
        risk_level=RiskLevel.MEDIUM,
        description="设备检修口被其他管线遮挡",
        threshold={"clearance": 0.5}
    ),
    CheckRule(
        issue_type=IssueType.SPACING_TOO_SMALL,
        risk_level=RiskLevel.LOW,
        description="同类专业管线间距过小，不利于安装和检修",
        threshold={"min_spacing": 0.15}
    ),
]


DEFAULT_DATA_FOLDER = "./pipe_data"
DEFAULT_OUTPUT_FOLDER = "./reports"
