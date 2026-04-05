"""CLI 导出命令处理器

将分析结果导出为 JSON、CSV、Excel 或 HTML 格式。
"""
import csv
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Dict, Any

from src.models import (
    DiscrepancyResult,
    MatchedPrescription,
    SystemSource,
    DiscrepancyType,
    Severity,
)
from src.exporters.excel_exporter import export_to_excel
from src.visualization.gantt_chart import generate_gantt_html

logger = logging.getLogger(__name__)

# 默认结果文件路径
DEFAULT_RESULTS_FILE = "output/analysis_results.json"
DEFAULT_MATCHED_FILE = "output/matched_prescriptions.json"


class ExportHandler:
    """导出命令处理器

    支持多种格式导出：JSON、CSV、Excel、HTML。
    """

    def __init__(self, results_file: Optional[str] = None):
        """初始化导出处理器

        Args:
            results_file: 分析结果 JSON 文件路径
        """
        self.results_file = results_file or DEFAULT_RESULTS_FILE
        self._results: List[DiscrepancyResult] = []
        self._matched_prescriptions: List[MatchedPrescription] = []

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
                raw_data = data["results"]
            elif "discrepancies" in data:
                raw_data = data["discrepancies"]
            else:
                raw_data = data
        elif isinstance(data, list):
            raw_data = data
        else:
            raise ValueError(f"不支持的 JSON 格式: {type(data)}")

        self._results = self._deserialize_results(raw_data)
        logger.info(f"成功加载 {len(self._results)} 条分析结果")
        return self._results

    def load_matched_prescriptions(self) -> List[MatchedPrescription]:
        """加载匹配的处方列表

        Returns:
            匹配的处方列表

        Raises:
            FileNotFoundError: 匹配处方文件不存在
        """
        # 尝试从结果文件同目录加载 matched_prescriptions.json
        results_path = Path(self.results_file)
        matched_path = results_path.parent / "matched_prescriptions.json"

        if not matched_path.exists():
            raise FileNotFoundError(
                f"匹配的处方文件不存在: {matched_path}\n"
                f"请先运行 analyze 命令生成分析结果。"
            )

        with open(matched_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        if isinstance(data, dict) and "matched_prescriptions" in data:
            raw_data = data["matched_prescriptions"]
        elif isinstance(data, list):
            raw_data = data
        else:
            raise ValueError(f"不支持的 JSON 格式: {type(data)}")

        self._matched_prescriptions = self._deserialize_matched_prescriptions(raw_data)
        logger.info(f"成功加载 {len(self._matched_prescriptions)} 条匹配处方")
        return self._matched_prescriptions

    def _deserialize_results(
        self, raw_data: List[Dict[str, Any]]
    ) -> List[DiscrepancyResult]:
        """反序列化差异检测结果"""
        results = []
        for item in raw_data:
            try:
                node_a = SystemSource(int(item.get("node_a", 0)))
                node_b = SystemSource(int(item.get("node_b", 0)))
                discrepancy_type = DiscrepancyType(int(item.get("discrepancy_type", 0)))
                severity = Severity(int(item.get("severity", 0)))

                timestamp_str = item.get("timestamp") or item.get("detected_at")
                if timestamp_str:
                    if isinstance(timestamp_str, str):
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
                    matched_prescription=None,
                )
                result.extra["timestamp"] = timestamp
                result.extra["dept"] = item.get("dept", "")
                result.extra["patient_name"] = item.get("patient_name", "")
                results.append(result)
            except (ValueError, TypeError) as e:
                logger.warning(f"跳过无法解析的结果项: {item}, 错误: {e}")
                continue

        return results

    def _deserialize_matched_prescriptions(
        self, raw_data: List[Dict[str, Any]]
    ) -> List[MatchedPrescription]:
        """反序列化匹配的处方"""
        matched = []
        for item in raw_data:
            try:
                mp = MatchedPrescription(
                    patient_id=item.get("patient_id", ""),
                    drug_name=item.get("drug_name", ""),
                    dosage=item.get("dosage", ""),
                    frequency=item.get("frequency", ""),
                )
                matched.append(mp)
            except (ValueError, TypeError) as e:
                logger.warning(f"跳过无法解析的匹配处方: {item}, 错误: {e}")
                continue

        return matched

    def export_json(self, output_path: str) -> None:
        """导出为 JSON 格式

        Args:
            output_path: 输出文件路径
        """
        output_data = {
            "export_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "total_count": len(self._results),
            "results": [
                {
                    "prescription_key": r.prescription_key,
                    "node_a": r.node_a.value,
                    "node_b": r.node_b.value,
                    "delay_minutes": r.delay_minutes,
                    "discrepancy_type": r.discrepancy_type.value,
                    "severity": r.severity.value,
                    "timestamp": r.extra.get("timestamp").strftime("%Y-%m-%d %H:%M:%S") if r.extra.get("timestamp") else None,
                    "dept": r.extra.get("dept", ""),
                    "patient_name": r.extra.get("patient_name", ""),
                }
                for r in self._results
            ],
        }

        output_file = Path(output_path)
        output_file.parent.mkdir(parents=True, exist_ok=True)

        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(output_data, f, ensure_ascii=False, indent=2)

        logger.info(f"JSON 导出完成: {output_path}")

    def export_csv(self, output_path: str) -> None:
        """导出为 CSV 格式

        Args:
            output_path: 输出文件路径
        """
        output_file = Path(output_path)
        output_file.parent.mkdir(parents=True, exist_ok=True)

        with open(output_file, "w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f)

            # 写入表头
            writer.writerow([
                "处方标识",
                "患者ID",
                "药品名称",
                "节点A",
                "节点B",
                "延迟(分钟)",
                "差异类型",
                "严重程度",
                "科室",
                "时间",
            ])

            # 写入数据
            for r in self._results:
                # 从 prescription_key 提取患者ID和药品信息
                parts = r.prescription_key.split("|")
                patient_id = parts[0] if len(parts) > 0 else ""
                drug_name = parts[1] if len(parts) > 1 else ""

                writer.writerow([
                    r.prescription_key,
                    patient_id,
                    drug_name,
                    _system_source_str(r.node_a),
                    _system_source_str(r.node_b),
                    f"{r.delay_minutes:.1f}" if r.delay_minutes >= 0 else "N/A",
                    _discrepancy_type_str(r.discrepancy_type),
                    _severity_str(r.severity),
                    r.extra.get("dept", ""),
                    r.extra.get("timestamp").strftime("%Y-%m-%d %H:%M:%S") if r.extra.get("timestamp") else "",
                ])

        logger.info(f"CSV 导出完成: {output_path}")

    def export_excel(self, output_path: str) -> None:
        """导出为 Excel 格式

        Args:
            output_path: 输出文件路径
        """
        output_file = Path(output_path)
        output_file.parent.mkdir(parents=True, exist_ok=True)

        # 导出 Excel（需要 matched_prescriptions）
        export_to_excel(
            results=self._results,
            matched_prescriptions=self._matched_prescriptions,
            output_path=str(output_file),
        )

        logger.info(f"Excel 导出完成: {output_path}")

    def export_html(self, output_path: str) -> None:
        """导出为 HTML 甘特图

        Args:
            output_path: 输出文件路径
        """
        output_file = Path(output_path)
        output_file.parent.mkdir(parents=True, exist_ok=True)

        # 生成 HTML 甘特图
        generate_gantt_html(
            matched_prescriptions=self._matched_prescriptions,
            discrepancy_results=self._results,
            output_path=str(output_file),
            title="处方流转时间线甘特图",
        )

        logger.info(f"HTML 甘特图导出完成: {output_path}")


def _system_source_str(source: SystemSource) -> str:
    """获取系统来源字符串"""
    source_map = {
        SystemSource.CPOE: "CPOE",
        SystemSource.PHARMACY: "药房审方",
        SystemSource.PIVAS: "PIVAS",
        SystemSource.NURSING: "护理执行",
        SystemSource.BILLING: "计费",
    }
    return source_map.get(source, "未知")


def _discrepancy_type_str(discrepancy_type: DiscrepancyType) -> str:
    """获取差异类型字符串"""
    type_map = {
        DiscrepancyType.MISSING_NODE: "节点缺失",
        DiscrepancyType.EXCESSIVE_DELAY: "过度延迟",
        DiscrepancyType.STATUS_MISMATCH: "状态矛盾",
        DiscrepancyType.REVERSE_ORDER: "时间倒流",
    }
    return type_map.get(discrepancy_type, "未知")


def _severity_str(severity: Severity) -> str:
    """获取严重程度字符串"""
    severity_map = {
        Severity.INFO: "信息",
        Severity.WARNING: "警告",
        Severity.CRITICAL: "严重",
    }
    return severity_map.get(severity, "未知")


def handle_export(args) -> int:
    """处理 export 命令

    Args:
        args: 解析后的命令行参数

    Returns:
        0 表示成功，非0 表示错误
    """
    try:
        # 确定结果文件路径
        results_file = args.results_file
        if not results_file:
            results_file = DEFAULT_RESULTS_FILE

        # 创建导出处理器并加载结果
        handler = ExportHandler(results_file)
        handler.load_results()

        # 对于 excel 和 html 格式，需要加载匹配的处方数据
        export_format = args.format.lower()
        if export_format in ("excel", "html"):
            try:
                handler.load_matched_prescriptions()
            except FileNotFoundError as e:
                print(f"错误: {e}", file=None)
                return 1

        # 根据格式导出
        output_path = args.output

        if export_format == "json":
            handler.export_json(output_path)
        elif export_format == "csv":
            handler.export_csv(output_path)
        elif export_format == "excel":
            handler.export_excel(output_path)
        elif export_format == "html":
            handler.export_html(output_path)
        else:
            print(f"错误: 不支持的导出格式: {export_format}", file=None)
            return 1

        print(f"导出成功: {output_path}")
        return 0

    except FileNotFoundError as e:
        print(f"错误: {e}", file=None)
        return 1
    except json.JSONDecodeError as e:
        print(f"错误: JSON 解析失败 - {e}", file=None)
        return 1
    except Exception as e:
        print(f"错误: 导出失败 - {e}", file=None)
        logger.exception("导出处理失败")
        return 1