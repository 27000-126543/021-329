import click
import os
from rich.console import Console
from rich.panel import Panel
from rich.text import Text
from .models import ProjectType
from .config import DEFAULT_DATA_FOLDER, DEFAULT_OUTPUT_FOLDER
from .reader import read_pipe_list
from .checker import run_checks
from .reporter import generate_report
from .exporter import export_summary
from .rule_config import show_config_command, create_config_command, list_configs_command
from .rule_comparison import compare_rules

console = Console()


@click.group(help="管综排布检查工具 - 机电管线交付前轻量自检工具")
@click.version_option(package_name="pipe-checker", prog_name="pipe-checker")
def main():
    pass


@main.command(help="读取管线清单文件")
@click.option('--folder', '-f', default=DEFAULT_DATA_FOLDER,
              help=f'管线清单文件夹路径，默认: {DEFAULT_DATA_FOLDER}')
@click.option('--project-type', '-t',
              type=click.Choice([e.value for e in ProjectType]),
              prompt='请选择项目类型',
              help='项目类型（商业综合体、医院、住宅地下室）')
@click.option('--output', '-o', default=DEFAULT_OUTPUT_FOLDER,
              help=f'输出文件夹路径，默认: {DEFAULT_OUTPUT_FOLDER}')
def read(folder, project_type, output):
    """读取各专业导出的管线清单文件"""
    console.print(Panel(
        Text("📋 读取管线清单", style="bold cyan", justify="center"),
        border_style="cyan"
    ))

    try:
        pt = ProjectType(project_type)
        read_pipe_list(folder, pt, output)
    except Exception as e:
        console.print(f"[red]✗ 读取失败: {str(e)}[/red]")
        raise SystemExit(1)


@main.command(help="按预设规则检查管线排布")
@click.option('--project-type', '-t',
              type=click.Choice([e.value for e in ProjectType]),
              prompt='请选择项目类型',
              help='项目类型（商业综合体、医院、住宅地下室）')
@click.option('--output', '-o', default=DEFAULT_OUTPUT_FOLDER,
              help=f'输出文件夹路径，默认: {DEFAULT_OUTPUT_FOLDER}')
@click.option('--config-file', '-c', default=None,
              help='临时指定配置文件路径（临时文件）')
@click.option('--scheme', '-s', default=None,
              help='使用方案库中的指定方案名')
@click.option('--default', '-d', 'use_default', is_flag=True, default=False,
              help='强制使用内置默认规则，忽略方案库')
def check(project_type, output, config_file, scheme, use_default):
    """按预设规则检查管线排布问题"""
    console.print(Panel(
        Text("🔍 规则检查", style="bold magenta", justify="center"),
        border_style="magenta"
    ))

    try:
        pt = ProjectType(project_type)
        run_checks(pt, output, config_file, use_default, scheme)
    except Exception as e:
        console.print(f"[red]✗ 检查失败: {str(e)}[/red]")
        raise SystemExit(1)


@main.command(help="生成检查报告")
@click.option('--output', '-o', default=DEFAULT_OUTPUT_FOLDER,
              help=f'输出文件夹路径，默认: {DEFAULT_OUTPUT_FOLDER}')
def report(output):
    """生成简明检查报告"""
    console.print(Panel(
        Text("📑 生成报告", style="bold green", justify="center"),
        border_style="green"
    ))

    try:
        generate_report(output)
    except Exception as e:
        console.print(f"[red]✗ 生成报告失败: {str(e)}[/red]")
        raise SystemExit(1)


@main.command(help="导出检查结果汇总表")
@click.option('--format', '-f', default='excel',
              type=click.Choice(['excel', 'csv'], case_sensitive=False),
              help='导出格式（excel或csv），默认: excel')
@click.option('--output', '-o', default=DEFAULT_OUTPUT_FOLDER,
              help=f'输出文件夹路径，默认: {DEFAULT_OUTPUT_FOLDER}')
@click.option('--filename', '-n', default=None,
              help='输出文件名（可选）')
def export(format, output, filename):
    """导出检查结果汇总表为CSV或Excel"""
    console.print(Panel(
        Text("📤 导出汇总表", style="bold blue", justify="center"),
        border_style="blue"
    ))

    try:
        export_summary(format, output, filename)
    except Exception as e:
        console.print(f"[red]✗ 导出失败: {str(e)}[/red]")
        raise SystemExit(1)


@main.command(help="一键执行完整检查流程（读取+检查+报告+导出）")
@click.option('--folder', '-f', default=DEFAULT_DATA_FOLDER,
              help=f'管线清单文件夹路径，默认: {DEFAULT_DATA_FOLDER}')
@click.option('--project-type', '-t',
              type=click.Choice([e.value for e in ProjectType]),
              prompt='请选择项目类型',
              help='项目类型（商业综合体、医院、住宅地下室）')
@click.option('--output', '-o', default=DEFAULT_OUTPUT_FOLDER,
              help=f'输出文件夹路径，默认: {DEFAULT_OUTPUT_FOLDER}')
@click.option('--config-file', '-c', default=None,
              help='临时指定配置文件路径（临时文件）')
@click.option('--scheme', '-s', default=None,
              help='使用方案库中的指定方案名')
@click.option('--default', '-d', 'use_default', is_flag=True, default=False,
              help='强制使用内置默认规则，忽略方案库')
