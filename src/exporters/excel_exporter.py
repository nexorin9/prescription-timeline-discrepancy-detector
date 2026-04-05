"""Excel 导出模块 - 将差异分析结果导出为 Excel 格式"""
import logging
from datetime import datetime
from typing import List, Dict, Any, Optional

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

from src.models import (
    DiscrepancyResult,
    MatchedPrescription,
    SystemSource,
    DiscrepancyType,
    Severity,
)

logger = logging.getLogger(__name__)

# 颜色定义
COLOR_CRITICAL = "FF0000"  # 红色
COLOR_WARNING = "FFFF00"  # 黄色
COLOR_HEADER = "4472C4"  # 蓝色
COLOR_HEADER_FONT = "FFFFFF"  # 白色
COLOR_INFO_BG = "FFFFFF"  # 白色背景

# 边框样式
thin_border = Border(
    left=Side(style='thin'),
    right=Side(style='thin'),
    top=Side(style='thin'),
    bottom=Side(style='thin')
)


def _get_severity_fill(severity: Severity) -> PatternFill:
    """根据严重程度获取单元格填充颜色"""
    if severity == Severity.CRITICAL:
        return PatternFill(start_color=COLOR_CRITICAL, end_color=COLOR_CRITICAL, fill_type="solid")
    elif severity == Severity.WARNING:
        return PatternFill(start_color=COLOR_WARNING, end_color=COLOR_WARNING, fill_type="solid")
    else:
        return PatternFill(start_color=COLOR_INFO_BG, end_color=COLOR_INFO_BG, fill_type="solid")


def _get_severity_str(severity: Severity) -> str:
    """获取严重程度字符串"""
    severity_map = {
        Severity.INFO: "信息",
        Severity.WARNING: "警告",
        Severity.CRITICAL: "严重",
    }
    return severity_map.get(severity, "未知")


def _get_discrepancy_type_str(discrepancy_type: DiscrepancyType) -> str:
    """获取差异类型字符串"""
    type_map = {
        DiscrepancyType.MISSING_NODE: "节点缺失",
        DiscrepancyType.EXCESSIVE_DELAY: "过度延迟",
        DiscrepancyType.STATUS_MISMATCH: "状态矛盾",
        DiscrepancyType.REVERSE_ORDER: "时间倒流",
    }
    return type_map.get(discrepancy_type, "未知")


def _get_system_source_str(system_source: SystemSource) -> str:
    """获取系统来源字符串"""
    source_map = {
        SystemSource.CPOE: "CPOE",
        SystemSource.PHARMACY: "药房审方",
        SystemSource.PIVAS: "PIVAS",
        SystemSource.NURSING: "护理执行",
        SystemSource.BILLING: "计费",
    }
    return source_map.get(system_source, "未知")


def _get_status_display(status: Optional[str]) -> str:
    """获取状态的友好显示"""
    if not status:
        return "无记录"
    status_lower = status.lower()
    status_map = {
        "confirmed": "已确认",
        "approved": "已通过",
        "rejected": "已拒绝",
        "pending": "待处理",
        "executed": "已执行",
        "missed": "已漏执行",
        "partial": "部分执行",
        "billed": "已开账",
        "settled": "已结算",
        "in_preparation": "配置中",
        "completed": "已完成",
        "released": "已发放",
        "已确认": "已确认",
        "已通过": "已通过",
        "已拒绝": "已拒绝",
        "待处理": "待处理",
        "已执行": "已执行",
        "已漏执行": "已漏执行",
        "部分执行": "部分执行",
        "已开账": "已开账",
        "已结算": "已结算",
        "配置中": "配置中",
        "已完成": "已完成",
        "已发放": "已发放",
    }
    return status_map.get(status_lower, status)


def export_to_excel(
    results: List[DiscrepancyResult],
    matched_prescriptions: List[MatchedPrescription],
    output_path: str,
) -> None:
    """导出差异分析结果到 Excel 文件

    生成三个 Sheet：
    1. 差异总览 - 所有差异记录
    2. 处方时间线 - 每张处方的五个节点时间戳
    3. 统计摘要 - 各科室差异数量、严重程度分布、平均延迟

    Args:
        results: 差异检测结果列表
        matched_prescriptions: 匹配的处方列表
        output_path: 输出文件路径
    """
    wb = Workbook()

    # 移除默认 sheet
    if "Sheet" in wb.sheetnames:
        wb.remove(wb["Sheet"])

    # 创建三个 Sheet
    _create_discrepancy_overview_sheet(wb, results)
    _create_prescription_timeline_sheet(wb, matched_prescriptions)
    _create_statistics_summary_sheet(wb, results, matched_prescriptions)

    # 保存文件
    wb.save(output_path)
    logger.info(f"Excel 导出完成: {output_path}")


