import os
import glob
import pandas as pd
from typing import List, Dict, Tuple
from rich.console import Console
from rich.table import Table
from .models import PipeSegment, PipeSystem, ProjectType
from .utils import parse_pipe_system, parse_float, parse_point, save_json
from .config import DEFAULT_DATA_FOLDER, DEFAULT_OUTPUT_FOLDER

console = Console()


class PipeDataReader:
    def __init__(self, data_folder: str = DEFAULT_DATA_FOLDER):
        self.data_folder = data_folder
        self.pipes: List[PipeSegment] = []
        self.metadata: Dict = {}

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

        if ext in ['.xlsx', '.xls']:
            df = pd.read_excel(filepath)
        else:
            df = pd.read_csv(filepath, encoding='utf-8-sig')

        pipes = []
        for _, row in df.iterrows():
            try:
                pipe = self._parse_row(row)
                if pipe:
                    pipes.append(pipe)
            except Exception:
                continue

        return pipes

    def _parse_row(self, row: pd.Series) -> PipeSegment:
        def get_col(*cols):
            for col in cols:
                if col in row.index and pd.notna(row[col]):
                    return row[col]
            return None

        element_id = str(get_col('构件编号', 'ElementID', 'ID', '元素ID') or "UNKNOWN")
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

        bottom_elevation = parse_float(get_col('底标高', 'BottomElevation', '底部标高', '管底标高'))
        top_elevation = parse_float(get_col('顶标高', 'TopElevation', '顶部标高', '管顶标高'))

        if bottom_elevation == 0 and start_point[2] != 0:
            bottom_elevation = start_point[2]
        if top_elevation == 0 and end_point[2] != 0 and height != 0:
            top_elevation = bottom_elevation + height
        if top_elevation == 0 and bottom_elevation != 0:
            if height != 0:
                top_elevation = bottom_elevation + height
            elif diameter:
                top_elevation = bottom_elevation + diameter

        has_access_panel = str(get_col('有检修口', '检修口', 'AccessPanel', 'HasAccess')).lower() in ['true', '1', '是', 'y', 'yes']
        remarks = str(get_col('备注', 'Remarks', '说明') or "")

        return PipeSegment(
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
        )

    def save_read_data(self, project_type: ProjectType, output_folder: str = DEFAULT_OUTPUT_FOLDER) -> Tuple[str, str]:
        if not self.pipes:
            raise ValueError("没有可保存的管线数据，请先读取清单文件。")

        os.makedirs(output_folder, exist_ok=True)

        pipes_file = os.path.join(output_folder, "pipes_data.json")
        metadata_file = os.path.join(output_folder, "project_metadata.json")

        pipes_data = {
            "pipes": self.pipes,
            "count": len(self.pipes),
            "system_summary": self._get_system_summary(),
        }

        self.metadata = {
            "project_type": project_type.value,
            "total_pipes": len(self.pipes),
            "data_folder": self.data_folder,
            "system_summary": self._get_system_summary(),
        }

        save_json(pipes_data, pipes_file)
        save_json(self.metadata, metadata_file)

        return pipes_file, metadata_file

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


def read_pipe_list(data_folder: str, project_type: ProjectType, output_folder: str = DEFAULT_OUTPUT_FOLDER) -> List[PipeSegment]:
    reader = PipeDataReader(data_folder)
    pipes = reader.read_all_files()
    pipes_file, metadata_file = reader.save_read_data(project_type, output_folder)
    reader.print_summary()
    console.print(f"\n[green]✓ 数据已保存到:[/green]")
    console.print(f"  - 管线数据: {pipes_file}")
    console.print(f"  - 项目元数据: {metadata_file}")
    return pipes