@click.option('--export-format', '-e', default=None,
              type=click.Choice(['excel', 'csv'], case_sensitive=False),
              help='完成后自动导出汇总表（可选）')
def run(folder, project_type, output, config_file, scheme, use_default, export_format):
    """一键执行完整检查流程"""
    console.print(Panel(
        Text("⚡ 一键管综检查", style="bold yellow", justify="center"),
        border_style="yellow"
    ))

    try:
        pt = ProjectType(project_type)

        console.print("\n[bold]第一步: 读取管线清单[/bold]")
        read_pipe_list(folder, pt, output)

        console.print("\n[bold]第二步: 执行规则检查[/bold]")
        run_checks(pt, output, config_file, use_default, scheme)

        console.print("\n[bold]第三步: 生成检查报告[/bold]")
        generate_report(output)

        if export_format:
            console.print(f"\n[bold]第四步: 导出{export_format.upper()}汇总表[/bold]")
            export_summary(export_format, output)

        console.print("\n[bold green]✓ 完整检查流程执行完成！[/bold green]")

    except Exception as e:
        console.print(f"[red]✗ 检查失败: {str(e)}[/red]")
        raise SystemExit(1)


@main.command(help="对比两套规则方案的检查结果")
@click.option('--project-type', '-t',
              type=click.Choice([e.value for e in ProjectType]),
              prompt='请选择项目类型',
              help='项目类型（商业综合体、医院、住宅地下室）')
@click.option('--output', '-o', default=DEFAULT_OUTPUT_FOLDER,
              help=f'输出文件夹路径，默认: {DEFAULT_OUTPUT_FOLDER}')
@click.option('--config-a', '-a', default=None,
              help='方案A 临时配置文件路径')
@click.option('--scheme-a', default=None,
              help='方案A 使用方案库中的指定方案名')
@click.option('--default-a', '-d', 'use_default_a', is_flag=True, default=False,
              help='方案A 使用内置默认规则')
@click.option('--config-b', '-b', default=None,
              help='方案B 临时配置文件路径')
@click.option('--scheme-b', default=None,
              help='方案B 使用方案库中的指定方案名')
@click.option('--default-b', '-e', 'use_default_b', is_flag=True, default=False,
              help='方案B 使用内置默认规则')
@click.option('--export-markdown', '-m', is_flag=True, default=False,
              help='同时导出Markdown对比报告')
def compare(project_type, output, config_a, scheme_a, use_default_a,
            config_b, scheme_b, use_default_b, export_markdown):
    """对比两套规则方案的检查结果差异"""
    console.print(Panel(
        Text("🔄 规则方案对比", style="bold cyan", justify="center"),
        border_style="cyan"
    ))

    try:
        pt = ProjectType(project_type)
        result = compare_rules(
            project_type=pt.value, output_folder=output,
            config_a=config_a, scheme_a=scheme_a, use_default_a=use_default_a,
            config_b=config_b, scheme_b=scheme_b, use_default_b=use_default_b,
            export_markdown=export_markdown
        )
        return result
    except Exception as e:
        console.print(f"[red]✗ 对比失败: {str(e)}[/red]")
        raise SystemExit(1)


@main.group(help="规则配置管理")
def config():
    """管理检查规则配置"""
    pass


@config.command(name="list", help="列出所有可用配置")
def config_list():
    """列出所有可用的规则配置"""
    list_configs_command()


@config.command(name="show", help="显示指定项目类型的配置详情")
@click.option('--project-type', '-t',
              type=click.Choice([e.value for e in ProjectType]),
              prompt='请选择项目类型',
              help='项目类型（商业综合体、医院、住宅地下室）')
@click.option('--config-file', '-c', default=None,
              help='临时指定配置文件路径')
@click.option('--scheme', '-s', default=None,
              help='查看方案库中的指定方案')
@click.option('--default', '-d', 'use_default', is_flag=True, default=False,
              help='查看内置默认规则')
def config_show(project_type, config_file, scheme, use_default):
    """显示指定项目类型的配置详情"""
    show_config_command(project_type, config_file, scheme, use_default)


@config.command(name="create", help="创建自定义规则配置/方案")
@click.option('--project-type', '-t',
              type=click.Choice([e.value for e in ProjectType]),
              prompt='请选择项目类型',
              help='项目类型（商业综合体、医院、住宅地下室）')
@click.option('--output', '-o', default=None,
              help='输出文件名（可选，默认保存在 configs/ 目录）')
@click.option('--scheme', '-s', default=None,
              help='保存到方案库中的方案名')
@click.option('--min-height', type=float, default=None,
              help='最小净高要求（米）')
@click.option('--min-spacing', type=float, default=None,
              help='最小管线间距（米）')
@click.option('--tolerance', type=float, default=None,
              help='标高冲突容差（米）')
@click.option('--access-clearance', type=float, default=None,
              help='检修口净距要求（米）')
def config_create(project_type, output, scheme, min_height, min_spacing, tolerance, access_clearance):
    """创建自定义规则配置文件或方案库方案"""
    create_config_command(
        project_type=project_type,
        output=output,
        scheme_name=scheme,
        min_height=min_height,
        min_spacing=min_spacing,
        tolerance=tolerance,
        access_clearance=access_clearance,
    )


if __name__ == "__main__":
    main()
