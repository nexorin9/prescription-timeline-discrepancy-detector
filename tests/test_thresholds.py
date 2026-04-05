"""延迟阈值配置单元测试"""
import tempfile
from pathlib import Path

import pytest
import yaml

from src.config import DelayThresholdConfig, ThresholdValidationError


class TestDelayThresholdConfig:
    """测试 DelayThresholdConfig 类"""

    @pytest.fixture
    def valid_yaml_content(self) -> str:
        """有效的YAML配置内容"""
        return """
thresholds:
  - node_a: CPOE
    node_b: PHARMACY
    max_delay_minutes: 30
  - node_a: PHARMACY
    node_b: PIVAS_RECEIVE
    max_delay_minutes: 15
  - node_a: PIVAS_RECEIVE
    node_b: PIVAS_COMPLETE
    max_delay_minutes: 60
  - node_a: PIVAS_COMPLETE
    node_b: NURSING
    max_delay_minutes: 120
  - node_a: NURSING
    node_b: BILLING
    max_delay_minutes: 30

severity_multipliers:
  critical_threshold: 3.0
  warning_threshold: 1.0
"""

    @pytest.fixture
    def temp_config_file(self, valid_yaml_content: str) -> Path:
        """创建临时配置文件"""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".yaml", delete=False, encoding="utf-8"
        ) as f:
            f.write(valid_yaml_content)
            return Path(f.name)

    def test_load_valid_config(self, temp_config_file: Path):
        """测试加载有效配置"""
        config = DelayThresholdConfig(str(temp_config_file))

        assert config.get_threshold("CPOE", "PHARMACY") == 30.0
        assert config.get_threshold("PHARMACY", "PIVAS_RECEIVE") == 15.0
        assert config.get_threshold("PIVAS_RECEIVE", "PIVAS_COMPLETE") == 60.0
        assert config.get_threshold("PIVAS_COMPLETE", "NURSING") == 120.0
        assert config.get_threshold("NURSING", "BILLING") == 30.0

    def test_get_nonexistent_threshold(self, temp_config_file: Path):
        """测试获取不存在的节点对阈值"""
        config = DelayThresholdConfig(str(temp_config_file))

        assert config.get_threshold("CPOE", "BILLING") is None
        assert config.get_threshold("INVALID", "NURSING") is None

    def test_severity_multipliers(self, temp_config_file: Path):
        """测试严重程度倍数配置"""
        config = DelayThresholdConfig(str(temp_config_file))

        assert config.severity_multipliers.critical_threshold == 3.0
        assert config.severity_multipliers.warning_threshold == 1.0

    def test_is_critical(self, temp_config_file: Path):
        """测试CRITICAL判定"""
        config = DelayThresholdConfig(str(temp_config_file))
        threshold = config.get_threshold("CPOE", "PHARMACY")  # 30分钟

        # 3倍及以上 → CRITICAL
        assert config.is_critical(90, threshold) is True   # 3倍
        assert config.is_critical(100, threshold) is True  # 超过3倍
        # 3倍以下 → 不是CRITICAL
        assert config.is_critical(60, threshold) is False  # 2倍
        assert config.is_critical(30, threshold) is False  # 1倍

    def test_is_warning(self, temp_config_file: Path):
        """测试WARNING判定"""
        config = DelayThresholdConfig(str(temp_config_file))
        threshold = config.get_threshold("CPOE", "PHARMACY")  # 30分钟

        # 1-3倍之间 → WARNING
        assert config.is_warning(30, threshold) is True   # 1倍
        assert config.is_warning(60, threshold) is True    # 2倍
        assert config.is_warning(89, threshold) is True   # 略低于3倍
        # 超出3倍或低于1倍 → 不是WARNING
        assert config.is_warning(90, threshold) is False   # 3倍
        assert config.is_warning(15, threshold) is False  # 0.5倍

    def test_is_info(self, temp_config_file: Path):
        """测试INFO判定"""
        config = DelayThresholdConfig(str(temp_config_file))
        threshold = config.get_threshold("CPOE", "PHARMACY")  # 30分钟

        # 低于1倍 → INFO
        assert config.is_info(15, threshold) is True    # 0.5倍
        assert config.is_info(0, threshold) is True     # 0倍
        # 1倍及以上 → 不是INFO
        assert config.is_info(30, threshold) is False   # 1倍
        assert config.is_info(60, threshold) is False   # 2倍

    def test_file_not_found(self):
        """测试配置文件不存在"""
        with pytest.raises(ThresholdValidationError, match="配置文件不存在"):
            DelayThresholdConfig("/nonexistent/path/config.yaml")

    def test_empty_config(self):
        """测试空配置文件"""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".yaml", delete=False, encoding="utf-8"
        ) as f:
            f.write("")
            path = Path(f.name)

        try:
            with pytest.raises(ThresholdValidationError, match="配置文件为空"):
                DelayThresholdConfig(str(path))
        finally:
            path.unlink()

    def test_missing_thresholds_section(self):
        """测试缺少thresholds节点"""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".yaml", delete=False, encoding="utf-8"
        ) as f:
            yaml.dump({"severity_multipliers": {"critical_threshold": 3.0}}, f)
            path = Path(f.name)

        try:
            with pytest.raises(ThresholdValidationError, match="缺少 thresholds 节点"):
                DelayThresholdConfig(str(path))
        finally:
            path.unlink()

    def test_invalid_node_name(self):
        """测试无效的节点名称"""
        content = """
thresholds:
  - node_a: INVALID_NODE
    node_b: PHARMACY
    max_delay_minutes: 30
"""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".yaml", delete=False, encoding="utf-8"
        ) as f:
            f.write(content)
            path = Path(f.name)

        try:
            with pytest.raises(ThresholdValidationError, match="无效的节点A"):
                DelayThresholdConfig(str(path))
        finally:
            path.unlink()

    def test_negative_delay(self):
        """测试负数延迟阈值"""
        content = """
thresholds:
  - node_a: CPOE
    node_b: PHARMACY
    max_delay_minutes: -10
"""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".yaml", delete=False, encoding="utf-8"
        ) as f:
            f.write(content)
            path = Path(f.name)

        try:
            with pytest.raises(ThresholdValidationError, match="延迟阈值必须为正数"):
                DelayThresholdConfig(str(path))
        finally:
            path.unlink()

    def test_zero_delay(self):
        """测试零延迟阈值"""
        content = """
thresholds:
  - node_a: CPOE
    node_b: PHARMACY
    max_delay_minutes: 0
"""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".yaml", delete=False, encoding="utf-8"
        ) as f:
            f.write(content)
            path = Path(f.name)

        try:
            with pytest.raises(ThresholdValidationError, match="延迟阈值必须为正数"):
                DelayThresholdConfig(str(path))
        finally:
            path.unlink()

    def test_invalid_node_order(self):
        """测试节点顺序非法（节点B在节点A之前）"""
        content = """
thresholds:
  - node_a: PHARMACY
    node_b: CPOE
    max_delay_minutes: 30
"""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".yaml", delete=False, encoding="utf-8"
        ) as f:
            f.write(content)
            path = Path(f.name)

        try:
            with pytest.raises(ThresholdValidationError, match="节点顺序非法"):
                DelayThresholdConfig(str(path))
        finally:
            path.unlink()

    def test_invalid_severity_multipliers(self):
        """测试严重程度倍数配置无效"""
        content = """
thresholds:
  - node_a: CPOE
    node_b: PHARMACY
    max_delay_minutes: 30

severity_multipliers:
  critical_threshold: 1.0
  warning_threshold: 3.0
"""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".yaml", delete=False, encoding="utf-8"
        ) as f:
            f.write(content)
            path = Path(f.name)

        try:
            with pytest.raises(
                ThresholdValidationError,
                match="critical_threshold.*必须.*>=.*warning_threshold",
            ):
                DelayThresholdConfig(str(path))
        finally:
            path.unlink()

    def test_get_all_thresholds(self, temp_config_file: Path):
        """测试获取所有阈值配置"""
        config = DelayThresholdConfig(str(temp_config_file))
        all_thresholds = config.get_all_thresholds()

        assert len(all_thresholds) == 5
        assert "CPOE_TO_PHARMACY" in all_thresholds
        assert all_thresholds["CPOE_TO_PHARMACY"]["max_delay_minutes"] == 30.0

    def test_repr(self, temp_config_file: Path):
        """测试__repr__方法"""
        config = DelayThresholdConfig(str(temp_config_file))
        repr_str = repr(config)

        assert "DelayThresholdConfig" in repr_str
        assert "thresholds=5" in repr_str

    def test_default_config_path(self, monkeypatch):
        """测试默认配置文件路径"""
        # 临时将模块路径切换到有效配置目录
        import src.config.thresholds as thresholds_module

        # 使用项目中的实际配置文件
        config = DelayThresholdConfig()
        assert config.get_threshold("CPOE", "PHARMACY") == 30.0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
