import os
from typing import List, Dict, Tuple, Optional
from collections import defaultdict
from datetime import datetime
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
                        scheme_a: Optional[str] = None,
                        config_b: Optional[str] = None, use_default_b: bool = False,
                        scheme_b: Optional[str] = None,
                        export_markdown: bool = False) -> Dict:
        console.print(f"\n[bold cyan]🔄 规则方案对比[/bold cyan]")
        console.print("-" * 60)

        info_a = self.manager.get_config_info(self.project_type, config_a, scheme_a, use_default_a)
        info_b = self.manager.get_config_info(self.project_type, config_b, scheme_b, use_default_b)

        console.print(f"  方案 A: [green]{info_a.source}[/green] ({info_a.source_detail})")
        console.print(f"  方案 B: [yellow]{info_b.source}[/yellow] ({info_b.source_detail})")
        console.print()

        issues_a = self._run_check_with_config(info_a, "A")
        issues_b = self._run_check_with_config(info_b, "B")

        comparison = self._compare_issues(issues_a, issues_b, info_a, info_b)
        self._print_comparison(comparison)

        comparison_file = self._save_comparison_json(comparison, info_a, info_b)
        comparison["json_file"] = comparison_file

        if export_markdown:
            md_file = self._save_comparison_markdown(comparison, info_a, info_b)
            comparison["markdown_file"] = md_file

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

        only_a_by_element = self._group_by_element([a_map[k] for k in sorted(only_a)])
        only_b_by_element = self._group_by_element([b_map[k] for k in sorted(only_b)])
        risk_changes_by_element = self._group_risk_changes_by_element(risk_changes)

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
                "scheme_name": info_a.scheme_name,
                "total": len(issues_a),
                "by_risk": count_by_risk(issues_a),
                "by_type": count_by_type(issues_a),
                "by_system": count_by_system(issues_a),
                "config_values": {
                    "min_clear_height": info_a.config.min_clear_height,
                    "min_pipe_spacing": info_a.config.min_pipe_spacing,
                    "elevation_conflict_tolerance": info_a.config.elevation_conflict_tolerance,
                    "access_panel_clearance": info_a.config.access_panel_clearance,
                    "area_classifications": info_a.config.area_classifications,
                },
            },
            "config_b": {
                "source": info_b.source,
                "source_detail": info_b.source_detail,
                "scheme_name": info_b.scheme_name,
                "total": len(issues_b),
                "by_risk": count_by_risk(issues_b),
                "by_type": count_by_type(issues_b),
                "by_system": count_by_system(issues_b),
                "config_values": {
                    "min_clear_height": info_b.config.min_clear_height,
                    "min_pipe_spacing": info_b.config.min_pipe_spacing,
                    "elevation_conflict_tolerance": info_b.config.elevation_conflict_tolerance,
                    "access_panel_clearance": info_b.config.access_panel_clearance,
                    "area_classifications": info_b.config.area_classifications,
                },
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
            "only_a_by_element": only_a_by_element,
            "only_b_by_element": only_b_by_element,
            "risk_changes_by_element": risk_changes_by_element,
        }

    def _group_by_element(self, issues: List[CheckIssue]) -> Dict[str, List[CheckIssue]]:
        element_issues = defaultdict(list)
        for issue in issues:
            for elem in issue.involved_elements:
                element_issues[elem].append(issue)
        return dict(sorted(element_issues.items()))

    def _group_risk_changes_by_element(self, risk_changes: List[Dict]) -> Dict[str, List[Dict]]:
        element_changes = defaultdict(list)
        for rc in risk_changes:
            issue = rc["issue_b"]
            for elem in issue.involved_elements:
                element_changes[elem].append(rc)
        return dict(sorted(element_changes.items()))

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
                    "is_area": False,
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
                    "is_area": True,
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
        table.add_row("仅 A 有（B中新增）", "-", str(s["only_in_b"]), "-")
        table.add_row("仅 B 有（A中消失）", str(s["only_in_a"]), "-", "-")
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
                style_prefix = "  " if d["is_area"] else ""
                diff_table.add_row(
                    style_prefix + d["name"],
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

    def _save_comparison_json(self, comparison: Dict, info_a: ConfigInfo, info_b: ConfigInfo) -> str:
        os.makedirs(self.output_folder, exist_ok=True)

        name_a = self._safe_filename(info_a.source_detail)
        name_b = self._safe_filename(info_b.source_detail)

        output_file = os.path.join(
            self.output_folder,
            f"规则对比_{name_a}_vs_{name_b}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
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
        console.print(f"\n[green]✓ 对比结果(JSON)已保存到: {output_file}[/green]")
        return output_file

    def _save_comparison_markdown(self, comparison: Dict, info_a: ConfigInfo, info_b: ConfigInfo) -> str:
        os.makedirs(self.output_folder, exist_ok=True)

        name_a = self._safe_filename(info_a.source_detail)
        name_b = self._safe_filename(info_b.source_detail)

        output_file = os.path.join(
            self.output_folder,
            f"规则对比报告_{name_a}_vs_{name_b}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.md"
        )

        lines = []
        lines.append("# 规则方案对比报告")
        lines.append("")
        lines.append(f"**对比时间**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        lines.append(f"**项目类型**: {comparison['project_type']}")
        lines.append("")
        lines.append("## 方案信息")
        lines.append("")
        lines.append("| 方案 | 来源 | 详情 |")
        lines.append("|------|------|------|")
        lines.append(f"| 方案 A | {comparison['config_a']['source']} | {comparison['config_a']['source_detail']} |")
        lines.append(f"| 方案 B | {comparison['config_b']['source']} | {comparison['config_b']['source_detail']} |")
        lines.append("")

        s = comparison["summary"]
        lines.append("## 问题数量对比")
        lines.append("")
        lines.append("| 指标 | 方案 A | 方案 B | 变化 (B-A) |")
        lines.append("|------|--------|--------|------------|")
        lines.append(f"| 问题总数 | {comparison['config_a']['total']} | {comparison['config_b']['total']} | {self._format_md_diff(comparison['config_b']['total'] - comparison['config_a']['total'])} |")

        for risk in ["高风险", "中风险", "低风险"]:
            a_count = comparison["config_a"]["by_risk"].get(risk, 0)
            b_count = comparison["config_b"]["by_risk"].get(risk, 0)
            lines.append(f"| &nbsp;&nbsp;{risk} | {a_count} | {b_count} | {self._format_md_diff(b_count - a_count)} |")

        lines.append("")
        lines.append("## 阈值差异")
        lines.append("")
        lines.append("| 配置项 | 方案 A | 方案 B | 变化 |")
        lines.append("|--------|--------|--------|------|")
        for d in comparison["threshold_diff"]:
            lines.append(f"| {d['name']} | {d['value_a']}{d['unit']} | {d['value_b']}{d['unit']} | {self._format_md_diff(d['diff'], d['unit'])} |")
        lines.append("")

        if s["only_in_b"] > 0:
            lines.append("## 🆕 方案B 新增问题（A中没有）")
            lines.append("")
            lines.append(f"> 共 {s['only_in_b']} 个问题，涉及 {len(comparison['only_b_by_element'])} 个构件")
            lines.append("")
            self._md_element_list(lines, comparison["only_b_by_element"], "新增")
            lines.append("")

        if s["only_in_a"] > 0:
            lines.append("## ✅ 方案B 解决的问题（B中消失）")
            lines.append("")
            lines.append(f"> 共 {s['only_in_a']} 个问题，涉及 {len(comparison['only_a_by_element'])} 个构件")
            lines.append("")
            self._md_element_list(lines, comparison["only_a_by_element"], "已解决")
            lines.append("")

        if s["risk_changes"] > 0:
            lines.append("## ⚠️ 风险等级变化")
            lines.append("")
            lines.append(f"> 共 {s['risk_changes']} 个问题风险等级发生变化，涉及 {len(comparison['risk_changes_by_element'])} 个构件")
            lines.append("")
            lines.append("| 构件编号 | 变化数量 | 详情 |")
            lines.append("|---------|---------|------|")
            for elem, changes in comparison["risk_changes_by_element"].items():
                change_details = []
                for rc in changes:
                    change_details.append(f"{rc['from']} → {rc['to']} ({rc['issue_b'].issue_type.value})")
                lines.append(f"| `{elem}` | {len(changes)} | {'; '.join(change_details)} |")
            lines.append("")

        lines.append("---")
        lines.append("")
        lines.append("> 本报告由管综排布检查工具自动生成，供会签前评估规则调整影响使用。")

        with open(output_file, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))

        console.print(f"[green]✓ 对比报告(Markdown)已保存到: {output_file}[/green]")
        return output_file

    def _md_element_list(self, lines: List[str], element_issues: Dict, label: str) -> None:
        idx = 1
        for elem, issues in element_issues.items():
            floor = issues[0].floor if issues else "?"
            grid = issues[0].grid_axis if issues else "?"
            lines.append(f"### [{idx}] `{elem}`")
            lines.append("")
            lines.append(f"- **楼层**: {floor}")
            lines.append(f"- **轴网**: {grid}")
            lines.append(f"- **{label}问题数**: {len(issues)} 个")
            lines.append("")
            lines.append("| # | 风险 | 问题类型 | 问题描述 | 处理建议 |")
            lines.append("|---|------|---------|---------|---------|")
            for j, issue in enumerate(issues, 1):
                risk_icon = "🔴" if issue.risk_level == RiskLevel.HIGH else \
                           "🟡" if issue.risk_level == RiskLevel.MEDIUM else "🟢"
                suggestion = issue.suggestion if issue.suggestion else "—"
                lines.append(f"| {j} | {risk_icon} | {issue.issue_type.value} | {issue.description} | {suggestion} |")
            lines.append("")
            idx += 1

    def _format_md_diff(self, diff: float, unit: str = "") -> str:
        if diff > 0:
            return f"🟢 +{diff}{unit}"
        elif diff < 0:
            return f"🔴 {diff}{unit}"
        else:
            return f"{diff}{unit}"

    def _safe_filename(self, name: str) -> str:
        invalid = ['\\', '/', '*', ':', '?', '"', '<', '>', '|', ' ']
        for ch in invalid:
            name = name.replace(ch, '_')
        if len(name) > 30:
            name = name[:30]
        return name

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
                  config_a: str = None, use_default_a: bool = False, scheme_a: str = None,
                  config_b: str = None, use_default_b: bool = False, scheme_b: str = None,
                  export_markdown: bool = False) -> Dict:
    pt = ProjectType(project_type)
    comparator = RuleComparator(pt, output_folder)
    return comparator.compare_configs(
        config_a=config_a, use_default_a=use_default_a, scheme_a=scheme_a,
        config_b=config_b, use_default_b=use_default_b, scheme_b=scheme_b,
        export_markdown=export_markdown
    )
