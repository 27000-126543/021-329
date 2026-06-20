import os
import glob
import pandas as pd
from typing import List, Dict, Tuple
from rich.console import Console
from rich.table import Table
from .models import PipeSegment, PipeSystem, ProjectType, ValidationIssue, ValidationSeverity
from .utils import parse_pipe_system, parse_float, parse_point, save_json
from .config import DEFAULT_DATA_FOLDER, DEFAULT_OUTPUT_FOLDER

console = Console()


class PipeDataReader:
    REQUIRED_FIELDS = [
        ('element_id', ['构件编号', 'ElementID', 'ID', '元素ID']),
        ('floor', ['楼层', 'Floor', '层']),
        ('grid_axis', ['轴网', 'GridAxis', '轴线']),
        ('bottom_elevation', ['底标高', 'BottomElevation', '底部标高', '管底标高']),
        ('top_elevation', ['顶标高', 'TopElevation', '顶部标高', '管顶标高']),
    ]

    def __init__(self, data_folder: str = DEFAULT_DATA_FOLDER):
        self.data_folder = data_folder
        self.pipes: List[PipeSegment] = []
        self.metadata: Dict = {}
        self.validation_issues: List[ValidationIssue] = []
        self.total_rows = 0
        self.valid_rows = 0

    def read_all_files(self) -> List[PipeSegment]:
        if not os.path.exists(self.data_folder):
            raise FileNotFoundError(f"数据文件夹不存在: {self.data_folder}")

        excel_files = glob.glob(os.path.join(self.data_folder, "*.xlsx")) + \
                      glob.glob(os.path.join(self.data_folder, "*.xls"))
        csv_files = glob.glob(os.path.join(self.data_folder, "*.csv"))

        all_files = excel_files + csv_files
        if not all_files:
            raise FileNotFoundError(f"在 {self.data_folder} 中未找到管线清单文件 (.xlsx, .xls, .csv)")

        console.print(f"[green]找到 {len(all_files)} 个管线清单文件[/green]")

        self.pipes = []
        for filepath in all_files:
            try:
                pipes = self._read_single_file(filepath)
                self.pipes.extend(pipes)
                console.print(f"  ✓ 已读取: {os.path.basename(filepath)} ({len(pipes)} 条记录)")
            except Exception as e:
                console.print(f"  ✗ 读取失败: {os.path.basename(filepath)} - {str(e)}")

        return self.pipes

    def _read_single_file(self, filepath: str) -> List[PipeSegment]:
        ext = os.path.splitext(filepath)[1].lower()
        filename = os.path.basename(filepath)

        if ext in ['.xlsx', '.xls']:
            df = pd.read_excel(filepath)
        else:
            df = pd.read_csv(filepath, encoding='utf-8-sig')

        pipes = []
        for row_idx, row in df.iterrows():
            self.total_rows += 1
            try:
                pipe = self._parse_row(row)
                if pipe:
                    validation_result = self._validate_row(row, filename, row_idx + 2, pipe.inferred_fields)
                    if validation_result:
                        self.validation_issues.append(validation_result)
                    pipes.append(pipe)
                    self.valid_rows += 1
            except Exception:
                continue

        return pipes

    def _validate_row(self, row: pd.Series, filename: str, row_number: int, inferred_fields: List[str]) -> ValidationIssue:
        def get_col(*cols):
            for col in cols:
                if col in row.index and pd.notna(row[col]) and str(row[col]).strip() != "":
                    return row[col]
            return None

        missing_fields = []
        for field_name, col_names in self.REQUIRED_FIELDS:
            if get_col(*col_names) is None:
                missing_fields.append(field_name)

        if missing_fields:
            field_display = {
                'element_id': '构件编号',
                'floor': '楼层',
                'grid_axis': '轴网',
                'bottom_elevation': '底标高',
                'top_elevation': '顶标高',
            }
            missing_display = [field_display[f] for f in missing_fields]
            inferred_display = [field_display.get(f, f) for f in inferred_fields
                              if field_display.get(f, f) in missing_display]

            row_data = {col: str(row[col]) if pd.notna(row[col]) else "" for col in row.index}

            if inferred_display:
                severity = ValidationSeverity.INFO
            else:
                severity = ValidationSeverity.WARNING

            return ValidationIssue(
                row_number=row_number,
                source_file=filename,
                missing_fields=missing_display,
                inferred_fields=inferred_display,
                row_data=row_data,
                severity=severity,
            )
        return None

    def _parse_row(self, row: pd.Series) -> PipeSegment:
        def get_col(*cols):
            for col in cols:
                if col in row.index and pd.notna(row[col]) and str(row[col]).strip() != "":
                    return row[col]
            return None

        def has_col(*cols):
            for col in cols:
                if col in row.index and pd.notna(row[col]) and str(row[col]).strip() != "":
                    return True
            return False

        inferred_fields = []

        element_id_raw = get_col('构件编号', 'ElementID', 'ID', '元素ID')
        element_id = str(element_id_raw or "UNKNOWN")

        system_str = str(get_col('系统', '专业', 'System', '管道类型', '管线类型') or "")
        floor = str(get_col('楼层', 'Floor', '层') or "未知楼层")
        grid_axis = str(get_col('轴网', 'GridAxis', '轴线') or "未知轴网")

        sx = parse_float(get_col('起点X', 'StartX', 'X1'))
        sy = parse_float(get_col('起点Y', 'StartY', 'Y1'))
        sz = parse_float(get_col('起点Z', 'StartZ', 'Z1'))
        ex = parse_float(get_col('终点X', 'EndX', 'X2'))
        ey = parse_float(get_col('终点Y', 'EndY', 'Y2'))
        ez = parse_float(get_col('终点Z', 'EndZ', 'Z2'))

        if sx != 0 or sy != 0 or sz != 0 or ex != 0 or ey != 0 or ez != 0:
            start_point = (sx, sy, sz)
            end_point = (ex, ey, ez)
        else:
            start_point_str = str(get_col('起点', 'StartPoint', '起点坐标') or "0,0,0")
            end_point_str = str(get_col('终点', 'EndPoint', '终点坐标') or "0,0,0")
            start_point = parse_point(start_point_str)
            end_point = parse_point(end_point_str)

        width = parse_float(get_col('宽度', 'Width', '宽'))
        height = parse_float(get_col('高度', 'Height', '高'))
        diameter = parse_float(get_col('直径', 'Diameter', '管径'))
        if diameter == 0:
            diameter = None

        has_bottom_raw = has_col('底标高', 'BottomElevation', '底部标高', '管底标高')
        has_top_raw = has_col('顶标高', 'TopElevation', '顶部标高', '管顶标高')

        bottom_elevation = parse_float(get_col('底标高', 'BottomElevation', '底部标高', '管底标高'))
        top_elevation = parse_float(get_col('顶标高', 'TopElevation', '顶部标高', '管顶标高'))

        if not has_bottom_raw and start_point[2] != 0:
            bottom_elevation = start_point[2]
            inferred_fields.append('bottom_elevation')

        if not has_top_raw:
            if end_point[2] != 0 and height != 0:
                top_elevation = bottom_elevation + height
                inferred_fields.append('top_elevation')
            elif bottom_elevation != 0:
                if height != 0:
                    top_elevation = bottom_elevation + height
                    inferred_fields.append('top_elevation')
                elif diameter:
                    top_elevation = bottom_elevation + diameter
                    inferred_fields.append('top_elevation')

        has_access_panel = str(get_col('有检修口', '检修口', 'AccessPanel', 'HasAccess')).lower() in ['true', '1', '是', 'y', 'yes']
        remarks = str(get_col('备注', 'Remarks', '说明') or "")

        pipe = PipeSegment(
            element_id=element_id,
            system=parse_pipe_system(system_str),
            floor=floor,
            grid_axis=grid_axis,
            start_point=start_point,
            end_point=end_point,
            width=width,
            height=height,
            diameter=diameter,
            bottom_elevation=bottom_elevation,
            top_elevation=top_elevation,
            has_access_panel=has_access_panel,
            remarks=remarks,
            inferred_fields=inferred_fields,
        )
        return pipe

    def save_read_data(self, project_type: ProjectType, output_folder: str = DEFAULT_OUTPUT_FOLDER) -> Tuple[str, str, str]:
        if not self.pipes:
            raise ValueError("没有可保存的管线数据，请先读取清单文件。")

        os.makedirs(output_folder, exist_ok=True)

        pipes_file = os.path.join(output_folder, "pipes_data.json")
        metadata_file = os.path.join(output_folder, "project_metadata.json")
        validation_file = os.path.join(output_folder, "validation_issues.json")

        pipes_data = {
            "pipes": self.pipes,
            "count": len(self.pipes),
            "system_summary": self._get_system_summary(),
        }

        self.metadata = {
            "project_type": project_type.value,
            "total_pipes": len(self.pipes),
            "total_rows": self.total_rows,
            "valid_rows": self.valid_rows,
            "invalid_rows": len(self.validation_issues),
            "data_folder": self.data_folder,
            "system_summary": self._get_system_summary(),
        }

        validation_data = {
            "total_rows": self.total_rows,
            "valid_rows": self.valid_rows,
            "invalid_rows": len(self.validation_issues),
            "issues": [
                {
                    "row_number": v.row_number,
                    "source_file": v.source_file,
                    "missing_fields": v.missing_fields,
                    "inferred_fields": v.inferred_fields,
                    "row_data": v.row_data,
                    "severity": v.severity.value if hasattr(v.severity, 'value') else v.severity,
                }
                for v in self.validation_issues
            ]
        }

        save_json(pipes_data, pipes_file)
        save_json(self.metadata, metadata_file)
        save_json(validation_data, validation_file)

        return pipes_file, metadata_file, validation_file

    def _get_system_summary(self) -> Dict[str, int]:
        summary = {}
        for pipe in self.pipes:
            system_name = pipe.system.value
            summary[system_name] = summary.get(system_name, 0) + 1
        return summary

    def print_summary(self) -> None:
        if not self.pipes:
            console.print("[yellow]没有管线数据。[/yellow]")
            return

        table = Table(title="管线清单摘要")
        table.add_column("专业系统", style="cyan")
        table.add_column("数量", justify="right")
        table.add_column("占比", justify="right")

        total = len(self.pipes)
        summary = self._get_system_summary()

        for system_name, count in sorted(summary.items()):
            percentage = (count / total * 100)
            table.add_row(system_name, str(count), f"{percentage:.1f}%")

        table.add_row("合计", str(total), "100.0%", style="bold")

        console.print(table)

        floors = sorted(set(p.floor for p in self.pipes))
        console.print(f"[blue]涉及楼层:[/blue] {', '.join(floors)}")

        grids = sorted(set(p.grid_axis for p in self.pipes))
        console.print(f"[blue]涉及轴网:[/blue] {', '.join(grids[:10])}{'...' if len(grids) > 10 else ''}")

        self._print_validation_summary()

    def _print_validation_summary(self) -> None:
        if not self.validation_issues:
            console.print("\n[green]✓ 所有记录字段完整，无数据缺失[/green]")
            return

        inferred_issues = [i for i in self.validation_issues if i.is_inferred]
        fully_missing_issues = [i for i in self.validation_issues if i.is_fully_missing]

        console.print(f"\n[yellow]⚠️  数据校验结果：发现 {len(self.validation_issues)} 条记录存在字段问题[/yellow]")
        console.print(f"   总行数: {self.total_rows}, 有效行数: {self.valid_rows}")
        console.print(f"   已推算补全: {len(inferred_issues)} 条（可用，但建议复核）")
        console.print(f"   完全缺失: {len(fully_missing_issues)} 条（需补原始资料）")

        if inferred_issues:
            console.print()
            table = Table(title="已推算补全的记录", show_lines=True, header_style="blue")
            table.add_column("序号", style="dim", width=6)
            table.add_column("源文件", style="cyan", width=16)
            table.add_column("行号", justify="right", width=6)
            table.add_column("推算字段", style="green", width=20)
            table.add_column("推算依据")

            for idx, issue in enumerate(inferred_issues[:5], 1):
                element_id = issue.row_data.get('构件编号', issue.row_data.get('ElementID', 'N/A'))
                system = issue.row_data.get('系统', issue.row_data.get('System', 'N/A'))
                inferred_str = ", ".join(issue.inferred_fields)
                basis = "根据坐标/尺寸推算"
                table.add_row(
                    str(idx),
                    issue.source_file,
                    str(issue.row_number),
                    inferred_str,
                    basis
                )

            if len(inferred_issues) > 5:
                table.add_row("...", "...", "...", f"... 还有 {len(inferred_issues) - 5} 条", "...")

            console.print(table)
            console.print("[blue]提示：以上记录已通过坐标或尺寸推算补齐，数据可用但建议复核。[/blue]")

        if fully_missing_issues:
            console.print()
            table = Table(title="完全缺失需补全的记录", show_lines=True, header_style="red")
            table.add_column("序号", style="dim", width=6)
            table.add_column("源文件", style="cyan", width=16)
            table.add_column("行号", justify="right", width=6)
            table.add_column("缺失字段", style="red", width=20)
            table.add_column("原始记录关键字段")

            for idx, issue in enumerate(fully_missing_issues[:5], 1):
                element_id = issue.row_data.get('构件编号', issue.row_data.get('ElementID', 'N/A'))
                system = issue.row_data.get('系统', issue.row_data.get('System', 'N/A'))
                key_fields = f"编号:{element_id}, 系统:{system}"
                table.add_row(
                    str(idx),
                    issue.source_file,
                    str(issue.row_number),
                    ", ".join(issue.missing_fields),
                    key_fields
                )

            if len(fully_missing_issues) > 5:
                table.add_row("...", "...", "...", f"... 还有 {len(fully_missing_issues) - 5} 条", "...")

            console.print(table)
            console.print("[red]提示：以上记录缺少关键字段，建议回头补全原始资料后再检查。[/red]")


def read_pipe_list(data_folder: str, project_type: ProjectType, output_folder: str = DEFAULT_OUTPUT_FOLDER) -> List[PipeSegment]:
    reader = PipeDataReader(data_folder)
    pipes = reader.read_all_files()
    pipes_file, metadata_file, validation_file = reader.save_read_data(project_type, output_folder)
    reader.print_summary()
    console.print(f"\n[green]✓ 数据已保存到:[/green]")
    console.print(f"  - 管线数据: {pipes_file}")
    console.print(f"  - 项目元数据: {metadata_file}")
    if reader.validation_issues:
        console.print(f"  - [yellow]数据校验问题: {validation_file}[/yellow]")
    return pipes
