import os
import json
from typing import Dict, Optional, Tuple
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


@dataclass
class ConfigInfo:
    config: ProjectConfig
    source: str
    source_detail: str


class RuleConfigManager:
    def __init__(self, config_folder: str = DEFAULT_CONFIG_FOLDER):
        self.config_folder = config_folder
        self._custom_configs: Dict[ProjectType, ProjectConfig] = {}

    def get_config_info(self, project_type: ProjectType, config_file: Optional[str] = None,
                        use_default: bool = False) -> ConfigInfo:
        if use_default:
            config = PROJECT_CONFIGS.get(project_type, PROJECT_CONFIGS[ProjectType.COMMERCIAL])
            return ConfigInfo(config=config, source="内置默认规则", source_detail=project_type.value)

        if config_file and os.path.exists(config_file):
            config = self._load_config_from_file(config_file)
            filename = os.path.basename(config_file)
            return ConfigInfo(config=config, source="指定配置文件", source_detail=filename)

        custom_file = os.path.join(self.config_folder, f"{project_type.value}_config.json")
        if os.path.exists(custom_file):
            config = self._load_config_from_file(custom_file)
            return ConfigInfo(config=config, source="已保存方案", source_detail=project_type.value)

        config = PROJECT_CONFIGS.get(project_type, PROJECT_CONFIGS[ProjectType.COMMERCIAL])
        return ConfigInfo(config=config, source="内置默认规则", source_detail=project_type.value)

    def get_config(self, project_type: ProjectType, config_file: Optional[str] = None) -> ProjectConfig:
        return self.get_config_info(project_type, config_file).config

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
            configs[pt.value] = "默认配置"

        if os.path.exists(self.config_folder):
            for filename in os.listdir(self.config_folder):
                if filename.endswith("_config.json"):
                    pt_name = filename.replace("_config.json", "")
                    for pt in ProjectType:
                        if pt.value == pt_name:
                            configs[pt.value] = "自定义配置"
                            break

        return configs

    def print_config(self, project_type: ProjectType, config_file: Optional[str] = None) -> None:
        config = self.get_config(project_type, config_file)
        source = "自定义配置文件" if config_file else ("自定义配置" if self._has_custom_config(project_type) else "默认配置")

        console.print()
        console.print(Panel(
            Text(f"📋 {project_type.value} 规则配置", style="bold cyan", justify="center"),
            subtitle=source,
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
        custom_file = os.path.join(self.config_folder, f"{project_type.value}_config.json")
        return os.path.exists(custom_file)


def create_config_command(project_type: str, output: str = None,
                          min_height: float = None, min_spacing: float = None,
                          tolerance: float = None, access_clearance: float = None) -> str:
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
    filename = f"{pt.value}_config.json" if output is None else output
    filepath = manager.save_config(config, filename)

    console.print(f"\n[green]✓ 配置文件已生成: {filepath}[/green]")
    manager.print_config(pt, filepath)
    return filepath


def show_config_command(project_type: str, config_file: str = None) -> None:
    pt = ProjectType(project_type)
    manager = RuleConfigManager()
    manager.print_config(pt, config_file)


def list_configs_command() -> None:
    manager = RuleConfigManager()
    configs = manager.list_configs()

    console.print()
    console.print(Panel(
        Text("📚 可用规则配置", style="bold cyan", justify="center"),
        border_style="cyan"
    ))

    table = Table(show_header=True, header_style="bold")
    table.add_column("项目类型", style="cyan")
    table.add_column("配置类型", style="green")

    for pt_name, config_type in sorted(configs.items()):
        style = "green" if "自定义" in config_type else "dim"
        table.add_row(pt_name, f"[{style}]{config_type}[/{style}]")

    console.print(table)
    console.print("[dim]提示: 使用 'pipe_checker config show' 查看具体配置参数[/dim]")
