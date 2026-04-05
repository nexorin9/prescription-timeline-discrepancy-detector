"""统一数据模型定义"""
from dataclasses import dataclass, field
from datetime import datetime
from enum import IntEnum
from typing import Optional


class SystemSource(IntEnum):
    """处方流转系统来源枚举"""
    CPOE = 0       # 医生工作站
    PHARMACY = 1   # 药房审方
    PIVAS = 2      # 静配中心
    NURSING = 3    # 护理执行
    BILLING = 4    # HIS计费


class DiscrepancyType(IntEnum):
    """差异类型枚举"""
    MISSING_NODE = 0      # 节点缺失
    EXCESSIVE_DELAY = 1  # 过度延迟
    STATUS_MISMATCH = 2  # 状态矛盾
    REVERSE_ORDER = 3    # 时间倒流


class Severity(IntEnum):
    """严重程度枚举"""
    INFO = 0      # 信息级
    WARNING = 1   # 警告级
    CRITICAL = 2  # 严重级


@dataclass
class PrescriptionRecord:
    """处方记录统一数据模型"""
    patient_id: str                      # 患者ID
    prescription_id: str                 # 处方ID（各系统原始ID）
    drug_name: str                       # 药品名称
    dosage: str                          # 剂量
    frequency: str                       # 用药频率
    timestamp: datetime                  # 事件时间戳
    status: str                          # 状态（各系统原始值）
    system_source: SystemSource          # 系统来源
    # 以下为可选扩展字段
    patient_name: Optional[str] = None   # 患者姓名
    doctor: Optional[str] = None          # 医生
    pharmacist: Optional[str] = None     # 药师
    nurse: Optional[str] = None          # 护士
    dept: Optional[str] = None           # 科室
    extra: dict = field(default_factory=dict)  # 各系统特有扩展字段


@dataclass
class MatchedPrescription:
    """跨系统匹配的处方"""
    patient_id: str
    drug_name: str
    dosage: str
    frequency: str
    cpoe: Optional[PrescriptionRecord] = None
    pharmacy: Optional[PrescriptionRecord] = None
    pivas: Optional[PrescriptionRecord] = None
    nursing: Optional[PrescriptionRecord] = None
    billing: Optional[PrescriptionRecord] = None


@dataclass
class DiscrepancyResult:
    """差异检测结果"""
    prescription_key: str                 # 处方唯一标识（patient_id + drug_name + dosage + frequency）
    node_a: SystemSource                  # 节点A
    node_b: SystemSource                  # 节点B
    delay_minutes: float                  # 延迟分钟数
    discrepancy_type: DiscrepancyType     # 差异类型
    severity: Severity                   # 严重程度
    matched_prescription: Optional[MatchedPrescription] = None  # 关联的匹配处方
    extra: dict = field(default_factory=dict)  # 扩展字段（用于查询结果存储额外信息如时间戳、科室等）

    def __str__(self) -> str:
        node_a_name = SystemSource(self.node_a).name
        node_b_name = SystemSource(self.node_b).name
        type_name = DiscrepancyType(self.discrepancy_type).name
        severity_name = Severity(self.severity).name
        return (
            f"[{severity_name}] {self.prescription_key}: "
            f"{node_a_name} → {node_b_name} | "
            f"类型: {type_name} | 延迟: {self.delay_minutes:.1f}分钟"
        )
