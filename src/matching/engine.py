"""处方匹配引擎 - 跨系统处方记录匹配"""
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import List, Optional, Tuple, Dict

from src.models import (
    PrescriptionRecord,
    MatchedPrescription,
    SystemSource,
)

logger = logging.getLogger(__name__)

# 默认时间窗口（分钟）
DEFAULT_TIME_WINDOW_MINUTES = 30


@dataclass
class MatchOptions:
    """匹配选项配置"""
    time_window_minutes: int = DEFAULT_TIME_WINDOW_MINUTES
    fuzzy_match_enabled: bool = True
    require_same_patient: bool = True
    require_same_drug: bool = True


class PrescriptionMatcher:
    """跨系统处方匹配引擎

    使用复合键（patient_id + drug_name + dosage + frequency + 时间窗口）
    匹配 CPOE、药房审方、PIVAS、护理执行、计费五个系统的处方记录。
    """

    def __init__(self, options: Optional[MatchOptions] = None):
        """初始化匹配引擎

        Args:
            options: 匹配选项，默认使用 DEFAULT_TIME_WINDOW_MINUTES=30分钟
        """
        self.options = options or MatchOptions()

    def match_across_systems(
        self,
        cpoe_records: List[PrescriptionRecord],
        pharmacy_records: List[PrescriptionRecord],
        pivas_records: List[PrescriptionRecord],
        nursing_records: List[PrescriptionRecord],
        billing_records: List[PrescriptionRecord],
    ) -> List[MatchedPrescription]:
        """跨系统匹配处方记录

        以 CPOE 记录为基准，依次匹配其他五个系统的记录。

        Args:
            cpoe_records: CPOE 处方记录列表
            pharmacy_records: 药房审方记录列表
            pivas_records: PIVAS 记录列表
            nursing_records: 护理执行记录列表
            billing_records: 计费记录列表

        Returns:
            匹配成功的处方列表（MatchedPrescription）
        """
        matched: List[MatchedPrescription] = []

        # 构建各系统的索引字典，加速查询
        pharmacy_index = self._build_index(pharmacy_records)
        pivas_index = self._build_index(pivas_records)
        nursing_index = self._build_index(nursing_records)
        billing_index = self._build_index(billing_records)

        for cpoe_rec in cpoe_records:
            match = MatchedPrescription(
                patient_id=cpoe_rec.patient_id,
                drug_name=cpoe_rec.drug_name,
                dosage=cpoe_rec.dosage,
                frequency=cpoe_rec.frequency,
                cpoe=cpoe_rec,
            )

            # 查找药房审方记录
            match.pharmacy = self._find_best_match(
                cpoe_rec, pharmacy_index, SystemSource.PHARMACY
            )

            # 查找 PIVAS 记录
            match.pivas = self._find_best_match(
                cpoe_rec, pivas_index, SystemSource.PIVAS
            )

            # 查找护理执行记录
            match.nursing = self._find_best_match(
                cpoe_rec, nursing_index, SystemSource.NURSING
            )

            # 查找计费记录
            match.billing = self._find_best_match(
                cpoe_rec, billing_index, SystemSource.BILLING
            )

            matched.append(match)

        logger.info(f"处方匹配完成: 共处理 {len(cpoe_records)} 条 CPOE 记录，"
                    f"生成 {len(matched)} 条匹配结果")
        return matched

    def _build_index(
        self, records: List[PrescriptionRecord]
    ) -> Dict[str, List[PrescriptionRecord]]:
        """构建处方记录索引字典

        按复合键（patient_id + drug_name + dosage + frequency）分组索引，
        便于快速查找。

        Args:
            records: 处方记录列表

        Returns:
            索引字典 {composite_key: [records]}
        """
        index: Dict[str, List[PrescriptionRecord]] = {}
        for rec in records:
            key = self._build_composite_key(rec)
            if key not in index:
                index[key] = []
            index[key].append(rec)
        return index

    def _build_composite_key(
        self,
        record: PrescriptionRecord,
        base_time: Optional[datetime] = None,
    ) -> str:
        """构建处方复合键

        Args:
            record: 处方记录
            base_time: 基准时间（用于时间窗口分组），默认为记录自身时间戳

        Returns:
            复合键字符串: patient_id|drug_name|dosage|frequency|hour_bucket
        """
        if base_time is None:
            base_time = record.timestamp

        # 按小时分桶，±30分钟内同一处方会落在同一桶
        hour_bucket = base_time.strftime("%Y%m%d%H")

        return (
            f"{record.patient_id}|{record.drug_name}|{record.dosage}|"
            f"{record.frequency}|{hour_bucket}"
        )

    def _find_best_match(
        self,
        cpoe_record: PrescriptionRecord,
        target_index: Dict[str, List[PrescriptionRecord]],
        target_system: SystemSource,
    ) -> Optional[PrescriptionRecord]:
        """在目标系统记录中查找最佳匹配

        优先精确匹配（时间窗口±30分钟内），若精确匹配失败则尝试模糊匹配。

        Args:
            cpoe_record: CPOE 处方记录（基准）
            target_index: 目标系统的索引字典
            target_system: 目标系统来源

        Returns:
            最佳匹配的处方记录，若无匹配则返回 None
        """
        candidates = self._fuzzy_search(cpoe_record, target_index, target_system)

        if not candidates:
            return None

        if len(candidates) == 1:
            return candidates[0]

        # 多条候选记录时，选择时间最接近的
        return self._select_nearest(cpoe_record, candidates)

    def _fuzzy_search(
        self,
        cpoe_record: PrescriptionRecord,
        target_index: Dict[str, List[PrescriptionRecord]],
        target_system: SystemSource,
    ) -> List[PrescriptionRecord]:
        """模糊搜索匹配记录

        按 patient_id + drug_name + dosage + frequency + 时间窗口搜索。

        Args:
            cpoe_record: CPOE 处方记录（基准）
            target_index: 目标系统的索引字典
            target_system: 目标系统来源

        Returns:
            匹配的处方记录列表
        """
        candidates: List[PrescriptionRecord] = []
        base_time = cpoe_record.timestamp

        if self.options.time_window_minutes <= 0:
            # 时间窗口为0，只用基本信息匹配
            base_key = (
                f"{cpoe_record.patient_id}|{cpoe_record.drug_name}|"
                f"{cpoe_record.dosage}|{cpoe_record.frequency}"
            )
            return target_index.get(base_key, [])

        # 计算时间窗口范围
        window_delta = timedelta(minutes=self.options.time_window_minutes)
        time_start = base_time - window_delta
        time_end = base_time + window_delta

        # 生成时间窗口内的所有小时桶
        current = datetime(time_start.year, time_start.month, time_start.day,
                          time_start.hour)
        end = datetime(time_end.year, time_end.month, time_end.day, time_end.hour)

        base_key = (
            f"{cpoe_record.patient_id}|{cpoe_record.drug_name}|"
            f"{cpoe_record.dosage}|{cpoe_record.frequency}"
        )

        # 搜索时间窗口内的所有桶
        while current <= end:
            hour_bucket = current.strftime("%Y%m%d%H")
            full_key = f"{base_key}|{hour_bucket}"
            if full_key in target_index:
                for rec in target_index[full_key]:
                    # 再次验证时间是否真正在窗口内
                    if time_start <= rec.timestamp <= time_end:
                        candidates.append(rec)
            current += timedelta(hours=1)

        # 如果没找到且启用模糊匹配，尝试扩大时间窗口搜索
        # 扩展搜索：查找在相邻小时桶中、且在较大时间窗口内的记录
        if not candidates and self.options.fuzzy_match_enabled:
            candidates = self._extended_fuzzy_search(
                cpoe_record, target_index, target_system
            )

        return candidates

    def _extended_fuzzy_search(
        self,
        cpoe_record: PrescriptionRecord,
        target_index: Dict[str, List[PrescriptionRecord]],
        target_system: SystemSource,
    ) -> List[PrescriptionRecord]:
        """扩展模糊搜索

        当默认时间窗口内无匹配时，扩大时间窗口并在相邻小时桶中搜索。
        用于处理跨小时边界的情况（如 CPOE 10:00， pharmacy 11:05，
        由于桶边界问题在默认搜索中未找到）。

        注意：此扩展搜索仅查找与 CPOE 在相邻小时桶内的记录，
        不匹配同一桶内但明显超出时间窗口的记录。

        Args:
            cpoe_record: CPOE 处方记录（基准）
            target_index: 目标系统的索引字典
            target_system: 目标系统来源

        Returns:
            匹配的处方记录列表
        """
        base_time = cpoe_record.timestamp
        base_key = (
            f"{cpoe_record.patient_id}|{cpoe_record.drug_name}|"
            f"{cpoe_record.dosage}|{cpoe_record.frequency}"
        )

        # 计算基础时间窗口
        window_delta = timedelta(minutes=self.options.time_window_minutes)
        time_start = base_time - window_delta
        time_end = base_time + window_delta

        candidates: List[PrescriptionRecord] = []

        # 计算基础搜索覆盖的小时桶范围
        # 基础搜索覆盖从 time_start 小时到 time_end 小时
        start_hour_dt = datetime(time_start.year, time_start.month, time_start.day,
                                time_start.hour)
        end_hour_dt = datetime(time_end.year, time_end.month, time_end.day, time_end.hour)

        # 扩展搜索：仅添加前一个和后一个小时桶（不重复搜索基础桶）
        # 前一个小时桶
        prev_hour_dt = start_hour_dt - timedelta(hours=1)
        # 后一个小时桶
        next_hour_dt = end_hour_dt + timedelta(hours=1)

        # 只检查相邻桶，不检查已经在主搜索中搜索过的桶
        adjacent_buckets = [
            prev_hour_dt.strftime("%Y%m%d%H"),
            next_hour_dt.strftime("%Y%m%d%H"),
        ]

        # 扩大时间窗口至 2 小时（用于真正的延迟场景如 PIVAS/护理）
        extended_delta = timedelta(hours=2)
        extended_start = base_time - extended_delta
        extended_end = base_time + extended_delta

        for hour_bucket in adjacent_buckets:
            full_key = f"{base_key}|{hour_bucket}"
            if full_key in target_index:
                for rec in target_index[full_key]:
                    # 检查时间是否在扩展窗口内
                    if extended_start <= rec.timestamp <= extended_end:
                        candidates.append(rec)

        if candidates:
            logger.debug(
                f"扩展模糊搜索在相邻桶 {adjacent_buckets} 中找到 "
                f"{len(candidates)} 条 {target_system.name} 记录"
            )

        return candidates

    def _select_nearest(
        self,
        cpoe_record: PrescriptionRecord,
        candidates: List[PrescriptionRecord],
    ) -> PrescriptionRecord:
        """从多个候选记录中选择时间最接近的记录

        Args:
            cpoe_record: CPOE 处方记录（基准）
            candidates: 候选记录列表

        Returns:
            时间最接近的记录
        """
        nearest = candidates[0]
        min_diff = abs((candidates[0].timestamp - cpoe_record.timestamp).total_seconds())

        for rec in candidates[1:]:
            diff = abs((rec.timestamp - cpoe_record.timestamp).total_seconds())
            if diff < min_diff:
                min_diff = diff
                nearest = rec

        return nearest

    def get_match_summary(
        self, matched: List[MatchedPrescription]
    ) -> Dict[str, int]:
        """获取匹配统计摘要

        Args:
            matched: 匹配结果列表

        Returns:
            统计字典，包含各系统匹配率
        """
        total = len(matched)
        if total == 0:
            return {
                "total": 0,
                "cpoe_match_rate": 0.0,
                "pharmacy_match_rate": 0.0,
                "pivas_match_rate": 0.0,
                "nursing_match_rate": 0.0,
                "billing_match_rate": 0.0,
            }

        pharmacy_matched = sum(1 for m in matched if m.pharmacy is not None)
        pivas_matched = sum(1 for m in matched if m.pivas is not None)
        nursing_matched = sum(1 for m in matched if m.nursing is not None)
        billing_matched = sum(1 for m in matched if m.billing is not None)

        return {
            "total": total,
            "cpoe_match_rate": 100.0,
            "pharmacy_match_rate": pharmacy_matched / total * 100,
            "pivas_match_rate": pivas_matched / total * 100,
            "nursing_match_rate": nursing_matched / total * 100,
            "billing_match_rate": billing_matched / total * 100,
        }
