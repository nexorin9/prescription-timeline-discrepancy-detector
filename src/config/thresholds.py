"""延迟阈值配置类"""
from dataclasses import dataclass
from enum import IntEnum
from pathlib import Path
from typing import Dict, Optional

import yaml

from ..models import SystemSource


class ThresholdValidationError(Exception):
    """阈值配置验证异常"""
    pass


# 内部节点标识（包含PIVAS的子阶段）
class InternalNode(IntEnum):
    """内部节点标识（含PIVAS子阶段）"""
    CPOE = 0
    PHARMACY = 1
    PIVAS_RECEIVE = 2
    PIVAS_COMPLETE = 3
    NURSING = 4
    BILLING = 5


@dataclass
class NodePair:
    """节点对及延迟阈值"""
    node_a: str
    node_b: str
    max_delay_minutes: float


@dataclass
class SeverityMultipliers:
    """严重程度倍数阈值"""
    critical_threshold: float = 3.0
    warning_threshold: float = 1.0


class DelayThresholdConfig:
    """延迟阈值配置管理器"""

    # 有效的节点名称映射（支持内部节点标识与字符串互转）
    VALID_NODES = {
        "CPOE": InternalNode.CPOE,
        "PHARMACY": InternalNode.PHARMACY,
        "PIVAS_RECEIVE": InternalNode.PIVAS_RECEIVE,
        "PIVAS_COMPLETE": InternalNode.PIVAS_COMPLETE,
        "NURSING": InternalNode.NURSING,
        "BILLING": InternalNode.BILLING,
    }

    # 节点显示名称
    NODE_DISPLAY_NAMES = {
        "CPOE": "CPOE开立",
        "PHARMACY": "药房审方",
        "PIVAS_RECEIVE": "PIVAS接收",
        "PIVAS_COMPLETE": "PIVAS完成",
        "NURSING": "护理执行",
        "BILLING": "计费开账",
    }

    def __init__(self, config_path: Optional[str] = None):
        """
        初始化延迟阈值配置

        Args:
            config_path: YAML配置文件路径，默认使用 src/config/delay_thresholds.yaml
        """
        if config_path is None:
            config_path = Path(__file__).parent / "delay_thresholds.yaml"
        else:
            config_path = Path(config_path)

        self._config_path = config_path
        self._thresholds: Dict[str, Dict[str, float]] = {}
        self._severity_multipliers = SeverityMultipliers()
        self._load_and_validate()

    def _load_and_validate(self) -> None:
        """加载并验证配置"""
        if not self._config_path.exists():
            raise ThresholdValidationError(f"配置文件不存在: {self._config_path}")

        with open(self._config_path, "r", encoding="utf-8") as f:
            config = yaml.safe_load(f)

        if not config:
            raise ThresholdValidationError("配置文件为空")

        # 加载阈值配置
        thresholds_data = config.get("thresholds", [])
        if not thresholds_data:
            raise ThresholdValidationError("配置中缺少 thresholds 节点")

        for item in thresholds_data:
            node_a = item.get("node_a", "")
            node_b = item.get("node_b", "")
            delay = item.get("max_delay_minutes", 0)

            # 验证节点名称
            if node_a not in self.VALID_NODES:
                raise ThresholdValidationError(f"无效的节点A: {node_a}")
            if node_b not in self.VALID_NODES:
                raise ThresholdValidationError(f"无效的节点B: {node_b}")

            # 验证延迟值
            if not isinstance(delay, (int, float)) or delay <= 0:
                raise ThresholdValidationError(
                    f"节点对 {node_a} → {node_b} 的延迟阈值必须为正数，实际值: {delay}"
                )

            # 检查节点顺序是否合法（节点B必须在节点A之后）
            if self.VALID_NODES[node_b] <= self.VALID_NODES[node_a]:
                raise ThresholdValidationError(
                    f"节点顺序非法: {node_a} → {node_b}，节点B必须在节点A之后"
                )

            key = f"{node_a}_TO_{node_b}"
            self._thresholds[key] = {
                "node_a": node_a,
                "node_b": node_b,
                "max_delay_minutes": float(delay),
            }

        # 加载严重程度倍数
        multipliers = config.get("severity_multipliers", {})
        self._severity_multipliers = SeverityMultipliers(
            critical_threshold=float(multipliers.get("critical_threshold", 3.0)),
            warning_threshold=float(multipliers.get("warning_threshold", 1.0)),
        )

        # 验证倍数值
        if self._severity_multipliers.critical_threshold < self._severity_multipliers.warning_threshold:
            raise ThresholdValidationError(
                f"critical_threshold ({self._severity_multipliers.critical_threshold}) "
                f"必须 >= warning_threshold ({self._severity_multipliers.warning_threshold})"
            )

    def get_threshold(self, node_a: str, node_b: str) -> Optional[float]:
        """
        获取两个节点间的延迟阈值

        Args:
            node_a: 起始节点名称
            node_b: 目标节点名称

        Returns:
            延迟阈值（分钟），如果节点对不存在返回None
        """
        key = f"{node_a}_TO_{node_b}"
        return self._thresholds.get(key, {}).get("max_delay_minutes")

    def get_all_thresholds(self) -> Dict[str, Dict[str, float]]:
        """获取所有阈值配置"""
        return dict(self._thresholds)

    @property
    def severity_multipliers(self) -> SeverityMultipliers:
        """获取严重程度倍数配置"""
        return self._severity_multipliers

    def is_critical(self, delay_minutes: float, threshold_minutes: float) -> bool:
        """判断是否为严重延迟（CRITICAL）"""
        if threshold_minutes <= 0:
            return False
        return (delay_minutes / threshold_minutes) >= self._severity_multipliers.critical_threshold

    def is_warning(self, delay_minutes: float, threshold_minutes: float) -> bool:
        """判断是否为警告延迟（WARNING）"""
        if threshold_minutes <= 0:
            return False
        ratio = delay_minutes / threshold_minutes
        return self._severity_multipliers.warning_threshold <= ratio < self._severity_multipliers.critical_threshold

    def is_info(self, delay_minutes: float, threshold_minutes: float) -> bool:
        """判断是否为信息级（INFO）"""
        return not self.is_critical(delay_minutes, threshold_minutes) and \
               not self.is_warning(delay_minutes, threshold_minutes)

    def __repr__(self) -> str:
        return (
            f"DelayThresholdConfig(path={self._config_path}, "
            f"thresholds={len(self._thresholds)})"
        )