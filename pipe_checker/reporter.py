import os
from datetime import datetime
from typing import List, Dict
from collections import defaultdict
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.text import Text
from .models import CheckIssue, RiskLevel, IssueType, ProjectType
from .utils import load_json
from .config import DEFAULT_OUTPUT_FOLDER

console = Console()


class ReportGenerator:
    def __init__(self, output_folder: str = DEFAULT_OUTPUT_FOLDER):
        self.output_folder = output_folder
        self.issues: List[CheckIssue] = []
        self.project_type: ProjectType = None
        self.metadata: Dict = {}

    def load_data(self) -> None:
        issues_file = os.path.join(self.output_folder, "check_issues.json")
        metadata_file = os.path.join(self.output_folder, "project_metadata.json")

        if not os.path.exists(issues_file):
            raise FileNotFoundError(f"未找到检查结果文件: {issues_file}，请先执行 'check' 命令。")

        issues_data = load_json(issues_file)
        self.project_type = ProjectType(issues_data.get("project_type", ProjectType.COMMERCIAL.value))
        self.issues = self._deserialize_issues(issues_data.get("issues", []))

        if os.path.exists(metadata_file):
            self.metadata = load_json(metadata_file)

    def _deserialize_issues(self, issues_data: List[Dict]) -> List[CheckIssue]:
        issues = []
        for i in issues_data:
            issue = CheckIssue(
                issue_type=IssueType(i["issue_type"]),
                risk_level=RiskLevel(i["risk_level"]),
                floor=i["floor"],
                grid_axis=i["grid_axis"],
                description=i["description"],
                involved_elements=i["involved_elements"],
                suggestion=i.get("suggestion", ""),
                details=i.get("details", {}),
            )
            issues.append(issue)
        return issues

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

    def _group_issues(self) -> Dict[str, Dict[str, Dict[str, List[CheckIssue]]]]:
        grouped = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
        for issue in self.issues:
            grouped[issue.floor][issue.grid_axis][issue.issue_type.value].append(issue)
        return grouped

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

        self._print_detailed_issues()

    def _print_detailed_issues(self) -> None:
        grouped = self._group_issues()

        console.print(f"\n[bold]按楼层、轴网排列的详细问题[/bold]")
        console.print("=" * 80)

        for floor in sorted(grouped.keys()):
            console.print(f"\n[bold blue]▲ 楼层: {floor}[/bold blue]")

            for grid in sorted(grouped[floor].keys()):
                console.print(f"\n  [bold]  轴网: {grid}[/bold]")

                for issue_type in sorted(grouped[floor][grid].keys()):
                    issues = grouped[floor][grid][issue_type]
                    issues.sort(key=lambda x: x.risk_level.value)

                    for issue in issues:
                        risk_color = "red" if issue.risk_level == RiskLevel.HIGH else \
                                    "yellow" if issue.risk_level == RiskLevel.MEDIUM else "green"
                        elements = ", ".join(issue.involved_elements)

                        console.print(f"    [{risk_color}]●[/{risk_color}] "
                                      f"[{risk_color}]{issue.risk_level.value}[/{risk_color}] "
                                      f"| {issue.issue_type.value} "
                                      f"| 构件: [cyan]{elements}[/cyan]")
                        console.print(f"       {issue.description}")
                        if issue.suggestion:
                            console.print(f"       [green]建议:[/green] {issue.suggestion}")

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

        grouped = self._group_issues()

        lines.append("=" * 80)
        lines.append("详细问题清单（按楼层、轴网排列）")
        lines.append("=" * 80)

        for floor in sorted(grouped.keys()):
            lines.append("")
            lines.append(f"【楼层】{floor}")
            lines.append("-" * 60)

            for grid in sorted(grouped[floor].keys()):
                lines.append("")
                lines.append(f"  [轴网] {grid}")
                lines.append("  " + "-" * 50)

                issues_by_type = defaultdict(list)
                for issue_type, issues in grouped[floor][grid].items():
                    for issue in issues:
                        issues_by_type[issue.risk_level.value].extend(issues)

                for risk in ["高风险", "中风险", "低风险"]:
                    for issue in grouped[floor][grid].values():
                        for iss in issue:
                            if iss.risk_level.value != risk:
                                continue
                            elements = ", ".join(iss.involved_elements)
                            lines.append(f") [{risk}] {iss.issue_type.value}")
                            lines.append(f"   构件编号: {elements}")
                            lines.append(f"   问题描述: {iss.description}")
                            if iss.suggestion:
                                lines.append(f"   处理建议: {iss.suggestion}")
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

        grouped = self._group_issues()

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

                issues_by_risk = defaultdict(list)
                for issue_type, issues in grouped[floor][grid].items():
                    for issue in issues:
                        issues_by_risk[issue.risk_level].append(issue)

                for risk, risk_name in [(RiskLevel.HIGH, "🔴 高风险"),
                                        (RiskLevel.MEDIUM, "🟡 中风险"),
                                        (RiskLevel.LOW, "🟢 低风险")]:
                    if risk not in issues_by_risk:
                        continue

                    lines.append(f"##### {risk_name}")
                    lines.append("")
                    lines.append("| 序号 | 问题类型 | 构件编号 | 问题描述 | 处理建议 |")
                    lines.append("|------|---------|---------|---------|---------|")

                    for idx, issue in enumerate(issues_by_risk[risk], 1):
                        elements = ", ".join(issue.involved_elements)
                        suggestion = issue.suggestion if issue.suggestion else "—"
                        lines.append(f"| {idx} | {issue.issue_type.value} | `{elements}` | {issue.description} | {suggestion} |")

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
