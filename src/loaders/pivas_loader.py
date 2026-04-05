"""PIVAS（静配中心）数据加载器"""
import csv
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from src.models import PrescriptionRecord, SystemSource


class PivasLoader:
    """PIVAS 静配中心数据加载器

    从 PIVAS 系统导出 CSV 文件加载处方记录。
    CSV 列：pivas_id, order_id, patient_id, drug_name, dosage, frequency,
            receive_time, preparation_start, preparation_end, release_time, status
    """

    def __init__(self, file_path: str):
        """初始化加载器

        Args:
            file_path: PIVAS 数据 CSV 文件路径
        """
        self.file_path = Path(file_path)
        self._records: Optional[List[PrescriptionRecord]] = None

    def load(self) -> List[PrescriptionRecord]:
        """加载 PIVAS 静配记录

        Returns:
            PrescriptionRecord 列表

        Raises:
            FileNotFoundError: CSV 文件不存在
        """
        if not self.file_path.exists():
            raise FileNotFoundError(f"PIVAS 数据文件不存在: {self.file_path}")

        records: List[PrescriptionRecord] = []
        with open(self.file_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                record = self._parse_row(row)
                records.append(record)

        self._records = records
        return records

    def _parse_row(self, row: dict) -> PrescriptionRecord:
        """解析单行 CSV 数据

        Args:
            row: CSV 字典行

        Returns:
            PrescriptionRecord 实例
        """
        # 获取状态
        status = row.get("status", "").strip().lower()

        # 根据状态获取对应时间戳
        timestamp = self._get_timestamp_by_status(row, status)

        return PrescriptionRecord(
            patient_id=row["patient_id"].strip(),
            prescription_id=row["pivas_id"].strip(),
            drug_name=row["drug_name"].strip(),
            dosage=row["dosage"].strip(),
            frequency=row["frequency"].strip(),
            timestamp=timestamp,
            status=status,
            system_source=SystemSource.PIVAS,
            extra={
                "order_id": row.get("order_id", "").strip(),
                "receive_time": row.get("receive_time", "").strip(),
                "preparation_start": row.get("preparation_start", "").strip(),
                "preparation_end": row.get("preparation_end", "").strip(),
                "release_time": row.get("release_time", "").strip(),
            },
        )

    def _get_timestamp_by_status(self, row: dict, status: str) -> datetime:
        """根据状态获取对应时间戳

        PIVAS 流程：receive_time -> preparation_start -> preparation_end -> release_time
        状态与时间对应关系：
        - pending: receive_time
        - in_preparation: preparation_start
        - completed: preparation_end
        - released: release_time

        Args:
            row: CSV 字典行
            status: 状态值

        Returns:
            对应状态的时间戳
        """
        time_formats = ["%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"]

        def parse_time(time_str: str) -> datetime:
            """尝试解析时间字符串"""
            time_str = time_str.strip()
            if not time_str:
                return None
            for fmt in time_formats:
                try:
                    return datetime.strptime(time_str, fmt)
                except ValueError:
                    continue
            return None

        if status == "pending":
            time_str = row.get("receive_time", "").strip()
            ts = parse_time(time_str)
            if ts:
                return ts
        elif status == "in_preparation":
            time_str = row.get("preparation_start", "").strip()
            ts = parse_time(time_str)
            if ts:
                return ts
            # 回退到 receive_time
            ts = parse_time(row.get("receive_time", "").strip())
            if ts:
                return ts
        elif status == "completed":
            time_str = row.get("preparation_end", "").strip()
            ts = parse_time(time_str)
            if ts:
                return ts
            # 回退链
            ts = parse_time(row.get("preparation_start", "").strip())
            if ts:
                return ts
            ts = parse_time(row.get("receive_time", "").strip())
            if ts:
                return ts
        elif status == "released":
            time_str = row.get("release_time", "").strip()
            ts = parse_time(time_str)
            if ts:
                return ts
            # 回退链
            ts = parse_time(row.get("preparation_end", "").strip())
            if ts:
                return ts
            ts = parse_time(row.get("preparation_start", "").strip())
            if ts:
                return ts
            ts = parse_time(row.get("receive_time", "").strip())
            if ts:
                return ts

        # 默认使用 receive_time
        ts = parse_time(row.get("receive_time", "").strip())
        if ts:
            return ts

        return datetime.now()

    def get_records(self) -> List[PrescriptionRecord]:
        """获取已加载的记录（带缓存）

        Returns:
            PrescriptionRecord 列表
        """
        if self._records is None:
            return self.load()
        return self._records