"""CLI 参数解析器"""
import argparse
import sys
from pathlib import Path
from typing import Optional


DEFAULT_DATA_DIR = "data"
DEFAULT_THRESHOLD_CONFIG = "src/config/delay_thresholds.yaml"

# 阈值配置帮助文本
THRESHOLD_CONFIG_HELP = """延迟阈值 YAML 配置文件路径（默认: src/config/delay_thresholds.yaml）

阈值配置支持自定义修改，可调整各节点间的最大允许延迟时间（单位：分钟）。
有效节点顺序：CPOE → PHARMACY → PIVAS_RECEIVE → PIVAS_COMPLETE → NURSING → BILLING

节点对配置示例：
  - node_a: CPOE
    node_b: PHARMACY
    max_delay_minutes: 30  # CPOE开立到药房接收的最大允许延迟

严重程度倍数（可选）：
  - critical_threshold: 3.0  # 超阈值3倍及以上 → CRITICAL
  - warning_threshold: 1.0    # 超阈值1-3倍 → WARNING

可用节点对：
  CPOE→PHARMACY, PHARMACY→PIVAS_RECEIVE, PIVAS_RECEIVE→PIVAS_COMPLETE,
  PIVAS_COMPLETE→NURSING, NURSING→BILLING"""


def create_parser() -> argparse.ArgumentParser:
    """创建 CLI 参数解析器

    全局参数：
        --data-dir: 数据文件目录，默认 data/
        --threshold-config: 延迟阈值 YAML 文件路径，默认 src/config/delay_thresholds.yaml
        --verbose: 启用详细日志输出

    子命令：
        analyze: 执行全流程分析（加载→匹配→延迟分析→保存结果）
        query: 查询已有分析结果
        export: 导出分析结果（支持 JSON/CSV/Excel/HTML）
        visualize: 生成 HTML 甘特图
    """
    # 创建父解析器，用于全局参数
    parent_parser = argparse.ArgumentParser(add_help=False)
    parent_parser.add_argument(
        "--data-dir",
        type=str,
        default=DEFAULT_DATA_DIR,
        help=f"数据文件目录（默认: {DEFAULT_DATA_DIR}）",
    )
    parent_parser.add_argument(
        "--threshold-config",
        type=str,
        default=DEFAULT_THRESHOLD_CONFIG,
        help=THRESHOLD_CONFIG_HELP,
        metavar="YAML_PATH",
    )
    parent_parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="启用详细日志输出（DEBUG级别）",
    )

    parser = argparse.ArgumentParser(
        prog="prescription-timeline-discrepancy-detector",
        description="处方流转时间线对齐仪 — 对接 CPOE、药房审方、PIVAS、护理执行、计费五个系统，"
                    "自动对齐并标出断点与异常延迟。",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例用法：
  python -m src.cli.main analyze --data-dir data
  python -m src.cli.main query --patient-id P001 --min-severity WARNING
  python -m src.cli.main export --format excel --output results.xlsx
  python -m src.cli.main visualize --output gantt.html
        """,
        parents=[parent_parser],
    )

    # 子命令解析器
    subparsers = parser.add_subparsers(
        title="子命令",
        dest="command",
        required=True,
        help="可用的操作命令",
    )

    # ========== analyze 子命令 ==========
    analyze_parser = subparsers.add_parser(
        "analyze",
        help="执行全流程分析：加载五系统数据→匹配→延迟分析→保存结果",
        description="执行完整分析流水线，包括数据加载、跨系统匹配、延迟检测和结果保存。",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例：
  python -m src.cli.main analyze
  python -m src.cli.main analyze --data-dir ./data --threshold-config ./src/config/delay_thresholds.yaml
  python -m src.cli.main analyze --output-json results.json
        """,
        parents=[parent_parser],
    )
    analyze_parser.add_argument(
        "--output-json",
        type=str,
        default=None,
        help="指定分析结果的 JSON 输出路径（默认不单独输出JSON，随Excel/HTML一同保存）",
    )
    analyze_parser.add_argument(
        "--output-dir",
        type=str,
        default="output",
        help="输出目录路径（默认: output）",
    )

    # ========== query 子命令 ==========
    query_parser = subparsers.add_parser(
        "query",
        help="查询已有分析结果",
        description="从 analysis_results.json 加载结果，按条件过滤并美化打印输出。",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例：
  python -m src.cli.main query
  python -m src.cli.main query --patient-id P001
  python -m src.cli.main query --drug-name 阿司匹林 --min-severity WARNING
  python -m src.cli.main query --dept 内科 --start-date 2024-01-01 --end-date 2024-12-31
        """,
        parents=[parent_parser],
    )
    query_parser.add_argument(
        "--patient-id",
        type=str,
        default=None,
        help="按患者ID过滤（精确匹配）",
    )
    query_parser.add_argument(
        "--drug-name",
        type=str,
        default=None,
        help="按药品名称过滤（模糊匹配）",
    )
    query_parser.add_argument(
        "--dept",
        type=str,
        default=None,
        help="按科室过滤（精确匹配）",
    )
    query_parser.add_argument(
        "--min-severity",
        type=str,
        choices=["CRITICAL", "WARNING", "INFO"],
        default=None,
        help="显示指定严重程度及以上的差异（CRITICAL > WARNING > INFO）",
    )
    query_parser.add_argument(
        "--start-date",
        type=str,
        default=None,
        help="按时间范围起始日期过滤（格式: YYYY-MM-DD）",
    )
    query_parser.add_argument(
        "--end-date",
        type=str,
        default=None,
        help="按时间范围结束日期过滤（格式: YYYY-MM-DD）",
    )
    query_parser.add_argument(
        "--results-file",
        type=str,
        default=None,
        help="分析结果 JSON 文件路径（默认: output/analysis_results.json）",
    )

    # ========== export 子命令 ==========
    export_parser = subparsers.add_parser(
        "export",
        help="导出分析结果为多种格式",
        description="将分析结果导出为 JSON、CSV、Excel 或 HTML 格式。",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例：
  python -m src.cli.main export --format excel --output results.xlsx
  python -m src.cli.main export --format json --output results.json
  python -m src.cli.main export --format html --output gantt.html
        """,
        parents=[parent_parser],
    )
    export_parser.add_argument(
        "--format",
        type=str,
        choices=["json", "csv", "excel", "html"],
        default="excel",
        help="导出文件格式（默认: excel）",
    )
    export_parser.add_argument(
        "--output",
        type=str,
        required=True,
        help="输出文件路径",
    )
    export_parser.add_argument(
        "--results-file",
        type=str,
        default=None,
        help="分析结果 JSON 文件路径（默认: output/analysis_results.json）",
    )

    # ========== visualize 子命令 ==========
    visualize_parser = subparsers.add_parser(
        "visualize",
        help="生成交互式 HTML 甘特图",
        description="读取分析结果，生成可交互的 HTML 甘特图页面。",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例：
  python -m src.cli.main visualize
  python -m src.cli.main visualize --output gantt.html
        """,
        parents=[parent_parser],
    )
    visualize_parser.add_argument(
        "--output",
        type=str,
        default="gantt.html",
        help="HTML 甘特图输出路径（默认: gantt.html）",
    )
    visualize_parser.add_argument(
        "--results-file",
        type=str,
        default=None,
        help="分析结果 JSON 文件路径（默认: output/analysis_results.json）",
    )

    return parser


def parse_args(args: Optional[list] = None) -> argparse.Namespace:
    """解析命令行参数

    Args:
        args: 要解析的参数列表，默认为 sys.argv

    Returns:
        解析后的命名空间对象
    """
    parser = create_parser()
    return parser.parse_args(args)


def validate_args(namespace: argparse.Namespace) -> bool:
    """验证命令行参数的合法性

    Args:
        namespace: 解析后的命名空间对象

    Returns:
        参数是否合法
    """
    # 验证 --data-dir 路径存在（仅 analyze 命令）
    if hasattr(namespace, 'command') and namespace.command == 'analyze':
        data_dir = Path(namespace.data_dir)
        if not data_dir.exists():
            print(f"错误: 数据目录不存在: {data_dir}", file=sys.stderr)
            return False

    # 验证 --threshold-config 路径存在
    if hasattr(namespace, 'threshold_config'):
        threshold_path = Path(namespace.threshold_config)
        if not threshold_path.exists():
            print(f"错误: 阈值配置文件不存在: {threshold_path}", file=sys.stderr)
            return False

    # 验证日期格式（query 命令）
    if hasattr(namespace, 'command') and namespace.command == 'query':
        from datetime import datetime
        if namespace.start_date:
            try:
                datetime.strptime(namespace.start_date, "%Y-%m-%d")
            except ValueError:
                print(f"错误: 起始日期格式不正确，请使用 YYYY-MM-DD 格式", file=sys.stderr)
                return False
        if namespace.end_date:
            try:
                datetime.strptime(namespace.end_date, "%Y-%m-%d")
            except ValueError:
                print(f"错误: 结束日期格式不正确，请使用 YYYY-MM-DD 格式", file=sys.stderr)
                return False
        # 检查日期范围逻辑
        if namespace.start_date and namespace.end_date:
            start = datetime.strptime(namespace.start_date, "%Y-%m-%d")
            end = datetime.strptime(namespace.end_date, "%Y-%m-%d")
            if start > end:
                print(f"错误: 起始日期不能晚于结束日期", file=sys.stderr)
                return False

    return True


if __name__ == "__main__":
    args = parse_args()
    if validate_args(args):
        print(f"命令: {args.command}")
        print(f"数据目录: {args.data_dir}")
        print(f"阈值配置: {args.threshold_config}")
        print(f"详细日志: {args.verbose}")
