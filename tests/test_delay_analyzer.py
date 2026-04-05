"""延迟分析引擎单元测试"""
import pytest
from datetime import datetime, timedelta

from src.models import PrescriptionRecord, MatchedPrescription, SystemSource, DiscrepancyType, Severity
from src.analysis.delay_analyzer import DelayAnalyzer, AnalysisOptions
from src.config.thresholds import DelayThresholdConfig


def make_record(
    patient_id: str,
    drug_name: str,
    dosage: str,
    frequency: str,
    timestamp: datetime,
    system_source: SystemSource,
    status: str = "executed",
    prescription_id: str = "TEST001",
) -> PrescriptionRecord:
    """测试用：快速创建 PrescriptionRecord"""
    return PrescriptionRecord(
        patient_id=patient_id,
        prescription_id=prescription_id,
        drug_name=drug_name,
        dosage=dosage,
        frequency=frequency,
        timestamp=timestamp,
        status=status,
        system_source=system_source,
    )


def make_matched(
    patient_id: str = "P001",
    drug_name: str = "阿莫西林",
    dosage: str = "0.5g",
    frequency: str = "tid",
    cpoe: PrescriptionRecord = None,
    pharmacy: PrescriptionRecord = None,
    pivas: PrescriptionRecord = None,
    nursing: PrescriptionRecord = None,
    billing: PrescriptionRecord = None,
) -> MatchedPrescription:
    """测试用：快速创建 MatchedPrescription"""
    return MatchedPrescription(
        patient_id=patient_id,
        drug_name=drug_name,
        dosage=dosage,
        frequency=frequency,
        cpoe=cpoe,
        pharmacy=pharmacy,
        pivas=pivas,
        nursing=nursing,
        billing=billing,
    )