def _create_discrepancy_overview_sheet(
    wb: Workbook, results: List[DiscrepancyResult]
) -> None:
    """创建差异总览 Sheet

    列：处方key、节点对、延迟分钟、类型、严重程度、科室
    CRITICAL 行红色、WARNING 行黄色背景
    """
    ws = wb.create_sheet("差异总览", 0)

    # 定义表头
    headers = ["处方标识", "节点A", "节点B", "延迟(分钟)", "差异类型", "严重程度", "科室"]

    # 写入表头
    header_fill = PatternFill(start_color=COLOR_HEADER, end_color=COLOR_HEADER, fill_type="solid")
    header_font = Font(color=COLOR_HEADER_FONT, bold=True)

    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = thin_border

    # 写入数据
    for row_idx, result in enumerate(results, 2):
        matched = result.matched_prescription
        dept = matched.nursing.dept if matched and matched.nursing and matched.nursing.dept else ""

        row_data = [
            result.prescription_key,
            _get_system_source_str(result.node_a),
            _get_system_source_str(result.node_b),
            f"{result.delay_minutes:.1f}" if result.delay_minutes >= 0 else "N/A",
            _get_discrepancy_type_str(result.discrepancy_type),
            _get_severity_str(result.severity),
            dept,
        ]

        for col, value in enumerate(row_data, 1):
            cell = ws.cell(row=row_idx, column=col, value=value)
            cell.border = thin_border
            cell.alignment = Alignment(horizontal="left", vertical="center")

            # 根据严重程度设置颜色
            if result.severity == Severity.CRITICAL:
                cell.fill = _get_severity_fill(Severity.CRITICAL)
                cell.font = Font(color="FFFFFF", bold=True)
            elif result.severity == Severity.WARNING:
                cell.fill = _get_severity_fill(Severity.WARNING)

    # 设置列宽
    column_widths = [40, 12, 12, 12, 12, 10, 15]
    for col, width in enumerate(column_widths, 1):
        ws.column_dimensions[get_column_letter(col)].width = width

    # 冻结首行
    ws.freeze_panes = "A2"

    logger.debug(f"差异总览 Sheet 写入 {len(results)} 条记录")


def _create_prescription_timeline_sheet(
    wb: Workbook, matched_prescriptions: List[MatchedPrescription]
) -> None:
    """创建处方时间线 Sheet

    每张处方一行，五个节点时间戳列：CPOE时间、药房审方时间、PIVAS配置时间、护理执行时间、计费时间
    """
    ws = wb.create_sheet("处方时间线", 1)

    # 定义表头
    headers = [
        "患者ID", "药品名称", "剂量", "频率",
        "CPOE时间", "CPOE状态",
        "药房审方时间", "药房审方状态",
        "PIVAS配置时间", "PIVAS状态",
        "护理执行时间", "护理执行状态",
        "计费时间", "计费状态",
    ]

    # 写入表头
    header_fill = PatternFill(start_color=COLOR_HEADER, end_color=COLOR_HEADER, fill_type="solid")
    header_font = Font(color=COLOR_HEADER_FONT, bold=True)

    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = thin_border

    # 写入数据
    for row_idx, matched in enumerate(matched_prescriptions, 2):
        # 基本信息
        row_data = [
            matched.patient_id,
            matched.drug_name,
            matched.dosage,
            matched.frequency,
        ]

        # 五个节点的时间戳和状态
        nodes = [
            (matched.cpoe, "CPOE"),
            (matched.pharmacy, "药房审方"),
            (matched.pivas, "PIVAS"),
            (matched.nursing, "护理执行"),
            (matched.billing, "计费"),
        ]

        for node_rec, node_name in nodes:
            if node_rec:
                timestamp_str = node_rec.timestamp.strftime("%Y-%m-%d %H:%M:%S") if node_rec.timestamp else "无"
                row_data.append(timestamp_str)
                row_data.append(_get_status_display(node_rec.status))
            else:
                row_data.extend(["无", "无"])

        # 写入行数据
        for col, value in enumerate(row_data, 1):
            cell = ws.cell(row=row_idx, column=col, value=value)
            cell.border = thin_border
            cell.alignment = Alignment(horizontal="left", vertical="center")

    # 设置列宽
    column_widths = [12, 15, 10, 8, 18, 10, 18, 10, 18, 10, 18, 10, 18, 10]
    for col, width in enumerate(column_widths, 1):
        ws.column_dimensions[get_column_letter(col)].width = width

    # 冻结首行
    ws.freeze_panes = "A2"

    logger.debug(f"处方时间线 Sheet 写入 {len(matched_prescriptions)} 条记录")


