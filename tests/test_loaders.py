"""数据加载器单元测试"""
import csv
import os
import tempfile
from datetime import datetime
from pathlib import Path

import pytest

from src.loaders.billing_loader import BillingLoader
from src.loaders.cpoe_loader import CpoeLoader
from src.loaders.pharmacy_loader import PharmacyLoader
from src.loaders.pivas_loader import PivasLoader
from src.loaders.nursing_loader import NursingLoader
from src.models import SystemSource


class TestCpoeLoader:
    """CpoeLoader 单元测试"""

    def setup_method(self):
        """创建临时测试文件"""
        self.temp_dir = tempfile.mkdtemp()
        self.test_csv_path = os.path.join(self.temp_dir, "cpoe_orders.csv")

    def teardown_method(self):
        """清理临时文件"""
        if os.path.exists(self.test_csv_path):
            os.remove(self.test_csv_path)
        if os.path.exists(self.temp_dir):
            os.rmdir(self.temp_dir)

    def _create_test_csv(self, content: str):
        """创建测试 CSV 文件"""
        with open(self.test_csv_path, "w", encoding="utf-8") as f:
            f.write(content)

    def test_load_valid_csv(self):
        """测试加载有效 CSV 文件"""
        csv_content = (
            "order_id,patient_id,patient_name,drug_name,dosage,frequency,doctor,dept,order_time,confirm_time,cancel_time\n"
            "ORD001,P001,张三,注射用头孢呋辛钠,0.75g,q8h,李医生,呼吸内科,2024-01-15 08:00:00,2024-01-15 08:15:00,\n"
            "ORD002,P002,李四,阿莫西林胶囊,0.5g,tid,王医生,消化内科,2024-01-15 09:00:00,2024-01-15 09:30:00,\n"
        )
        self._create_test_csv(csv_content)

        loader = CpoeLoader(self.test_csv_path)
        records = loader.load()

        assert len(records) == 2
        assert records[0].patient_id == "P001"
        assert records[0].prescription_id == "ORD001"
        assert records[0].drug_name == "注射用头孢呋辛钠"
        assert records[0].dosage == "0.75g"
        assert records[0].frequency == "q8h"
        assert records[0].status == "confirmed"
        assert records[0].system_source == SystemSource.CPOE
        assert records[0].timestamp == datetime(2024, 1, 15, 8, 15, 0)

        assert records[1].patient_id == "P002"
        assert records[1].status == "confirmed"

    def test_canceled_prescription(self):
        """测试已取消处方"""
        csv_content = (
            "order_id,patient_id,patient_name,drug_name,dosage,frequency,doctor,dept,order_time,confirm_time,cancel_time\n"
            "ORD003,P003,王五,注射用奥美拉唑,40mg,qd,赵医生,急诊科,2024-01-15 10:00:00,,2024-01-15 10:30:00\n"
        )
        self._create_test_csv(csv_content)

        loader = CpoeLoader(self.test_csv_path)
        records = loader.load()

        assert len(records) == 1
        assert records[0].status == "canceled"

    def test_pending_prescription(self):
        """测试待确认处方（无 confirm_time 和 cancel_time）"""
        csv_content = (
            "order_id,patient_id,patient_name,drug_name,dosage,frequency,doctor,dept,order_time,confirm_time,cancel_time\n"
            "ORD006,P006,周八,注射用头孢曲松钠,1g,qd,吴医生,感染科,2024-01-15 12:00:00,,\n"
        )
        self._create_test_csv(csv_content)

        loader = CpoeLoader(self.test_csv_path)
        records = loader.load()

        assert len(records) == 1
        assert records[0].status == "pending"

    def test_file_not_found(self):
        """测试文件不存在时抛出 FileNotFoundError"""
        loader = CpoeLoader("/nonexistent/path/cpoe_orders.csv")
        with pytest.raises(FileNotFoundError):
            loader.load()

    def test_empty_csv(self):
        """测试空 CSV 文件返回空列表"""
        csv_content = "order_id,patient_id,patient_name,drug_name,dosage,frequency,doctor,dept,order_time,confirm_time,cancel_time\n"
        self._create_test_csv(csv_content)

        loader = CpoeLoader(self.test_csv_path)
        records = loader.load()

        assert len(records) == 0

    def test_get_records_cached(self):
        """测试记录缓存机制"""
        csv_content = (
            "order_id,patient_id,patient_name,drug_name,dosage,frequency,doctor,dept,order_time,confirm_time,cancel_time\n"
            "ORD001,P001,张三,注射用头孢呋辛钠,0.75g,q8h,李医生,呼吸内科,2024-01-15 08:00:00,2024-01-15 08:15:00,\n"
        )
        self._create_test_csv(csv_content)

        loader = CpoeLoader(self.test_csv_path)
        records1 = loader.get_records()
        records2 = loader.get_records()

        assert records1 is records2  # 应该是同一个缓存对象


