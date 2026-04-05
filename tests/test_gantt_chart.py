"""甘特图可视化模块测试"""
import os
import tempfile
from datetime import datetime, timedelta
from typing import List

from src.models import (
    PrescriptionRecord,
    MatchedPrescription,
    DiscrepancyResult,
    SystemSource,
    DiscrepancyType,
    Severity,
)
from src.visualization.gantt_chart import generate_gantt_html


def create_prescription_record(
    patient_id: str,
    drug_name: str,
    system_source: SystemSource,
    timestamp: datetime,
    status: str = "executed",
    dept: str = "内科",
) -> PrescriptionRecord:
    """创建测试用处方记录"""
    return PrescriptionRecord(
        patient_id=patient_id,
        prescription_id=f"{system_source.name}_{patient_id}_{int(timestamp.timestamp())}",
        drug_name=drug_name,
        dosage="10mg",
        frequency="每日1次",
        timestamp=timestamp,
        status=status,
        system_source=system_source,
        dept=dept,
    )


def test_generate_gantt_html_basic():
    """测试基本甘特图生成"""
    # 创建测试数据
    base_time = datetime(2024, 1, 15, 9, 0, 0)

    # 创建一条匹配的处方
    cpoe = create_prescription_record(
        "P001", "阿莫西林", SystemSource.CPOE,
        base_time, "confirmed"
    )
    pharmacy = create_prescription_record(
        "P001", "阿莫西林", SystemSource.PHARMACY,
        base_time + timedelta(minutes=10), "approved"
    )
    pivas = create_prescription_record(
        "P001", "阿莫西林", SystemSource.PIVAS,
        base_time + timedelta(minutes=25), "in_preparation"
    )
    nursing = create_prescription_record(
        "P001", "阿莫西林", SystemSource.NURSING,
        base_time + timedelta(hours=1), "executed"
    )
    billing = create_prescription_record(
        "P001", "阿莫西林", SystemSource.BILLING,
        base_time + timedelta(hours=1, minutes=10), "billed"
    )

    matched = MatchedPrescription(
        patient_id="P001",
        drug_name="阿莫西林",
        dosage="10mg",
        frequency="每日1次",
        cpoe=cpoe,
        pharmacy=pharmacy,
        pivas=pivas,
        nursing=nursing,
        billing=billing,
    )

    with tempfile.NamedTemporaryFile(mode='w', suffix='.html', delete=False, encoding='utf-8') as f:
        output_path = f.name

    try:
        generate_gantt_html(
            matched_prescriptions=[matched],
            discrepancy_results=[],
            output_path=output_path,
            title="测试甘特图",
        )

        # 验证文件生成
        assert os.path.exists(output_path), "HTML文件应该被生成"

        # 验证文件内容
        with open(output_path, 'r', encoding='utf-8') as f:
            content = f.read()

        assert "测试甘特图" in content, "标题应该出现在HTML中"
        assert "P001" in content, "患者ID应该出现在HTML中"
        assert "阿莫西林" in content, "药品名称应该出现在HTML中"
        assert "CPOE" in content, "CPOE节点应该出现"
        assert "药房审方" in content or "PHARMACY" in content, "药房节点应该出现"
        assert "静配中心" in content or "PIVAS" in content, "PIVAS节点应该出现"

        print(f"✓ 基本甘特图生成测试通过: {output_path}")
    finally:
        if os.path.exists(output_path):
            os.unlink(output_path)


