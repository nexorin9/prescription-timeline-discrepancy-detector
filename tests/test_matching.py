"""处方匹配引擎单元测试"""
import pytest
from datetime import datetime, timedelta

from src.models import PrescriptionRecord, MatchedPrescription, SystemSource
from src.matching.engine import PrescriptionMatcher, MatchOptions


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


class TestPrescriptionMatcher:
    """PrescriptionMatcher 单元测试"""

    def test_exact_match(self):
        """测试精确匹配：同一处方在30分钟时间窗口内被正确匹配"""
        base_time = datetime(2024, 1, 15, 10, 0, 0)

        cpoe = make_record(
            "P001", "阿莫西林", "0.5g", "tid",
            base_time, SystemSource.CPOE, "confirmed"
        )
        pharmacy = make_record(
            "P001", "阿莫西林", "0.5g", "tid",
            base_time + timedelta(minutes=10), SystemSource.PHARMACY, "approved"
        )

        matcher = PrescriptionMatcher()
        matched = matcher.match_across_systems(
            [cpoe], [pharmacy], [], [], []
        )

        assert len(matched) == 1
        assert matched[0].cpoe is not None
        assert matched[0].pharmacy is not None
        assert matched[0].pharmacy.timestamp == pharmacy.timestamp

    def test_fuzzy_match_within_window(self):
        """测试模糊匹配：处方在±30分钟时间窗口内被匹配"""
        base_time = datetime(2024, 1, 15, 10, 0, 0)

        cpoe = make_record(
            "P001", "阿莫西林", "0.5g", "tid",
            base_time, SystemSource.CPOE, "confirmed"
        )
        # 药房记录在25分钟后（仍在30分钟窗口内）
        pharmacy = make_record(
            "P001", "阿莫西林", "0.5g", "tid",
            base_time + timedelta(minutes=25), SystemSource.PHARMACY, "approved"
        )

        matcher = PrescriptionMatcher()
        matched = matcher.match_across_systems(
            [cpoe], [pharmacy], [], [], []
        )

        assert len(matched) == 1
        assert matched[0].pharmacy is not None

    def test_no_match_outside_window(self):
        """测试无匹配：药房记录在30分钟时间窗口外"""
        base_time = datetime(2024, 1, 15, 10, 0, 0)

        cpoe = make_record(
            "P001", "阿莫西林", "0.5g", "tid",
            base_time, SystemSource.CPOE, "confirmed"
        )
        # 药房记录在45分钟后（超出30分钟窗口）
        pharmacy = make_record(
            "P001", "阿莫西林", "0.5g", "tid",
            base_time + timedelta(minutes=45), SystemSource.PHARMACY, "approved"
        )

        matcher = PrescriptionMatcher()
        matched = matcher.match_across_systems(
            [cpoe], [pharmacy], [], [], []
        )

        assert len(matched) == 1
        assert matched[0].pharmacy is None

    def test_multiple_candidates_select_nearest(self):
        """测试多条候选记录时选择时间最接近的"""
        base_time = datetime(2024, 1, 15, 10, 0, 0)

        cpoe = make_record(
            "P001", "阿莫西林", "0.5g", "tid",
            base_time, SystemSource.CPOE, "confirmed"
        )
        # 两条药房记录，一条在10分钟后，一条在20分钟后
        pharmacy_near = make_record(
            "P001", "阿莫西林", "0.5g", "tid",
            base_time + timedelta(minutes=10), SystemSource.PHARMACY, "approved",
            prescription_id="PH001"
        )
        pharmacy_far = make_record(
            "P001", "阿莫西林", "0.5g", "tid",
            base_time + timedelta(minutes=20), SystemSource.PHARMACY, "approved",
            prescription_id="PH002"
        )

        matcher = PrescriptionMatcher()
        matched = matcher.match_across_systems(
            [cpoe], [pharmacy_near, pharmacy_far], [], [], []
        )

        assert len(matched) == 1
        assert matched[0].pharmacy is not None
        # 应该选择时间最近的
        assert matched[0].pharmacy.prescription_id == "PH001"

    def test_different_patient_no_match(self):
        """测试不同患者ID不匹配"""
        base_time = datetime(2024, 1, 15, 10, 0, 0)

        cpoe = make_record(
            "P001", "阿莫西林", "0.5g", "tid",
            base_time, SystemSource.CPOE, "confirmed"
        )
        # 不同患者
        pharmacy = make_record(
            "P002", "阿莫西林", "0.5g", "tid",
            base_time + timedelta(minutes=5), SystemSource.PHARMACY, "approved"
        )

        matcher = PrescriptionMatcher()
        matched = matcher.match_across_systems(
            [cpoe], [pharmacy], [], [], []
        )

        assert len(matched) == 1
        assert matched[0].pharmacy is None

    def test_different_drug_no_match(self):
        """测试不同药品不匹配"""
        base_time = datetime(2024, 1, 15, 10, 0, 0)

        cpoe = make_record(
            "P001", "阿莫西林", "0.5g", "tid",
            base_time, SystemSource.CPOE, "confirmed"
        )
        # 不同药品
        pharmacy = make_record(
            "P001", "头孢克洛", "0.5g", "tid",
            base_time + timedelta(minutes=5), SystemSource.PHARMACY, "approved"
        )

        matcher = PrescriptionMatcher()
        matched = matcher.match_across_systems(
            [cpoe], [pharmacy], [], [], []
        )

        assert len(matched) == 1
        assert matched[0].pharmacy is None

    def test_five_system_match(self):
        """测试五系统完整匹配"""
        base_time = datetime(2024, 1, 15, 10, 0, 0)

        cpoe = make_record(
            "P001", "阿莫西林", "0.5g", "tid",
            base_time, SystemSource.CPOE, "confirmed"
        )
        pharmacy = make_record(
            "P001", "阿莫西林", "0.5g", "tid",
            base_time + timedelta(minutes=10), SystemSource.PHARMACY, "approved"
        )
        pivas = make_record(
            "P001", "阿莫西林", "0.5g", "tid",
            base_time + timedelta(minutes=25), SystemSource.PIVAS, "completed"
        )
        nursing = make_record(
            "P001", "阿莫西林", "0.5g", "tid",
            base_time + timedelta(minutes=90), SystemSource.NURSING, "executed"
        )
        billing = make_record(
            "P001", "阿莫西林", "0.5g", "tid",
            base_time + timedelta(minutes=105), SystemSource.BILLING, "billed"
        )

        matcher = PrescriptionMatcher()
        matched = matcher.match_across_systems(
            [cpoe], [pharmacy], [pivas], [nursing], [billing]
        )

        assert len(matched) == 1
        assert matched[0].cpoe is not None
        assert matched[0].pharmacy is not None
        assert matched[0].pivas is not None
        assert matched[0].nursing is not None
        assert matched[0].billing is not None

    def test_missing_nodes(self):
        """测试节点缺失场景：某些系统没有对应记录"""
        base_time = datetime(2024, 1, 15, 10, 0, 0)

        cpoe = make_record(
            "P001", "阿莫西林", "0.5g", "tid",
            base_time, SystemSource.CPOE, "confirmed"
        )
        # 只有 CPOE 和护理执行，PIVAS 和计费缺失
        nursing = make_record(
            "P001", "阿莫西林", "0.5g", "tid",
            base_time + timedelta(minutes=90), SystemSource.NURSING, "executed"
        )

        matcher = PrescriptionMatcher()
        matched = matcher.match_across_systems(
            [cpoe], [], [], [nursing], []
        )

        assert len(matched) == 1
        assert matched[0].cpoe is not None
        assert matched[0].pharmacy is None
        assert matched[0].pivas is None
        assert matched[0].nursing is not None
        assert matched[0].billing is None

    def test_match_summary(self):
        """测试匹配统计摘要"""
        base_time = datetime(2024, 1, 15, 10, 0, 0)

        cpoe_records = [
            make_record(
                f"P00{i}", "阿莫西林", "0.5g", "tid",
                base_time + timedelta(minutes=i*10), SystemSource.CPOE, "confirmed"
            )
            for i in range(3)
        ]
        pharmacy_records = [
            make_record(
                "P001", "阿莫西林", "0.5g", "tid",
                base_time + timedelta(minutes=5), SystemSource.PHARMACY, "approved"
            ),
            # P002 和 P003 没有药房记录
        ]

        matcher = PrescriptionMatcher()
        matched = matcher.match_across_systems(
            cpoe_records, pharmacy_records, [], [], []
        )

        summary = matcher.get_match_summary(matched)
        assert summary["total"] == 3
        assert summary["pharmacy_match_rate"] == pytest.approx(33.33, rel=0.1)

    def test_custom_time_window(self):
        """测试自定义时间窗口"""
        base_time = datetime(2024, 1, 15, 10, 0, 0)

        cpoe = make_record(
            "P001", "阿莫西林", "0.5g", "tid",
            base_time, SystemSource.CPOE, "confirmed"
        )
        # 药房记录在40分钟后
        pharmacy = make_record(
            "P001", "阿莫西林", "0.5g", "tid",
            base_time + timedelta(minutes=40), SystemSource.PHARMACY, "approved"
        )

        # 默认30分钟窗口不应匹配
        matcher_default = PrescriptionMatcher()
        matched_default = matcher_default.match_across_systems(
            [cpoe], [pharmacy], [], [], []
        )
        assert matched_default[0].pharmacy is None

        # 扩大时间窗口到60分钟应该匹配
        options = MatchOptions(time_window_minutes=60)
        matcher_extended = PrescriptionMatcher(options)
        matched_extended = matcher_extended.match_across_systems(
            [cpoe], [pharmacy], [], [], []
        )
        assert matched_extended[0].pharmacy is not None

    def test_build_composite_key(self):
        """测试复合键构建"""
        record = make_record(
            "P001", "阿莫西林", "0.5g", "tid",
            datetime(2024, 1, 15, 10, 30, 0), SystemSource.CPOE
        )

        matcher = PrescriptionMatcher()
        key = matcher._build_composite_key(record)

        assert key.startswith("P001|阿莫西林|0.5g|tid|")
        assert "2024011510" in key  # 10:30 应该落在 10 点桶

    def test_empty_records(self):
        """测试空记录列表"""
        matcher = PrescriptionMatcher()
        matched = matcher.match_across_systems([], [], [], [], [])
        assert len(matched) == 0

    def test_same_different_dosage_no_match(self):
        """测试相同患者和药品但剂量不同不匹配"""
        base_time = datetime(2024, 1, 15, 10, 0, 0)

        cpoe = make_record(
            "P001", "阿莫西林", "0.5g", "tid",
            base_time, SystemSource.CPOE, "confirmed"
        )
        # 不同剂量
        pharmacy = make_record(
            "P001", "阿莫西林", "0.75g", "tid",
            base_time + timedelta(minutes=5), SystemSource.PHARMACY, "approved"
        )

        matcher = PrescriptionMatcher()
        matched = matcher.match_across_systems(
            [cpoe], [pharmacy], [], [], []
        )

        assert len(matched) == 1
        assert matched[0].pharmacy is None