class TestNursingLoader:
    """NursingLoader 单元测试"""

    def setup_method(self):
        """创建临时测试文件"""
        self.temp_dir = tempfile.mkdtemp()
        self.test_csv_path = os.path.join(self.temp_dir, "nursing_records.csv")

    def teardown_method(self):
        """清理临时文件"""
        if os.path.exists(self.test_csv_path):
            os.remove(self.test_csv_path)
        if os.path.exists(self.temp_dir):
            os.rmdir(self.temp_dir)

    def _create_test_csv(self, content: str):
        """创建测试 CSV 文件"""
        with open(self.test_csv_path, "w", encoding="utf-8") as f:
            f.write(content)

    def test_load_valid_csv_executed(self):
        """测试加载有效 CSV 文件（executed 状态）"""
        csv_content = (
            "record_id,order_id,patient_id,patient_name,drug_name,dosage,frequency,nurse,execute_time,scan_time,status\n"
            "NR001,ORD001,P001,张三,注射用头孢呋辛钠,0.75g,q8h,刘护士,2024-01-15 10:30:00,2024-01-15 10:35:00,executed\n"
            "NR002,ORD002,P002,李四,阿莫西林胶囊,0.5g,tid,王护士,2024-01-15 11:00:00,2024-01-15 11:05:00,executed\n"
        )
        self._create_test_csv(csv_content)

        loader = NursingLoader(self.test_csv_path)
        records = loader.load()

        assert len(records) == 2
        assert records[0].patient_id == "P001"
        assert records[0].prescription_id == "NR001"
        assert records[0].drug_name == "注射用头孢呋辛钠"
        assert records[0].dosage == "0.75g"
        assert records[0].frequency == "q8h"
        assert records[0].status == "executed"
        assert records[0].system_source == SystemSource.NURSING
        assert records[0].timestamp == datetime(2024, 1, 15, 10, 35, 0)  # scan_time
        assert records[0].nurse == "刘护士"
        assert records[0].patient_name == "张三"
        assert records[0].extra["order_id"] == "ORD001"

        assert records[1].patient_id == "P002"
        assert records[1].status == "executed"
        assert records[1].timestamp == datetime(2024, 1, 15, 11, 5, 0)

    def test_missed_prescription(self):
        """测试漏执行处方"""
        csv_content = (
            "record_id,order_id,patient_id,patient_name,drug_name,dosage,frequency,nurse,execute_time,scan_time,status\n"
            "NR003,ORD003,P003,王五,注射用奥美拉唑,40mg,qd,赵护士,2024-01-15 14:00:00,2024-01-15 14:05:00,missed\n"
        )
        self._create_test_csv(csv_content)

        loader = NursingLoader(self.test_csv_path)
        records = loader.load()

        assert len(records) == 1
        assert records[0].status == "missed"
        assert records[0].nurse == "赵护士"

    def test_partial_prescription(self):
        """测试部分执行处方"""
        csv_content = (
            "record_id,order_id,patient_id,patient_name,drug_name,dosage,frequency,nurse,execute_time,scan_time,status\n"
            "NR004,ORD004,P004,赵六,布洛芬混悬液,10ml,q6h,钱护士,2024-01-15 15:00:00,2024-01-15 15:02:00,partial\n"
        )
        self._create_test_csv(csv_content)

        loader = NursingLoader(self.test_csv_path)
        records = loader.load()

        assert len(records) == 1
        assert records[0].status == "partial"

    def test_fallback_to_execute_time(self):
        """测试无 scan_time 时回退到 execute_time"""
        csv_content = (
            "record_id,order_id,patient_id,patient_name,drug_name,dosage,frequency,nurse,execute_time,scan_time,status\n"
            "NR005,ORD005,P005,孙七,注射用氨溴索,30mg,qd,孙护士,2024-01-15 16:00:00,,executed\n"
        )
        self._create_test_csv(csv_content)

        loader = NursingLoader(self.test_csv_path)
        records = loader.load()

        assert len(records) == 1
        assert records[0].timestamp == datetime(2024, 1, 15, 16, 0, 0)  # execute_time
        assert records[0].status == "executed"

    def test_scan_time_vs_execute_time(self):
        """测试 scan_time 和 execute_time 的差异处理"""
        csv_content = (
            "record_id,order_id,patient_id,patient_name,drug_name,dosage,frequency,nurse,execute_time,scan_time,status\n"
            "NR006,ORD006,P006,周八,注射用头孢曲松钠,1g,qd,吴护士,2024-01-15 17:00:00,2024-01-15 17:10:00,executed\n"
        )
        self._create_test_csv(csv_content)

        loader = NursingLoader(self.test_csv_path)
        records = loader.load()

        assert len(records) == 1
        # scan_time 应优先于 execute_time
        assert records[0].timestamp == datetime(2024, 1, 15, 17, 10, 0)
        assert records[0].extra["execute_time"] == "2024-01-15 17:00:00"
        assert records[0].extra["scan_time"] == "2024-01-15 17:10:00"

    def test_file_not_found(self):
        """测试文件不存在时抛出 FileNotFoundError"""
        loader = NursingLoader("/nonexistent/path/nursing_records.csv")
        with pytest.raises(FileNotFoundError):
            loader.load()

    def test_empty_csv(self):
        """测试空 CSV 文件返回空列表"""
        csv_content = "record_id,order_id,patient_id,patient_name,drug_name,dosage,frequency,nurse,execute_time,scan_time,status\n"
        self._create_test_csv(csv_content)

        loader = NursingLoader(self.test_csv_path)
        records = loader.load()

        assert len(records) == 0

    def test_get_records_cached(self):
        """测试记录缓存机制"""
        csv_content = (
            "record_id,order_id,patient_id,patient_name,drug_name,dosage,frequency,nurse,execute_time,scan_time,status\n"
            "NR001,ORD001,P001,张三,注射用头孢呋辛钠,0.75g,q8h,刘护士,2024-01-15 10:30:00,2024-01-15 10:35:00,executed\n"
        )
        self._create_test_csv(csv_content)

        loader = NursingLoader(self.test_csv_path)
        records1 = loader.get_records()
        records2 = loader.get_records()

        assert records1 is records2  # 应该是同一个缓存对象

    def test_optional_fields(self):
        """测试可选字段处理"""
        csv_content = (
            "record_id,order_id,patient_id,patient_name,drug_name,dosage,frequency,nurse,execute_time,scan_time,status\n"
            "NR007,ORD007,P007,孙九,注射用头孢呋辛钠,0.75g,q8h,刘护士,2024-01-15 10:30:00,2024-01-15 10:35:00,executed\n"
        )
        self._create_test_csv(csv_content)

        loader = NursingLoader(self.test_csv_path)
        records = loader.load()

        assert records[0].patient_name == "孙九"
        assert records[0].nurse == "刘护士"
        assert records[0].extra["order_id"] == "ORD007"


