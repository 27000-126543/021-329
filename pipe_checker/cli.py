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
def check(project_type, output):
    """按预设规则检查管线排布问题"""
    console.print(Panel(
        Text("🔍 规则检查", style="bold magenta", justify="center"),
        border_style="magenta"
    ))

    try:
        pt = ProjectType(project_type)
        run_checks(pt, output)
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


@main.command(help="一键执行完整检查流程（读取+检查+报告）")
@click.option('--folder', '-f', default=DEFAULT_DATA_FOLDER,
              help=f'管线清单文件夹路径，默认: {DEFAULT_DATA_FOLDER}')
@click.option('--project-type', '-t',
              type=click.Choice([e.value for e in ProjectType]),
              prompt='请选择项目类型',
              help='项目类型（商业综合体、医院、住宅地下室）')
@click.option('--output', '-o', default=DEFAULT_OUTPUT_FOLDER,
              help=f'输出文件夹路径，默认: {DEFAULT_OUTPUT_FOLDER}')
def run(folder, project_type, output):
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
        run_checks(pt, output)

        console.print("\n[bold]第三步: 生成检查报告[/bold]")
        generate_report(output)

        console.print("\n[bold green]✓ 完整检查流程执行完成！[/bold green]")

    except Exception as e:
        console.print(f"[red]✗ 检查失败: {str(e)}[/red]")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
