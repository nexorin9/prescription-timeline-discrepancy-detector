"""处方流转分析主流水线

执行完整分析流程：加载数据 → 跨系统匹配 → 延迟分析 → 结果保存与可视化。
"""
import json
import logging
import os
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Dict, Any

from src.loaders import DataLoaderFactory
from src.matching.engine import PrescriptionMatcher
from src.analysis.delay_analyzer import DelayAnalyzer
from src.config.thresholds import DelayThresholdConfig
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


class PrescriptionTimelineAnalyzer:
    """处方流转时间线分析主流水线

    串联五系统数据加载、处方匹配、延迟分析、结果导出四个核心模块，
    提供一键式完整分析流程。
    """

    def __init__(
        self,
        data_dir: str = "data",
        threshold_config_path: Optional[str] = None,
        output_dir: str = "output",
    ):
        """初始化分析流水线

        Args:
            data_dir: 五系统 CSV 数据文件所在目录
            threshold_config_path: 延迟阈值 YAML 配置文件路径
            output_dir: 分析结果输出目录
        """
        self.data_dir = data_dir
        self.threshold_config_path = threshold_config_path
        self.output_dir = output_dir

        # 各阶段结果
        self._cpoe_records: List = []
        self._pharmacy_records: List = []
        self._pivas_records: List = []
        self._nursing_records: List = []
        self._billing_records: List = []
        self._matched_prescriptions: List[MatchedPrescription] = []
        self._discrepancy_results: List[DiscrepancyResult] = []

    def run(
        self,
        data_dir: Optional[str] = None,
        output_dir: Optional[str] = None,
        threshold_config_path: Optional[str] = None,
        generate_json: bool = True,
        generate_excel: bool = True,
        generate_html: bool = True,
    ) -> Dict[str, Any]:
        """执行完整分析流水线

        依次执行：数据加载 → 处方匹配 → 延迟分析 → 保存结果 → 生成导出文件。

        Args:
            data_dir: 数据文件目录（覆盖构造时设置）
            output_dir: 输出目录（覆盖构造时设置）
            threshold_config_path: 阈值配置文件路径（覆盖构造时设置）
            generate_json: 是否生成 JSON 结果文件
            generate_excel: 是否生成 Excel 报告
            generate_html: 是否生成 HTML 甘特图

        Returns:
            分析结果摘要字典
        """
        # 确定路径
        data_dir = data_dir or self.data_dir
        output_dir = output_dir or self.output_dir
        threshold_config_path = threshold_config_path or self.threshold_config_path

        # 确保输出目录存在
        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)

        # ========== 阶段 1: 数据加载 ==========
        logger.info("=" * 50)
        logger.info("阶段 1/4: 加载五系统数据...")
        print("[1/4] 加载五系统数据...")

        loader_factory = DataLoaderFactory(data_dir=data_dir)
        (
            self._cpoe_records,
            self._pharmacy_records,
            self._pivas_records,
            self._nursing_records,
            self._billing_records,
        ) = loader_factory.load_all_systems()

        print(
            f"  → CPOE={len(self._cpoe_records)}, "
            f"药房审方={len(self._pharmacy_records)}, "
            f"PIVAS={len(self._pivas_records)}, "
            f"护理={len(self._nursing_records)}, "
            f"计费={len(self._billing_records)}"
        )
        logger.info("数据加载完成")

        # ========== 阶段 2: 处方匹配 ==========
        logger.info("=" * 50)
        logger.info("阶段 2/4: 跨系统处方匹配...")
        print("[2/4] 跨系统处方匹配...")

        matcher = PrescriptionMatcher()
        self._matched_prescriptions = matcher.match_across_systems(
            cpoe_records=self._cpoe_records,
            pharmacy_records=self._pharmacy_records,
            pivas_records=self._pivas_records,
            nursing_records=self._nursing_records,
            billing_records=self._billing_records,
        )

        match_summary = matcher.get_match_summary(self._matched_prescriptions)
        print(
            f"  → 匹配完成: 共 {len(self._matched_prescriptions)} 条处方\n"
            f"    药房匹配率: {match_summary['pharmacy_match_rate']:.1f}%\n"
            f"    PIVAS匹配率: {match_summary['pivas_match_rate']:.1f}%\n"
            f"    护理匹配率: {match_summary['nursing_match_rate']:.1f}%\n"
            f"    计费匹配率: {match_summary['billing_match_rate']:.1f}%"
        )
        logger.info(f"处方匹配完成: {len(self._matched_prescriptions)} 条")

        # ========== 阶段 3: 延迟分析 ==========
        logger.info("=" * 50)
        logger.info("阶段 3/4: 延迟分析与差异检测...")
        print("[3/4] 延迟分析与差异检测...")

        threshold_config = DelayThresholdConfig(threshold_config_path)
        analyzer = DelayAnalyzer(threshold_config=threshold_config)
        self._discrepancy_results = analyzer.analyze(self._matched_prescriptions)

        analysis_summary = analyzer.get_analysis_summary(self._discrepancy_results)
        print(
            f"  → 检测到 {len(self._discrepancy_results)} 个差异:\n"
            f"    按类型: {analysis_summary['by_type']}\n"
            f"    按严重程度: {analysis_summary['by_severity']}\n"
            f"    按节点对: {analysis_summary['by_node_pair']}"
        )
        logger.info(f"延迟分析完成: 检测到 {len(self._discrepancy_results)} 个差异")

        # ========== 阶段 4: 保存结果与生成导出 ==========
        logger.info("=" * 50)
        logger.info("阶段 4/4: 保存结果与生成导出文件...")
        print("[4/4] 保存结果与生成导出文件...")

        # 保存 JSON 结果
        if generate_json:
            json_path = output_path / "analysis_results.json"
            self._save_results_json(json_path)
            print(f"  → JSON 结果已保存: {json_path}")

            matched_json_path = output_path / "matched_prescriptions.json"
            self._save_matched_json(matched_json_path)
            print(f"  → 匹配处方已保存: {matched_json_path}")

        # 生成 HTML 甘特图
        if generate_html:
            html_path = output_path / "timeline_gantt.html"
            generate_gantt_html(
                matched_prescriptions=self._matched_prescriptions,
                discrepancy_results=self._discrepancy_results,
                output_path=str(html_path),
                title="处方流转时间线甘特图",
            )
            print(f"  → HTML 甘特图已生成: {html_path}")

        # 生成 Excel 报告
        if generate_excel:
            excel_path = output_path / "analysis_report.xlsx"
            export_to_excel(
                results=self._discrepancy_results,
                matched_prescriptions=self._matched_prescriptions,
                output_path=str(excel_path),
            )
            print(f"  → Excel 报告已生成: {excel_path}")

        # ========== 完成摘要 ==========
        logger.info("=" * 50)
        print("\n" + "=" * 50)
        print(f"分析完成！输出目录: {output_path}")
        print(f"  - 分析处方数: {len(self._matched_prescriptions)}")
        print(f"  - 检测到差异: {len(self._discrepancy_results)}")
        print(
            f"    严重(CRITICAL): {analysis_summary['by_severity'].get('CRITICAL', 0) if isinstance(analysis_summary['by_severity'], dict) else analysis_summary['by_severity'].get('严重', 0)}"
        )
        print(
            f"    警告(WARNING): {analysis_summary['by_severity'].get('WARNING', 0) if isinstance(analysis_summary['by_severity'], dict) else analysis_summary['by_severity'].get('警告', 0)}"
        )
        print(
            f"    提示(INFO): {analysis_summary['by_severity'].get('INFO', 0) if isinstance(analysis_summary['by_severity'], dict) else analysis_summary['by_severity'].get('提示', 0)}"
        )
        print("=" * 50)

        return {
            "output_dir": str(output_path),
            "total_prescriptions": len(self._matched_prescriptions),
            "total_discrepancies": len(self._discrepancy_results),
            "discrepancy_summary": analysis_summary,
            "match_summary": match_summary,
            "files": {
                "json": str(json_path) if generate_json else None,
                "html": str(html_path) if generate_html else None,
                "excel": str(excel_path) if generate_excel else None,
            },
        }

    def _save_results_json(self, output_path: Path) -> None:
        """保存差异分析结果到 JSON 文件"""
        results_data = []
        for r in self._discrepancy_results:
            # 提取关联处方的时间戳和科室信息
            timestamp = None
            dept = None
            patient_name = None
            if r.matched_prescription:
                # 优先从护理记录取时间和科室
                if r.matched_prescription.nursing:
                    timestamp = r.matched_prescription.nursing.timestamp
                    dept = r.matched_prescription.nursing.dept
                    patient_name = r.matched_prescription.nursing.patient_name
                elif r.matched_prescription.cpoe:
                    timestamp = r.matched_prescription.cpoe.timestamp
                    dept = r.matched_prescription.cpoe.dept

            results_data.append({
                "prescription_key": r.prescription_key,
                "node_a": r.node_a.value,
                "node_b": r.node_b.value,
                "delay_minutes": r.delay_minutes,
                "discrepancy_type": r.discrepancy_type.value,
                "severity": r.severity.value,
                "timestamp": timestamp.strftime("%Y-%m-%d %H:%M:%S") if timestamp else None,
                "dept": dept or "",
                "patient_name": patient_name or "",
            })

        output_data = {
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "total_count": len(results_data),
            "results": results_data,
        }

        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(output_data, f, ensure_ascii=False, indent=2)

    def _save_matched_json(self, output_path: Path) -> None:
        """保存匹配处方列表到 JSON 文件"""
        matched_data = []
        for mp in self._matched_prescriptions:
            item = {
                "patient_id": mp.patient_id,
                "drug_name": mp.drug_name,
                "dosage": mp.dosage,
                "frequency": mp.frequency,
            }
            matched_data.append(item)

        output_data = {
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "total_count": len(matched_data),
            "matched_prescriptions": matched_data,
        }

        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(output_data, f, ensure_ascii=False, indent=2)

    @property
    def matched_prescriptions(self) -> List[MatchedPrescription]:
        """获取匹配处方列表"""
        return self._matched_prescriptions

    @property
    def discrepancy_results(self) -> List[DiscrepancyResult]:
        """获取差异检测结果列表"""
        return self._discrepancy_results
