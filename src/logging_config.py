"""日志配置模块

配置标准 Python logging：输出到 logs/app.log（自动创建目录），
格式包含时间戳、模块名、级别、消息，控制台和文件双 handler，默认级别 INFO
"""

import logging
import os
from pathlib import Path


def setup_logging(log_file: str = "logs/app.log", level: int = logging.INFO) -> logging.Logger:
    """配置日志系统

    Args:
        log_file: 日志文件路径（相对于项目根目录）
        level: 日志级别，默认 INFO

    Returns:
        配置好的 logger 实例
    """
    # 确保日志目录存在
    log_path = Path(log_file)
    log_path.parent.mkdir(parents=True, exist_ok=True)

    # 定义日志格式
    formatter = logging.Formatter(
        fmt="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )

    # 获取根 logger
    logger = logging.getLogger()
    logger.setLevel(level)

    # 避免重复添加 handler
    if logger.handlers:
        logger.handlers.clear()

    # 文件 handler
    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setLevel(level)
    file_handler.setFormatter(formatter)

    # 控制台 handler
    console_handler = logging.StreamHandler()
    console_handler.setLevel(level)
    console_handler.setFormatter(formatter)

    # 添加 handler
    logger.addHandler(file_handler)
    logger.addHandler(console_handler)

    return logger


# 默认 logger 实例
default_logger = setup_logging()