class TestPharmacyLoader:
    """PharmacyLoader 单元测试"""

    def setup_method(self):
        """创建临时测试文件"""
        self.temp_dir = tempfile.mkdtemp()
        self.test_csv_path = os.path.join(self.temp_dir, "pharmacy_review.csv")

    def teardown_method(self):
        """清理临时文件"""
        if os.path.exists(self.test_csv_path):
            os.remove(self.test_csv_path)
        if os.path.exists(self.temp_dir):
            os.rmdir(self.temp_dir)

    def _create_test_csv(self, content: str):
        """创建测试 CSV 文件"""
        with open(self.test_csv_path, "w", encoding="utf-8") as f:
            f.write(content)

    def test_load_valid_csv(self):
        """测试加载有效 CSV 文件（approved）"""
        csv_content = (
            "review_id,order_id,patient_id,drug_name,dosage,frequency,pharmacist,review_time,result,result_time\n"
            "REV001,ORD001,P001,注射用头孢呋辛钠,0.75g,q8h,张药师,2024-01-15 08:20:00,approved,2024-01-15 08:25:00\n"
            "REV002,ORD002,P002,阿莫西林胶囊,0.5g,tid,李药师,2024-01-15 09:35:00,approved,2024-01-15 09:40:00\n"
        )
        self._create_test_csv(csv_content)

        loader = PharmacyLoader(self.test_csv_path)
        records = loader.load()

        assert len(records) == 2
        assert records[0].patient_id == "P001"
        assert records[0].prescription_id == "REV001"
        assert records[0].drug_name == "注射用头孢呋辛钠"
        assert records[0].dosage == "0.75g"
        assert records[0].frequency == "q8h"
        assert records[0].status == "approved"
        assert records[0].system_source == SystemSource.PHARMACY
        assert records[0].timestamp == datetime(2024, 1, 15, 8, 25, 0)
        assert records[0].pharmacist == "张药师"

        assert records[1].patient_id == "P002"
        assert records[1].status == "approved"

    def test_rejected_prescription(self):
        """测试已拒绝处方"""
        csv_content = (
            "review_id,order_id,patient_id,drug_name,dosage,frequency,pharmacist,review_time,result,result_time\n"
            "REV003,ORD003,P003,注射用奥美拉唑,40mg,qd,王药师,2024-01-15 10:05:00,rejected,2024-01-15 10:10:00\n"
        )
        self._create_test_csv(csv_content)

        loader = PharmacyLoader(self.test_csv_path)
        records = loader.load()

        assert len(records) == 1
        assert records[0].status == "rejected"
        assert records[0].pharmacist == "王药师"

    def test_pending_prescription(self):
        """测试待审处方（pending）"""
        csv_content = (
            "review_id,order_id,patient_id,drug_name,dosage,frequency,pharmacist,review_time,result,result_time\n"
            "REV004,ORD004,P004,注射用头孢曲松钠,1g,qd,赵药师,2024-01-15 11:00:00,pending,2024-01-15 11:05:00\n"
        )
        self._create_test_csv(csv_content)

        loader = PharmacyLoader(self.test_csv_path)
        records = loader.load()

        assert len(records) == 1
        assert records[0].status == "pending"

    def test_fallback_to_review_time(self):
        """测试无 result_time 时回退到 review_time"""
        csv_content = (
            "review_id,order_id,patient_id,drug_name,dosage,frequency,pharmacist,review_time,result,result_time\n"
            "REV005,ORD005,P005,阿司匹林肠溶片,100mg,qd,孙药师,2024-01-15 12:00:00,approved,\n"
        )
        self._create_test_csv(csv_content)

        loader = PharmacyLoader(self.test_csv_path)
        records = loader.load()

        assert len(records) == 1
        assert records[0].timestamp == datetime(2024, 1, 15, 12, 0, 0)
        assert records[0].status == "approved"

    def test_file_not_found(self):
        """测试文件不存在时抛出 FileNotFoundError"""
        loader = PharmacyLoader("/nonexistent/path/pharmacy_review.csv")
        with pytest.raises(FileNotFoundError):
            loader.load()

    def test_empty_csv(self):
        """测试空 CSV 文件返回空列表"""
        csv_content = "review_id,order_id,patient_id,drug_name,dosage,frequency,pharmacist,review_time,result,result_time\n"
        self._create_test_csv(csv_content)

        loader = PharmacyLoader(self.test_csv_path)
        records = loader.load()

        assert len(records) == 0

    def test_get_records_cached(self):
        """测试记录缓存机制"""
        csv_content = (
            "review_id,order_id,patient_id,drug_name,dosage,frequency,pharmacist,review_time,result,result_time\n"
            "REV001,ORD001,P001,注射用头孢呋辛钠,0.75g,q8h,张药师,2024-01-15 08:20:00,approved,2024-01-15 08:25:00\n"
        )
        self._create_test_csv(csv_content)

        loader = PharmacyLoader(self.test_csv_path)
        records1 = loader.get_records()
        records2 = loader.get_records()

        assert records1 is records2  # 应该是同一个缓存对象


