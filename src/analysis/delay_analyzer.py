"""延迟分析与差异检测引擎"""
import logging
from dataclasses import dataclass
from datetime import datetime
from typing import List, Optional, Tuple, Dict

from src.models import (
    PrescriptionRecord,
    MatchedPrescription,
    DiscrepancyResult,
    DiscrepancyType,
    Severity,
    SystemSource,
)
from src.config.thresholds import DelayThresholdConfig

logger = logging.getLogger(__name__)


@dataclass
class AnalysisOptions:
    """分析选项配置"""
    enable_missing_node_detection: bool = True
    enable_status_mismatch_detection: bool = True
    enable_reverse_order_detection: bool = True


class DelayAnalyzer:
    """处方流转延迟分析与差异检测引擎

    对已匹配的处方记录（MatchedPrescription）进行时间线分析，
    检测各节点间的延迟是否超阈值、节点是否缺失、状态是否矛盾等。
    """

    # 系统来源到内部节点的映射
    # 注意：PIVAS 系统对应 PIVAS_RECEIVE 节点（配置接收）
    SYSTEM_TO_NODE: Dict[SystemSource, str] = {
        SystemSource.CPOE: "CPOE",
        SystemSource.PHARMACY: "PHARMACY",
        SystemSource.PIVAS: "PIVAS_RECEIVE",
        SystemSource.NURSING: "NURSING",
        SystemSource.BILLING: "BILLING",
    }

    # 节点顺序（用于检测reverse order）
    NODE_ORDER: List[str] = [
        "CPOE",
        "PHARMACY",
        "PIVAS_RECEIVE",
        "PIVAS_COMPLETE",
        "NURSING",
        "BILLING",
    ]

    def __init__(
        self,
        threshold_config: Optional[DelayThresholdConfig] = None,
        options: Optional[AnalysisOptions] = None,
    ):
        """初始化延迟分析引擎

        Args:
            threshold_config: 延迟阈值配置，默认从 YAML 加载
            options: 分析选项配置
        """
        self.threshold_config = threshold_config or DelayThresholdConfig()
        self.options = options or AnalysisOptions()

    def analyze(
        self,
        matched_prescriptions: List[MatchedPrescription],
    ) -> List[DiscrepancyResult]:
        """分析处方流转延迟并检测差异

        Args:
            matched_prescriptions: 跨系统匹配的处方列表

        Returns:
            差异检测结果列表
        """
        results: List[DiscrepancyResult] = []

        for matched in matched_prescriptions:
            # 构建处方唯一标识
            prescription_key = self._build_prescription_key(matched)

            # 获取各节点记录
            nodes = self._extract_nodes(matched)

            # 计算相邻节点对之间的延迟
            adjacent_delays = self._calculate_adjacent_delays(nodes)

            # 检测各类差异
            for node_a_name, node_b_name, delay_minutes, node_a_rec, node_b_rec in adjacent_delays:
                # 检测超阈值延迟
                threshold = self.threshold_config.get_threshold(node_a_name, node_b_name)
                if threshold is not None and delay_minutes > threshold:
                    discrepancy_type = DiscrepancyType.EXCESSIVE_DELAY
                    severity = self._determine_severity(delay_minutes, threshold)
                    results.append(DiscrepancyResult(
                        prescription_key=prescription_key,
                        node_a=self._node_name_to_system_source(node_a_name),
                        node_b=self._node_name_to_system_source(node_b_name),
                        delay_minutes=delay_minutes,
                        discrepancy_type=discrepancy_type,
                        severity=severity,
                        matched_prescription=matched,
                    ))
                    logger.debug(
                        f"检测到过度延迟: {prescription_key} "
                        f"{node_a_name} → {node_b_name}: {delay_minutes:.1f}min "
                        f"(阈值: {threshold:.1f}min)"
                    )

                # 检测状态矛盾（STATUS_MISMATCH）
                # 规则：如果 node_b 是 NURSING 且 node_b.status 为 "executed"，
                # 但 node_a 不是 PHARMACY approved（或根本不存在），则为状态矛盾
                # 此处简化为：护理执行记录存在但药房未审方通过
                if self.options.enable_status_mismatch_detection:
                    if node_a_name == "PHARMACY" and node_b_name == "PIVAS_RECEIVE":
                        # 药房打回：pharmacy.status 不是 approved
                        if node_a_rec and node_a_rec.status not in ("approved", "已确认", "approved"):
                            results.append(DiscrepancyResult(
                                prescription_key=prescription_key,
                                node_a=SystemSource.PHARMACY,
                                node_b=SystemSource.PIVAS,
                                delay_minutes=delay_minutes,
                                discrepancy_type=DiscrepancyType.STATUS_MISMATCH,
                                severity=Severity.WARNING,
                                matched_prescription=matched,
                            ))
                            logger.debug(
                                f"检测到状态矛盾: {prescription_key} "
                                f"药房审方未通过但PIVAS已接收"
                            )

                # 检测时间倒流（REVERSE_ORDER）
                # 时间倒流：当 delay_minutes < 0 时，表示 node_b 的实际时间戳早于 node_a
                if self.options.enable_reverse_order_detection:
                    if delay_minutes < 0:
                        results.append(DiscrepancyResult(
                            prescription_key=prescription_key,
                            node_a=self._node_name_to_system_source(node_a_name),
                            node_b=self._node_name_to_system_source(node_b_name),
                            delay_minutes=delay_minutes,
                            discrepancy_type=DiscrepancyType.REVERSE_ORDER,
                            severity=Severity.CRITICAL,
                            matched_prescription=matched,
                        ))
                        logger.warning(
                            f"检测到时间倒流: {prescription_key} "
                            f"{node_a_name} → {node_b_name}: {delay_minutes:.1f}分钟"
                        )

            # 检测节点缺失（MISSING_NODE）
            if self.options.enable_missing_node_detection:
                missing_results = self._detect_missing_nodes(
                    prescription_key, matched, nodes
                )
                results.extend(missing_results)

        logger.info(
            f"延迟分析完成: 共分析 {len(matched_prescriptions)} 条处方，"
            f"检测到 {len(results)} 个差异"
        )
        return results

    def _build_prescription_key(self, matched: MatchedPrescription) -> str:
        """构建处方唯一标识"""
        return (
            f"{matched.patient_id}|{matched.drug_name}|"
            f"{matched.dosage}|{matched.frequency}"
        )

    def _extract_nodes(
        self, matched: MatchedPrescription
    ) -> Dict[str, Optional[PrescriptionRecord]]:
        """提取各节点记录

        注意：PIVAS 记录在 matched.pivas 中，对应 PIVAS_RECEIVE 节点
        PIVAS_COMPLETE 节点需要从 PIVAS 记录中根据 status 推导

        Returns:
            节点名称到记录的字典
        """
        nodes: Dict[str, Optional[PrescriptionRecord]] = {
            "CPOE": matched.cpoe,
            "PHARMACY": matched.pharmacy,
            "PIVAS_RECEIVE": matched.pivas,  # PIVAS记录作为接收节点
            "PIVAS_COMPLETE": None,  # 从PIVAS记录推导
            "NURSING": matched.nursing,
            "BILLING": matched.billing,
        }

        # 尝试从 PIVAS 记录推导 PIVAS_COMPLETE
        # 如果 PIVAS 记录的 status 为 completed/released，则认为同时完成了接收和配置
        if matched.pivas:
            pivas_status = matched.pivas.status.lower() if matched.pivas.status else ""
            if pivas_status in ("completed", "released", "已完成", "已发放"):
                nodes["PIVAS_COMPLETE"] = matched.pivas

        return nodes

    def _calculate_adjacent_delays(
        self, nodes: Dict[str, Optional[PrescriptionRecord]]
    ) -> List[Tuple[str, str, float, Optional[PrescriptionRecord], Optional[PrescriptionRecord]]]:
        """计算相邻节点对之间的延迟

        Returns:
            List of (node_a_name, node_b_name, delay_minutes, node_a_rec, node_b_rec)
        """
        delays: List[Tuple[str, str, float, Optional[PrescriptionRecord], Optional[PrescriptionRecord]]] = []

        # 相邻节点对定义（按照流转顺序）
        node_pairs = [
            ("CPOE", "PHARMACY"),
            ("PHARMACY", "PIVAS_RECEIVE"),
            ("PIVAS_RECEIVE", "PIVAS_COMPLETE"),
            ("PIVAS_COMPLETE", "NURSING"),
            ("NURSING", "BILLING"),
        ]

        for node_a_name, node_b_name in node_pairs:
            node_a_rec = nodes.get(node_a_name)
            node_b_rec = nodes.get(node_b_name)

            # 如果任一节点不存在，跳过（MISSING_NODE由专门方法检测）
            if not node_a_rec or not node_b_rec:
                continue

            # 计算延迟（分钟）
            time_diff = (node_b_rec.timestamp - node_a_rec.timestamp).total_seconds()
            delay_minutes = time_diff / 60.0

            # 如果延迟为负数（时间倒流），仍然记录
            delays.append((node_a_name, node_b_name, delay_minutes, node_a_rec, node_b_rec))

        return delays

    def _detect_missing_nodes(
        self,
        prescription_key: str,
        matched: MatchedPrescription,
        nodes: Dict[str, Optional[PrescriptionRecord]],
    ) -> List[DiscrepancyResult]:
        """检测缺失节点

        规则：
        - 如果存在 NURSING 但不存在 PHARMACY，记录 PHARMACY 缺失
        - 如果存在 BILLING 但不存在 NURSING，记录 NURSING 缺失
        - 关键节点 CPOE 不检测缺失（因为所有处方都以CPOE为基准）
        """
        results: List[DiscrepancyResult] = []

        # 检测关键节点对的缺失
        # NURSING 存在但 PHARMACY 不存在
        if nodes.get("NURSING") and not nodes.get("PHARMACY"):
            # 查找 NURSING 的前一个应有节点
            prev_node = self._find_previous_node("NURSING")
            if prev_node:
                results.append(DiscrepancyResult(
                    prescription_key=prescription_key,
                    node_a=self._node_name_to_system_source(prev_node),
                    node_b=SystemSource.NURSING,
                    delay_minutes=-1,  # 无法计算延迟
                    discrepancy_type=DiscrepancyType.MISSING_NODE,
                    severity=Severity.CRITICAL,
                    matched_prescription=matched,
                ))
                logger.debug(
                    f"检测到缺失节点: {prescription_key} "
                    f"护理执行前缺少前置节点"
                )

        # BILLING 存在但 NURSING 不存在
        if nodes.get("BILLING") and not nodes.get("NURSING"):
            results.append(DiscrepancyResult(
                prescription_key=prescription_key,
                node_a=SystemSource.PHARMACY,  # 假定
                node_b=SystemSource.BILLING,
                delay_minutes=-1,
                discrepancy_type=DiscrepancyType.MISSING_NODE,
                severity=Severity.WARNING,
                matched_prescription=matched,
            ))
            logger.debug(
                f"检测到缺失节点: {prescription_key} "
                f"计费前缺少护理执行记录"
            )

        # PIVAS_COMPLETE 存在但 PIVAS_RECEIVE 不存在（理论上不应发生）
        if nodes.get("PIVAS_COMPLETE") and not nodes.get("PIVAS_RECEIVE"):
            results.append(DiscrepancyResult(
                prescription_key=prescription_key,
                node_a=SystemSource.PHARMACY,
                node_b=SystemSource.PIVAS,
                delay_minutes=-1,
                discrepancy_type=DiscrepancyType.MISSING_NODE,
                severity=Severity.WARNING,
                matched_prescription=matched,
            ))

        return results

    def _find_previous_node(self, node_name: str) -> Optional[str]:
        """查找指定节点的前一个节点"""
        try:
            index = self.NODE_ORDER.index(node_name)
            if index > 0:
                return self.NODE_ORDER[index - 1]
        except ValueError:
            pass
        return None

    def _determine_severity(
        self, delay_minutes: float, threshold_minutes: float
    ) -> Severity:
        """根据延迟倍数确定严重程度"""
        if self.threshold_config.is_critical(delay_minutes, threshold_minutes):
            return Severity.CRITICAL
        elif self.threshold_config.is_warning(delay_minutes, threshold_minutes):
            return Severity.WARNING
        else:
            return Severity.INFO

    def _node_name_to_system_source(self, node_name: str) -> SystemSource:
        """将内部节点名称转换为系统来源枚举"""
        mapping = {
            "CPOE": SystemSource.CPOE,
            "PHARMACY": SystemSource.PHARMACY,
            "PIVAS_RECEIVE": SystemSource.PIVAS,
            "PIVAS_COMPLETE": SystemSource.PIVAS,
            "NURSING": SystemSource.NURSING,
            "BILLING": SystemSource.BILLING,
        }
        return mapping.get(node_name, SystemSource.CPOE)

    def _get_node_order(self, node_name: str) -> int:
        """获取节点在流转顺序中的位置"""
        try:
            return self.NODE_ORDER.index(node_name)
        except ValueError:
            return -1

    def get_analysis_summary(
        self, results: List[DiscrepancyResult]
    ) -> Dict[str, any]:
        """获取分析统计摘要

        Args:
            results: 差异检测结果列表

        Returns:
            统计摘要字典
        """
        if not results:
            return {
                "total_discrepancies": 0,
                "by_type": {},
                "by_severity": {},
                "by_node_pair": {},
            }

        by_type: Dict[str, int] = {}
        by_severity: Dict[str, int] = {}
        by_node_pair: Dict[str, int] = {}

        for result in results:
            # 按类型统计
            type_name = DiscrepancyType(result.discrepancy_type).name
            by_type[type_name] = by_type.get(type_name, 0) + 1

            # 按严重程度统计
            severity_name = Severity(result.severity).name
            by_severity[severity_name] = by_severity.get(severity_name, 0) + 1

            # 按节点对统计
            node_a_name = SystemSource(result.node_a).name
            node_b_name = SystemSource(result.node_b).name
            node_pair = f"{node_a_name} → {node_b_name}"
            by_node_pair[node_pair] = by_node_pair.get(node_pair, 0) + 1

        return {
            "total_discrepancies": len(results),
            "by_type": by_type,
            "by_severity": by_severity,
            "by_node_pair": by_node_pair,
        }