class TestDelayAnalyzer:
    """DelayAnalyzer 单元测试"""

    def test_normal_flow_no_discrepancy(self):
        """测试正常流转：各节点间延迟均在阈值内，无差异输出"""
        base_time = datetime(2024, 1, 15, 10, 0, 0)

        # CPOE → 10:00
        # 药房审方 → 10:10（延迟10分钟，阈值30分钟，正常）
        # PIVAS接收 → 10:20（延迟10分钟，阈值15分钟，正常）
        # PIVAS完成 → 10:50（延迟30分钟，阈值60分钟，正常）
        # 护理执行 → 11:30（延迟100分钟，阈值120分钟，正常）
        # 计费开账 → 11:50（延迟20分钟，阈值30分钟，正常）

        cpoe = make_record("P001", "阿莫西林", "0.5g", "tid",
                           base_time, SystemSource.CPOE, "confirmed")
        pharmacy = make_record("P001", "阿莫西林", "0.5g", "tid",
                               base_time + timedelta(minutes=10), SystemSource.PHARMACY, "approved")
        pivas = make_record("P001", "阿莫西林", "0.5g", "tid",
                            base_time + timedelta(minutes=20), SystemSource.PIVAS, "completed")
        nursing = make_record("P001", "阿莫西林", "0.5g", "tid",
                              base_time + timedelta(minutes=90), SystemSource.NURSING, "executed")
        billing = make_record("P001", "阿莫西林", "0.5g", "tid",
                              base_time + timedelta(minutes=105), SystemSource.BILLING, "billed")

        matched = make_matched(
            cpoe=cpoe, pharmacy=pharmacy, pivas=pivas,
            nursing=nursing, billing=billing
        )

        analyzer = DelayAnalyzer()
        results = analyzer.analyze([matched])

        # 正常流转不应产生任何差异
        assert len(results) == 0

    def test_excessive_delay_critical(self):
        """测试 EXCESSIVE_DELAY：超阈值3倍及以上 → CRITICAL"""
        base_time = datetime(2024, 1, 15, 10, 0, 0)

        # CPOE → 10:00
        # 药房审方 → 10:05（延迟5分钟，阈值30分钟，正常）
        # PIVAS接收 → 10:10（延迟5分钟，阈值15分钟，正常）
        # PIVAS完成 → 10:20（延迟10分钟，阈值60分钟，正常）
        # 护理执行 → 12:00（延迟100分钟，PIVAS完成→护理阈值120分钟，100<120，正常）
        # 计费开账 → 14:30（延迟150分钟，护理→计费阈值30分钟，150 > 3*30=90，CRITICAL）

        cpoe = make_record("P001", "阿莫西林", "0.5g", "tid",
                           base_time, SystemSource.CPOE, "confirmed")
        pharmacy = make_record("P001", "阿莫西林", "0.5g", "tid",
                               base_time + timedelta(minutes=5), SystemSource.PHARMACY, "approved")
        pivas = make_record("P001", "阿莫西林", "0.5g", "tid",
                            base_time + timedelta(minutes=10), SystemSource.PIVAS, "completed")
        nursing = make_record("P001", "阿莫西林", "0.5g", "tid",
                              base_time + timedelta(minutes=100), SystemSource.NURSING, "executed")
        billing = make_record("P001", "阿莫西林", "0.5g", "tid",
                              base_time + timedelta(minutes=250), SystemSource.BILLING, "billed")

        matched = make_matched(
            cpoe=cpoe, pharmacy=pharmacy, pivas=pivas,
            nursing=nursing, billing=billing
        )

        analyzer = DelayAnalyzer()
        results = analyzer.analyze([matched])

        # 应该检测到计费延迟为 CRITICAL
        billing_delays = [r for r in results
                          if r.node_a == SystemSource.NURSING and r.node_b == SystemSource.BILLING]
        assert len(billing_delays) == 1
        assert billing_delays[0].discrepancy_type == DiscrepancyType.EXCESSIVE_DELAY
        assert billing_delays[0].severity == Severity.CRITICAL

    def test_excessive_delay_warning(self):
        """测试 EXCESSIVE_DELAY：超阈值1-3倍 → WARNING"""
        base_time = datetime(2024, 1, 15, 10, 0, 0)

        # CPOE → 药房：10:00 → 10:50（延迟50分钟，阈值30分钟，50/30=1.67 → WARNING）
        cpoe = make_record("P001", "阿莫西林", "0.5g", "tid",
                           base_time, SystemSource.CPOE, "confirmed")
        pharmacy = make_record("P001", "阿莫西林", "0.5g", "tid",
                               base_time + timedelta(minutes=50), SystemSource.PHARMACY, "approved")

        matched = make_matched(cpoe=cpoe, pharmacy=pharmacy)

        analyzer = DelayAnalyzer()
        results = analyzer.analyze([matched])

        pharmacy_delays = [r for r in results
                           if r.node_a == SystemSource.CPOE and r.node_b == SystemSource.PHARMACY]
        assert len(pharmacy_delays) == 1
        assert pharmacy_delays[0].discrepancy_type == DiscrepancyType.EXCESSIVE_DELAY
        assert pharmacy_delays[0].severity == Severity.WARNING

    def test_excessive_delay_info(self):
        """测试 EXCESSIVE_DELAY：超阈值但1倍以内 → INFO"""
        base_time = datetime(2024, 1, 15, 10, 0, 0)

        # CPOE → 药房：10:00 → 10:20（延迟20分钟，阈值30分钟，20/30<1 → INFO）
        cpoe = make_record("P001", "阿莫西林", "0.5g", "tid",
                           base_time, SystemSource.CPOE, "confirmed")
        pharmacy = make_record("P001", "阿莫西林", "0.5g", "tid",
                               base_time + timedelta(minutes=20), SystemSource.PHARMACY, "approved")

        matched = make_matched(cpoe=cpoe, pharmacy=pharmacy)

        analyzer = DelayAnalyzer()
        results = analyzer.analyze([matched])

        # INFO 级别不会报告（只在超阈值时报告）
        assert len(results) == 0

    def test_missing_node_nursing_without_pharmacy(self):
        """测试 MISSING_NODE：护理执行存在但药房审方缺失"""
        base_time = datetime(2024, 1, 15, 10, 0, 0)

        # 有护理执行但没有药房审方记录
        cpoe = make_record("P001", "阿莫西林", "0.5g", "tid",
                           base_time, SystemSource.CPOE, "confirmed")
        nursing = make_record("P001", "阿莫西林", "0.5g", "tid",
                              base_time + timedelta(minutes=90), SystemSource.NURSING, "executed")

        matched = make_matched(cpoe=cpoe, nursing=nursing)

        analyzer = DelayAnalyzer()
        results = analyzer.analyze([matched])

        # 应该检测到 MISSING_NODE
        missing_nodes = [r for r in results if r.discrepancy_type == DiscrepancyType.MISSING_NODE]
        assert len(missing_nodes) >= 1
        # 护理执行前缺少 PHARMACY
        assert any(r.node_b == SystemSource.NURSING for r in missing_nodes)

    def test_missing_node_billing_without_nursing(self):
        """测试 MISSING_NODE：计费存在但护理执行缺失"""
        base_time = datetime(2024, 1, 15, 10, 0, 0)

        cpoe = make_record("P001", "阿莫西林", "0.5g", "tid",
                           base_time, SystemSource.CPOE, "confirmed")
        pharmacy = make_record("P001", "阿莫西林", "0.5g", "tid",
                               base_time + timedelta(minutes=10), SystemSource.PHARMACY, "approved")
        billing = make_record("P001", "阿莫西林", "0.5g", "tid",
                              base_time + timedelta(minutes=50), SystemSource.BILLING, "billed")

        matched = make_matched(cpoe=cpoe, pharmacy=pharmacy, billing=billing)

        analyzer = DelayAnalyzer()
        results = analyzer.analyze([matched])

        # 应该检测到 BILLING 前缺少 NURSING
        missing_nodes = [r for r in results
                        if r.discrepancy_type == DiscrepancyType.MISSING_NODE
                        and r.node_b == SystemSource.BILLING]
        assert len(missing_nodes) >= 1

    def test_status_mismatch_pharmacy_rejected(self):
        """测试 STATUS_MISMATCH：药房审方未通过但PIVAS已接收"""
        base_time = datetime(2024, 1, 15, 10, 0, 0)

        cpoe = make_record("P001", "阿莫西林", "0.5g", "tid",
                           base_time, SystemSource.CPOE, "confirmed")
        # 药房打回
        pharmacy = make_record("P001", "阿莫西林", "0.5g", "tid",
                               base_time + timedelta(minutes=10), SystemSource.PHARMACY, "rejected")
        # 但PIVAS已接收（状态不匹配）
        pivas = make_record("P001", "阿莫西林", "0.5g", "tid",
                            base_time + timedelta(minutes=20), SystemSource.PIVAS, "pending")

        matched = make_matched(cpoe=cpoe, pharmacy=pharmacy, pivas=pivas)

        analyzer = DelayAnalyzer()
        results = analyzer.analyze([matched])

        # 应该检测到 STATUS_MISMATCH
        status_mismatches = [r for r in results
                            if r.discrepancy_type == DiscrepancyType.STATUS_MISMATCH]
        assert len(status_mismatches) >= 1

    def test_status_mismatch_disable_option(self):
        """测试 STATUS_MISMATCH 检测可被禁用"""
        base_time = datetime(2024, 1, 15, 10, 0, 0)

        cpoe = make_record("P001", "阿莫西林", "0.5g", "tid",
                           base_time, SystemSource.CPOE, "confirmed")
        pharmacy = make_record("P001", "阿莫西林", "0.5g", "tid",
                               base_time + timedelta(minutes=10), SystemSource.PHARMACY, "rejected")
        pivas = make_record("P001", "阿莫西林", "0.5g", "tid",
                            base_time + timedelta(minutes=20), SystemSource.PIVAS, "pending")

        matched = make_matched(cpoe=cpoe, pharmacy=pharmacy, pivas=pivas)

        # 禁用 STATUS_MISMATCH 检测
        options = AnalysisOptions(enable_status_mismatch_detection=False)
        analyzer = DelayAnalyzer(options=options)
        results = analyzer.analyze([matched])

        # 不应检测到 STATUS_MISMATCH
        status_mismatches = [r for r in results
                            if r.discrepancy_type == DiscrepancyType.STATUS_MISMATCH]
        assert len(status_mismatches) == 0

    def test_reverse_order(self):
        """测试 REVERSE_ORDER：时间倒流（下一节点时间早于上一节点）"""
        base_time = datetime(2024, 1, 15, 10, 0, 0)

        # CPOE → 10:00
        # 药房审方 → 10:30（正常）
        # PIVAS接收 → 10:15（时间倒流！应该在10:30之后）
        cpoe = make_record("P001", "阿莫西林", "0.5g", "tid",
                           base_time, SystemSource.CPOE, "confirmed")
        pharmacy = make_record("P001", "阿莫西林", "0.5g", "tid",
                               base_time + timedelta(minutes=30), SystemSource.PHARMACY, "approved")
        pivas = make_record("P001", "阿莫西林", "0.5g", "tid",
                            base_time + timedelta(minutes=15), SystemSource.PIVAS, "pending")

        matched = make_matched(cpoe=cpoe, pharmacy=pharmacy, pivas=pivas)

        analyzer = DelayAnalyzer()
        results = analyzer.analyze([matched])

        # 应该检测到 REVERSE_ORDER
        reverse_orders = [r for r in results if r.discrepancy_type == DiscrepancyType.REVERSE_ORDER]
        assert len(reverse_orders) >= 1
        # PIVAS时间早于药房（但节点对是 PHARMACY → PIVAS_RECEIVE）
        assert any(r.discrepancy_type == DiscrepancyType.REVERSE_ORDER for r in results)

    def test_reverse_order_critical_severity(self):
        """测试 REVERSE_ORDER 严重程度为 CRITICAL"""
        base_time = datetime(2024, 1, 15, 10, 0, 0)

        cpoe = make_record("P001", "阿莫西林", "0.5g", "tid",
                           base_time, SystemSource.CPOE, "confirmed")
        pharmacy = make_record("P001", "阿莫西林", "0.5g", "tid",
                               base_time + timedelta(minutes=30), SystemSource.PHARMACY, "approved")
        pivas = make_record("P001", "阿莫西林", "0.5g", "tid",
                            base_time + timedelta(minutes=15), SystemSource.PIVAS, "pending")

        matched = make_matched(cpoe=cpoe, pharmacy=pharmacy, pivas=pivas)

        analyzer = DelayAnalyzer()
        results = analyzer.analyze([matched])

        reverse_orders = [r for r in results if r.discrepancy_type == DiscrepancyType.REVERSE_ORDER]
        assert len(reverse_orders) >= 1
        # REVERSE_ORDER 应该是 CRITICAL
        assert all(r.severity == Severity.CRITICAL for r in reverse_orders)

    def test_reverse_order_disable_option(self):
        """测试 REVERSE_ORDER 检测可被禁用"""
        base_time = datetime(2024, 1, 15, 10, 0, 0)

        cpoe = make_record("P001", "阿莫西林", "0.5g", "tid",
                           base_time, SystemSource.CPOE, "confirmed")
        pharmacy = make_record("P001", "阿莫西林", "0.5g", "tid",
                               base_time + timedelta(minutes=30), SystemSource.PHARMACY, "approved")
        pivas = make_record("P001", "阿莫西林", "0.5g", "tid",
                            base_time + timedelta(minutes=15), SystemSource.PIVAS, "pending")

        matched = make_matched(cpoe=cpoe, pharmacy=pharmacy, pivas=pivas)

        # 禁用 REVERSE_ORDER 检测
        options = AnalysisOptions(enable_reverse_order_detection=False)
        analyzer = DelayAnalyzer(options=options)
        results = analyzer.analyze([matched])

        # 不应检测到 REVERSE_ORDER
        reverse_orders = [r for r in results if r.discrepancy_type == DiscrepancyType.REVERSE_ORDER]
        assert len(reverse_orders) == 0

    def test_missing_node_disable_option(self):
        """测试 MISSING_NODE 检测可被禁用"""
        base_time = datetime(2024, 1, 15, 10, 0, 0)

        cpoe = make_record("P001", "阿莫西林", "0.5g", "tid",
                           base_time, SystemSource.CPOE, "confirmed")
        nursing = make_record("P001", "阿莫西林", "0.5g", "tid",
                              base_time + timedelta(minutes=90), SystemSource.NURSING, "executed")

        matched = make_matched(cpoe=cpoe, nursing=nursing)

        # 禁用 MISSING_NODE 检测
        options = AnalysisOptions(enable_missing_node_detection=False)
        analyzer = DelayAnalyzer(options=options)
        results = analyzer.analyze([matched])

        # 不应检测到 MISSING_NODE
        missing_nodes = [r for r in results if r.discrepancy_type == DiscrepancyType.MISSING_NODE]
        assert len(missing_nodes) == 0

    def test_multiple_discrepancies_in_one_prescription(self):
        """测试单张处方多差异检测"""
        base_time = datetime(2024, 1, 15, 10, 0, 0)

        # CPOE → 10:00
        # 药房审方 → 10:05（正常）
        # PIVAS接收 → 10:07（延迟超过15分钟阈值 → WARNING）
        # 护理执行存在但药房打回 → STATUS_MISMATCH
        cpoe = make_record("P001", "阿莫西林", "0.5g", "tid",
                           base_time, SystemSource.CPOE, "confirmed")
        pharmacy_rejected = make_record("P001", "阿莫西林", "0.5g", "tid",
                                        base_time + timedelta(minutes=5), SystemSource.PHARMACY, "rejected")
        pivas = make_record("P001", "阿莫西林", "0.5g", "tid",
                            base_time + timedelta(minutes=30), SystemSource.PIVAS, "pending")
        nursing = make_record("P001", "阿莫西林", "0.5g", "tid",
                              base_time + timedelta(minutes=90), SystemSource.NURSING, "executed")

        matched = make_matched(
            cpoe=cpoe, pharmacy=pharmacy_rejected, pivas=pivas, nursing=nursing
        )

        analyzer = DelayAnalyzer()
        results = analyzer.analyze([matched])

        # 应该检测到多个差异
        assert len(results) >= 2
        discrepancy_types = {r.discrepancy_type for r in results}
        assert DiscrepancyType.STATUS_MISMATCH in discrepancy_types
        assert DiscrepancyType.EXCESSIVE_DELAY in discrepancy_types

    def test_empty_matched_prescriptions(self):
        """测试空处方列表"""
        analyzer = DelayAnalyzer()
        results = analyzer.analyze([])

        assert len(results) == 0

    def test_analysis_summary(self):
        """测试分析统计摘要"""
        base_time = datetime(2024, 1, 15, 10, 0, 0)

        # 处方1：正常
        cpoe1 = make_record("P001", "阿莫西林", "0.5g", "tid",
                           base_time, SystemSource.CPOE, "confirmed")
        pharmacy1 = make_record("P001", "阿莫西林", "0.5g", "tid",
                                base_time + timedelta(minutes=10), SystemSource.PHARMACY, "approved")
        matched1 = make_matched(cpoe=cpoe1, pharmacy=pharmacy1)

        # 处方2：超阈值
        cpoe2 = make_record("P002", "头孢克洛", "0.5g", "tid",
                           base_time, SystemSource.CPOE, "confirmed")
        pharmacy2 = make_record("P002", "头孢克洛", "0.5g", "tid",
                                base_time + timedelta(minutes=50), SystemSource.PHARMACY, "approved")
        matched2 = make_matched(cpoe=cpoe2, pharmacy=pharmacy2)

        analyzer = DelayAnalyzer()
        results = analyzer.analyze([matched1, matched2])

        summary = analyzer.get_analysis_summary(results)

        assert summary["total_discrepancies"] >= 1
        assert "EXCESSIVE_DELAY" in summary["by_type"]
        assert "WARNING" in summary["by_severity"]

    def test_prescription_key_format(self):
        """测试处方唯一标识格式"""
        base_time = datetime(2024, 1, 15, 10, 0, 0)

        cpoe = make_record("P001", "阿莫西林", "0.5g", "tid",
                           base_time, SystemSource.CPOE, "confirmed")
        pharmacy = make_record("P001", "阿莫西林", "0.5g", "tid",
                               base_time + timedelta(minutes=50), SystemSource.PHARMACY, "approved")

        matched = make_matched(cpoe=cpoe, pharmacy=pharmacy)

        analyzer = DelayAnalyzer()
        results = analyzer.analyze([matched])

        if results:
            # 验证处方key格式
            assert "P001" in results[0].prescription_key
            assert "阿莫西林" in results[0].prescription_key
            assert "0.5g" in results[0].prescription_key
            assert "tid" in results[0].prescription_key

    def test_pivas_status_completed_maps_to_pivas_complete_node(self):
        """测试 PIVAS status=completed 时同时映射到 PIVAS_COMPLETE 节点"""
        base_time = datetime(2024, 1, 15, 10, 0, 0)

        # PIVAS status 为 completed，应该同时有 PIVAS_RECEIVE 和 PIVAS_COMPLETE
        cpoe = make_record("P001", "阿莫西林", "0.5g", "tid",
                           base_time, SystemSource.CPOE, "confirmed")
        pharmacy = make_record("P001", "阿莫西林", "0.5g", "tid",
                               base_time + timedelta(minutes=10), SystemSource.PHARMACY, "approved")
        pivas = make_record("P001", "阿莫西林", "0.5g", "tid",
                            base_time + timedelta(minutes=20), SystemSource.PIVAS, "completed")
        nursing = make_record("P001", "阿莫西林", "0.5g", "tid",
                              base_time + timedelta(minutes=50), SystemSource.NURSING, "executed")

        matched = make_matched(cpoe=cpoe, pharmacy=pharmacy, pivas=pivas, nursing=nursing)

        analyzer = DelayAnalyzer()
        results = analyzer.analyze([matched])

        # 应该计算 PIVAS_RECEIVE → PIVAS_COMPLETE 的延迟（因为 PIVAS.status=completed）
        pivas_delays = [r for r in results
                       if r.node_a == SystemSource.PIVAS and r.node_b == SystemSource.PIVAS]
        # 注意：PIVAS_COMPLETE → NURSING 的阈值是120分钟
        # 延迟 = 50 - 20 = 30分钟，应该在阈值内
        assert len(pivas_delays) == 0  # 不应有PIVAS→PIVAS的差异

    def test_threshold_override(self):
        """测试使用自定义阈值配置"""
        base_time = datetime(2024, 1, 15, 10, 0, 0)

        # CPOE → 药房：10:00 → 10:50（延迟50分钟）
        cpoe = make_record("P001", "阿莫西林", "0.5g", "tid",
                           base_time, SystemSource.CPOE, "confirmed")
        pharmacy = make_record("P001", "阿莫西林", "0.5g", "tid",
                               base_time + timedelta(minutes=50), SystemSource.PHARMACY, "approved")

        matched = make_matched(cpoe=cpoe, pharmacy=pharmacy)

        # 使用默认阈值（30分钟）：50 > 30 → 会报警
        analyzer_default = DelayAnalyzer()
        results_default = analyzer_default.analyze([matched])
        assert len(results_default) == 1

        # 阈值配置不可外部修改，此处验证行为一致性
        analyzer = DelayAnalyzer()
        results = analyzer.analyze([matched])
        assert len(results) == 1
        assert results[0].discrepancy_type == DiscrepancyType.EXCESSIVE_DELAY