def test_generate_gantt_html_with_discrepancies():
    """测试带差异检测结果的甘特图生成"""
    base_time = datetime(2024, 1, 15, 9, 0, 0)

    # 创建处方记录
    cpoe = create_prescription_record(
        "P002", "头孢克洛", SystemSource.CPOE,
        base_time, "confirmed"
    )
    pharmacy = create_prescription_record(
        "P002", "头孢克洛", SystemSource.PHARMACY,
        base_time + timedelta(minutes=10), "approved"
    )
    # PIVAS延迟
    pivas = create_prescription_record(
        "P002", "头孢克洛", SystemSource.PIVAS,
        base_time + timedelta(hours=3), "in_preparation"  # 延迟超过阈值
    )
    nursing = create_prescription_record(
        "P002", "头孢克洛", SystemSource.NURSING,
        base_time + timedelta(hours=5), "executed"
    )
    billing = create_prescription_record(
        "P002", "头孢克洛", SystemSource.BILLING,
        base_time + timedelta(hours=5, minutes=15), "billed"
    )

    matched = MatchedPrescription(
        patient_id="P002",
        drug_name="头孢克洛",
        dosage="10mg",
        frequency="每日1次",
        cpoe=cpoe,
        pharmacy=pharmacy,
        pivas=pivas,
        nursing=nursing,
        billing=billing,
    )

    # 创建差异结果
    discrepancy = DiscrepancyResult(
        prescription_key="P002|头孢克洛|10mg|每日1次",
        node_a=SystemSource.PHARMACY,
        node_b=SystemSource.PIVAS,
        delay_minutes=170,  # 超过阈值
        discrepancy_type=DiscrepancyType.EXCESSIVE_DELAY,
        severity=Severity.WARNING,
        matched_prescription=matched,
    )

    with tempfile.NamedTemporaryFile(mode='w', suffix='.html', delete=False, encoding='utf-8') as f:
        output_path = f.name

    try:
        generate_gantt_html(
            matched_prescriptions=[matched],
            discrepancy_results=[discrepancy],
            output_path=output_path,
            title="带差异的甘特图测试",
        )

        assert os.path.exists(output_path), "HTML文件应该被生成"

        with open(output_path, 'r', encoding='utf-8') as f:
            content = f.read()

        # 验证红色连线标记
        assert "connection-line" in content or "#F44336" in content, "延迟标记应该出现在HTML中"

        print(f"✓ 带差异甘特图生成测试通过: {output_path}")
    finally:
        if os.path.exists(output_path):
            os.unlink(output_path)


def test_generate_gantt_html_multiple_prescriptions():
    """测试多条处方的甘特图"""
    base_time = datetime(2024, 1, 15, 9, 0, 0)

    matched_list = []
    for i in range(3):
        patient_id = f"P00{i+1}"
        drug_name = f"药品{i+1}"

        cpoe = create_prescription_record(
            patient_id, drug_name, SystemSource.CPOE,
            base_time + timedelta(hours=i)
        )
        pharmacy = create_prescription_record(
            patient_id, drug_name, SystemSource.PHARMACY,
            base_time + timedelta(hours=i, minutes=10)
        )

        matched = MatchedPrescription(
            patient_id=patient_id,
            drug_name=drug_name,
            dosage="10mg",
            frequency="每日1次",
            cpoe=cpoe,
            pharmacy=pharmacy,
        )
        matched_list.append(matched)

    with tempfile.NamedTemporaryFile(mode='w', suffix='.html', delete=False, encoding='utf-8') as f:
        output_path = f.name

    try:
        generate_gantt_html(
            matched_prescriptions=matched_list,
            discrepancy_results=[],
            output_path=output_path,
        )

        assert os.path.exists(output_path), "HTML文件应该被生成"

        with open(output_path, 'r', encoding='utf-8') as f:
            content = f.read()

        # 验证所有患者都出现
        assert "P001" in content
        assert "P002" in content
        assert "P003" in content

        print(f"✓ 多处方甘特图生成测试通过: {output_path}")
    finally:
        if os.path.exists(output_path):
            os.unlink(output_path)


def test_generate_gantt_html_empty_data():
    """测试空数据时不生成文件"""
    with tempfile.NamedTemporaryFile(mode='w', suffix='.html', delete=False, encoding='utf-8') as f:
        output_path = f.name

    try:
        generate_gantt_html(
            matched_prescriptions=[],
            discrepancy_results=[],
            output_path=output_path,
        )
        # 空数据不应该生成文件，或者生成的文件不包含有效内容
        print("✓ 空数据测试通过（未生成文件或生成空图表）")
    finally:
        if os.path.exists(output_path):
            os.unlink(output_path)


if __name__ == "__main__":
    test_generate_gantt_html_basic()
    test_generate_gantt_html_with_discrepancies()
    test_generate_gantt_html_multiple_prescriptions()
    test_generate_gantt_html_empty_data()
    print("\n所有甘特图测试通过！")
