import os
import pandas as pd
from datetime import datetime
from typing import List, Dict
from collections import defaultdict
from rich.console import Console
from .models import CheckIssue, RiskLevel, IssueType, ProjectType, PipeSystem
from .utils import load_json
from .config import DEFAULT_OUTPUT_FOLDER

console = Console()


class ResultExporter:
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
                is_cross_system=i.get("is_cross_system", False),
                suggestion=i.get("suggestion", ""),
                details=i.get("details", {}),
            )
            issues.append(issue)
        return issues

    def export_to_csv(self, filename: str = None) -> str:
        if not self.issues:
            self.load_data()

        if filename is None:
            filename = f"管综检查汇总_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"

        filepath = os.path.join(self.output_folder, filename)
        os.makedirs(os.path.dirname(filepath), exist_ok=True)

        df = self._build_summary_dataframe()
        df.to_csv(filepath, index=False, encoding='utf-8-sig')

        console.print(f"[green]✓ CSV汇总表已导出: {filepath}[/green]")
        return filepath

    def export_to_excel(self, filename: str = None, per_sheet: bool = True) -> str:
        if not self.issues:
            self.load_data()

        if filename is None:
            filename = f"管综检查汇总_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"

        filepath = os.path.join(self.output_folder, filename)
        os.makedirs(os.path.dirname(filepath), exist_ok=True)

        with pd.ExcelWriter(filepath, engine='openpyxl') as writer:
            df_summary = self._build_summary_dataframe()
            df_summary.to_excel(writer, sheet_name='检查问题汇总', index=False)

            df_element_review = self._build_element_review_dataframe()
            df_element_review.to_excel(writer, sheet_name='构件复核清单', index=False)

            if self.validation_issues:
                df_validation = self._build_validation_dataframe()
                df_validation.to_excel(writer, sheet_name='数据缺失提醒', index=False)

            df_stats = self._build_statistics_dataframe()
            df_stats.to_excel(writer, sheet_name='统计概览', index=False)

            df_by_system = self._build_system_summary_dataframe()
            df_by_system.to_excel(writer, sheet_name='各专业问题统计', index=False)

            if per_sheet:
                system_sheets = self._build_per_system_dataframes()
                for system_name, df in system_sheets.items():
                    safe_sheet_name = self._safe_sheet_name(system_name)
                    df.to_excel(writer, sheet_name=f'分专业-{safe_sheet_name}', index=False)

            self._adjust_column_widths(writer)

        sheet_list = ["检查问题汇总", "构件复核清单"]
        if self.validation_issues:
            sheet_list.append("数据缺失提醒")
        sheet_list.extend(["统计概览", "各专业问题统计"])
        if per_sheet:
            sheet_count = len(self._get_all_systems())
            sheet_list.append(f"分专业表×{sheet_count}")

        console.print(f"[green]✓ Excel汇总表已导出: {filepath}[/green]")
        console.print(f"  包含工作表: {'、'.join(sheet_list)}")
        console.print(f"  [dim]注：跨专业问题会同时出现在相关专业的分表中，方便分别发给各专业负责人[/dim]")
        return filepath

    def _safe_sheet_name(self, name: str) -> str:
        invalid_chars = ['\\', '/', '*', '[', ']', ':', '?']
        for ch in invalid_chars:
            name = name.replace(ch, '_')
        if len(name) > 25:
            name = name[:25]
        return name

    def _get_all_systems(self) -> List[str]:
        systems = set()
        for issue in self.issues:
            for sys in issue.unique_systems:
                systems.add(sys.value)
        return sorted(systems)

    def _group_issues_by_element(self) -> Dict[str, List[CheckIssue]]:
        element_issues = defaultdict(list)
        for issue in self.issues:
            for elem in issue.involved_elements:
                element_issues[elem].append(issue)
        return element_issues

    def _build_element_review_dataframe(self) -> pd.DataFrame:
        element_issues = self._group_issues_by_element()
        multi_issue = {elem: issues for elem, issues in element_issues.items() if len(issues) >= 2}

        data = []
        sorted_elements = sorted(multi_issue.items(),
                                key=lambda x: (
                                    -len([i for i in x[1] if i.risk_level == RiskLevel.HIGH]),
                                    -len(x[1]),
                                    x[0]
                                ))

        for elem_idx, (elem, issues) in enumerate(sorted_elements, 1):
            issues_sorted = sorted(issues, key=lambda x: (x.risk_level.value, x.issue_type.value))
            high_count = len([i for i in issues_sorted if i.risk_level == RiskLevel.HIGH])
            cross_count = len([i for i in issues_sorted if i.is_cross_system])
            issue_types = "、".join(sorted(set(i.issue_type.value for i in issues_sorted)))

            for issue_idx, issue in enumerate(issues_sorted, 1):
                related_elems = [e for e in issue.involved_elements if e != elem]
                related_str = "、".join(related_elems) if related_elems else "-"
                related_systems = "、".join([s.value for s in issue.unique_systems])

                row = {
                    '构件序号': elem_idx,
                    '构件编号': elem,
                    '楼层': issues_sorted[0].floor,
                    '轴网': issues_sorted[0].grid_axis,
                    '问题总数': len(issues_sorted),
                    '高风险数': high_count,
                    '跨专业数': cross_count,
                    '问题类型汇总': issue_types,
                    '问题序号': issue_idx,
                    '风险等级': issue.risk_level.value,
                    '问题类型': issue.issue_type.value,
                    '是否跨专业': '是' if issue.is_cross_system else '否',
                    '关联专业': related_systems,
                    '问题说明': issue.description,
                    '关联构件': related_str,
                    '处理建议': issue.suggestion,
                }
                data.append(row)

        if not data:
            return pd.DataFrame(columns=[
                '构件序号', '构件编号', '楼层', '轴网', '问题总数', '高风险数',
                '跨专业数', '问题类型汇总', '问题序号', '风险等级', '问题类型',
                '是否跨专业', '关联专业', '问题说明', '关联构件', '处理建议'
            ])

        return pd.DataFrame(data)

    def _build_per_system_dataframes(self) -> Dict[str, pd.DataFrame]:
        system_issues = defaultdict(list)

        for issue in self.issues:
            for sys in issue.unique_systems:
                system_issues[sys.value].append(issue)

        result = {}
        risk_order = {"高风险": 1, "中风险": 2, "低风险": 3}

        for system_name, issues in system_issues.items():
            issues_sorted = sorted(
                issues,
                key=lambda x: (risk_order.get(x.risk_level.value, 99), x.floor, x.grid_axis)
            )

            data = []
            for idx, issue in enumerate(issues_sorted, 1):
                is_cross = issue.is_cross_system
                related_systems = "、".join([s.value for s in issue.unique_systems if s.value != system_name])

                row = {
                    '序号': idx,
                    '楼层': issue.floor,
                    '轴网': issue.grid_axis,
                    '问题类型': issue.issue_type.value,
                    '风险等级': issue.risk_level.value,
                    '是否跨专业': '是' if is_cross else '否',
                    '关联专业': related_systems if is_cross else '-',
                    '构件编号': ", ".join(issue.involved_elements),
                    '问题描述': issue.description,
                    '处理建议': issue.suggestion,
                }
                data.append(row)

            result[system_name] = pd.DataFrame(data)

        return result

    def _build_summary_dataframe(self) -> pd.DataFrame:
        data = []
        risk_order = {"高风险": 1, "中风险": 2, "低风险": 3}

        sorted_issues = sorted(
            self.issues,
            key=lambda x: (risk_order.get(x.risk_level.value, 99), x.floor, x.grid_axis, x.primary_system_display)
        )

        for idx, issue in enumerate(sorted_issues, 1):
            systems_display = "、".join([s.value for s in issue.systems]) if issue.systems else issue.primary_system_display
            is_stuck = issue.details.get('is_stuck', False)

            row = {
                '序号': idx,
                '楼层': issue.floor,
                '轴网': issue.grid_axis,
                '专业': systems_display,
                '问题类型': issue.issue_type.value,
                '风险等级': issue.risk_level.value,
                '构件编号': ", ".join(issue.involved_elements),
                '问题描述': issue.description,
                '处理建议': issue.suggestion,
                '是否贴紧': '是' if is_stuck else '否',
                '详情备注': self._format_details(issue.details),
            }
            data.append(row)

        return pd.DataFrame(data)

    def _build_validation_dataframe(self) -> pd.DataFrame:
        data = []
        for idx, issue in enumerate(self.validation_issues, 1):
            inferred_fields = issue.get('inferred_fields', [])
            is_inferred = len(inferred_fields) > 0

            if is_inferred:
                status = '已推算补全'
                detail = f"推算: {', '.join(inferred_fields)}"
            else:
                status = '完全缺失'
                detail = '需补原始资料'

            row = {
                '序号': idx,
                '源文件': issue.get('source_file', 'N/A'),
                '行号': issue.get('row_number', 'N/A'),
                '缺失字段': ", ".join(issue.get('missing_fields', [])),
                '补全状态': status,
                '说明': detail,
                '构件编号': issue.get('row_data', {}).get('构件编号', issue.get('row_data', {}).get('ElementID', 'N/A')),
                '系统': issue.get('row_data', {}).get('系统', issue.get('row_data', {}).get('System', 'N/A')),
            }
            data.append(row)
        return pd.DataFrame(data)

    def _build_statistics_dataframe(self) -> pd.DataFrame:
        high = len([i for i in self.issues if i.risk_level == RiskLevel.HIGH])
        medium = len([i for i in self.issues if i.risk_level == RiskLevel.MEDIUM])
        low = len([i for i in self.issues if i.risk_level == RiskLevel.LOW])
        total = len(self.issues)

        data = [
            {'项目': '项目类型', '数值': self.project_type.value},
            {'项目': '导出时间', '数值': datetime.now().strftime('%Y-%m-%d %H:%M:%S')},
            {'项目': '管线总数量', '数值': self.metadata.get('total_pipes', 'N/A')},
            {'项目': '检查问题总数', '数值': total},
            {'项目': '高风险问题数', '数值': high},
            {'项目': '中风险问题数', '数值': medium},
            {'项目': '低风险问题数', '数值': low},
            {'项目': '数据缺失记录数', '数值': len(self.validation_issues)},
        ]

        issue_type_stats = defaultdict(int)
        for issue in self.issues:
            issue_type_stats[issue.issue_type.value] += 1

        for issue_type, count in sorted(issue_type_stats.items()):
            data.append({'项目': f'{issue_type}问题数', '数值': count})

        return pd.DataFrame(data)

    def _build_system_summary_dataframe(self) -> pd.DataFrame:
        system_stats = defaultdict(lambda: {'高风险': 0, '中风险': 0, '低风险': 0, '总数': 0})

        for issue in self.issues:
            system_display = issue.primary_system_display
            system_stats[system_display][issue.risk_level.value] += 1
            system_stats[system_display]['总数'] += 1

        data = []
        for system, stats in sorted(system_stats.items()):
            row = {
                '专业': system,
                '高风险': stats['高风险'],
                '中风险': stats['中风险'],
                '低风险': stats['低风险'],
                '合计': stats['总数'],
            }
            data.append(row)

        return pd.DataFrame(data)

    def _format_details(self, details: Dict) -> str:
        if not details:
            return ""

        parts = []
        spacing = details.get('spacing')
        if spacing is not None:
            parts.append(f"间距: {spacing:.2f}m")

        overlap = details.get('overlap', details.get('elevation_overlap'))
        if overlap is not None and overlap > 0:
            parts.append(f"重叠: {overlap:.2f}m")

        deficit = details.get('deficit')
        if deficit is not None:
            parts.append(f"差值: {deficit:.2f}m")

        clearance = details.get('clearance')
        if clearance is not None:
            parts.append(f"净距: {clearance:.2f}m")

        return "; ".join(parts)

    def _adjust_column_widths(self, writer) -> None:
        for sheet_name in writer.sheets:
            worksheet = writer.sheets[sheet_name]
            for column in worksheet.columns:
                max_length = 0
                column_letter = column[0].column_letter
                for cell in column:
                    try:
                        if len(str(cell.value)) > max_length:
                            max_length = len(str(cell.value))
                    except:
                        pass
                adjusted_width = min(max_length + 2, 50)
                worksheet.column_dimensions[column_letter].width = adjusted_width


def export_summary(format_type: str = "excel", output_folder: str = DEFAULT_OUTPUT_FOLDER,
                   filename: str = None, per_sheet: bool = True) -> str:
    exporter = ResultExporter(output_folder)

    if format_type.lower() == "csv":
        return exporter.export_to_csv(filename)
    elif format_type.lower() in ["excel", "xlsx", "xls"]:
        return exporter.export_to_excel(filename, per_sheet=per_sheet)
    else:
        raise ValueError(f"不支持的导出格式: {format_type}，请使用 'csv' 或 'excel'")
