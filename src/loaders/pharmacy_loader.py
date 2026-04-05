"""药房审方数据加载器"""
import csv
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from src.models import PrescriptionRecord, SystemSource


class PharmacyLoader:
    """药房审方数据加载器

    从药房审方系统导出 CSV 文件加载处方记录。
    CSV 列：review_id, order_id, patient_id, drug_name, dosage, frequency,
            pharmacist, review_time, result, result_time
    """

    def __init__(self, file_path: str):
        """初始化加载器

        Args:
            file_path: 药房审方数据 CSV 文件路径
        """
        self.file_path = Path(file_path)
        self._records: Optional[List[PrescriptionRecord]] = None

    def load(self) -> List[PrescriptionRecord]:
        """加载药房审方记录

        Returns:
            PrescriptionRecord 列表

        Raises:
            FileNotFoundError: CSV 文件不存在
        """
        if not self.file_path.exists():
            raise FileNotFoundError(f"药房审方数据文件不存在: {self.file_path}")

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
        # 解析时间字段：优先使用 result_time，其次 review_time
        result_time_str = row.get("result_time", "").strip()
        review_time_str = row.get("review_time", "").strip()

        timestamp: datetime
        if result_time_str:
            timestamp = datetime.strptime(result_time_str, "%Y-%m-%d %H:%M:%S")
        elif review_time_str:
            timestamp = datetime.strptime(review_time_str, "%Y-%m-%d %H:%M:%S")
        else:
            timestamp = datetime.now()

        # 处理 result 字段映射
        result_str = row.get("result", "").strip().lower()
        status = self._map_result_status(result_str)

        return PrescriptionRecord(
            patient_id=row["patient_id"].strip(),
            prescription_id=row["review_id"].strip(),
            drug_name=row["drug_name"].strip(),
            dosage=row["dosage"].strip(),
            frequency=row["frequency"].strip(),
            timestamp=timestamp,
            status=status,
            system_source=SystemSource.PHARMACY,
            pharmacist=row.get("pharmacist", "").strip() or None,
        )

    def _map_result_status(self, result: str) -> str:
        """将审方结果映射为状态字符串

        Args:
            result: 审方结果原始值

        Returns:
            状态字符串：approved/rejected/pending
        """
        if result == "approved":
            return "approved"
        elif result == "rejected":
            return "rejected"
        elif result == "pending":
            return "pending"
        else:
            # 未知状态时返回原始值
            return result if result else "pending"

    def get_records(self) -> List[PrescriptionRecord]:
        """获取已加载的记录（带缓存）

        Returns:
            PrescriptionRecord 列表
        """
        if self._records is None:
            return self.load()
        return self._records