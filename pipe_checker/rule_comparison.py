import os
from typing import List, Dict, Tuple, Optional
from collections import defaultdict
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.text import Text
from .models import CheckIssue, RiskLevel, IssueType, ProjectType, PipeSystem, ProjectConfig
from .utils import load_json, save_json
from .config import DEFAULT_OUTPUT_FOLDER
from .checker import PipeChecker
from .rule_config import RuleConfigManager, ConfigInfo

console = Console()


class RuleComparator:
    def __init__(self, project_type: ProjectType, output_folder: str = DEFAULT_OUTPUT_FOLDER):
        self.project_type = project_type
        self.output_folder = output_folder
        self.manager = RuleConfigManager()

    def compare_configs(self, config_a: Optional[str] = None, use_default_a: bool = False,
                        config_b: Optional[str] = None, use_default_b: bool = False) -> Dict:
        console.print(f"\n[bold cyan]🔄 规则方案对比[/bold cyan]")
        console.print("-" * 60)

        info_a = self.manager.get_config_info(self.project_type, config_a, use_default_a)
        info_b = self.manager.get_config_info(self.project_type, config_b, use_default_b)

        console.print(f"  方案 A: [green]{info_a.source}[/green] ({info_a.source_detail})")
        console.print(f"  方案 B: [yellow]{info_b.source}[/yellow] ({info_b.source_detail})")
        console.print()

        issues_a = self._run_check_with_config(info_a, "A")
        issues_b = self._run_check_with_config(info_b, "B")

        comparison = self._compare_issues(issues_a, issues_b, info_a, info_b)
        self._print_comparison(comparison)

        comparison_file = self._save_comparison(comparison, info_a, info_b)
        comparison["file"] = comparison_file

        return comparison

    def _run_check_with_config(self, config_info: ConfigInfo, label: str) -> List[CheckIssue]:
        console.print(f"  正在用方案 {label} 执行检查...")

        checker = PipeChecker(self.project_type, self.output_folder)
        checker.config = config_info.config
        checker.config_info = config_info
        checker.load_pipes_from_file()

        checker.issues = []
        checker._check_elevation_conflicts()
        checker._check_clear_height()
        checker._check_access_blocked()
        checker._check_spacing_too_small()

        console.print(f"    方案 {label} 结果: {len(checker.issues)} 个问题")
        return checker.issues

    def _compare_issues(self, issues_a: List[CheckIssue], issues_b: List[CheckIssue],
                        info_a: ConfigInfo, info_b: ConfigInfo) -> Dict:
        def issue_key(issue: CheckIssue) -> str:
            elems = sorted(issue.involved_elements)
            return f"{issue.floor}|{issue.grid_axis}|{issue.issue_type.value}|{','.join(elems)}"

        a_map = {issue_key(i): i for i in issues_a}
        b_map = {issue_key(i): i for i in issues_b}

        a_keys = set(a_map.keys())
        b_keys = set(b_map.keys())

        only_a = a_keys - b_keys
        only_b = b_keys - a_keys
        common = a_keys & b_keys

        risk_changes = []
        for key in common:
            ia = a_map[key]
            ib = b_map[key]
            if ia.risk_level != ib.risk_level:
                risk_changes.append({
                    "key": key,
                    "issue_a": ia,
                    "issue_b": ib,
                    "from": ia.risk_level.value,
                    "to": ib.risk_level.value,
                })

        def count_by_risk(issues: List[CheckIssue]) -> Dict[str, int]:
            counts = defaultdict(int)
            for i in issues:
                counts[i.risk_level.value] += 1
            return dict(counts)

        def count_by_type(issues: List[CheckIssue]) -> Dict[str, int]:
            counts = defaultdict(int)
            for i in issues:
                counts[i.issue_type.value] += 1
            return dict(counts)

        def count_by_system(issues: List[CheckIssue]) -> Dict[str, int]:
            counts = defaultdict(int)
            for i in issues:
                for s in i.unique_systems:
                    counts[s.value] += 1
            return dict(counts)

        threshold_diff = self._compare_thresholds(info_a.config, info_b.config)

        return {
            "project_type": self.project_type.value,
            "config_a": {
                "source": info_a.source,
                "source_detail": info_a.source_detail,
                "total": len(issues_a),
                "by_risk": count_by_risk(issues_a),
                "by_type": count_by_type(issues_a),
                "by_system": count_by_system(issues_a),
            },
            "config_b": {
                "source": info_b.source,
                "source_detail": info_b.source_detail,
                "total": len(issues_b),
                "by_risk": count_by_risk(issues_b),
                "by_type": count_by_type(issues_b),
                "by_system": count_by_system(issues_b),
            },
            "threshold_diff": threshold_diff,
            "summary": {
                "only_in_a": len(only_a),
                "only_in_b": len(only_b),
                "common": len(common),
                "risk_changes": len(risk_changes),
            },
            "only_a_details": [a_map[k] for k in sorted(only_a)],
            "only_b_details": [b_map[k] for k in sorted(only_b)],
            "risk_changes": risk_changes,
        }

    def _compare_thresholds(self, config_a: ProjectConfig, config_b: ProjectConfig) -> List[Dict]:
        diffs = []

        fields = [
            ("min_clear_height", "最小净高", "m"),
            ("min_pipe_spacing", "最小管线间距", "m"),
            ("elevation_conflict_tolerance", "标高冲突容差", "m"),
            ("access_panel_clearance", "检修口净距", "m"),
        ]

        for field, name, unit in fields:
            val_a = getattr(config_a, field)
            val_b = getattr(config_b, field)
            if val_a != val_b:
                diffs.append({
                    "name": name,
                    "value_a": val_a,
                    "value_b": val_b,
                    "unit": unit,
                    "diff": round(val_b - val_a, 4),
                })

        areas_a = config_a.area_classifications
        areas_b = config_b.area_classifications
        all_areas = set(areas_a.keys()) | set(areas_b.keys())
        for area in sorted(all_areas):
            val_a = areas_a.get(area, 0)
            val_b = areas_b.get(area, 0)
            if val_a != val_b:
                diffs.append({
                    "name": f"区域净高 - {area}",
                    "value_a": val_a,
                    "value_b": val_b,
                    "unit": "m",
                    "diff": round(val_b - val_a, 4),
                })

        return diffs

    def _print_comparison(self, comparison: Dict) -> None:
        console.print()
        console.print(Panel(
            Text("📊 对比结果汇总", style="bold cyan", justify="center"),
            border_style="cyan"
        ))

        ca = comparison["config_a"]
        cb = comparison["config_b"]
        s = comparison["summary"]

        table = Table(show_header=True, header_style="bold")
        table.add_column("指标", style="bold", width=20)
        table.add_column(f"方案 A ({ca['source']})", justify="right", style="green")
        table.add_column(f"方案 B ({cb['source']})", justify="right", style="yellow")
        table.add_column("变化 (B-A)", justify="right")

        table.add_row("问题总数", str(ca["total"]), str(cb["total"]),
                      self._format_diff(cb["total"] - ca["total"]))

        for risk in ["高风险", "中风险", "低风险"]:
            a_count = ca["by_risk"].get(risk, 0)
            b_count = cb["by_risk"].get(risk, 0)
            table.add_row(f"  {risk}", str(a_count), str(b_count),
                          self._format_diff(b_count - a_count))

        table.add_row("", "", "", "")
        table.add_row("仅 A 有", str(s["only_in_a"]), "-", "-")
        table.add_row("仅 B 有", "-", str(s["only_in_b"]), "-")
        table.add_row("共有问题", str(s["common"]), str(s["common"]), "-")
        table.add_row("风险等级变化", "-", "-", str(s["risk_changes"]))

        console.print(table)

        if comparison["threshold_diff"]:
            console.print()
            console.print("[bold]阈值差异:[/bold]")
            diff_table = Table(show_header=True, header_style="bold magenta")
            diff_table.add_column("配置项", style="bold")
            diff_table.add_column("方案 A", justify="right", style="green")
            diff_table.add_column("方案 B", justify="right", style="yellow")
            diff_table.add_column("变化", justify="right")

            for d in comparison["threshold_diff"]:
                diff_table.add_row(
                    d["name"],
                    f"{d['value_a']}{d['unit']}",
                    f"{d['value_b']}{d['unit']}",
                    self._format_diff(d["diff"], d["unit"])
                )
            console.print(diff_table)

        console.print()
        console.print("[dim]💡 提示: 可根据对比结果判断调整阈值后会影响哪些构件[/dim]")

    def _format_diff(self, diff: float, unit: str = "") -> str:
        if diff > 0:
            return f"[green]+{diff}{unit}[/green]"
        elif diff < 0:
            return f"[red]{diff}{unit}[/red]"
        else:
            return f"{diff}{unit}"

    def _save_comparison(self, comparison: Dict, info_a: ConfigInfo, info_b: ConfigInfo) -> str:
        from datetime import datetime
        os.makedirs(self.output_folder, exist_ok=True)

        output_file = os.path.join(
            self.output_folder,
            f"规则对比_{info_a.source_detail}_vs_{info_b.source_detail}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        )

        serializable = {
            "project_type": comparison["project_type"],
            "config_a": comparison["config_a"],
            "config_b": comparison["config_b"],
            "threshold_diff": comparison["threshold_diff"],
            "summary": comparison["summary"],
            "only_a_details": [self._issue_to_dict(i) for i in comparison["only_a_details"]],
            "only_b_details": [self._issue_to_dict(i) for i in comparison["only_b_details"]],
            "risk_changes": [
                {
                    "key": rc["key"],
                    "from": rc["from"],
                    "to": rc["to"],
                    "issue_a": self._issue_to_dict(rc["issue_a"]),
                    "issue_b": self._issue_to_dict(rc["issue_b"]),
                }
                for rc in comparison["risk_changes"]
            ],
        }

        save_json(serializable, output_file)
        console.print(f"\n[green]✓ 对比结果已保存到: {output_file}[/green]")
        return output_file

    def _issue_to_dict(self, issue: CheckIssue) -> Dict:
        return {
            "issue_type": issue.issue_type.value,
            "risk_level": issue.risk_level.value,
            "floor": issue.floor,
            "grid_axis": issue.grid_axis,
            "description": issue.description,
            "involved_elements": issue.involved_elements,
            "systems": [s.value for s in issue.systems],
            "is_cross_system": issue.is_cross_system,
            "suggestion": issue.suggestion,
        }


def compare_rules(project_type: str, output_folder: str = DEFAULT_OUTPUT_FOLDER,
                  config_a: str = None, use_default_a: bool = False,
                  config_b: str = None, use_default_b: bool = False) -> Dict:
    pt = ProjectType(project_type)
    comparator = RuleComparator(pt, output_folder)
    return comparator.compare_configs(config_a, use_default_a, config_b, use_default_b)
