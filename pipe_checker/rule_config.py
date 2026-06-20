import os
import json
from typing import Dict, Optional, List, Tuple
from dataclasses import dataclass
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.text import Text
from .models import ProjectType, ProjectConfig
from .config import PROJECT_CONFIGS, DEFAULT_OUTPUT_FOLDER
from .utils import save_json, load_json

console = Console()

DEFAULT_CONFIG_FOLDER = "./configs"
DEFAULT_SCHEME_NAME = "默认方案"


@dataclass
class ConfigInfo:
    config: ProjectConfig
    source: str
    source_detail: str
    scheme_name: Optional[str] = None


class RuleConfigManager:
    def __init__(self, config_folder: str = DEFAULT_CONFIG_FOLDER):
        self.config_folder = config_folder
        self._custom_configs: Dict[ProjectType, ProjectConfig] = {}

    def get_config_info(self, project_type: ProjectType, config_file: Optional[str] = None,
                        scheme_name: Optional[str] = None, use_default: bool = False) -> ConfigInfo:
        if use_default:
            config = PROJECT_CONFIGS.get(project_type, PROJECT_CONFIGS[ProjectType.COMMERCIAL])
            return ConfigInfo(
                config=config,
                source="内置默认规则",
                source_detail=project_type.value,
                scheme_name=DEFAULT_SCHEME_NAME
            )

        if config_file and os.path.exists(config_file):
            config = self._load_config_from_file(config_file)
            filename = os.path.basename(config_file)
            return ConfigInfo(
                config=config,
                source="指定配置文件",
                source_detail=filename,
                scheme_name=None
            )

        if scheme_name:
            config = self.load_scheme(project_type, scheme_name)
            if config:
                return ConfigInfo(
                    config=config,
                    source="方案库方案",
                    source_detail=f"{project_type.value} / {scheme_name}",
                    scheme_name=scheme_name
                )

        default_scheme_config = self._load_default_scheme(project_type)
        if default_scheme_config:
            return ConfigInfo(
                config=default_scheme_config,
                source="方案库方案",
                source_detail=f"{project_type.value} / {DEFAULT_SCHEME_NAME}",
                scheme_name=DEFAULT_SCHEME_NAME
            )

        config = PROJECT_CONFIGS.get(project_type, PROJECT_CONFIGS[ProjectType.COMMERCIAL])
        return ConfigInfo(
            config=config,
            source="内置默认规则",
            source_detail=project_type.value,
            scheme_name=DEFAULT_SCHEME_NAME
        )

    def get_config(self, project_type: ProjectType, config_file: Optional[str] = None) -> ProjectConfig:
        return self.get_config_info(project_type, config_file).config

    def list_schemes(self, project_type: Optional[ProjectType] = None) -> Dict[str, List[str]]:
        schemes = {}

        if not os.path.exists(self.config_folder):
            for pt in ProjectType:
                if project_type is None or pt == project_type:
                    schemes[pt.value] = [DEFAULT_SCHEME_NAME + " (内置)"]
            return schemes

        for pt in ProjectType:
            if project_type is not None and pt != project_type:
                continue

            pt_schemes = [DEFAULT_SCHEME_NAME + " (内置)"]

            for filename in os.listdir(self.config_folder):
                if not filename.endswith(".json"):
                    continue
                if not filename.startswith(pt.value + "_"):
                    continue

                scheme_part = filename[len(pt.value) + 1:-5]
                if scheme_part.endswith("_config"):
                    scheme_name = scheme_part[:-7]
                else:
                    scheme_name = scheme_part

                if scheme_name == "默认方案":
                    pt_schemes = [scheme_name + " (方案库)"] + [s for s in pt_schemes if "内置" in s]
                else:
                    pt_schemes.append(scheme_name + " (方案库)")

            schemes[pt.value] = pt_schemes

        return schemes

    def load_scheme(self, project_type: ProjectType, scheme_name: str) -> Optional[ProjectConfig]:
        candidate_files = [
            os.path.join(self.config_folder, f"{project_type.value}_{scheme_name}.json"),
            os.path.join(self.config_folder, f"{project_type.value}_{scheme_name}_config.json"),
        ]

        for f in candidate_files:
            if os.path.exists(f):
                return self._load_config_from_file(f)

        return None

    def _load_default_scheme(self, project_type: ProjectType) -> Optional[ProjectConfig]:
        return self.load_scheme(project_type, "默认方案")

    def _load_config_from_file(self, filepath: str) -> ProjectConfig:
        data = load_json(filepath)

        project_type = ProjectType(data.get("project_type", ProjectType.COMMERCIAL.value))
        config = ProjectConfig(
            project_type=project_type,
            min_clear_height=data.get("min_clear_height", 2.4),
            min_pipe_spacing=data.get("min_pipe_spacing", 0.15),
            elevation_conflict_tolerance=data.get("elevation_conflict_tolerance", 0.05),
            access_panel_clearance=data.get("access_panel_clearance", 0.5),
            area_classifications=data.get("area_classifications", {}),
        )
        return config

    def save_scheme(self, config: ProjectConfig, scheme_name: str) -> str:
        os.makedirs(self.config_folder, exist_ok=True)

        filename = f"{config.project_type.value}_{scheme_name}.json"
        filepath = os.path.join(self.config_folder, filename)

        config_data = {
            "project_type": config.project_type.value,
            "scheme_name": scheme_name,
            "min_clear_height": config.min_clear_height,
            "min_pipe_spacing": config.min_pipe_spacing,
            "elevation_conflict_tolerance": config.elevation_conflict_tolerance,
            "access_panel_clearance": config.access_panel_clearance,
            "area_classifications": config.area_classifications,
        }

        save_json(config_data, filepath)
        return filepath

    def save_config(self, config: ProjectConfig, filename: Optional[str] = None) -> str:
        os.makedirs(self.config_folder, exist_ok=True)

        if filename is None:
            filename = f"{config.project_type.value}_config.json"

        filepath = os.path.join(self.config_folder, filename)

        config_data = {
            "project_type": config.project_type.value,
            "min_clear_height": config.min_clear_height,
            "min_pipe_spacing": config.min_pipe_spacing,
            "elevation_conflict_tolerance": config.elevation_conflict_tolerance,
            "access_panel_clearance": config.access_panel_clearance,
            "area_classifications": config.area_classifications,
        }

        save_json(config_data, filepath)
        return filepath

    def create_custom_config(self, project_type: ProjectType, **overrides) -> ProjectConfig:
        base_config = PROJECT_CONFIGS.get(project_type, PROJECT_CONFIGS[ProjectType.COMMERCIAL])

        config = ProjectConfig(
            project_type=project_type,
            min_clear_height=overrides.get("min_clear_height", base_config.min_clear_height),
            min_pipe_spacing=overrides.get("min_pipe_spacing", base_config.min_pipe_spacing),
            elevation_conflict_tolerance=overrides.get(
                "elevation_conflict_tolerance", base_config.elevation_conflict_tolerance
            ),
            access_panel_clearance=overrides.get(
                "access_panel_clearance", base_config.access_panel_clearance
            ),
            area_classifications=overrides.get(
                "area_classifications", base_config.area_classifications.copy()
            ),
        )

        return config

    def list_configs(self) -> Dict[str, str]:
        configs = {}

        for pt in ProjectType:
            schemes = self.list_schemes(pt).get(pt.value, [])
            scheme_names = ", ".join(schemes)
            configs[pt.value] = scheme_names

        return configs

    def print_config(self, project_type: ProjectType, config_file: Optional[str] = None,
                     scheme_name: Optional[str] = None, use_default: bool = False) -> None:
        info = self.get_config_info(project_type, config_file, scheme_name, use_default)
        config = info.config

        console.print()
        console.print(Panel(
            Text(f"📋 {project_type.value} 规则配置", style="bold cyan", justify="center"),
            subtitle=f"{info.source}: {info.source_detail}",
            border_style="cyan"
        ))

        table = Table(show_header=False, show_lines=True)
        table.add_column("配置项", style="bold", width=25)
        table.add_column("数值", style="cyan", width=15)
        table.add_column("说明", style="dim")

        table.add_row("最小净高", f"{config.min_clear_height}m", "区域最低净高要求")
        table.add_row("最小管线间距", f"{config.min_pipe_spacing}m", "同类管线最小净距")
        table.add_row("标高冲突容差", f"{config.elevation_conflict_tolerance}m", "标高重叠判定阈值")
        table.add_row("检修口净距", f"{config.access_panel_clearance}m", "检修口上方操作空间要求")

        console.print(table)

        if config.area_classifications:
            console.print()
            console.print("[bold]区域分类净高要求:[/bold]")
            area_table = Table(show_header=True, header_style="bold")
            area_table.add_column("区域类型", style="cyan")
            area_table.add_column("净高要求", justify="right")
            for area, height in sorted(config.area_classifications.items()):
                area_table.add_row(area, f"{height}m")
            console.print(area_table)

    def _has_custom_config(self, project_type: ProjectType) -> bool:
        schemes = self.list_schemes(project_type).get(project_type.value, [])
        return any("方案库" in s for s in schemes)