def _create_statistics_summary_sheet(
    wb: Workbook,
    results: List[DiscrepancyResult],
    matched_prescriptions: List[MatchedPrescription],
) -> None:
    """创建统计摘要 Sheet

    包含：
    - 各科室差异数量
    - 严重程度分布
    - 平均延迟统计
    - 节点对差异统计
    """
    ws = wb.create_sheet("统计摘要", 2)

    # 计算统计数据
    stats = _calculate_statistics(results, matched_prescriptions)

    # 写入标题
    title_font = Font(bold=True, size=14)
    ws.cell(row=1, column=1, value="处方流转差异分析统计摘要").font = title_font
    ws.cell(row=1, column=1, value="处方流转差异分析统计摘要")
    ws.merge_cells("A1:D1")

    current_row = 3

    # 1. 总体统计
    ws.cell(row=current_row, column=1, value="总体统计").font = Font(bold=True)
    current_row += 1

    summary_data = [
        ("分析处方总数", stats["total_prescriptions"]),
        ("检测到差异总数", stats["total_discrepancies"]),
        ("平均每处方差异数", f"{stats['avg_discrepancies_per_prescription']:.2f}"),
    ]
    for label, value in summary_data:
        ws.cell(row=current_row, column=1, value=label)
        ws.cell(row=current_row, column=2, value=value)
        current_row += 1

    current_row += 1

    # 2. 严重程度分布
    ws.cell(row=current_row, column=1, value="严重程度分布").font = Font(bold=True)
    current_row += 1

    severity_headers = ["严重程度", "数量", "占比"]
    for col, header in enumerate(severity_headers, 1):
        cell = ws.cell(row=current_row, column=col, value=header)
        cell.fill = PatternFill(start_color=COLOR_HEADER, end_color=COLOR_HEADER, fill_type="solid")
        cell.font = Font(color=COLOR_HEADER_FONT, bold=True)
        cell.border = thin_border
    current_row += 1

    for severity_name, count in stats["by_severity"].items():
        ws.cell(row=current_row, column=1, value=severity_name)
        ws.cell(row=current_row, column=2, value=count)
        ws.cell(row=current_row, column=3, value=f"{stats['severity_percentages'].get(severity_name, 0):.1f}%")

        # 设置颜色
        if "严重" in severity_name:
            ws.cell(row=current_row, column=1).fill = PatternFill(start_color="FF6666", end_color="FF6666", fill_type="solid")
        elif "警告" in severity_name:
            ws.cell(row=current_row, column=1).fill = PatternFill(start_color="FFFF66", end_color="FFFF66", fill_type="solid")

        current_row += 1

    current_row += 1

    # 3. 差异类型分布
    ws.cell(row=current_row, column=1, value="差异类型分布").font = Font(bold=True)
    current_row += 1

    type_headers = ["差异类型", "数量", "占比"]
    for col, header in enumerate(type_headers, 1):
        cell = ws.cell(row=current_row, column=col, value=header)
        cell.fill = PatternFill(start_color=COLOR_HEADER, end_color=COLOR_HEADER, fill_type="solid")
        cell.font = Font(color=COLOR_HEADER_FONT, bold=True)
        cell.border = thin_border
    current_row += 1

    for type_name, count in stats["by_type"].items():
        ws.cell(row=current_row, column=1, value=type_name)
        ws.cell(row=current_row, column=2, value=count)
        ws.cell(row=current_row, column=3, value=f"{stats['type_percentages'].get(type_name, 0):.1f}%")
        current_row += 1

    current_row += 1

    # 4. 节点对差异统计
    ws.cell(row=current_row, column=1, value="节点对差异统计").font = Font(bold=True)
    current_row += 1

    node_headers = ["节点对", "差异数量"]
    for col, header in enumerate(node_headers, 1):
        cell = ws.cell(row=current_row, column=col, value=header)
        cell.fill = PatternFill(start_color=COLOR_HEADER, end_color=COLOR_HEADER, fill_type="solid")
        cell.font = Font(color=COLOR_HEADER_FONT, bold=True)
        cell.border = thin_border
    current_row += 1

    for node_pair, count in sorted(stats["by_node_pair"].items(), key=lambda x: x[1], reverse=True):
        ws.cell(row=current_row, column=1, value=node_pair)
        ws.cell(row=current_row, column=2, value=count)
        current_row += 1

    current_row += 1

    # 5. 各科室差异统计
    ws.cell(row=current_row, column=1, value="各科室差异统计").font = Font(bold=True)
    current_row += 1

    if stats["by_dept"]:
        dept_headers = ["科室", "差异数量"]
        for col, header in enumerate(dept_headers, 1):
            cell = ws.cell(row=current_row, column=col, value=header)
            cell.fill = PatternFill(start_color=COLOR_HEADER, end_color=COLOR_HEADER, fill_type="solid")
            cell.font = Font(color=COLOR_HEADER_FONT, bold=True)
            cell.border = thin_border
        current_row += 1

        for dept, count in sorted(stats["by_dept"].items(), key=lambda x: x[1], reverse=True):
            ws.cell(row=current_row, column=1, value=dept)
            ws.cell(row=current_row, column=2, value=count)
            current_row += 1
    else:
        ws.cell(row=current_row, column=1, value="暂无科室数据")
        current_row += 1

    current_row += 1

    # 6. 平均延迟统计
    ws.cell(row=current_row, column=1, value="平均延迟统计（分钟）").font = Font(bold=True)
    current_row += 1

    delay_headers = ["节点对", "平均延迟", "最大延迟", "最小延迟"]
    for col, header in enumerate(delay_headers, 1):
        cell = ws.cell(row=current_row, column=col, value=header)
        cell.fill = PatternFill(start_color=COLOR_HEADER, end_color=COLOR_HEADER, fill_type="solid")
        cell.font = Font(color=COLOR_HEADER_FONT, bold=True)
        cell.border = thin_border
    current_row += 1

    for node_pair, delay_stats in sorted(stats["avg_delays_by_node_pair"].items()):
        ws.cell(row=current_row, column=1, value=node_pair)
        ws.cell(row=current_row, column=2, value=f"{delay_stats['avg']:.1f}")
        ws.cell(row=current_row, column=3, value=f"{delay_stats['max']:.1f}")
        ws.cell(row=current_row, column=4, value=f"{delay_stats['min']:.1f}")
        current_row += 1

    # 设置列宽
    ws.column_dimensions["A"].width = 25
    ws.column_dimensions["B"].width = 15
    ws.column_dimensions["C"].width = 15
    ws.column_dimensions["D"].width = 15

    logger.debug("统计摘要 Sheet 创建完成")