class TestPivasLoader:
    """PivasLoader 单元测试"""

    def setup_method(self):
        """创建临时测试文件"""
        self.temp_dir = tempfile.mkdtemp()
        self.test_csv_path = os.path.join(self.temp_dir, "pivas_records.csv")

    def teardown_method(self):
        """清理临时文件"""
        if os.path.exists(self.test_csv_path):
            os.remove(self.test_csv_path)
        if os.path.exists(self.temp_dir):
            os.rmdir(self.temp_dir)

    def _create_test_csv(self, content: str):
        """创建测试 CSV 文件"""
        with open(self.test_csv_path, "w", encoding="utf-8") as f:
            f.write(content)

    def test_load_valid_csv_released(self):
        """测试加载有效 CSV 文件（released 状态）"""
        csv_content = (
            "pivas_id,order_id,patient_id,drug_name,dosage,frequency,receive_time,preparation_start,preparation_end,release_time,status\n"
            "PIV001,ORD001,P001,注射用头孢呋辛钠,0.75g,q8h,2024-01-15 08:30:00,2024-01-15 08:45:00,2024-01-15 09:30:00,2024-01-15 10:00:00,released\n"
            "PIV002,ORD002,P002,阿莫西林胶囊,0.5g,tid,2024-01-15 09:00:00,2024-01-15 09:15:00,2024-01-15 10:00:00,2024-01-15 10:30:00,released\n"
        )
        self._create_test_csv(csv_content)

        loader = PivasLoader(self.test_csv_path)
        records = loader.load()

        assert len(records) == 2
        assert records[0].patient_id == "P001"
        assert records[0].prescription_id == "PIV001"
        assert records[0].drug_name == "注射用头孢呋辛钠"
        assert records[0].dosage == "0.75g"
        assert records[0].frequency == "q8h"
        assert records[0].status == "released"
        assert records[0].system_source == SystemSource.PIVAS
        assert records[0].timestamp == datetime(2024, 1, 15, 10, 0, 0)  # release_time
        assert records[0].extra["order_id"] == "ORD001"

        assert records[1].patient_id == "P002"
        assert records[1].status == "released"
        assert records[1].timestamp == datetime(2024, 1, 15, 10, 30, 0)

    def test_pending_status(self):
        """测试 pending 状态使用 receive_time"""
        csv_content = (
            "pivas_id,order_id,patient_id,drug_name,dosage,frequency,receive_time,preparation_start,preparation_end,release_time,status\n"
            "PIV003,ORD003,P003,注射用奥美拉唑,40mg,qd,2024-01-15 10:00:00,2024-01-15 10:30:00,2024-01-15 11:00:00,2024-01-15 11:30:00,pending\n"
        )
        self._create_test_csv(csv_content)

        loader = PivasLoader(self.test_csv_path)
        records = loader.load()

        assert len(records) == 1
        assert records[0].status == "pending"
        assert records[0].timestamp == datetime(2024, 1, 15, 10, 0, 0)  # receive_time

    def test_in_preparation_status(self):
        """测试 in_preparation 状态使用 preparation_start"""
        csv_content = (
            "pivas_id,order_id,patient_id,drug_name,dosage,frequency,receive_time,preparation_start,preparation_end,release_time,status\n"
            "PIV004,ORD004,P004,布洛芬混悬液,10ml,q6h,2024-01-15 11:00:00,2024-01-15 11:15:00,2024-01-15 12:00:00,2024-01-15 12:30:00,in_preparation\n"
        )
        self._create_test_csv(csv_content)

        loader = PivasLoader(self.test_csv_path)
        records = loader.load()

        assert len(records) == 1
        assert records[0].status == "in_preparation"
        assert records[0].timestamp == datetime(2024, 1, 15, 11, 15, 0)  # preparation_start

    def test_completed_status(self):
        """测试 completed 状态使用 preparation_end"""
        csv_content = (
            "pivas_id,order_id,patient_id,drug_name,dosage,frequency,receive_time,preparation_start,preparation_end,release_time,status\n"
            "PIV005,ORD005,P005,注射用氨溴索,30mg,qd,2024-01-15 14:00:00,2024-01-15 14:20:00,2024-01-15 15:00:00,2024-01-15 15:30:00,completed\n"
        )
        self._create_test_csv(csv_content)

        loader = PivasLoader(self.test_csv_path)
        records = loader.load()

        assert len(records) == 1
        assert records[0].status == "completed"
        assert records[0].timestamp == datetime(2024, 1, 15, 15, 0, 0)  # preparation_end

    def test_fallback_time(self):
        """测试时间字段缺失时的回退逻辑"""
        csv_content = (
            "pivas_id,order_id,patient_id,drug_name,dosage,frequency,receive_time,preparation_start,preparation_end,release_time,status\n"
            "PIV006,ORD006,P006,注射用头孢曲松钠,1g,qd,2024-01-15 16:00:00,,2024-01-15 17:00:00,,completed\n"
        )
        self._create_test_csv(csv_content)

        loader = PivasLoader(self.test_csv_path)
        records = loader.load()

        assert len(records) == 1
        assert records[0].status == "completed"
        # completed 状态应使用 preparation_end
        assert records[0].timestamp == datetime(2024, 1, 15, 17, 0, 0)

    def test_file_not_found(self):
        """测试文件不存在时抛出 FileNotFoundError"""
        loader = PivasLoader("/nonexistent/path/pivas_records.csv")
        with pytest.raises(FileNotFoundError):
            loader.load()

    def test_empty_csv(self):
        """测试空 CSV 文件返回空列表"""
        csv_content = "pivas_id,order_id,patient_id,drug_name,dosage,frequency,receive_time,preparation_start,preparation_end,release_time,status\n"
        self._create_test_csv(csv_content)

        loader = PivasLoader(self.test_csv_path)
        records = loader.load()

        assert len(records) == 0

    def test_get_records_cached(self):
        """测试记录缓存机制"""
        csv_content = (
            "pivas_id,order_id,patient_id,drug_name,dosage,frequency,receive_time,preparation_start,preparation_end,release_time,status\n"
            "PIV001,ORD001,P001,注射用头孢呋辛钠,0.75g,q8h,2024-01-15 08:30:00,2024-01-15 08:45:00,2024-01-15 09:30:00,2024-01-15 10:00:00,released\n"
        )
        self._create_test_csv(csv_content)

        loader = PivasLoader(self.test_csv_path)
        records1 = loader.get_records()
        records2 = loader.get_records()

        assert records1 is records2  # 应该是同一个缓存对象

