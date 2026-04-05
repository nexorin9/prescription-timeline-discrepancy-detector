"""CPOE（医生工作站）数据加载器"""
import csv
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from src.models import PrescriptionRecord, SystemSource


class CpoeLoader:
    """CPOE 处方数据加载器

    从 CPOE 系统导出 CSV 文件加载处方记录。
    CSV 列：order_id, patient_id, patient_name, drug_name, dosage, frequency,
            doctor, dept, order_time, confirm_time, cancel_time
    """

    def __init__(self, file_path: str):
        """初始化加载器

        Args:
            file_path: CPOE 数据 CSV 文件路径
        """
        self.file_path = Path(file_path)
        self._records: Optional[List[PrescriptionRecord]] = None

    def load(self) -> List[PrescriptionRecord]:
        """加载 CPOE 处方记录

        Returns:
            PrescriptionRecord 列表

        Raises:
            FileNotFoundError: CSV 文件不存在
        """
        if not self.file_path.exists():
            raise FileNotFoundError(f"CPOE 数据文件不存在: {self.file_path}")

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
        # 解析时间字段
        confirm_time_str = row.get("confirm_time", "").strip()
        cancel_time_str = row.get("cancel_time", "").strip()
        order_time_str = row.get("order_time", "").strip()

        # 使用 confirm_time 作为主时间戳
        timestamp: datetime
        if confirm_time_str:
            timestamp = datetime.strptime(confirm_time_str, "%Y-%m-%d %H:%M:%S")
        elif order_time_str:
            timestamp = datetime.strptime(order_time_str, "%Y-%m-%d %H:%M:%S")
        else:
            timestamp = datetime.now()

        # 推断状态
        status = self._infer_status(confirm_time_str, cancel_time_str)

        return PrescriptionRecord(
            patient_id=row["patient_id"].strip(),
            prescription_id=row["order_id"].strip(),
            drug_name=row["drug_name"].strip(),
            dosage=row["dosage"].strip(),
            frequency=row["frequency"].strip(),
            timestamp=timestamp,
            status=status,
            system_source=SystemSource.CPOE,
            patient_name=row.get("patient_name", "").strip() or None,
            doctor=row.get("doctor", "").strip() or None,
            dept=row.get("dept", "").strip() or None,
        )

    def _infer_status(self, confirm_time: str, cancel_time: str) -> str:
        """根据时间字段推断处方状态

        Args:
            confirm_time: 确认时间
            cancel_time: 取消时间

        Returns:
            状态字符串：confirmed/canceled/pending
        """
        if cancel_time:
            return "canceled"
        if confirm_time:
            return "confirmed"
        return "pending"

    def get_records(self) -> List[PrescriptionRecord]:
        """获取已加载的记录（带缓存）

        Returns:
            PrescriptionRecord 列表
        """
        if self._records is None:
            return self.load()
        return self._records