def create_config_command(project_type: str, output: str = None,
                          min_height: float = None, min_spacing: float = None,
                          tolerance: float = None, access_clearance: float = None,
                          scheme_name: str = None) -> str:
    pt = ProjectType(project_type)
    manager = RuleConfigManager()

    overrides = {}
    if min_height is not None:
        overrides["min_clear_height"] = min_height
    if min_spacing is not None:
        overrides["min_pipe_spacing"] = min_spacing
    if tolerance is not None:
        overrides["elevation_conflict_tolerance"] = tolerance
    if access_clearance is not None:
        overrides["access_panel_clearance"] = access_clearance

    config = manager.create_custom_config(pt, **overrides)

    if scheme_name:
        filepath = manager.save_scheme(config, scheme_name)
        console.print(f"\n[green]✓ 方案已保存到方案库: {scheme_name}[/green]")
    else:
        filename = f"{pt.value}_config.json" if output is None else output
        filepath = manager.save_config(config, filename)
        console.print(f"\n[green]✓ 配置文件已生成: {filepath}[/green]")

    manager.print_config(pt, filepath)
    return filepath


def show_config_command(project_type: str, config_file: str = None,
                        scheme_name: str = None, use_default: bool = False) -> None:
    pt = ProjectType(project_type)
    manager = RuleConfigManager()
    manager.print_config(pt, config_file, scheme_name, use_default)


def list_configs_command() -> None:
    manager = RuleConfigManager()

    console.print()
    console.print(Panel(
        Text("📚 规则方案库", style="bold cyan", justify="center"),
        border_style="cyan"
    ))

    table = Table(show_header=True, header_style="bold")
    table.add_column("项目类型", style="cyan", width=18)
    table.add_column("可用方案", style="green")

    for pt in ProjectType:
        schemes = manager.list_schemes(pt).get(pt.value, [])
        scheme_display = "\n".join(f"  • {s}" for s in schemes)
        table.add_row(pt.value, scheme_display)

    console.print(table)
    console.print("[dim]提示: 使用 'pipe_checker config show --scheme 方案名' 查看具体配置参数[/dim]")
    console.print("[dim]提示: 使用 'pipe_checker config create --scheme 方案名' 创建新方案[/dim]")
