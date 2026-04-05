"""HIS计费数据加载器"""
import csv
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from src.models import PrescriptionRecord, SystemSource


class BillingLoader:
    """HIS计费数据加载器

    从HIS计费系统导出 CSV 文件加载处方记录。
    CSV 列：billing_id, order_id, patient_id, drug_name, dosage, frequency,
            dept, charge_type, bill_time, settle_time, status
    """

    def __init__(self, file_path: str):
        """初始化加载器

        Args:
            file_path: HIS计费数据 CSV 文件路径
        """
        self.file_path = Path(file_path)
        self._records: Optional[List[PrescriptionRecord]] = None

    def load(self) -> List[PrescriptionRecord]:
        """加载HIS计费记录

        Returns:
            PrescriptionRecord 列表

        Raises:
            FileNotFoundError: CSV 文件不存在
        """
        if not self.file_path.exists():
            raise FileNotFoundError(f"HIS计费数据文件不存在: {self.file_path}")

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
        # 解析时间字段：优先使用 bill_time（开账时间），其次 settle_time（结算时间）
        bill_time_str = row.get("bill_time", "").strip()
        settle_time_str = row.get("settle_time", "").strip()

        timestamp: datetime
        if bill_time_str:
            timestamp = datetime.strptime(bill_time_str, "%Y-%m-%d %H:%M:%S")
        elif settle_time_str:
            timestamp = datetime.strptime(settle_time_str, "%Y-%m-%d %H:%M:%S")
        else:
            timestamp = datetime.now()

        # 处理 status 字段映射
        status_str = row.get("status", "").strip().lower()
        mapped_status = self._map_billing_status(status_str)

        return PrescriptionRecord(
            patient_id=row["patient_id"].strip(),
            prescription_id=row["billing_id"].strip(),
            drug_name=row["drug_name"].strip(),
            dosage=row["dosage"].strip(),
            frequency=row["frequency"].strip(),
            timestamp=timestamp,
            status=mapped_status,
            system_source=SystemSource.BILLING,
            dept=row.get("dept", "").strip() or None,
            extra={
                "order_id": row.get("order_id", "").strip(),
                "charge_type": row.get("charge_type", "").strip(),
                "settle_time": settle_time_str,
            },
        )

    def _map_billing_status(self, status: str) -> str:
        """将计费状态映射为标准状态字符串

        Args:
            status: 计费状态原始值

        Returns:
            标准状态字符串：pending/billed/settled
        """
        if status == "pending":
            return "pending"
        elif status == "billed":
            return "billed"
        elif status == "settled":
            return "settled"
        else:
            # 未知状态时返回原始值
            return status if status else "unknown"

    def get_records(self) -> List[PrescriptionRecord]:
        """获取已加载的记录（带缓存）

        Returns:
            PrescriptionRecord 列表
        """
        if self._records is None:
            return self.load()
        return self._records