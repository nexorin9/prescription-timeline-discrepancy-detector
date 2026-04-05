"""护理执行数据加载器"""
import csv
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from src.models import PrescriptionRecord, SystemSource


class NursingLoader:
    """护理执行数据加载器

    从护理执行系统导出 CSV 文件加载处方记录。
    CSV 列：record_id, order_id, patient_id, patient_name, drug_name, dosage, frequency,
            nurse, execute_time, scan_time, status
    """

    def __init__(self, file_path: str):
        """初始化加载器

        Args:
            file_path: 护理执行数据 CSV 文件路径
        """
        self.file_path = Path(file_path)
        self._records: Optional[List[PrescriptionRecord]] = None

    def load(self) -> List[PrescriptionRecord]:
        """加载护理执行记录

        Returns:
            PrescriptionRecord 列表

        Raises:
            FileNotFoundError: CSV 文件不存在
        """
        if not self.file_path.exists():
            raise FileNotFoundError(f"护理执行数据文件不存在: {self.file_path}")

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
        # 解析时间字段：优先使用 scan_time（扫码时间），其次 execute_time
        scan_time_str = row.get("scan_time", "").strip()
        execute_time_str = row.get("execute_time", "").strip()

        timestamp: datetime
        if scan_time_str:
            timestamp = datetime.strptime(scan_time_str, "%Y-%m-%d %H:%M:%S")
        elif execute_time_str:
            timestamp = datetime.strptime(execute_time_str, "%Y-%m-%d %H:%M:%S")
        else:
            timestamp = datetime.now()

        # 处理 status 字段映射
        status_str = row.get("status", "").strip().lower()
        mapped_status = self._map_nursing_status(status_str)

        return PrescriptionRecord(
            patient_id=row["patient_id"].strip(),
            prescription_id=row["record_id"].strip(),
            drug_name=row["drug_name"].strip(),
            dosage=row["dosage"].strip(),
            frequency=row["frequency"].strip(),
            timestamp=timestamp,
            status=mapped_status,
            system_source=SystemSource.NURSING,
            patient_name=row.get("patient_name", "").strip() or None,
            nurse=row.get("nurse", "").strip() or None,
            extra={
                "order_id": row.get("order_id", "").strip(),
                "execute_time": execute_time_str,
                "scan_time": scan_time_str,
            },
        )

    def _map_nursing_status(self, status: str) -> str:
        """将护理执行状态映射为标准状态字符串

        Args:
            status: 护理执行状态原始值

        Returns:
            标准状态字符串：executed/missed/partial
        """
        if status == "executed":
            return "executed"
        elif status == "missed":
            return "missed"
        elif status == "partial":
            return "partial"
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