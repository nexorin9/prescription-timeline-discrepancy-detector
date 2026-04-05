"""HTML 甘特图可视化模块"""
import logging
import os
from datetime import datetime
from typing import List, Optional, Dict, Tuple

from src.models import (
    MatchedPrescription,
    DiscrepancyResult,
    SystemSource,
    DiscrepancyType,
    Severity,
)

logger = logging.getLogger(__name__)

# 节点颜色配置
NODE_COLORS = {
    SystemSource.CPOE: "#4CAF50",      # 绿色
    SystemSource.PHARMACY: "#FFC107",   # 黄色
    SystemSource.PIVAS: "#2196F3",      # 蓝色
    SystemSource.NURSING: "#FF9800",    # 橙色
    SystemSource.BILLING: "#F44336",    # 红色
}

NODE_NAMES = {
    SystemSource.CPOE: "CPOE",
    SystemSource.PHARMACY: "药房审方",
    SystemSource.PIVAS: "PIVAS",
    SystemSource.NURSING: "护理执行",
    SystemSource.BILLING: "计费",
}

# 严重程度颜色
SEVERITY_COLORS = {
    Severity.CRITICAL: "#F44336",
    Severity.WARNING: "#FF9800",
    Severity.INFO: "#2196F3",
}


def generate_gantt_html(
    matched_prescriptions: List[MatchedPrescription],
    discrepancy_results: List[DiscrepancyResult],
    output_path: str,
    title: str = "处方流转时间线甘特图",
) -> None:
    """生成交互式 HTML 甘特图

    Args:
        matched_prescriptions: 匹配的处方列表
        discrepancy_results: 差异检测结果列表
        output_path: 输出 HTML 文件路径
        title: 甘特图标题
    """
    if not matched_prescriptions:
        logger.warning("没有处方数据，跳过甘特图生成")
        return

    # 构建差异映射：prescription_key -> List[DiscrepancyResult]
    discrepancy_map: Dict[str, List[DiscrepancyResult]] = {}
    for disc in discrepancy_results:
        if disc.prescription_key not in discrepancy_map:
            discrepancy_map[disc.prescription_key] = []
        discrepancy_map[disc.prescription_key].append(disc)

    # 收集所有时间戳用于计算时间轴范围
    all_timestamps: List[datetime] = []
    prescription_rows: List[Dict] = []

    for mp in matched_prescriptions:
        # 构建处方唯一标识
        prescription_key = f"{mp.patient_id}|{mp.drug_name}|{mp.dosage}|{mp.frequency}"
        row = {
            "key": prescription_key,
            "patient_id": mp.patient_id,
            "drug_name": mp.drug_name,
            "nodes": {},
        }

        # 提取各节点时间戳
        for system_source, record_attr in [
            (SystemSource.CPOE, mp.cpoe),
            (SystemSource.PHARMACY, mp.pharmacy),
            (SystemSource.PIVAS, mp.pivas),
            (SystemSource.NURSING, mp.nursing),
            (SystemSource.BILLING, mp.billing),
        ]:
            if record_attr is not None:
                row["nodes"][system_source] = {
                    "timestamp": record_attr.timestamp,
                    "status": record_attr.status,
                    "dept": getattr(record_attr, "dept", None),
                }
                all_timestamps.append(record_attr.timestamp)

        # 添加差异信息
        row["discrepancies"] = discrepancy_map.get(prescription_key, [])

        # 提取科室（从 CPOE 记录）
        if mp.cpoe and mp.cpoe.dept:
            row["dept"] = mp.cpoe.dept
        else:
            row["dept"] = "未知"

        # 提取严重程度（取最高）
        row["max_severity"] = _get_max_severity(row["discrepancies"])

        prescription_rows.append(row)

    if not all_timestamps:
        logger.warning("没有有效的时间戳数据，跳过甘特图生成")
        return

    # 计算时间轴范围
    min_time = min(all_timestamps)
    max_time = max(all_timestamps)
    # 扩展范围以便于显示
    time_range = (max_time - min_time).total_seconds()
    if time_range < 3600:  # 小于1小时，扩展到1小时
        time_range = 3600
    padding = time_range * 0.05
    axis_min = _datetime_to_millis(min_time) - padding * 1000
    axis_max = _datetime_to_millis(max_time) + padding * 1000

    # 生成 HTML
    html_content = _build_html(
        prescription_rows=prescription_rows,
        axis_min=axis_min,
        axis_max=axis_max,
        title=title,
        min_time=min_time,
    )

    # 写入文件
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html_content)

    logger.info(f"甘特图已生成: {output_path}")


