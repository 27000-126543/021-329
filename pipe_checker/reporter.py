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
        self.config_source: str = ""
        self.config_source_detail: str = ""
        self.config_values: Dict = {}

    def load_data(self) -> None:
        issues_file = os.path.join(self.output_folder, "check_issues.json")
        metadata_file = os.path.join(self.output_folder, "project_metadata.json")
        validation_file = os.path.join(self.output_folder, "validation_issues.json")

        if not os.path.exists(issues_file):
            raise FileNotFoundError(f"未找到检查结果文件: {issues_file}，请先执行 'check' 命令。")

        issues_data = load_json(issues_file)
        self.project_type = ProjectType(issues_data.get("project_type", ProjectType.COMMERCIAL.value))
        self.issues = self._deserialize_issues(issues_data.get("issues", []))
        self.config_source = issues_data.get("config_source", "未知")
        self.config_source_detail = issues_data.get("config_source_detail", "")
        self.config_values = issues_data.get("config_values", {})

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
                is_cross_system=i.get("is_cross_system", False),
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
            unique_systems = issue.unique_systems
            for sys in unique_systems:
                grouped[issue.floor][issue.grid_axis][sys.value].append(issue)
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

        if self.config_source:
            source_style = "green" if "默认" in self.config_source else "yellow"
            console.print(f"  规则来源: [{source_style}]{self.config_source}[/{source_style}] ({self.config_source_detail})")
            if self.config_values:
                console.print(f"  规则阈值: 净高{self.config_values.get('min_clear_height', '?')}m / "
                              f"间距{self.config_values.get('min_pipe_spacing', '?')}m / "
                              f"容差{self.config_values.get('elevation_conflict_tolerance', '?')}m / "
                              f"检修口{self.config_values.get('access_panel_clearance', '?')}m")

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
        table.add_column("高风险", justify="right")
        table.add_column("问题类型")

        for elem, issues in sorted(multi_issue.items(), key=lambda x: len(x[1]), reverse=True):
            issue_types = sorted(set(i.issue_type.value for i in issues))
            high_count = len([i for i in issues if i.risk_level == RiskLevel.HIGH])
            table.add_row(elem, str(len(issues)), str(high_count), ", ".join(issue_types))

        console.print(table)
        console.print("[yellow]提示：以上构件涉及多个问题，建议按构件编号一次性复核处理。[/yellow]")

    def _print_element_review_list(self) -> None:
        element_issues = self._group_by_element()
        multi_issue = {elem: issues for elem, issues in element_issues.items() if len(issues) >= 2}

        if not multi_issue:
            return

        console.print(f"\n[bold magenta]📑 构件复核清单（详细）[/bold magenta]")
        console.print("=" * 80)
        console.print("[dim]按构件编号整理，工程师可按构件逐一处理[/dim]")
        console.print()

        sorted_elements = sorted(multi_issue.items(),
                                key=lambda x: (
                                    -len([i for i in x[1] if i.risk_level == RiskLevel.HIGH]),
                                    -len(x[1]),
                                    x[0]
                                ))

        for idx, (elem, issues) in enumerate(sorted_elements[:10], 1):
            issues.sort(key=lambda x: (x.risk_level.value, x.issue_type.value))

            console.print(f"\n[bold]  [{idx}] 构件: [cyan]{elem}[/cyan] [dim](共{len(issues)}个问题)[/dim][/bold]")
            console.print(f"      楼层: {issues[0].floor} | 轴网: {issues[0].grid_axis}")
            console.print(f"      {'─' * 60}")

            for j, issue in enumerate(issues, 1):
                risk_icon = "🔴" if issue.risk_level == RiskLevel.HIGH else \
                           "🟡" if issue.risk_level == RiskLevel.MEDIUM else "🟢"
                cross_tag = " [跨专业]" if issue.is_cross_system else ""
                related_elems = [e for e in issue.involved_elements if e != elem]

                console.print(f"      {risk_icon} {j}. {issue.issue_type.value}{cross_tag}")
                console.print(f"         问题: {issue.description}")
                if related_elems:
                    console.print(f"         关联构件: {', '.join(related_elems)}")
                if issue.suggestion:
                    console.print(f"         建议: [green]{issue.suggestion}[/green]")

            console.print()

        if len(sorted_elements) > 10:
            console.print(f"\n[dim]... 还有 {len(sorted_elements) - 10} 个多问题构件，详见完整报告[/dim]")

    def _print_detailed_issues(self) -> None:
        self._print_element_review_list()

        grouped = self._group_by_floor_grid_system()

        console.print(f"\n[bold]按楼层、轴网、专业排列的详细问题[/bold]")
        console.print("=" * 80)
        console.print("[dim]注：跨专业问题会在相关专业下各出现一次，方便各专业分别复核[/dim]")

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

                    cross_count = len([i for i in issues if i.is_cross_system])
                    cross_info = f" [dim](含{cross_count}项跨专业)[/dim]" if cross_count > 0 else ""

                    console.print(f"\n    [bold magenta]▶ 专业: {system_display}[/bold magenta]{cross_info}")

                    for issue in issues:
                        risk_color = "red" if issue.risk_level == RiskLevel.HIGH else \
                                    "yellow" if issue.risk_level == RiskLevel.MEDIUM else "green"
                        elements = ", ".join(issue.involved_elements)
                        cross_tag = " [blue]【跨专业】[/blue]" if issue.is_cross_system else ""

                        console.print(f"      [{risk_color}]●[/{risk_color}] "
                                      f"[{risk_color}]{issue.risk_level.value}[/{risk_color}] "
                                      f"| {issue.issue_type.value}{cross_tag} "
                                      f"| 构件: [cyan]{elements}[/cyan]")
                        console.print(f"         {issue.description}")
                        if issue.suggestion:
                            console.print(f"         [green]建议:[/green] {issue.suggestion}")

    def _print_validation_warnings(self) -> None:
        if not self.validation_issues:
            return

        inferred_issues = [i for i in self.validation_issues if i.get('inferred_fields')]
        fully_missing_issues = [i for i in self.validation_issues if not i.get('inferred_fields')]

        console.print(f"\n[bold yellow]⚠️  原始数据缺失提醒（共{len(self.validation_issues)}条）[/bold yellow]")
        console.print("-" * 80)

        if inferred_issues:
            console.print(f"[blue]【已推算补全】共{len(inferred_issues)}条 - 数据可用，建议复核[/blue]")
            table = Table(show_header=True, header_style="bold blue")
            table.add_column("源文件", style="cyan")
            table.add_column("行号", justify="right")
            table.add_column("推算字段", style="green")
            table.add_column("原缺失字段", style="yellow")

            for issue in inferred_issues[:5]:
                table.add_row(
                    issue.get("source_file", "N/A"),
                    str(issue.get("row_number", "N/A")),
                    ", ".join(issue.get("inferred_fields", [])),
                    ", ".join(issue.get("missing_fields", []))
                )

            if len(inferred_issues) > 5:
                table.add_row("...", "...", f"... 还有 {len(inferred_issues) - 5} 条", "...")

            console.print(table)
            console.print()

        if fully_missing_issues:
            console.print(f"[red]【完全缺失】共{len(fully_missing_issues)}条 - 需补原始资料[/red]")
            table = Table(show_header=True, header_style="bold red")
            table.add_column("源文件", style="cyan")
            table.add_column("行号", justify="right")
            table.add_column("缺失字段", style="red")

            for issue in fully_missing_issues[:5]:
                table.add_row(
                    issue.get("source_file", "N/A"),
                    str(issue.get("row_number", "N/A")),
                    ", ".join(issue.get("missing_fields", []))
                )

            if len(fully_missing_issues) > 5:
                table.add_row("...", "...", f"... 还有 {len(fully_missing_issues) - 5} 条")

            console.print(table)

        console.print("[yellow]建议：已推算数据可用于初步检查，但建议尽快补全原始资料以提高准确性。[/yellow]")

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

        if self.config_source:
            lines.append(f"规则来源: {self.config_source} ({self.config_source_detail})")
            if self.config_values:
                lines.append(f"规则阈值: 最小净高={self.config_values.get('min_clear_height', '?')}m / "
                            f"最小间距={self.config_values.get('min_pipe_spacing', '?')}m / "
                            f"标高容差={self.config_values.get('elevation_conflict_tolerance', '?')}m / "
                            f"检修口净距={self.config_values.get('access_panel_clearance', '?')}m")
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
            lines.append(f"{'构件编号':<16} {'问题数':<6} {'高风险':<6} {'问题类型'}")
            lines.append("-" * 70)
            for elem, issues in sorted(multi_issue.items(),
                                      key=lambda x: (-len([i for i in x[1] if i.risk_level == RiskLevel.HIGH]), -len(x[1]))):
                issue_types = sorted(set(i.issue_type.value for i in issues))
                high_count = len([i for i in issues if i.risk_level == RiskLevel.HIGH])
                lines.append(f"{elem:<16} {len(issues):<6} {high_count:<6} {', '.join(issue_types)}")
            lines.append("")

            lines.append("=" * 80)
            lines.append("构件复核清单（详细）")
            lines.append("=" * 80)
            lines.append("说明：按构件编号整理，工程师可按构件逐一处理")
            lines.append("")

            sorted_elements = sorted(multi_issue.items(),
                                    key=lambda x: (
                                        -len([i for i in x[1] if i.risk_level == RiskLevel.HIGH]),
                                        -len(x[1]),
                                        x[0]
                                    ))

            for idx, (elem, issues) in enumerate(sorted_elements, 1):
                issues.sort(key=lambda x: (x.risk_level.value, x.issue_type.value))

                lines.append(f"[{idx}] 构件: {elem}")
                lines.append(f"     楼层: {issues[0].floor} | 轴网: {issues[0].grid_axis} | 共{len(issues)}个问题")
                lines.append("  " + "-" * 60)

                for j, issue in enumerate(issues, 1):
                    risk = issue.risk_level.value
                    cross_tag = " 【跨专业】" if issue.is_cross_system else ""
                    related_elems = [e for e in issue.involved_elements if e != elem]

                    lines.append(f"  {j}. [{risk}] {issue.issue_type.value}{cross_tag}")
                    lines.append(f"     问题: {issue.description}")
                    if related_elems:
                        lines.append(f"     关联构件: {', '.join(related_elems)}")
                    if issue.suggestion:
                        lines.append(f"     建议: {issue.suggestion}")

                lines.append("")

        grouped = self._group_by_floor_grid_system()
        system_order = ["暖通_风管", "电气_桥架", "给排水_水管", "消防_喷淋", "消防_消火栓"]

        lines.append("=" * 80)
        lines.append("详细问题清单（按楼层、轴网、专业排列）")
        lines.append("=" * 80)
        lines.append("说明：跨专业问题会在相关专业下各出现一次，方便各专业分别复核")
        lines.append("")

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
                    issues = grouped[floor][grid][system_display]
                    issues.sort(key=lambda x: (x.risk_level.value, x.issue_type.value))
                    cross_count = len([i for i in issues if i.is_cross_system])
                    cross_info = f" (含{cross_count}项跨专业)" if cross_count > 0 else ""

                    lines.append("")
                    lines.append(f"    【专业】{system_display}{cross_info}")
                    lines.append("    " + "-" * 45)

                    for iss in issues:
                        risk = iss.risk_level.value
                        elements = ", ".join(iss.involved_elements)
                        is_stuck = iss.details.get('is_stuck', False)
                        stuck_marker = " [贴紧!]" if is_stuck else ""
                        cross_marker = " [跨专业]" if iss.is_cross_system else ""

                        lines.append(f"    [{risk}] {iss.issue_type.value}{stuck_marker}{cross_marker}")
                        lines.append(f"      构件编号: {elements}")
                        lines.append(f"      问题描述: {iss.description}")
                        if iss.suggestion:
                            lines.append(f"      处理建议: {iss.suggestion}")
                        lines.append("")

        if self.validation_issues:
            inferred_issues = [i for i in self.validation_issues if i.get('inferred_fields')]
            fully_missing_issues = [i for i in self.validation_issues if not i.get('inferred_fields')]

            lines.append("=" * 80)
            lines.append(f"原始数据缺失提醒（共{len(self.validation_issues)}条）")
            lines.append("=" * 80)
            lines.append("")

            if inferred_issues:
                lines.append(f"【已推算补全】共{len(inferred_issues)}条 - 数据可用，建议复核")
                lines.append("-" * 60)
                lines.append(f"{'源文件':<20} {'行号':<6} {'推算字段':<18} {'推算依据'}")
                lines.append("-" * 60)
                for issue in inferred_issues[:10]:
                    lines.append(f"{issue.get('source_file', 'N/A'):<20} "
                               f"{issue.get('row_number', 'N/A'):<6} "
                               f"{', '.join(issue.get('inferred_fields', [])):<18} "
                               f"根据坐标/尺寸推算")
                if len(inferred_issues) > 10:
                    lines.append(f"... 还有 {len(inferred_issues) - 10} 条")
                lines.append("")

            if fully_missing_issues:
                lines.append(f"【完全缺失】共{len(fully_missing_issues)}条 - 需补原始资料")
                lines.append("-" * 60)
                lines.append(f"{'源文件':<20} {'行号':<6} {'缺失字段'}")
                lines.append("-" * 60)
                for issue in fully_missing_issues[:10]:
                    lines.append(f"{issue.get('source_file', 'N/A'):<20} "
                               f"{issue.get('row_number', 'N/A'):<6} "
                               f"{', '.join(issue.get('missing_fields', []))}")
                if len(fully_missing_issues) > 10:
                    lines.append(f"... 还有 {len(fully_missing_issues) - 10} 条")
                lines.append("")
                lines.append("建议：请回头补全以上完全缺失记录的关键字段，以提高检查准确性。")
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

        if self.config_source:
            source_badge = "🟢" if "默认" in self.config_source else "🟡"
            lines.append("")
            lines.append("## 规则配置")
            lines.append("")
            lines.append(f"- **规则来源**: {source_badge} {self.config_source} ({self.config_source_detail})")
            if self.config_values:
                lines.append(f"- **最小净高**: {self.config_values.get('min_clear_height', '?')}m")
                lines.append(f"- **最小管线间距**: {self.config_values.get('min_pipe_spacing', '?')}m")
                lines.append(f"- **标高冲突容差**: {self.config_values.get('elevation_conflict_tolerance', '?')}m")
                lines.append(f"- **检修口净距要求**: {self.config_values.get('access_panel_clearance', '?')}m")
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
            lines.append("## 📋 构件复核清单")
            lines.append("")
            lines.append(f"> 共 {len(multi_issue)} 个构件涉及多个问题，按构件编号整理，可逐一处理")
            lines.append("")

            sorted_elements = sorted(multi_issue.items(),
                                    key=lambda x: (
                                        -len([i for i in x[1] if i.risk_level == RiskLevel.HIGH]),
                                        -len(x[1]),
                                        x[0]
                                    ))

            for idx, (elem, issues) in enumerate(sorted_elements, 1):
                issues.sort(key=lambda x: (x.risk_level.value, x.issue_type.value))
                high_count = len([i for i in issues if i.risk_level == RiskLevel.HIGH])
                cross_count = len([i for i in issues if i.is_cross_system])

                lines.append(f"### [{idx}] `{elem}`")
                lines.append("")
                lines.append(f"- **楼层**: {issues[0].floor}")
                lines.append(f"- **轴网**: {issues[0].grid_axis}")
                lines.append(f"- **问题总数**: {len(issues)} 个 (🔴 高风险 {high_count} 个"
                            f"{f', 🔗 跨专业 {cross_count} 个' if cross_count > 0 else ''})")
                lines.append("")
                lines.append("| # | 风险 | 问题类型 | 问题说明 | 关联构件 | 处理建议 |")
                lines.append("|---|------|---------|---------|---------|---------|")

                for j, issue in enumerate(issues, 1):
                    risk_icon = "🔴" if issue.risk_level == RiskLevel.HIGH else \
                               "🟡" if issue.risk_level == RiskLevel.MEDIUM else "🟢"
                    cross_marker = " <kbd>跨专业</kbd>" if issue.is_cross_system else ""
                    related_elems = [e for e in issue.involved_elements if e != elem]
                    related_str = ", ".join(related_elems) if related_elems else "—"
                    suggestion = issue.suggestion if issue.suggestion else "—"
                    type_display = issue.issue_type.value + cross_marker

                    lines.append(f"| {j} | {risk_icon} | {type_display} | {issue.description} | `{related_str}` | {suggestion} |")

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
                    issues = grouped[floor][grid][system_display]
                    issues.sort(key=lambda x: (x.risk_level.value, x.issue_type.value))

                    cross_count = sum(1 for i in issues if i.is_cross_system)
                    cross_badge = f" <span style=\"color:orange\">🔗 跨专业×{cross_count}</span>" if cross_count > 0 else ""
                    lines.append(f"##### 🔧 专业: {system_display}{cross_badge}")
                    lines.append("")

                    lines.append("| 序号 | 风险 | 类型 | 构件编号 | 问题描述 | 处理建议 |")
                    lines.append("|------|------|------|---------|---------|---------|")

                    for idx, issue in enumerate(issues, 1):
                        risk_icon = "🔴" if issue.risk_level == RiskLevel.HIGH else \
                                   "🟡" if issue.risk_level == RiskLevel.MEDIUM else "🟢"
                        is_stuck = issue.details.get('is_stuck', False)
                        cross_marker = " <kbd>跨专业</kbd>" if issue.is_cross_system else ""
                        stuck_marker = " ⚠️贴紧" if is_stuck else ""
                        elements = ", ".join(issue.involved_elements)
                        suggestion = issue.suggestion if issue.suggestion else "—"
                        type_display = issue.issue_type.value + cross_marker
                        desc = issue.description + stuck_marker
                        lines.append(f"| {idx} | {risk_icon} | {type_display} | `{elements}` | {desc} | {suggestion} |")

                    lines.append("")

        if self.validation_issues:
            inferred_issues = [i for i in self.validation_issues if i.get('inferred_fields')]
            fully_missing_issues = [i for i in self.validation_issues if not i.get('inferred_fields')]

            lines.append("## ⚠️ 原始数据缺失提醒")
            lines.append("")
            lines.append(f"共 {len(self.validation_issues)} 条记录存在字段问题，分为两类：")
            lines.append("")

            if inferred_issues:
                lines.append(f"### 🟦 已推算补全（{len(inferred_issues)}条）")
                lines.append("")
                lines.append("> 数据已根据坐标或尺寸推算补齐，可用于初步检查，建议复核。")
                lines.append("")
                lines.append("| 源文件 | 行号 | 推算字段 | 原缺失字段 |")
                lines.append("|-------|------|---------|-----------|")
                for issue in inferred_issues:
                    lines.append(f"| {issue.get('source_file', 'N/A')} | {issue.get('row_number', 'N/A')} | {', '.join(issue.get('inferred_fields', []))} | {', '.join(issue.get('missing_fields', []))} |")
                lines.append("")

            if fully_missing_issues:
                lines.append(f"### 🟥 完全缺失（{len(fully_missing_issues)}条）")
                lines.append("")
                lines.append("> 缺少关键字段且无法推算，需补全原始资料后再检查。")
                lines.append("")
                lines.append("| 源文件 | 行号 | 缺失字段 |")
                lines.append("|-------|------|---------|")
                for issue in fully_missing_issues:
                    lines.append(f"| {issue.get('source_file', 'N/A')} | {issue.get('row_number', 'N/A')} | {', '.join(issue.get('missing_fields', []))} |")
                lines.append("")

            lines.append("> **建议**: 已推算数据可用于初步检查，但建议尽快补全原始资料以提高检查准确性。")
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