class TestBillingLoader:
    """BillingLoader 单元测试"""

    def setup_method(self):
        """创建临时测试文件"""
        self.temp_dir = tempfile.mkdtemp()
        self.test_csv_path = os.path.join(self.temp_dir, "billing_records.csv")

    def teardown_method(self):
        """清理临时文件"""
        if os.path.exists(self.test_csv_path):
            os.remove(self.test_csv_path)
        if os.path.exists(self.temp_dir):
            os.rmdir(self.temp_dir)

    def _create_test_csv(self, content: str):
        """创建测试 CSV 文件"""
        with open(self.test_csv_path, "w", encoding="utf-8") as f:
            f.write(content)

    def test_load_valid_csv_billed(self):
        """测试加载有效 CSV 文件（billed 状态）"""
        csv_content = (
            "billing_id,order_id,patient_id,drug_name,dosage,frequency,dept,charge_type,bill_time,settle_time,status\n"
            "BIL001,ORD001,P001,注射用头孢呋辛钠,0.75g,q8h,呼吸内科,药品费,2024-01-15 10:40:00,2024-01-15 10:45:00,billed\n"
            "BIL002,ORD002,P002,阿莫西林胶囊,0.5g,tid,消化内科,药品费,2024-01-15 11:10:00,2024-01-15 11:15:00,billed\n"
        )
        self._create_test_csv(csv_content)

        loader = BillingLoader(self.test_csv_path)
        records = loader.load()

        assert len(records) == 2
        assert records[0].patient_id == "P001"
        assert records[0].prescription_id == "BIL001"
        assert records[0].drug_name == "注射用头孢呋辛钠"
        assert records[0].dosage == "0.75g"
        assert records[0].frequency == "q8h"
        assert records[0].status == "billed"
        assert records[0].system_source == SystemSource.BILLING
        assert records[0].timestamp == datetime(2024, 1, 15, 10, 40, 0)  # bill_time
        assert records[0].dept == "呼吸内科"
        assert records[0].extra["order_id"] == "ORD001"
        assert records[0].extra["charge_type"] == "药品费"

        assert records[1].patient_id == "P002"
        assert records[1].status == "billed"
        assert records[1].timestamp == datetime(2024, 1, 15, 11, 10, 0)

    def test_pending_status(self):
        """测试 pending 状态"""
        csv_content = (
            "billing_id,order_id,patient_id,drug_name,dosage,frequency,dept,charge_type,bill_time,settle_time,status\n"
            "BIL003,ORD003,P003,注射用奥美拉唑,40mg,qd,急诊科,药品费,2024-01-15 12:00:00,,pending\n"
        )
        self._create_test_csv(csv_content)

        loader = BillingLoader(self.test_csv_path)
        records = loader.load()

        assert len(records) == 1
        assert records[0].status == "pending"
        assert records[0].dept == "急诊科"

    def test_settled_status(self):
        """测试 settled 状态"""
        csv_content = (
            "billing_id,order_id,patient_id,drug_name,dosage,frequency,dept,charge_type,bill_time,settle_time,status\n"
            "BIL004,ORD004,P004,布洛芬混悬液,10ml,q6h,儿科,药品费,2024-01-15 13:00:00,2024-01-15 13:05:00,settled\n"
        )
        self._create_test_csv(csv_content)

        loader = BillingLoader(self.test_csv_path)
        records = loader.load()

        assert len(records) == 1
        assert records[0].status == "settled"
        assert records[0].extra["settle_time"] == "2024-01-15 13:05:00"

    def test_fallback_to_settle_time(self):
        """测试无 bill_time 时回退到 settle_time"""
        csv_content = (
            "billing_id,order_id,patient_id,drug_name,dosage,frequency,dept,charge_type,bill_time,settle_time,status\n"
            "BIL005,ORD005,P005,注射用氨溴索,30mg,qd,呼吸内科,药品费,,2024-01-15 14:00:00,billed\n"
        )
        self._create_test_csv(csv_content)

        loader = BillingLoader(self.test_csv_path)
        records = loader.load()

        assert len(records) == 1
        assert records[0].timestamp == datetime(2024, 1, 15, 14, 0, 0)  # settle_time
        assert records[0].status == "billed"

    def test_bill_time_vs_settle_time(self):
        """测试 bill_time 和 settle_time 的差异处理"""
        csv_content = (
            "billing_id,order_id,patient_id,drug_name,dosage,frequency,dept,charge_type,bill_time,settle_time,status\n"
            "BIL006,ORD006,P006,注射用头孢曲松钠,1g,qd,感染科,药品费,2024-01-15 15:00:00,2024-01-15 15:10:00,settled\n"
        )
        self._create_test_csv(csv_content)

        loader = BillingLoader(self.test_csv_path)
        records = loader.load()

        assert len(records) == 1
        # bill_time 应优先于 settle_time
        assert records[0].timestamp == datetime(2024, 1, 15, 15, 0, 0)
        assert records[0].extra["settle_time"] == "2024-01-15 15:10:00"

    def test_file_not_found(self):
        """测试文件不存在时抛出 FileNotFoundError"""
        loader = BillingLoader("/nonexistent/path/billing_records.csv")
        with pytest.raises(FileNotFoundError):
            loader.load()

    def test_empty_csv(self):
        """测试空 CSV 文件返回空列表"""
        csv_content = "billing_id,order_id,patient_id,drug_name,dosage,frequency,dept,charge_type,bill_time,settle_time,status\n"
        self._create_test_csv(csv_content)

        loader = BillingLoader(self.test_csv_path)
        records = loader.load()

        assert len(records) == 0

    def test_get_records_cached(self):
        """测试记录缓存机制"""
        csv_content = (
            "billing_id,order_id,patient_id,drug_name,dosage,frequency,dept,charge_type,bill_time,settle_time,status\n"
            "BIL001,ORD001,P001,注射用头孢呋辛钠,0.75g,q8h,呼吸内科,药品费,2024-01-15 10:40:00,2024-01-15 10:45:00,billed\n"
        )
        self._create_test_csv(csv_content)

        loader = BillingLoader(self.test_csv_path)
        records1 = loader.get_records()
        records2 = loader.get_records()

        assert records1 is records2  # 应该是同一个缓存对象
