"""CLI 查询命令处理器

从 analysis_results.json 加载分析结果，按条件过滤并美化打印输出。
"""
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Dict, Any

from src.models import DiscrepancyResult, SystemSource, DiscrepancyType, Severity

logger = logging.getLogger(__name__)

# 默认结果文件路径
DEFAULT_RESULTS_FILE = "output/analysis_results.json"

# 严重程度排序（用于 min-severity 过滤）
SEVERITY_ORDER = ["INFO", "WARNING", "CRITICAL"]


class QueryHandler:
    """查询命令处理器

    加载已有的分析结果 JSON，按条件过滤并美化输出。
    """

    def __init__(self, results_file: Optional[str] = None):
        """初始化查询处理器

        Args:
            results_file: 分析结果 JSON 文件路径
        """
        self.results_file = results_file or DEFAULT_RESULTS_FILE
        self._results: List[DiscrepancyResult] = []
        self._raw_data: List[Dict[str, Any]] = []

    def load_results(self) -> List[DiscrepancyResult]:
        """加载分析结果

        Returns:
            差异检测结果列表

        Raises:
            FileNotFoundError: 结果文件不存在
            json.JSONDecodeError: JSON 解析失败
        """
        results_path = Path(self.results_file)

        if not results_path.exists():
            raise FileNotFoundError(
                f"分析结果文件不存在: {results_path}\n"
                f"请先运行 analyze 命令生成分析结果。"
            )

        with open(results_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        # 支持多种 JSON 格式
        if isinstance(data, dict):
            if "results" in data:
                # 新格式: {"results": [...]}
                self._raw_data = data["results"]
            elif "discrepancies" in data:
                # 旧格式: {"discrepancies": [...]}
                self._raw_data = data["discrepancies"]
            else:
                # 可能是直接的数组
                self._raw_data = data
        elif isinstance(data, list):
            self._raw_data = data
        else:
            raise ValueError(f"不支持的 JSON 格式: {type(data)}")

        self._results = self._deserialize_results(self._raw_data)
        logger.info(f"成功加载 {len(self._results)} 条分析结果")
        return self._results

    def _deserialize_results(
        self, raw_data: List[Dict[str, Any]]
    ) -> List[DiscrepancyResult]:
        """反序列化结果

        Args:
            raw_data: 原始 JSON 数据

        Returns:
            DiscrepancyResult 对象列表
        """
        results = []
        for item in raw_data:
            try:
                # 处理枚举值的转换
                node_a = SystemSource(int(item.get("node_a", 0)))
                node_b = SystemSource(int(item.get("node_b", 0)))
                discrepancy_type = DiscrepancyType(int(item.get("discrepancy_type", 0)))
                severity = Severity(int(item.get("severity", 0)))

                # 处理时间戳
                timestamp_str = item.get("timestamp") or item.get("detected_at")
                if timestamp_str:
                    if isinstance(timestamp_str, str):
                        # 尝试多种时间格式
                        for fmt in ["%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"]:
                            try:
                                timestamp = datetime.strptime(timestamp_str, fmt)
                                break
                            except ValueError:
                                continue
                        else:
                            timestamp = datetime.now()
                    else:
                        timestamp = timestamp_str
                else:
                    timestamp = datetime.now()

                result = DiscrepancyResult(
                    prescription_key=item.get("prescription_key", ""),
                    node_a=node_a,
                    node_b=node_b,
                    delay_minutes=float(item.get("delay_minutes", 0)),
                    discrepancy_type=discrepancy_type,
                    severity=severity,
                    matched_prescription=None,  # 查询结果中不包含完整匹配对象
                )
                # 将原始数据中的扩展字段存储到 extra
                result.extra["timestamp"] = timestamp
                result.extra["dept"] = item.get("dept", "")
                result.extra["patient_name"] = item.get("patient_name", "")
                results.append(result)
            except (ValueError, TypeError) as e:
                logger.warning(f"跳过无法解析的结果项: {item}, 错误: {e}")
                continue

        return results

    def filter_results(
        self,
        patient_id: Optional[str] = None,
        drug_name: Optional[str] = None,
        dept: Optional[str] = None,
        min_severity: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> List[DiscrepancyResult]:
        """过滤分析结果

        Args:
            patient_id: 患者ID（精确匹配）
            drug_name: 药品名称（模糊匹配）
            dept: 科室（精确匹配）
            min_severity: 最低严重程度（CRITICAL > WARNING > INFO）
            start_date: 起始日期
            end_date: 结束日期

        Returns:
            过滤后的结果列表
        """
        filtered = self._results

        # 按患者ID过滤（精确匹配）
        if patient_id:
            filtered = [
                r for r in filtered
                if r.prescription_key.startswith(patient_id + "|")
            ]

        # 按药品名称过滤（模糊匹配，包含关系）
        if drug_name:
            drug_name_lower = drug_name.lower()
            filtered = [
                r for r in filtered
                if drug_name_lower in r.prescription_key.lower()
            ]

        # 按科室过滤（精确匹配）
        if dept:
            filtered = [r for r in filtered if r.extra.get("dept", "") == dept]

        # 按最低严重程度过滤
        if min_severity:
            try:
                min_severity_idx = SEVERITY_ORDER.index(min_severity.upper())
                filtered = [
                    r for r in filtered
                    if SEVERITY_ORDER.index(r.severity.name) >= min_severity_idx
                ]
            except ValueError:
                logger.warning(f"无效的严重程度: {min_severity}")

        # 按日期范围过滤
        if start_date:
            filtered = [
                r for r in filtered
                if r.extra.get("timestamp") and r.extra["timestamp"] >= start_date
            ]

        if end_date:
            filtered = [
                r for r in filtered
                if r.extra.get("timestamp") and r.extra["timestamp"] <= end_date
            ]

        logger.info(f"过滤条件: patient_id={patient_id}, drug_name={drug_name}, "
                    f"dept={dept}, min_severity={min_severity}, "
                    f"start_date={start_date}, end_date={end_date}")
        logger.info(f"过滤后结果数量: {len(filtered)}")

        return filtered

    def format_output(
        self,
        results: List[DiscrepancyResult],
        show_details: bool = False,
    ) -> str:
        """格式化输出

        Args:
            results: 差异检测结果列表
            show_details: 是否显示详细信息

        Returns:
            格式化的字符串输出
        """
        if not results:
            return self._format_no_results()

        output_lines = []
        output_lines.append(self._format_header(len(results)))
        output_lines.append(self._format_summary(results))

        if show_details:
            output_lines.append(self._format_detail_table(results))
        else:
            output_lines.append(self._format_table(results))

        return "\n".join(output_lines)

    def _format_no_results(self) -> str:
        """格式化无结果输出"""
        return """
╔════════════════════════════════════════════════════════════════╗
║                     查询结果：无匹配记录                         ║
╠════════════════════════════════════════════════════════════════╣
║  未找到符合条件的差异记录。                                      ║
║  可能的原因：                                                    ║
║    - 分析结果文件尚未生成（请先运行 analyze 命令）                ║
║    - 过滤条件过于严格                                           ║
║    - 当前时间范围内无差异记录                                    ║
╚════════════════════════════════════════════════════════════════╝
"""

    def _format_header(self, count: int) -> str:
        """格式化表头"""
        return f"""
╔════════════════════════════════════════════════════════════════╗
║                 处方流转差异查询结果                             ║
║                 共找到 {count} 条匹配记录                         ║
╚════════════════════════════════════════════════════════════════╝
"""

    def _format_summary(self, results: List[DiscrepancyResult]) -> str:
        """格式化统计摘要"""
        # 按严重程度统计
        severity_counts = {"CRITICAL": 0, "WARNING": 0, "INFO": 0}
        # 按类型统计
        type_counts = {
            "EXCESSIVE_DELAY": 0,
            "MISSING_NODE": 0,
            "STATUS_MISMATCH": 0,
            "REVERSE_ORDER": 0,
        }
        # 按节点对统计
        node_pair_counts: Dict[str, int] = {}

        for r in results:
            severity_counts[r.severity.name] = severity_counts.get(r.severity.name, 0) + 1
            type_counts[r.discrepancy_type.name] = type_counts.get(r.discrepancy_type.name, 0) + 1

            node_a_name = SystemSource(r.node_a).name
            node_b_name = SystemSource(r.node_b).name
            node_pair = f"{node_a_name} → {node_b_name}"
            node_pair_counts[node_pair] = node_pair_counts.get(node_pair, 0) + 1

        summary_lines = [
            "【统计摘要】",
            f"  按严重程度: CRITICAL={severity_counts['CRITICAL']} "
            f"WARNING={severity_counts['WARNING']} INFO={severity_counts['INFO']}",
            f"  按类型: EXCESSIVE_DELAY={type_counts['EXCESSIVE_DELAY']} "
            f"MISSING_NODE={type_counts['MISSING_NODE']} "
            f"STATUS_MISMATCH={type_counts['STATUS_MISMATCH']} "
            f"REVERSE_ORDER={type_counts['REVERSE_ORDER']}",
            "",
            "  按节点对统计:",
        ]

        for node_pair, count in sorted(node_pair_counts.items(), key=lambda x: -x[1]):
            summary_lines.append(f"    {node_pair}: {count}")

        summary_lines.append("")

        return "\n".join(summary_lines)

    def _format_table(self, results: List[DiscrepancyResult]) -> str:
        """格式化表格输出（简洁版）"""
        # 表头
        header = (
            f"{'严重程度':<10} {'类型':<20} {'节点对':<30} "
            f"{'延迟(分钟)':<12} {'处方ID':<30}"
        )
        separator = "─" * 110

        lines = [header, separator]

        for r in results:
            node_a_name = SystemSource(r.node_a).name
            node_b_name = SystemSource(r.node_b).name
            node_pair = f"{node_a_name} → {node_b_name}"
            type_name = DiscrepancyType(r.discrepancy_type).name

            # 严重程度着色标记
            severity_display = r.severity.name
            if r.severity == Severity.CRITICAL:
                severity_display = f"[CRITICAL]"
            elif r.severity == Severity.WARNING:
                severity_display = f"[WARNING]"
            else:
                severity_display = f"[INFO]"

            # 截断过长的处方ID
            prescription_key = r.prescription_key
            if len(prescription_key) > 30:
                prescription_key = prescription_key[:27] + "..."

            line = (
                f"{severity_display:<10} {type_name:<20} {node_pair:<30} "
                f"{r.delay_minutes:<12.1f} {prescription_key:<30}"
            )
            lines.append(line)

        lines.append("")
        lines.append("提示: 使用 --verbose 查看完整处方ID")

        return "\n".join(lines)

    def _format_detail_table(self, results: List[DiscrepancyResult]) -> str:
        """格式化详细表格输出"""
        # 表头
        header = (
            f"{'严重程度':<12} {'类型':<22} {'节点对':<32} "
            f"{'延迟(分钟)':<14} {'科室':<15} {'处方完整ID'}"
        )
        separator = "─" * 130

        lines = ["【详细记录】", header, separator]

        for r in results:
            node_a_name = SystemSource(r.node_a).name
            node_b_name = SystemSource(r.node_b).name
            node_pair = f"{node_a_name} → {node_b_name}"
            type_name = DiscrepancyType(r.discrepancy_type).name

            severity_display = r.severity.name
            if r.severity == Severity.CRITICAL:
                severity_display = f"[CRITICAL]"
            elif r.severity == Severity.WARNING:
                severity_display = f"[WARNING]"
            else:
                severity_display = f"[INFO]"

            dept = r.extra.get("dept", "-")
            if len(dept) > 12:
                dept = dept[:9] + "..."

            timestamp = r.extra.get("timestamp")
            time_str = timestamp.strftime("%m-%d %H:%M") if timestamp else "-"

            prescription_key = r.prescription_key

            line = (
                f"{severity_display:<12} {type_name:<22} {node_pair:<32} "
                f"{r.delay_minutes:<14.1f} {dept:<15} [{time_str}] {prescription_key}"
            )
            lines.append(line)

        lines.append("")

        return "\n".join(lines)


def handle_query(args) -> int:
    """处理 query 命令

    Args:
        args: 解析后的命令行参数

    Returns:
        0 表示成功，非0 表示错误
    """
    try:
        # 确定结果文件路径
        results_file = args.results_file
        if not results_file:
            # 默认路径：output/analysis_results.json
            results_file = "output/analysis_results.json"

        # 解析日期参数
        start_date = None
        end_date = None
        if args.start_date:
            start_date = datetime.strptime(args.start_date, "%Y-%m-%d")
        if args.end_date:
            end_date = datetime.strptime(args.end_date, "%Y-%m-%d")
            # 设置为当天结束
            end_date = end_date.replace(hour=23, minute=59, second=59)

        # 创建查询处理器并加载结果
        handler = QueryHandler(results_file)
        handler.load_results()

        # 过滤结果
        filtered = handler.filter_results(
            patient_id=args.patient_id,
            drug_name=args.drug_name,
            dept=args.dept,
            min_severity=args.min_severity,
            start_date=start_date,
            end_date=end_date,
        )

        # 输出结果
        output = handler.format_output(filtered, show_details=args.verbose)
        print(output)

        return 0

    except FileNotFoundError as e:
        print(f"错误: {e}", file=None)
        return 1
    except json.JSONDecodeError as e:
        print(f"错误: JSON 解析失败 - {e}", file=None)
        return 1
    except Exception as e:
        print(f"错误: {e}", file=None)
        logger.exception("查询处理失败")
        return 1