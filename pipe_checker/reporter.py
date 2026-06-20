import os
from datetime import datetime
from typing import List, Dict, Tuple
from collections import defaultdict
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.text import Text
from .models import CheckIssue, RiskLevel, IssueType, ProjectType, PipeSystem
from .utils import load_json
from .config import DEFAULT_OUTPUT_FOLDER

console = Console()


class ReportGenerator:
    def __init__(self, output_folder: str = DEFAULT_OUTPUT_FOLDER):
        self.output_folder = output_folder
        self.issues: List[CheckIssue] = []
        self.project_type: ProjectType = None
        self.metadata: Dict = {}
        self.validation_issues: List[Dict] = []

    def load_data(self) -> None:
        issues_file = os.path.join(self.output_folder, "check_issues.json")
        metadata_file = os.path.join(self.output_folder, "project_metadata.json")
        validation_file = os.path.join(self.output_folder, "validation_issues.json")

        if not os.path.exists(issues_file):
            raise FileNotFoundError(f"未找到检查结果文件: {issues_file}，请先执行 'check' 命令。")

        issues_data = load_json(issues_file)
        self.project_type = ProjectType(issues_data.get("project_type", ProjectType.COMMERCIAL.value))
        self.issues = self._deserialize_issues(issues_data.get("issues", []))

        if os.path.exists(metadata_file):
            self.metadata = load_json(metadata_file)

        if os.path.exists(validation_file):
            v_data = load_json(validation_file)
            self.validation_issues = v_data.get("issues", [])

    def _deserialize_issues(self, issues_data: List[Dict]) -> List[CheckIssue]:
        issues = []
        for i in issues_data:
            systems = []
            for s in i.get("systems", []):
                try:
                    systems.append(PipeSystem(s))
                except (ValueError, KeyError):
                    pass
            issue = CheckIssue(
                issue_type=IssueType(i["issue_type"]),
                risk_level=RiskLevel(i["risk_level"]),
                floor=i["floor"],
                grid_axis=i["grid_axis"],
                description=i["description"],
                involved_elements=i["involved_elements"],
                systems=systems,
                suggestion=i.get("suggestion", ""),
                details=i.get("details", {}),
            )
            issues.append(issue)
        return issues

    def _group_by_element(self) -> Dict[str, List[CheckIssue]]:
        element_issues = defaultdict(list)
        for issue in self.issues:
            for elem in issue.involved_elements:
                element_issues[elem].append(issue)
        return element_issues

    def _group_by_floor_grid_system(self) -> Dict[str, Dict[str, Dict[str, List[CheckIssue]]]]:
        grouped = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
        for issue in self.issues:
            system_display = issue.primary_system_display
            grouped[issue.floor][issue.grid_axis][system_display].append(issue)
        return grouped

    def generate_reports(self) -> tuple:
        if not self.issues:
            self.load_data()

        console.print(f"\n[bold cyan]正在生成检查报告...[/bold cyan]")

        self._print_console_summary()
        txt_report = self._generate_text_report()
        md_report = self._generate_markdown_report()

        console.print(f"\n[green]✓ 报告已生成[/green]")
        console.print(f"  - 文本报告: {txt_report}")
        console.print(f"  - Markdown报告: {md_report}")

        return txt_report, md_report



    def _print_console_summary(self) -> None:
        console.print()
        console.print(Panel(
            Text("管综排布检查报告", style="bold cyan", justify="center"),
            border_style="cyan"
        ))

        console.print(f"\n[bold]项目信息[/bold]")
        console.print(f"  项目类型: {self.project_type.value}")
        console.print(f"  报告生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

        if self.metadata:
            console.print(f"  管线总数量: {self.metadata.get('total_pipes', 'N/A')}")
            system_summary = self.metadata.get('system_summary', {})
            systems = ", ".join([f"{k}({v})" for k, v in system_summary.items()])
            console.print(f"  各专业数量: {systems}")

            invalid_rows = self.metadata.get('invalid_rows', 0)
            if invalid_rows > 0:
                console.print(f"  [yellow]⚠️  数据缺失记录: {invalid_rows} 条（建议回头补全资料）[/yellow]")

        console.print(f"\n[bold]问题统计[/bold]")
        high = len([i for i in self.issues if i.risk_level == RiskLevel.HIGH])
        medium = len([i for i in self.issues if i.risk_level == RiskLevel.MEDIUM])
        low = len([i for i in self.issues if i.risk_level == RiskLevel.LOW])
        total = len(self.issues)

        table = Table(show_header=True, header_style="bold")
        table.add_column("风险等级", style="bold")
        table.add_column("数量", justify="right")
        table.add_column("占比", justify="right")

        table.add_row("[red]高风险[/red]", str(high), f"{(high/total*100):.1f}%" if total > 0 else "0.0%")
        table.add_row("[yellow]中风险[/yellow]", str(medium), f"{(medium/total*100):.1f}%" if total > 0 else "0.0%")
        table.add_row("[green]低风险[/green]", str(low), f"{(low/total*100):.1f}%" if total > 0 else "0.0%")
        table.add_row("[bold]合计[/bold]", str(total), "100.0%")

        console.print(table)

        self._print_multi_issue_elements()
        self._print_detailed_issues()
        self._print_validation_warnings()

    def _print_multi_issue_elements(self) -> None:
        element_issues = self._group_by_element()
        multi_issue = {elem: issues for elem, issues in element_issues.items() if len(issues) >= 2}

        if not multi_issue:
            return

        console.print(f"\n[bold yellow]📋 同一构件涉及多个问题（共{len(multi_issue)}个构件）[/bold yellow]")
        console.print("-" * 80)

        table = Table(show_header=True, header_style="bold yellow")
        table.add_column("构件编号", style="cyan")
        table.add_column("问题数量", justify="right")
        table.add_column("问题类型")

        for elem, issues in sorted(multi_issue.items(), key=lambda x: len(x[1]), reverse=True):
            issue_types = sorted(set(i.issue_type.value for i in issues))
            table.add_row(elem, str(len(issues)), ", ".join(issue_types))

        console.print(table)
        console.print("[yellow]提示：以上构件涉及多个问题，建议重点复核。[/yellow]")

    def _print_detailed_issues(self) -> None:
        grouped = self._group_by_floor_grid_system()

        console.print(f"\n[bold]按楼层、轴网、专业排列的详细问题[/bold]")
        console.print("=" * 80)

        system_order = ["暖通_风管", "电气_桥架", "给排水_水管", "消防_喷淋", "消防_消火栓"]

        for floor in sorted(grouped.keys()):
            console.print(f"\n[bold blue]▲ 楼层: {floor}[/bold blue]")

            for grid in sorted(grouped[floor].keys()):
                console.print(f"\n  [bold]  轴网: {grid}[/bold]")

                systems_in_grid = sorted(
                    grouped[floor][grid].keys(),
                    key=lambda x: system_order.index(x) if x in system_order else 99
                )

                for system_display in systems_in_grid:
                    issues = grouped[floor][grid][system_display]
                    issues.sort(key=lambda x: (x.risk_level.value, x.issue_type.value))

                    console.print(f"\n    [bold magenta]▶ 专业: {system_display}[/bold magenta]")

                    for issue in issues:
                        risk_color = "red" if issue.risk_level == RiskLevel.HIGH else \
                                    "yellow" if issue.risk_level == RiskLevel.MEDIUM else "green"
                        elements = ", ".join(issue.involved_elements)

                        console.print(f"      [{risk_color}]●[/{risk_color}] "
                                      f"[{risk_color}]{issue.risk_level.value}[/{risk_color}] "
                                      f"| {issue.issue_type.value} "
                                      f"| 构件: [cyan]{elements}[/cyan]")
                        console.print(f"         {issue.description}")
                        if issue.suggestion:
                            console.print(f"         [green]建议:[/green] {issue.suggestion}")

    def _print_validation_warnings(self) -> None:
        if not self.validation_issues:
            return

        console.print(f"\n[bold red]⚠️  原始数据缺失提醒（共{len(self.validation_issues)}条）[/bold red]")
        console.print("-" * 80)

        table = Table(show_header=True, header_style="bold red")
        table.add_column("源文件", style="cyan")
        table.add_column("行号", justify="right")
        table.add_column("缺失字段", style="yellow")

        for issue in self.validation_issues[:10]:
            table.add_row(
                issue.get("source_file", "N/A"),
                str(issue.get("row_number", "N/A")),
                ", ".join(issue.get("missing_fields", []))
            )

        if len(self.validation_issues) > 10:
            table.add_row("...", "...", f"... 还有 {len(self.validation_issues) - 10} 条")

        console.print(table)
        console.print("[red]建议：请回头补全以上原始记录的缺失字段，以提高检查准确性。[/red]")

    def _generate_text_report(self) -> str:
        os.makedirs(self.output_folder, exist_ok=True)
        report_file = os.path.join(self.output_folder, f"管综检查报告_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt")

        lines = []
        lines.append("=" * 80)
        lines.append("                    管综排布检查报告")
        lines.append("=" * 80)
        lines.append("")
        lines.append(f"项目类型: {self.project_type.value}")
        lines.append(f"报告生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        lines.append("")

        if self.metadata:
            lines.append(f"管线总数量: {self.metadata.get('total_pipes', 'N/A')}")
            lines.append("各专业数量:")
            for system, count in self.metadata.get('system_summary', {}).items():
                lines.append(f"  - {system}: {count}")
            invalid_rows = self.metadata.get('invalid_rows', 0)
            if invalid_rows > 0:
                lines.append(f"")
                lines.append(f"【数据质量提醒】发现 {invalid_rows} 条记录存在字段缺失，详见报告末尾。")
            lines.append("")

        high = len([i for i in self.issues if i.risk_level == RiskLevel.HIGH])
        medium = len([i for i in self.issues if i.risk_level == RiskLevel.MEDIUM])
        low = len([i for i in self.issues if i.risk_level == RiskLevel.LOW])
        total = len(self.issues)

        lines.append("-" * 40)
        lines.append("问题统计")
        lines.append("-" * 40)
        lines.append(f"高风险: {high} 个")
        lines.append(f"中风险: {medium} 个")
        lines.append(f"低风险: {low} 个")
        lines.append(f"合计:   {total} 个")
        lines.append("")

        element_issues = self._group_by_element()
        multi_issue = {elem: issues for elem, issues in element_issues.items() if len(issues) >= 2}
        if multi_issue:
            lines.append("=" * 80)
            lines.append(f"重点关注：同一构件涉及多个问题（共{len(multi_issue)}个构件）")
            lines.append("=" * 80)
            lines.append("")
            lines.append(f"{'构件编号':<16} {'问题数':<6} {'问题类型'}")
            lines.append("-" * 60)
            for elem, issues in sorted(multi_issue.items(), key=lambda x: len(x[1]), reverse=True):
                issue_types = sorted(set(i.issue_type.value for i in issues))
                lines.append(f"{elem:<16} {len(issues):<6} {', '.join(issue_types)}")
            lines.append("")

        grouped = self._group_by_floor_grid_system()
        system_order = ["暖通_风管", "电气_桥架", "给排水_水管", "消防_喷淋", "消防_消火栓"]

        lines.append("=" * 80)
        lines.append("详细问题清单（按楼层、轴网、专业排列）")
        lines.append("=" * 80)

        for floor in sorted(grouped.keys()):
            lines.append("")
            lines.append(f"【楼层】{floor}")
            lines.append("-" * 60)

            for grid in sorted(grouped[floor].keys()):
                lines.append("")
                lines.append(f"  [轴网] {grid}")
                lines.append("  " + "-" * 50)

                systems_in_grid = sorted(
                    grouped[floor][grid].keys(),
                    key=lambda x: system_order.index(x) if x in system_order else 99
                )

                for system_display in systems_in_grid:
                    lines.append("")
                    lines.append(f"    【专业】{system_display}")
                    lines.append("    " + "-" * 45)

                    issues = grouped[floor][grid][system_display]
                    issues.sort(key=lambda x: (x.risk_level.value, x.issue_type.value))

                    for iss in issues:
                        risk = iss.risk_level.value
                        elements = ", ".join(iss.involved_elements)
                        is_stuck = iss.details.get('is_stuck', False)
                        stuck_marker = " [贴紧!]" if is_stuck else ""

                        lines.append(f"    [{risk}] {iss.issue_type.value}{stuck_marker}")
                        lines.append(f"      构件编号: {elements}")
                        lines.append(f"      问题描述: {iss.description}")
                        if iss.suggestion:
                            lines.append(f"      处理建议: {iss.suggestion}")
                        lines.append("")

        if self.validation_issues:
            lines.append("=" * 80)
            lines.append(f"原始数据缺失提醒（共{len(self.validation_issues)}条）")
            lines.append("=" * 80)
            lines.append("")
            lines.append(f"{'源文件':<20} {'行号':<6} {'缺失字段'}")
            lines.append("-" * 60)
            for issue in self.validation_issues:
                lines.append(f"{issue.get('source_file', 'N/A'):<20} "
                           f"{issue.get('row_number', 'N/A'):<6} "
                           f"{', '.join(issue.get('missing_fields', []))}")
            lines.append("")
            lines.append("建议：请回头补全以上原始记录的缺失字段，以提高检查准确性。")
            lines.append("")

        lines.append("=" * 80)
        lines.append("报告结束")
        lines.append("=" * 80)

        with open(report_file, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))

        return report_file

    def _generate_markdown_report(self) -> str:
        os.makedirs(self.output_folder, exist_ok=True)
        report_file = os.path.join(self.output_folder, f"管综检查报告_{datetime.now().strftime('%Y%m%d_%H%M%S')}.md")

        lines = []
        lines.append("# 管综排布检查报告")
        lines.append("")
        lines.append("## 项目信息")
        lines.append("")
        lines.append(f"- **项目类型**: {self.project_type.value}")
        lines.append(f"- **报告生成时间**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        lines.append("")

        if self.metadata:
            lines.append(f"- **管线总数量**: {self.metadata.get('total_pipes', 'N/A')}")
            lines.append("- **各专业数量**:")
            for system, count in self.metadata.get('system_summary', {}).items():
                lines.append(f"  - {system}: {count}")
            invalid_rows = self.metadata.get('invalid_rows', 0)
            if invalid_rows > 0:
                lines.append("")
                lines.append(f"> ⚠️ **数据质量提醒**: 发现 {invalid_rows} 条记录存在字段缺失，详见报告末尾。")
            lines.append("")

        high = len([i for i in self.issues if i.risk_level == RiskLevel.HIGH])
        medium = len([i for i in self.issues if i.risk_level == RiskLevel.MEDIUM])
        low = len([i for i in self.issues if i.risk_level == RiskLevel.LOW])
        total = len(self.issues)

        lines.append("## 问题统计")
        lines.append("")
        lines.append("| 风险等级 | 数量 | 占比 |")
        lines.append("|---------|------|------|")
        lines.append(f"| 🔴 高风险 | {high} | {(high/total*100):.1f}% |" if total > 0 else "| 🔴 高风险 | 0 | 0.0% |")
        lines.append(f"| 🟡 中风险 | {medium} | {(medium/total*100):.1f}% |" if total > 0 else "| 🟡 中风险 | 0 | 0.0% |")
        lines.append(f"| 🟢 低风险 | {low} | {(low/total*100):.1f}% |" if total > 0 else "| 🟢 低风险 | 0 | 0.0% |")
        lines.append(f"| **合计** | **{total}** | **100.0%** |")
        lines.append("")

        element_issues = self._group_by_element()
        multi_issue = {elem: issues for elem, issues in element_issues.items() if len(issues) >= 2}
        if multi_issue:
            lines.append("## 📋 重点关注：同一构件涉及多个问题")
            lines.append("")
            lines.append(f"> 共 {len(multi_issue)} 个构件涉及多个问题，建议重点复核")
            lines.append("")
            lines.append("| 构件编号 | 问题数量 | 问题类型 |")
            lines.append("|---------|---------|---------|")
            for elem, issues in sorted(multi_issue.items(), key=lambda x: len(x[1]), reverse=True):
                issue_types = sorted(set(i.issue_type.value for i in issues))
                lines.append(f"| `{elem}` | {len(issues)} | {', '.join(issue_types)} |")
            lines.append("")

        grouped = self._group_by_floor_grid_system()
        system_order = ["暖通_风管", "电气_桥架", "给排水_水管", "消防_喷淋", "消防_消火栓"]

        lines.append("## 详细问题清单")
        lines.append("")
        lines.append("> 按楼层、轴网、专业排列，标明建议复核的构件编号")
        lines.append("")

        for floor in sorted(grouped.keys()):
            lines.append(f"### 📍 楼层: {floor}")
            lines.append("")

            for grid in sorted(grouped[floor].keys()):
                lines.append(f"#### 🔹 轴网: {grid}")
                lines.append("")

                systems_in_grid = sorted(
                    grouped[floor][grid].keys(),
                    key=lambda x: system_order.index(x) if x in system_order else 99
                )

                for system_display in systems_in_grid:
                    lines.append(f"##### 🔧 专业: {system_display}")
                    lines.append("")

                    issues = grouped[floor][grid][system_display]
                    issues.sort(key=lambda x: (x.risk_level.value, x.issue_type.value))

                    lines.append("| 序号 | 风险 | 问题类型 | 构件编号 | 问题描述 | 处理建议 |")
                    lines.append("|------|------|---------|---------|---------|---------|")

                    for idx, issue in enumerate(issues, 1):
                        risk_icon = "🔴" if issue.risk_level == RiskLevel.HIGH else \
                                   "🟡" if issue.risk_level == RiskLevel.MEDIUM else "🟢"
                        is_stuck = issue.details.get('is_stuck', False)
                        stuck_marker = " ⚠️贴紧" if is_stuck else ""
                        elements = ", ".join(issue.involved_elements)
                        suggestion = issue.suggestion if issue.suggestion else "—"
                        desc = issue.description + stuck_marker
                        lines.append(f"| {idx} | {risk_icon} | {issue.issue_type.value} | `{elements}` | {desc} | {suggestion} |")

                    lines.append("")

        if self.validation_issues:
            lines.append("## ⚠️ 原始数据缺失提醒")
            lines.append("")
            lines.append(f"共 {len(self.validation_issues)} 条记录存在字段缺失，建议回头补全原始资料：")
            lines.append("")
            lines.append("| 源文件 | 行号 | 缺失字段 |")
            lines.append("|-------|------|---------|")
            for issue in self.validation_issues:
                lines.append(f"| {issue.get('source_file', 'N/A')} | {issue.get('row_number', 'N/A')} | {', '.join(issue.get('missing_fields', []))} |")
            lines.append("")
            lines.append("> **建议**: 请补全以上原始记录的缺失字段，以提高检查准确性。")
            lines.append("")

        lines.append("---")
        lines.append("")
        lines.append("> **说明**: 本报告为交付前轻量自检辅助工具，不替代专业建模软件的详细碰撞检查。")
        lines.append("> 高风险问题建议优先复核处理。")

        with open(report_file, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))

        return report_file


def generate_report(output_folder: str = DEFAULT_OUTPUT_FOLDER) -> tuple:
    reporter = ReportGenerator(output_folder)
    return reporter.generate_reports()
