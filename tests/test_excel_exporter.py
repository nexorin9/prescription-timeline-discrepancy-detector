"""Excel 导出功能单元测试"""
import os
import pytest
from datetime import datetime, timedelta
from openpyxl import load_workbook

from src.models import (
    PrescriptionRecord,
    MatchedPrescription,
    DiscrepancyResult,
    SystemSource,
    DiscrepancyType,
    Severity,
)
from src.exporters.excel_exporter import export_to_excel, _calculate_statistics


def make_record(
    patient_id: str,
    drug_name: str,
    dosage: str,
    frequency: str,
    timestamp: datetime,
    system_source: SystemSource,
    status: str = "executed",
    dept: str = "内科",
) -> PrescriptionRecord:
    """测试用：快速创建 PrescriptionRecord"""
    return PrescriptionRecord(
        patient_id=patient_id,
        prescription_id=f"ORD_{patient_id}_{system_source.name}",
        drug_name=drug_name,
        dosage=dosage,
        frequency=frequency,
        timestamp=timestamp,
        status=status,
        system_source=system_source,
        dept=dept,
    )


def make_matched_prescription(
    patient_id: str = "P001",
    drug_name: str = "阿莫西林",
    dosage: str = "0.5g",
    frequency: str = "tid",
) -> MatchedPrescription:
    """测试用：快速创建 MatchedPrescription"""
    base_time = datetime(2024, 1, 15, 10, 0, 0)

    matched = MatchedPrescription(
        patient_id=patient_id,
        drug_name=drug_name,
        dosage=dosage,
        frequency=frequency,
    )

    # CPOE
    matched.cpoe = make_record(
        patient_id, drug_name, dosage, frequency,
        base_time, SystemSource.CPOE, "confirmed"
    )

    # Pharmacy
    matched.pharmacy = make_record(
        patient_id, drug_name, dosage, frequency,
        base_time + timedelta(minutes=10), SystemSource.PHARMACY, "approved"
    )

    # PIVAS
    matched.pivas = make_record(
        patient_id, drug_name, dosage, frequency,
        base_time + timedelta(minutes=25), SystemSource.PIVAS, "completed"
    )

    # Nursing
    matched.nursing = make_record(
        patient_id, drug_name, dosage, frequency,
        base_time + timedelta(minutes=90), SystemSource.NURSING, "executed", dept="内科"
    )

    # Billing
    matched.billing = make_record(
        patient_id, drug_name, dosage, frequency,
        base_time + timedelta(minutes=105), SystemSource.BILLING, "billed", dept="内科"
    )

    return matched