def _datetime_to_millis(dt: datetime) -> float:
    """将 datetime 转换为毫秒时间戳"""
    return dt.timestamp() * 1000


def _format_datetime(dt: Optional[datetime]) -> str:
    """格式化日期时间"""
    if dt is None:
        return ""
    return dt.strftime("%m-%d %H:%M")


def _get_max_severity(discrepancies: List[DiscrepancyResult]) -> Severity:
    """获取最高的严重程度"""
    if not discrepancies:
        return Severity.INFO
    max_sev = Severity.INFO
    for disc in discrepancies:
        if disc.severity > max_sev:
            max_sev = disc.severity
    return max_sev


def _build_html(
    prescription_rows: List[Dict],
    axis_min: float,
    axis_max: float,
    title: str,
    min_time: datetime,
) -> str:
    """构建 HTML 内容"""

    # 构建筛选选项
    depts = sorted(set(row["dept"] for row in prescription_rows if row["dept"]))
    severity_options = [("全部", ""), ("严重", "CRITICAL"), ("警告", "WARNING"), ("信息", "INFO")]

    # 预计算节点位置和连接线
    rows_json = _build_rows_data(prescription_rows, axis_min)

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{title}</title>
    <style>
        * {{
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Microsoft YaHei", sans-serif;
            background: #f5f5f5;
            padding: 20px;
        }}
        .container {{
            max-width: 1400px;
            margin: 0 auto;
            background: white;
            border-radius: 8px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.1);
            overflow: hidden;
        }}
        .header {{
            background: linear-gradient(135deg, #2196F3, #1976D2);
            color: white;
            padding: 20px 30px;
        }}
        .header h1 {{
            font-size: 1.5rem;
            font-weight: 600;
        }}
        .header p {{
            margin-top: 8px;
            opacity: 0.9;
            font-size: 0.9rem;
        }}
        .filters {{
            padding: 15px 30px;
            background: #fafafa;
            border-bottom: 1px solid #eee;
            display: flex;
            gap: 20px;
            flex-wrap: wrap;
            align-items: center;
        }}
        .filter-group {{
            display: flex;
            align-items: center;
            gap: 8px;
        }}
        .filter-group label {{
            font-size: 0.9rem;
            color: #666;
        }}
        .filter-group select {{
            padding: 6px 12px;
            border: 1px solid #ddd;
            border-radius: 4px;
            font-size: 0.9rem;
            background: white;
        }}
        .stats {{
            padding: 15px 30px;
            background: #fff;
            border-bottom: 1px solid #eee;
            display: flex;
            gap: 30px;
            font-size: 0.9rem;
        }}
        .stat-item {{
            display: flex;
            align-items: center;
            gap: 8px;
        }}
        .stat-dot {{
            width: 10px;
            height: 10px;
            border-radius: 50%;
        }}
        .chart-container {{
            padding: 20px 30px;
            overflow-x: auto;
        }}
        .chart {{
            min-width: 1000px;
        }}
        .time-axis {{
            display: flex;
            justify-content: space-between;
            padding: 0 150px 10px 150px;
            border-bottom: 2px solid #333;
            font-size: 0.8rem;
            color: #666;
            position: relative;
        }}
        .time-tick {{
            position: absolute;
            transform: translateX(-50%);
        }}
        .gantt-rows {{
            position: relative;
        }}
        .gantt-row {{
            display: flex;
            align-items: center;
            height: 50px;
            border-bottom: 1px solid #eee;
        }}
        .gantt-row:hover {{
            background: #f8f9fa;
        }}
        .row-label {{
            width: 150px;
            min-width: 150px;
            padding: 5px 10px;
            font-size: 0.85rem;
            border-right: 1px solid #eee;
            overflow: hidden;
            text-overflow: ellipsis;
            white-space: nowrap;
        }}
        .row-label .patient {{
            font-weight: 600;
            color: #333;
        }}
        .row-label .drug {{
            font-size: 0.75rem;
            color: #666;
            margin-top: 2px;
        }}
        .row-bars {{
            flex: 1;
            height: 100%;
            position: relative;
            min-width: 500px;
        }}
        .node-bar {{
            position: absolute;
            height: 28px;
            top: 11px;
            border-radius: 4px;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 0.7rem;
            color: white;
            font-weight: 500;
            cursor: pointer;
            transition: transform 0.2s, box-shadow 0.2s;
            box-shadow: 0 1px 3px rgba(0,0,0,0.2);
        }}
        .node-bar:hover {{
            transform: scale(1.05);
            box-shadow: 0 2px 8px rgba(0,0,0,0.3);
            z-index: 10;
        }}
        .node-bar.cpoe {{ background: #4CAF50; }}
        .node-bar.pharmacy {{ background: #FFC107; color: #333; }}
        .node-bar.pivas {{ background: #2196F3; }}
        .node-bar.nursing {{ background: #FF9800; }}
        .node-bar.billing {{ background: #F44336; }}
        .connection-line {{
            position: absolute;
            height: 3px;
            background: #F44336;
            top: 24px;
            z-index: 5;
            opacity: 0.8;
        }}
        .legend {{
            display: flex;
            justify-content: center;
            gap: 30px;
            padding: 15px;
            background: #fafafa;
            border-top: 1px solid #eee;
        }}
        .legend-item {{
            display: flex;
            align-items: center;
            gap: 8px;
            font-size: 0.85rem;
        }}
        .legend-color {{
            width: 20px;
            height: 14px;
            border-radius: 3px;
        }}
        .footer {{
            padding: 15px 30px;
            background: #fafafa;
            border-top: 1px solid #eee;
            font-size: 0.8rem;
            color: #999;
            text-align: center;
        }}
        .severity-badge {{
            display: inline-block;
            padding: 2px 6px;
            border-radius: 3px;
            font-size: 0.7rem;
            font-weight: 600;
        }}
        .severity-badge.CRITICAL {{ background: #FFEBEE; color: #F44336; }}
        .severity-badge.WARNING {{ background: #FFF3E0; color: #FF9800; }}
        .severity-badge.INFO {{ background: #E3F2FD; color: #2196F3; }}
        .no-data {{
            padding: 60px;
            text-align: center;
            color: #999;
        }}
        .tooltip {{
            position: absolute;
            background: rgba(0,0,0,0.85);
            color: white;
            padding: 10px 14px;
            border-radius: 6px;
            font-size: 0.85rem;
            z-index: 100;
            pointer-events: none;
            max-width: 250px;
            display: none;
        }}
        .tooltip .title {{
            font-weight: 600;
            margin-bottom: 6px;
        }}
        .tooltip .info {{
            font-size: 0.8rem;
            opacity: 0.9;
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>{title}</h1>
            <p>处方流转时间线对齐仪 — 自动对齐 CPOE、药房审方、PIVAS、护理执行、计费五个系统的处方流转时间戳</p>
        </div>

        <div class="filters">
            <div class="filter-group">
                <label>科室:</label>
                <select id="deptFilter" onchange="filterRows()">
                    <option value="">全部科室</option>
                    {''.join(f'<option value="{dept}">{dept}</option>' for dept in depts)}
                </select>
            </div>
            <div class="filter-group">
                <label>严重程度:</label>
                <select id="severityFilter" onchange="filterRows()">
                    {''.join(f'<option value="{val}">{name}</option>' for name, val in severity_options)}
                </select>
            </div>
            <div class="filter-group">
                <label>显示:</label>
                <select id="showFilter" onchange="filterRows()">
                    <option value="">全部处方</option>
                    <option value="discrepancy">仅显示异常</option>
                </select>
            </div>
        </div>

        <div class="stats">
            <div class="stat-item">
                <span class="stat-dot" style="background: #4CAF50;"></span>
                <span>CPOE: 医生开方</span>
            </div>
            <div class="stat-item">
                <span class="stat-dot" style="background: #FFC107;"></span>
                <span>药房审方</span>
            </div>
            <div class="stat-item">
                <span class="stat-dot" style="background: #2196F3;"></span>
                <span>PIVAS: 静配中心</span>
            </div>
            <div class="stat-item">
                <span class="stat-dot" style="background: #FF9800;"></span>
                <span>护理执行</span>
            </div>
            <div class="stat-item">
                <span class="stat-dot" style="background: #F44336;"></span>
                <span>计费</span>
            </div>
        </div>

        <div class="chart-container">
            <div class="chart">
                <div class="time-axis" id="timeAxis"></div>
                <div class="gantt-rows" id="ganttRows"></div>
            </div>
        </div>

        <div class="legend">
            <div class="legend-item">
                <span class="legend-color" style="background: #F44336;"></span>
                <span>红色连线 = 延迟超阈值</span>
            </div>
            <div class="legend-item">
                <span class="severity-badge CRITICAL">严重</span>
                <span>= 超阈值3倍+或缺失关键节点</span>
            </div>
            <div class="legend-item">
                <span class="severity-badge WARNING">警告</span>
                <span>= 超阈值1-3倍</span>
            </div>
        </div>

        <div class="footer">
            处方流转时间线对齐仪 | Prescription Timeline Discrepancy Detector | {datetime.now().strftime('%Y-%m-%d')}
        </div>
    </div>

    <div class="tooltip" id="tooltip"></div>

    <script>
        // 数据
        const axisMin = {axis_min};
        const axisMax = {axis_max};
        const rowsData = {rows_json};

        // 时间轴
        function renderTimeAxis() {{
            const axis = document.getElementById('timeAxis');
            const range = axisMax - axisMin;
            const ticks = 8;
            let html = '';
            for (let i = 0; i <= ticks; i++) {{
                const millis = axisMin + (range * i / ticks);
                const date = new Date(millis);
                const label = formatDate(date);
                const left = ((millis - axisMin) / (axisMax - axisMin)) * 100;
                html += `<div class="time-tick" style="left: ${{left}}%">${{label}}</div>`;
            }}
            axis.innerHTML = html;
        }}

        function formatDate(date) {{
            const month = String(date.getMonth() + 1).padStart(2, '0');
            const day = String(date.getDate()).padStart(2, '0');
            const hour = String(date.getHours()).padStart(2, '0');
            const min = String(date.getMinutes()).padStart(2, '0');
            return `${{month}}-${{day}} ${{hour}}:${{min}}`;
        }}

        // 渲染甘特图行
        function renderRows(data) {{
            const container = document.getElementById('ganttRows');
            if (data.length === 0) {{
                container.innerHTML = '<div class="no-data">没有匹配的处方数据</div>';
                return;
            }}

            let html = '';
            for (const row of data) {{
                const severityClass = getSeverityClass(row.maxSeverity);
                html += `<div class="gantt-row" data-dept="${{row.dept}}" data-severity="${{row.maxSeverity}}" data-has-discrepancy="${{row.discrepancies.length > 0}}">`;

                // 标签
                html += `<div class="row-label">
                    <div class="patient">${{row.patientId}}</div>
                    <div class="drug">${{row.drugName}}</div>
                </div>`;

                // 条形区域
                html += `<div class="row-bars">`;

                // 渲染节点条
                for (const node of row.nodes) {{
                    const left = ((node.time - axisMin) / (axisMax - axisMin)) * 100;
                    const width = Math.max(2, (node.duration / (axisMax - axisMin)) * 100);
                    const nodeClass = getNodeClass(node.system);
                    html += `<div class="node-bar ${{nodeClass}}"
                        style="left: ${{left}}%; width: ${{Math.max(width, 4)}}%;"
                        onmouseover="showTooltip(event, '${{row.key}}', '${{node.systemName}}', '${{node.timeStr}}', '${{node.status}}')"
                        onmouseout="hideTooltip()">
                        ${{node.systemName.substring(0, 2)}}
                    </div>`;
                }}

                // 渲染连接线（延迟超阈值）
                for (const conn of row.connections) {{
                    const left = ((conn.start - axisMin) / (axisMax - axisMin)) * 100;
                    const width = ((conn.end - conn.start) / (axisMax - axisMin)) * 100;
                    if (width > 0) {{
                        html += `<div class="connection-line" style="left: ${{left}}%; width: ${{width}}%;" title="${{conn.delay}}分钟延迟"></div>`;
                    }}
                }}

                html += `</div>`; // row-bars
                html += `</div>`; // gantt-row
            }}
            container.innerHTML = html;
        }}

        function getNodeClass(system) {{
            const map = {{
                'CPOE': 'cpoe',
                'PHARMACY': 'pharmacy',
                'PIVAS': 'pivas',
                'NURSING': 'nursing',
                'BILLING': 'billing'
            }};
            return map[system] || '';
        }}

        function getSeverityClass(severity) {{
            if (severity === 2) return 'CRITICAL';
            if (severity === 1) return 'WARNING';
            return 'INFO';
        }}

        // 筛选
        function filterRows() {{
            const deptFilter = document.getElementById('deptFilter').value;
            const severityFilter = document.getElementById('severityFilter').value;
            const showFilter = document.getElementById('showFilter').value;

            const filtered = rowsData.filter(row => {{
                if (deptFilter && row.dept !== deptFilter) return false;
                if (severityFilter) {{
                    const sevMap = {{'CRITICAL': 2, 'WARNING': 1, 'INFO': 0}};
                    if (row.maxSeverity < sevMap[severityFilter]) return false;
                }}
                if (showFilter === 'discrepancy' && row.discrepancies.length === 0) return false;
                return true;
            }});

            renderRows(filtered);
        }}

        // Tooltip
        function showTooltip(event, key, system, time, status) {{
            const tooltip = document.getElementById('tooltip');
            tooltip.innerHTML = `
                <div class="title">${{key}}</div>
                <div class="info">
                    <div><strong>${{system}}</strong></div>
                    <div>时间: ${{time}}</div>
                    <div>状态: ${{status}}</div>
                </div>
            `;
            tooltip.style.display = 'block';
            tooltip.style.left = (event.pageX + 10) + 'px';
            tooltip.style.top = (event.pageY + 10) + 'px';
        }}

        function hideTooltip() {{
            document.getElementById('tooltip').style.display = 'none';
        }}

        // 初始化
        renderTimeAxis();
        renderRows(rowsData);
    </script>
</body>
</html>"""

    return html


def _build_rows_data(
    prescription_rows: List[Dict], axis_min: float
) -> str:
    """构建甘特图行数据（JSON）"""

    rows_json = []
    for row in prescription_rows:
        row_data = {
            "key": row["key"],
            "patientId": row["patient_id"],
            "drugName": row["drug_name"],
            "dept": row["dept"],
            "maxSeverity": row["max_severity"].value if isinstance(row["max_severity"], Severity) else row["max_severity"],
            "nodes": [],
            "connections": [],
            "discrepancies": [
                {
                    "type": d.discrepancy_type.name if hasattr(d.discrepancy_type, 'name') else str(d.discrepancy_type),
                    "severity": d.severity.name if hasattr(d.severity, 'name') else str(d.severity),
                    "delay": d.delay_minutes,
                }
                for d in row["discrepancies"]
            ],
        }

        # 计算节点位置
        node_times = []
        for system_source in [SystemSource.CPOE, SystemSource.PHARMACY, SystemSource.PIVAS,
                              SystemSource.NURSING, SystemSource.BILLING]:
            if system_source in row["nodes"]:
                node_info = row["nodes"][system_source]
                node_times.append((system_source, node_info["timestamp"], node_info["status"]))

        # 添加节点
        for system, timestamp, status in node_times:
            system_name = NODE_NAMES.get(system, system.name)
            row_data["nodes"].append({
                "system": system.name,
                "systemName": system_name,
                "time": timestamp.timestamp() * 1000,
                "timeStr": _format_datetime(timestamp),
                "status": status or "",
                "duration": 300000,  # 5分钟默认宽度
            })

        # 添加连接线（用于超阈值延迟显示）
        sorted_nodes = sorted(node_times, key=lambda x: x[1])
        for i in range(len(sorted_nodes) - 1):
            _, time_a, _ = sorted_nodes[i]
            _, time_b, _ = sorted_nodes[i + 1]
            delay_minutes = (time_b - time_a).total_seconds() / 60
            if delay_minutes > 0:
                row_data["connections"].append({
                    "start": time_a.timestamp() * 1000,
                    "end": time_b.timestamp() * 1000,
                    "delay": delay_minutes,
                })

        rows_json.append(row_data)

    import json
    return json.dumps(rows_json, ensure_ascii=False)