import os
from typing import List, Dict
from collections import defaultdict
from itertools import combinations
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.text import Text
from .models import PipeSegment, CheckIssue, IssueType, RiskLevel, ProjectConfig, ProjectType, PipeSystem
from .utils import load_json, save_json, format_elevation, get_system_display_name
from .config import PROJECT_CONFIGS, DEFAULT_OUTPUT_FOLDER
from .rule_config import RuleConfigManager, ConfigInfo

console = Console()


class PipeChecker:
    def __init__(self, project_type: ProjectType, output_folder: str = DEFAULT_OUTPUT_FOLDER,
                 config_file: str = None, use_default_config: bool = False,
                 scheme_name: str = None):
        self.project_type = project_type
        self.config_file = config_file
        self.use_default_config = use_default_config
        self.scheme_name = scheme_name
        self.config_info: ConfigInfo = self._load_config_info()
        self.config: ProjectConfig = self.config_info.config
        self.output_folder = output_folder
        self.pipes: List[PipeSegment] = []
        self.issues: List[CheckIssue] = []

    def _load_config_info(self) -> ConfigInfo:
        config_manager = RuleConfigManager()
        return config_manager.get_config_info(
            self.project_type, self.config_file, self.scheme_name, self.use_default_config
        )

    def _load_config(self) -> ProjectConfig:
        return self._load_config_info().config

    def load_pipes_from_file(self) -> List[PipeSegment]:
        pipes_file = os.path.join(self.output_folder, "pipes_data.json")
        if not os.path.exists(pipes_file):
            raise FileNotFoundError(f"未找到管线数据文件: {pipes_file}，请先执行 'read' 命令。")

        data = load_json(pipes_file)
        self.pipes = self._deserialize_pipes(data.get("pipes", []))
        return self.pipes

    def _deserialize_pipes(self, pipes_data: List[Dict]) -> List[PipeSegment]:
        pipes = []
        for p in pipes_data:
            pipe = PipeSegment(
                element_id=p["element_id"],
                system=PipeSystem(p["system"]),
                floor=p["floor"],
                grid_axis=p["grid_axis"],
                start_point=tuple(p["start_point"]),
                end_point=tuple(p["end_point"]),
                width=p["width"],
                height=p["height"],
                diameter=p["diameter"],
                bottom_elevation=p["bottom_elevation"],
                top_elevation=p["top_elevation"],
                has_access_panel=p.get("has_access_panel", False),
                remarks=p.get("remarks", ""),
                inferred_fields=p.get("inferred_fields", []),
            )
            pipes.append(pipe)
        return pipes

    def run_all_checks(self) -> List[CheckIssue]:
        if not self.pipes:
            self.load_pipes_from_file()

        self.issues = []

        console.print(f"\n[bold cyan]正在执行检查规则...[/bold cyan]")
        console.print(f"  项目类型: {self.project_type.value}")
        console.print(f"  规则来源: [green]{self.config_info.source}[/green] ({self.config_info.source_detail})")
        console.print(f"  最小净高要求: {self.config.min_clear_height}m")
        console.print(f"  最小管线间距: {self.config.min_pipe_spacing}m")
        console.print(f"  标高冲突容差: {self.config.elevation_conflict_tolerance}m")
        console.print(f"  检修口净距要求: {self.config.access_panel_clearance}m")
        console.print()

        self._check_elevation_conflicts()
        self._check_clear_height()
        self._check_access_blocked()
        self._check_spacing_too_small()

        self._save_check_results()
        self._print_high_risk_issues()

        return self.issues

    def _group_pipes_by_zone(self) -> Dict[str, Dict[str, List[PipeSegment]]]:
        zones = defaultdict(lambda: defaultdict(list))
        for pipe in self.pipes:
            zones[pipe.floor][pipe.grid_axis].append(pipe)
        return zones

    def _check_elevation_conflicts(self) -> None:
        console.print("[cyan]1. 检查标高冲突...[/cyan]")
        zones = self._group_pipes_by_zone()
        count = 0

        for floor, grid_pipes in zones.items():
            for grid, pipes in grid_pipes.items():
                if len(pipes) < 2:
                    continue

                for p1, p2 in combinations(pipes, 2):
                    if p1.system == p2.system:
                        continue

                    if not p1.overlaps_horizontally(p2):
                        continue

                    p1_range = (p1.bottom_elevation, p1.top_elevation)
                    p2_range = (p2.bottom_elevation, p2.top_elevation)

                    overlap_lower = max(p1_range[0], p2_range[0])
                    overlap_upper = min(p1_range[1], p2_range[1])
                    overlap = overlap_upper - overlap_lower

                    if overlap > self.config.elevation_conflict_tolerance:
                        issue = CheckIssue(
                            issue_type=IssueType.ELEVATION_CONFLICT,
                            risk_level=RiskLevel.HIGH,
                            floor=floor,
                            grid_axis=grid,
                            description=f"{get_system_display_name(p1.system)}与{get_system_display_name(p2.system)}标高重叠{format_elevation(overlap)}",
                            involved_elements=[p1.element_id, p2.element_id],
                            systems=[p1.system, p2.system],
                            is_cross_system=True,
                            suggestion=f"建议调整{p1.element_id}或{p2.element_id}的标高，错开至少{format_elevation(self.config.elevation_conflict_tolerance + 0.1)}",
                            details={
                                "pipe1": {
                                    "system": get_system_display_name(p1.system),
                                    "bottom": p1.bottom_elevation,
                                    "top": p1.top_elevation,
                                },
                                "pipe2": {
                                    "system": get_system_display_name(p2.system),
                                    "bottom": p2.bottom_elevation,
                                    "top": p2.top_elevation,
                                },
                                "overlap": overlap,
                            }
                        )
                        self.issues.append(issue)
                        count += 1

        console.print(f"  [yellow]发现 {count} 处标高冲突[/yellow]")

    def _check_clear_height(self) -> None:
        console.print("[cyan]2. 检查净高不足...[/cyan]")
        count = 0

        for pipe in self.pipes:
            area_type = self._extract_area_type(pipe.remarks)
            min_height = self.config.area_classifications.get(area_type, self.config.min_clear_height)

            if pipe.bottom_elevation > 0 and pipe.bottom_elevation < min_height:
                deficit = min_height - pipe.bottom_elevation
                issue = CheckIssue(
                    issue_type=IssueType.CLEAR_HEIGHT_INSUFFICIENT,
                    risk_level=RiskLevel.HIGH,
                    floor=pipe.floor,
                    grid_axis=pipe.grid_axis,
                    description=f"{get_system_display_name(pipe.system)}底标高{format_elevation(pipe.bottom_elevation)}，低于{area_type}净高要求{format_elevation(min_height)}",
                    involved_elements=[pipe.element_id],
                    systems=[pipe.system],
                    suggestion=f"建议将{pipe.element_id}抬高至少{format_elevation(deficit + 0.05)}，或调整路由",
                    details={
                        "system": get_system_display_name(pipe.system),
                        "bottom_elevation": pipe.bottom_elevation,
                        "required_height": min_height,
                        "area_type": area_type,
                        "deficit": deficit,
                    }
                )
                self.issues.append(issue)
                count += 1

        console.print(f"  [yellow]发现 {count} 处净高不足[/yellow]")

    def _extract_area_type(self, remarks: str) -> str:
        for area_type in self.config.area_classifications.keys():
            if area_type in remarks:
                return area_type
        return "default"

    def _check_access_blocked(self) -> None:
        console.print("[cyan]3. 检查检修口遮挡...[/cyan]")
        zones = self._group_pipes_by_zone()
        count = 0

        for floor, grid_pipes in zones.items():
            for grid, pipes in grid_pipes.items():
                access_pipes = [p for p in pipes if p.has_access_panel]

                for access_pipe in access_pipes:
                    for other_pipe in pipes:
                        if access_pipe.element_id == other_pipe.element_id:
                            continue

                        if not access_pipe.overlaps_horizontally(other_pipe):
                            continue

                        clearance = abs(other_pipe.bottom_elevation - access_pipe.top_elevation)
                        if clearance < self.config.access_panel_clearance:
                            is_cross = access_pipe.system != other_pipe.system
                            issue = CheckIssue(
                                issue_type=IssueType.ACCESS_BLOCKED,
                                risk_level=RiskLevel.MEDIUM,
                                floor=floor,
                                grid_axis=grid,
                                description=f"{get_system_display_name(access_pipe.system)}检修口被{get_system_display_name(other_pipe.system)}遮挡，净距仅{format_elevation(clearance)}",
                                involved_elements=[access_pipe.element_id, other_pipe.element_id],
                                systems=[access_pipe.system, other_pipe.system],
                                is_cross_system=is_cross,
                                suggestion=f"建议将{other_pipe.element_id}抬高或平移，保证检修口上方至少{format_elevation(self.config.access_panel_clearance)}的操作空间",
                                details={
                                    "access_pipe": {
                                        "system": get_system_display_name(access_pipe.system),
                                        "top_elevation": access_pipe.top_elevation,
                                    },
                                    "blocking_pipe": {
                                        "system": get_system_display_name(other_pipe.system),
                                        "bottom_elevation": other_pipe.bottom_elevation,
                                    },
                                    "clearance": clearance,
                                    "required_clearance": self.config.access_panel_clearance,
                                }
                            )
                            self.issues.append(issue)
                            count += 1

        console.print(f"  [yellow]发现 {count} 处检修口遮挡[/yellow]")

    def _check_spacing_too_small(self) -> None:
        console.print("[cyan]4. 检查管线间距...[/cyan]")
        zones = self._group_pipes_by_zone()
        count = 0

        for floor, grid_pipes in zones.items():
            for grid, pipes in grid_pipes.items():
                same_system_pipes = defaultdict(list)
                for p in pipes:
                    same_system_pipes[p.system].append(p)

                for system, system_pipes in same_system_pipes.items():
                    if len(system_pipes) < 2:
                        continue

                    for p1, p2 in combinations(system_pipes, 2):
                        if not p1.overlaps_horizontally(p2):
                            continue

                        p1_range = (p1.bottom_elevation, p1.top_elevation)
                        p2_range = (p2.bottom_elevation, p2.top_elevation)

                        overlap_lower = max(p1_range[0], p2_range[0])
                        overlap_upper = min(p1_range[1], p2_range[1])
                        elevation_overlap = overlap_upper - overlap_lower

                        vertical_spacing = abs(p1.bottom_elevation - p2.bottom_elevation)

                        if elevation_overlap > self.config.elevation_conflict_tolerance:
                            risk_level = RiskLevel.HIGH if elevation_overlap > 0.1 else RiskLevel.MEDIUM
                            issue = CheckIssue(
                                issue_type=IssueType.SPACING_TOO_SMALL,
                                risk_level=risk_level,
                                floor=floor,
                                grid_axis=grid,
                                description=f"同类{get_system_display_name(system)}管线标高重叠{format_elevation(elevation_overlap)}，存在严重碰撞风险",
                                involved_elements=[p1.element_id, p2.element_id],
                                systems=[system, system],
                                suggestion=f"紧急：{p1.element_id}与{p2.element_id}完全贴在一起，必须立即调整标高或路由",
                                details={
                                    "system": get_system_display_name(system),
                                    "spacing": vertical_spacing,
                                    "elevation_overlap": elevation_overlap,
                                    "min_spacing": self.config.min_pipe_spacing,
                                    "pipe1_bottom": p1.bottom_elevation,
                                    "pipe1_top": p1.top_elevation,
                                    "pipe2_bottom": p2.bottom_elevation,
                                    "pipe2_top": p2.top_elevation,
                                    "is_stuck": True,
                                }
                            )
                            self.issues.append(issue)
                            count += 1
                        elif vertical_spacing < self.config.min_pipe_spacing:
                            risk_level = RiskLevel.MEDIUM if vertical_spacing == 0 else RiskLevel.LOW
                            desc_suffix = "完全贴在一起" if vertical_spacing == 0 else f"垂直间距仅{format_elevation(vertical_spacing)}"
                            issue = CheckIssue(
                                issue_type=IssueType.SPACING_TOO_SMALL,
                                risk_level=risk_level,
                                floor=floor,
                                grid_axis=grid,
                                description=f"同类{get_system_display_name(system)}管线{desc_suffix}，小于规范要求的{format_elevation(self.config.min_pipe_spacing)}",
                                involved_elements=[p1.element_id, p2.element_id],
                                systems=[system, system],
                                suggestion=f"建议增大{p1.element_id}与{p2.element_id}的间距至{format_elevation(self.config.min_pipe_spacing + 0.05)}以上",
                                details={
                                    "system": get_system_display_name(system),
                                    "spacing": vertical_spacing,
                                    "elevation_overlap": elevation_overlap,
                                    "min_spacing": self.config.min_pipe_spacing,
                                    "pipe1_elevation": p1.bottom_elevation,
                                    "pipe2_elevation": p2.bottom_elevation,
                                    "is_stuck": vertical_spacing == 0,
                                }
                            )
                            self.issues.append(issue)
                            count += 1

        console.print(f"  [yellow]发现 {count} 处管线间距过小[/yellow]")

    def _save_check_results(self) -> str:
        os.makedirs(self.output_folder, exist_ok=True)
        issues_file = os.path.join(self.output_folder, "check_issues.json")

        issues_data = {
            "project_type": self.project_type.value,
            "config_source": self.config_info.source,
            "config_source_detail": self.config_info.source_detail,
            "config_values": {
                "min_clear_height": self.config.min_clear_height,
                "min_pipe_spacing": self.config.min_pipe_spacing,
                "elevation_conflict_tolerance": self.config.elevation_conflict_tolerance,
                "access_panel_clearance": self.config.access_panel_clearance,
                "area_classifications": self.config.area_classifications,
            },
            "total_issues": len(self.issues),
            "high_risk": len([i for i in self.issues if i.risk_level == RiskLevel.HIGH]),
            "medium_risk": len([i for i in self.issues if i.risk_level == RiskLevel.MEDIUM]),
            "low_risk": len([i for i in self.issues if i.risk_level == RiskLevel.LOW]),
            "issues": [
                {
                    "issue_type": issue.issue_type.value,
                    "risk_level": issue.risk_level.value,
                    "floor": issue.floor,
                    "grid_axis": issue.grid_axis,
                    "description": issue.description,
                    "involved_elements": issue.involved_elements,
                    "systems": [s.value for s in issue.systems],
                    "is_cross_system": issue.is_cross_system,
                    "suggestion": issue.suggestion,
                    "details": issue.details,
                }
                for issue in self.issues
            ]
        }

        save_json(issues_data, issues_file)
        console.print(f"\n[green]✓ 检查结果已保存到: {issues_file}[/green]")
        return issues_file

    def _print_high_risk_issues(self) -> None:
        high_risk = [i for i in self.issues if i.risk_level == RiskLevel.HIGH]
        if not high_risk:
            console.print("\n[bold green]✓ 未发现高风险问题[/bold green]")
            return

        console.print()
        console.print(Panel(
            Text(f"⚠️  发现 {len(high_risk)} 个高风险问题，建议优先处理", style="bold red"),
            title="高风险问题汇总",
            border_style="red"
        ))

        table = Table(show_header=True, header_style="bold magenta")
        table.add_column("序号", style="dim", width=6)
        table.add_column("楼层", width=12)
        table.add_column("轴网", width=12)
        table.add_column("问题类型", width=12)
        table.add_column("涉及构件", width=24)
        table.add_column("问题描述")

        for idx, issue in enumerate(high_risk, 1):
            table.add_row(
                str(idx),
                issue.floor,
                issue.grid_axis,
                issue.issue_type.value,
                ", ".join(issue.involved_elements),
                issue.description
            )

        console.print(table)


def run_checks(project_type: ProjectType, output_folder: str = DEFAULT_OUTPUT_FOLDER,
               config_file: str = None, use_default_config: bool = False,
               scheme_name: str = None) -> List[CheckIssue]:
    checker = PipeChecker(project_type, output_folder, config_file, use_default_config, scheme_name)
    issues = checker.run_all_checks()
    return issues