class TestExcelExporter:
    """Excel 导出功能单元测试"""

    def test_export_creates_file(self, tmp_path):
        """测试导出功能正常创建 Excel 文件"""
        results = []
        matched = [make_matched_prescription()]

        output_path = tmp_path / "test_output.xlsx"
        export_to_excel(results, matched, str(output_path))

        assert output_path.exists()
        assert output_path.stat().st_size > 0

    def test_discrepancy_overview_sheet(self, tmp_path):
        """测试差异总览 Sheet 数据正确性"""
        matched = make_matched_prescription()

        # 创建一个 CRITICAL 差异
        result_critical = DiscrepancyResult(
            prescription_key="P001|阿莫西林|0.5g|tid",
            node_a=SystemSource.CPOE,
            node_b=SystemSource.PHARMACY,
            delay_minutes=120.0,
            discrepancy_type=DiscrepancyType.EXCESSIVE_DELAY,
            severity=Severity.CRITICAL,
            matched_prescription=matched,
        )

        # 创建一个 WARNING 差异
        result_warning = DiscrepancyResult(
            prescription_key="P001|阿莫西林|0.5g|tid",
            node_a=SystemSource.PHARMACY,
            node_b=SystemSource.PIVAS,
            delay_minutes=60.0,
            discrepancy_type=DiscrepancyType.EXCESSIVE_DELAY,
            severity=Severity.WARNING,
            matched_prescription=matched,
        )

        # 创建一个 INFO 差异
        result_info = DiscrepancyResult(
            prescription_key="P001|阿莫西林|0.5g|tid",
            node_a=SystemSource.NURSING,
            node_b=SystemSource.BILLING,
            delay_minutes=15.0,
            discrepancy_type=DiscrepancyType.EXCESSIVE_DELAY,
            severity=Severity.INFO,
            matched_prescription=matched,
        )

        results = [result_critical, result_warning, result_info]
        output_path = tmp_path / "test_discrepancy.xlsx"

        export_to_excel(results, [matched], str(output_path))

        # 读取 Excel 验证
        wb = load_workbook(str(output_path))
        ws = wb["差异总览"]

        # 验证表头
        headers = [cell.value for cell in ws[1]]
        assert "处方标识" in headers
        assert "节点A" in headers
        assert "节点B" in headers
        assert "延迟(分钟)" in headers
        assert "差异类型" in headers
        assert "严重程度" in headers

        # 验证数据行数（3条差异 + 1行表头）
        assert ws.max_row == 4

        # 验证严重程度值
        severity_values = [ws.cell(row=r, column=6).value for r in range(2, 5)]
        assert "严重" in severity_values
        assert "警告" in severity_values
        assert "信息" in severity_values

        wb.close()

    def test_prescription_timeline_sheet(self, tmp_path):
        """测试处方时间线 Sheet 数据正确性"""
        matched = make_matched_prescription()
        results = []

        output_path = tmp_path / "test_timeline.xlsx"
        export_to_excel(results, [matched], str(output_path))

        # 读取 Excel 验证
        wb = load_workbook(str(output_path))
        ws = wb["处方时间线"]

        # 验证表头
        headers = [cell.value for cell in ws[1]]
        assert "患者ID" in headers
        assert "CPOE时间" in headers
        assert "药房审方时间" in headers
        assert "PIVAS配置时间" in headers
        assert "护理执行时间" in headers
        assert "计费时间" in headers

        # 验证数据（1条 + 1行表头）
        assert ws.max_row == 2

        # 验证基本信息
        assert ws.cell(row=2, column=1).value == "P001"
        assert ws.cell(row=2, column=2).value == "阿莫西林"
        assert ws.cell(row=2, column=3).value == "0.5g"
        assert ws.cell(row=2, column=4).value == "tid"

        # 验证五个节点时间戳存在
        assert ws.cell(row=2, column=5).value is not None  # CPOE时间
        assert ws.cell(row=2, column=7).value is not None  # 药房审方时间
        assert ws.cell(row=2, column=9).value is not None  # PIVAS配置时间
        assert ws.cell(row=2, column=11).value is not None  # 护理执行时间
        assert ws.cell(row=2, column=13).value is not None  # 计费时间

        wb.close()

    def test_statistics_summary_sheet(self, tmp_path):
        """测试统计摘要 Sheet 数据正确性"""
        matched = make_matched_prescription()

        # 创建一些差异
        result1 = DiscrepancyResult(
            prescription_key="P001|阿莫西林|0.5g|tid",
            node_a=SystemSource.CPOE,
            node_b=SystemSource.PHARMACY,
            delay_minutes=120.0,
            discrepancy_type=DiscrepancyType.EXCESSIVE_DELAY,
            severity=Severity.CRITICAL,
            matched_prescription=matched,
        )

        result2 = DiscrepancyResult(
            prescription_key="P001|阿莫西林|0.5g|tid",
            node_a=SystemSource.PHARMACY,
            node_b=SystemSource.PIVAS,
            delay_minutes=60.0,
            discrepancy_type=DiscrepancyType.EXCESSIVE_DELAY,
            severity=Severity.WARNING,
            matched_prescription=matched,
        )

        results = [result1, result2]
        output_path = tmp_path / "test_stats.xlsx"

        export_to_excel(results, [matched], str(output_path))

        # 读取 Excel 验证
        wb = load_workbook(str(output_path))
        ws = wb["统计摘要"]

        # 验证包含统计摘要标题
        title_cell = ws.cell(row=1, column=1).value
        assert "统计摘要" in title_cell

        # 验证有三个 Sheet
        assert "差异总览" in wb.sheetnames
        assert "处方时间线" in wb.sheetnames
        assert "统计摘要" in wb.sheetnames

        wb.close()

    def test_empty_results(self, tmp_path):
        """测试空结果列表导出"""
        results = []
        matched = []

        output_path = tmp_path / "test_empty.xlsx"
        export_to_excel(results, matched, str(output_path))

        assert output_path.exists()

        # 读取验证
        wb = load_workbook(str(output_path))
        ws = wb["差异总览"]

        # 只有表头，没有数据
        assert ws.max_row == 1

        wb.close()

    def test_calculate_statistics(self):
        """测试统计计算功能"""
        matched = make_matched_prescription()

        results = [
            DiscrepancyResult(
                prescription_key="P001|阿莫西林|0.5g|tid",
                node_a=SystemSource.CPOE,
                node_b=SystemSource.PHARMACY,
                delay_minutes=120.0,
                discrepancy_type=DiscrepancyType.EXCESSIVE_DELAY,
                severity=Severity.CRITICAL,
                matched_prescription=matched,
            ),
            DiscrepancyResult(
                prescription_key="P001|阿莫西林|0.5g|tid",
                node_a=SystemSource.PHARMACY,
                node_b=SystemSource.PIVAS,
                delay_minutes=60.0,
                discrepancy_type=DiscrepancyType.EXCESSIVE_DELAY,
                severity=Severity.WARNING,
                matched_prescription=matched,
            ),
        ]

        stats = _calculate_statistics(results, [matched])

        assert stats["total_prescriptions"] == 1
        assert stats["total_discrepancies"] == 2
        assert "严重" in stats["by_severity"]
        assert "警告" in stats["by_severity"]
        assert stats["by_severity"]["严重"] == 1
        assert stats["by_severity"]["警告"] == 1

    def test_missing_node_discrepancy(self, tmp_path):
        """测试节点缺失差异"""
        matched = MatchedPrescription(
            patient_id="P002",
            drug_name="头孢克洛",
            dosage="0.75g",
            frequency="bid",
            # 只设置 CPOE，其他节点为 None
            cpoe=make_record("P002", "头孢克洛", "0.75g", "bid",
                           datetime(2024, 1, 15, 10, 0), SystemSource.CPOE, "confirmed"),
        )

        result = DiscrepancyResult(
            prescription_key="P002|头孢克洛|0.75g|bid",
            node_a=SystemSource.PHARMACY,
            node_b=SystemSource.NURSING,
            delay_minutes=-1,
            discrepancy_type=DiscrepancyType.MISSING_NODE,
            severity=Severity.CRITICAL,
            matched_prescription=matched,
        )

        results = [result]
        output_path = tmp_path / "test_missing_node.xlsx"

        export_to_excel(results, [matched], str(output_path))

        # 读取验证
        wb = load_workbook(str(output_path))
        ws = wb["差异总览"]

        # 验证缺失节点差异类型
        discrepancy_type = ws.cell(row=2, column=5).value
        assert "缺失" in discrepancy_type

        wb.close()