def _calculate_statistics(
    results: List[DiscrepancyResult],
    matched_prescriptions: List[MatchedPrescription],
) -> Dict[str, Any]:
    """计算统计数据"""
    total_prescriptions = len(matched_prescriptions)
    total_discrepancies = len(results)

    # 按严重程度统计
    by_severity: Dict[str, int] = {}
    severity_percentages: Dict[str, float] = {}
    for result in results:
        severity_name = _get_severity_str(result.severity)
        by_severity[severity_name] = by_severity.get(severity_name, 0) + 1

    for severity, count in by_severity.items():
        severity_percentages[severity] = (count / total_discrepancies * 100) if total_discrepancies > 0 else 0

    # 按类型统计
    by_type: Dict[str, int] = {}
    type_percentages: Dict[str, float] = {}
    for result in results:
        type_name = _get_discrepancy_type_str(result.discrepancy_type)
        by_type[type_name] = by_type.get(type_name, 0) + 1

    for type_name, count in by_type.items():
        type_percentages[type_name] = (count / total_discrepancies * 100) if total_discrepancies > 0 else 0

    # 按节点对统计
    by_node_pair: Dict[str, int] = {}
    for result in results:
        node_pair = f"{_get_system_source_str(result.node_a)} → {_get_system_source_str(result.node_b)}"
        by_node_pair[node_pair] = by_node_pair.get(node_pair, 0) + 1

    # 按科室统计
    by_dept: Dict[str, int] = {}
    for result in results:
        matched = result.matched_prescription
        if matched and matched.nursing and matched.nursing.dept:
            dept = matched.nursing.dept
            by_dept[dept] = by_dept.get(dept, 0) + 1

    # 平均延迟统计
    delays_by_node_pair: Dict[str, List[float]] = {}
    for result in results:
        if result.delay_minutes >= 0:  # 只统计有效的延迟值
            node_pair = f"{_get_system_source_str(result.node_a)} → {_get_system_source_str(result.node_b)}"
            if node_pair not in delays_by_node_pair:
                delays_by_node_pair[node_pair] = []
            delays_by_node_pair[node_pair].append(result.delay_minutes)

    avg_delays_by_node_pair: Dict[str, Dict[str, float]] = {}
    for node_pair, delays in delays_by_node_pair.items():
        avg_delays_by_node_pair[node_pair] = {
            "avg": sum(delays) / len(delays) if delays else 0,
            "max": max(delays) if delays else 0,
            "min": min(delays) if delays else 0,
        }

    # 平均每处方差异数
    avg_discrepancies_per_prescription = (
        total_discrepancies / total_prescriptions if total_prescriptions > 0 else 0
    )

    return {
        "total_prescriptions": total_prescriptions,
        "total_discrepancies": total_discrepancies,
        "by_severity": by_severity,
        "severity_percentages": severity_percentages,
        "by_type": by_type,
        "type_percentages": type_percentages,
        "by_node_pair": by_node_pair,
        "by_dept": by_dept,
        "avg_delays_by_node_pair": avg_delays_by_node_pair,
        "avg_discrepancies_per_prescription": avg_discrepancies_per_prescription,
    }
