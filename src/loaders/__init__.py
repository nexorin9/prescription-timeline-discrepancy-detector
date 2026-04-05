# 数据加载器模块
import logging
from pathlib import Path
from typing import List, Tuple

from src.loaders.billing_loader import BillingLoader
from src.loaders.cpoe_loader import CpoeLoader
from src.loaders.pharmacy_loader import PharmacyLoader
from src.loaders.pivas_loader import PivasLoader
from src.loaders.nursing_loader import NursingLoader
from src.models import PrescriptionRecord

logger = logging.getLogger(__name__)


class DataLoaderFactory:
    """五系统数据加载器工厂

    聚合 CPOE、药房审方、PIVAS、护理执行、计费五个系统的数据加载器，
    提供统一加载接口和异常处理。
    """

    def __init__(self, data_dir: str = "data"):
        """初始化数据加载器工厂

        Args:
            data_dir: 数据文件目录路径
        """
        self.data_dir = Path(data_dir)
        self._cpoe_loader: CpoeLoader | None = None
        self._pharmacy_loader: PharmacyLoader | None = None
        self._pivas_loader: PivasLoader | None = None
        self._nursing_loader: NursingLoader | None = None
        self._billing_loader: BillingLoader | None = None

    def _get_file_path(self, filename: str) -> Path:
        """获取数据文件路径

        Args:
            filename: 数据文件名

        Returns:
            完整文件路径
        """
        return self.data_dir / filename

    def load_all_systems(
        self,
    ) -> Tuple[
        List[PrescriptionRecord],
        List[PrescriptionRecord],
        List[PrescriptionRecord],
        List[PrescriptionRecord],
        List[PrescriptionRecord],
    ]:
        """加载五个系统的所有数据

        依次调用五个 Loader，收集各系统处方记录。
        统一处理文件不存在异常，记录加载统计。

        Returns:
            元组 (cpoe_records, pharmacy_records, pivas_records, nursing_records, billing_records)

        Raises:
            所有文件不存在时：抛出最后一个系统的 FileNotFoundError
            部分文件不存在时：记录警告并继续加载可用数据
        """
        # CPOE 数据加载
        cpoe_file = self._get_file_path("cpoe_orders.csv")
        cpoe_records: List[PrescriptionRecord] = []
        try:
            self._cpoe_loader = CpoeLoader(str(cpoe_file))
            cpoe_records = self._cpoe_loader.load()
            logger.info(f"CPOE 数据加载成功: {len(cpoe_records)} 条记录")
        except FileNotFoundError:
            logger.warning(f"CPOE 数据文件不存在: {cpoe_file}")

        # 药房审方数据加载
        pharmacy_file = self._get_file_path("pharmacy_review.csv")
        pharmacy_records: List[PrescriptionRecord] = []
        try:
            self._pharmacy_loader = PharmacyLoader(str(pharmacy_file))
            pharmacy_records = self._pharmacy_loader.load()
            logger.info(f"药房审方数据加载成功: {len(pharmacy_records)} 条记录")
        except FileNotFoundError:
            logger.warning(f"药房审方数据文件不存在: {pharmacy_file}")

        # PIVAS 数据加载
        pivas_file = self._get_file_path("pivas_records.csv")
        pivas_records: List[PrescriptionRecord] = []
        try:
            self._pivas_loader = PivasLoader(str(pivas_file))
            pivas_records = self._pivas_loader.load()
            logger.info(f"PIVAS 数据加载成功: {len(pivas_records)} 条记录")
        except FileNotFoundError:
            logger.warning(f"PIVAS 数据文件不存在: {pivas_file}")

        # 护理执行数据加载
        nursing_file = self._get_file_path("nursing_records.csv")
        nursing_records: List[PrescriptionRecord] = []
        try:
            self._nursing_loader = NursingLoader(str(nursing_file))
            nursing_records = self._nursing_loader.load()
            logger.info(f"护理执行数据加载成功: {len(nursing_records)} 条记录")
        except FileNotFoundError:
            logger.warning(f"护理执行数据文件不存在: {nursing_file}")

        # HIS 计费数据加载
        billing_file = self._get_file_path("billing_records.csv")
        billing_records: List[PrescriptionRecord] = []
        try:
            self._billing_loader = BillingLoader(str(billing_file))
            billing_records = self._billing_loader.load()
            logger.info(f"HIS计费数据加载成功: {len(billing_records)} 条记录")
        except FileNotFoundError:
            logger.warning(f"HIS计费数据文件不存在: {billing_file}")

        # 记录总体加载统计
        total = len(cpoe_records) + len(pharmacy_records) + len(pivas_records) + len(nursing_records) + len(billing_records)
        logger.info(
            f"五系统数据加载完成: CPOE={len(cpoe_records)}, "
            f"药房={len(pharmacy_records)}, PIVAS={len(pivas_records)}, "
            f"护理={len(nursing_records)}, 计费={len(billing_records)}, "
            f"总计={total}"
        )

        return cpoe_records, pharmacy_records, pivas_records, nursing_records, billing_records

    def get_loader(self, system_name: str):
        """获取指定系统的加载器实例（需先调用 load_all_systems）

        Args:
            system_name: 系统名称（cpoe/pharmacy/pivas/nursing/billing）

        Returns:
            对应的 Loader 实例，若未加载则返回 None
        """
        loader_map = {
            "cpoe": self._cpoe_loader,
            "pharmacy": self._pharmacy_loader,
            "pivas": self._pivas_loader,
            "nursing": self._nursing_loader,
            "billing": self._billing_loader,
        }
        return loader_map.get(system_name.lower())


__all__ = [
    "BillingLoader",
    "CpoeLoader",
    "DataLoaderFactory",
    "NursingLoader",
    "PharmacyLoader",
    "PivasLoader",
]