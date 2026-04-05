"""CLI 主入口模块

当直接运行 python -m src.cli.main 时调用此入口点。
"""
import logging
import sys
from pathlib import Path

# 添加项目根目录到 path
project_root = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(project_root))

from src.cli.parser import create_parser, validate_args
from src.pipeline.analyzer import PrescriptionTimelineAnalyzer


def setup_logging(verbose: bool = False) -> None:
    """配置日志输出

    Args:
        verbose: 是否启用 DEBUG 级别详细日志
    """
    log_level = logging.DEBUG if verbose else logging.INFO
    log_format = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"

    # 配置根日志记录器
    logging.basicConfig(
        level=log_level,
        format=log_format,
        handlers=[
            logging.StreamHandler(sys.stdout),
        ],
    )

    # 设置第三方库日志级别为 WARNING，减少噪音
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    logging.getLogger("openpyxl").setLevel(logging.WARNING)


def handle_analyze(args) -> int:
    """处理 analyze 子命令

    Args:
        args: 解析后的命令行参数

    Returns:
        0 表示成功，非0 表示错误
    """
    try:
        # 创建分析流水线并执行
        analyzer = PrescriptionTimelineAnalyzer(
            data_dir=args.data_dir,
            threshold_config_path=args.threshold_config,
            output_dir=args.output_dir,
        )

        result = analyzer.run(
            data_dir=args.data_dir,
            output_dir=args.output_dir,
            threshold_config_path=args.threshold_config,
            generate_json=True,
            generate_excel=True,
            generate_html=True,
        )

        # 如果指定了单独的 JSON 输出路径，复制一份
        if args.output_json:
            import shutil
            json_path = Path(args.output_dir) / "analysis_results.json"
            if json_path.exists():
                shutil.copy(json_path, args.output_json)

        return 0

    except FileNotFoundError as e:
        print(f"错误: 找不到必要的文件 - {e}", file=sys.stderr)
        return 1
    except Exception as e:
        print(f"错误: 分析失败 - {e}", file=sys.stderr)
        logging.exception("分析流水线异常")
        return 1


def main() -> int:
    """CLI 主入口函数

    Returns:
        退出码：0 成功，非0 失败
    """
    parser = create_parser()
    args = parser.parse_args()

    # 验证参数
    if not validate_args(args):
        return 1

    # 配置日志
    setup_logging(verbose=args.verbose)

    # 处理各子命令
    command = args.command

    if command == "analyze":
        return handle_analyze(args)
    elif command == "query":
        from src.cli.query_handler import handle_query
        return handle_query(args)
    elif command == "export":
        from src.cli.export_handler import handle_export
        return handle_export(args)
    elif command == "visualize":
        from src.cli.export_handler import ExportHandler
        try:
            results_file = args.results_file or "output/analysis_results.json"
            handler = ExportHandler(results_file)
            handler.load_results()
            handler.load_matched_prescriptions()

            output_path = args.output
            handler.export_html(output_path)
            print(f"甘特图已生成: {output_path}")
            return 0
        except FileNotFoundError as e:
            print(f"错误: {e}", file=sys.stderr)
            return 1
        except Exception as e:
            print(f"错误: 生成失败 - {e}", file=sys.stderr)
            return 1
    else:
        parser.print_help()
        return 1


if __name__ == "__main__":
    sys.exit(main())
