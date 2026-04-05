# 处方流转时间线对齐仪

## 项目简介

处方流转时间线对齐仪 — 对接 CPOE、药房审方、PIVAS、护理执行、计费五个系统的处方流转时间戳，自动对齐并标出断点与异常延迟，输出可视化甘特图和待排查清单。

## 核心功能

- **五系统数据加载**：CPOE、药房审方、PIVAS、护理执行、HIS 计费
- **处方匹配引擎**：基于复合键（患者ID+药品名称+剂量+频次+时间窗口）跨系统匹配
- **延迟分析与差异检测**：自动计算节点间延迟，对比阈值，识别异常
- **CLI 命令行工具**：analyze（执行全流程）、query（查询）、export（导出）、visualize（甘特图）
- **HTML 甘特图可视化**：交互式甘特图，按科室/严重程度筛选
- **Excel 导出**：差异总览、处方时间线、统计摘要三个 Sheet

## 目录结构

```
prescription-timeline-discrepancy-detector/
├── src/
│   ├── loaders/          # 五系统数据加载器
│   ├── matching/         # 处方匹配引擎
│   ├── analysis/         # 延迟分析引擎
│   ├── visualization/    # HTML 甘特图可视化
│   ├── exporters/        # Excel 导出
│   ├── config/           # 延迟阈值配置
│   ├── cli/              # CLI 命令行
│   └── pipeline/         # 主分析流水线
├── data/                 # 模拟测试数据
├── templates/            # HTML 模板
├── tests/                # 单元测试与集成测试
├── requirements.txt
├── README.md
└── buymeacoffee.png
```

## 安装依赖

```bash
pip install -r requirements.txt
```

## 快速开始

### 生成模拟数据

```bash
python data/generate_mock_data.py --seed 42 --count 100
```

### 执行全流程分析

```bash
python -m src.cli.main analyze --data-dir data/
```

### 查询差异结果

```bash
python -m src.cli.main query --patient-id P001 --min-severity WARNING
```

### 导出 Excel 报告

```bash
python -m src.cli.main export --format excel --output results.xlsx
```

### 生成甘特图

```bash
python -m src.cli.main visualize --output gantt.html
```

## 项目架构图

```
┌─────────────────────────────────────────────────────────────────┐
│                         CLI 入口 (main)                          │
│          analyze / query / export / visualize                    │
└────────────────────────────┬────────────────────────────────────┘
                             │
              ┌──────────────▼──────────────┐
              │      主分析流水线            │
              │  PrescriptionTimelineAnalyzer │
              └──────────────┬──────────────┘
                             │
     ┌───────────────────────┼───────────────────────┐
     ▼                       ▼                       ▼
┌─────────┐           ┌─────────────┐          ┌──────────┐
│ 数据加载 │           │  处方匹配引擎 │          │ 结果输出  │
│  Factory│           │  Matcher     │          │          │
└────┬────┘           └──────┬──────┘          └────┬─────┘
     │                       │                     │
  ┌──┴──┐  ┌──┐  ┌───┐  ┌───┐  ┌───┐      ┌────┴─────┐
  │CPOE │  │药 │  │PIV│  │护理│  │计费│      │ HTML甘特 │
  │     │  │房 │  │AS │  │执行│  │   │      │ Excel导出│
  └──┬──┘  └──┘  └───┘  └───┘  └───┘      └──────────┘
     │                                          │
     └──────────────────┬───────────────────────┘
                        ▼
              ┌─────────────────┐
              │  延迟分析引擎    │
              │  DelayAnalyzer  │
              └────────┬────────┘
                       ▼
              ┌─────────────────┐
              │ DiscrepancyResult│
              │ 差异结果列表      │
              └─────────────────┘
```

## 模拟数据说明

`data/generate_mock_data.py` 脚本生成五套相互关联的模拟数据，用于测试和分析。

**生成参数：**
- `--seed`：随机种子（默认 42，保证可复现）
- `--count`：每系统生成记录数（默认 100）

```bash
# 生成 200 条记录
python data/generate_mock_data.py --seed 2024 --count 200
```

**生成的 CSV 文件：**

| 文件 | 字段 | 说明 |
|------|------|------|
| `cpoe_orders.csv` | order_id, patient_id, patient_name, drug_name, dosage, frequency, doctor, dept, order_time, confirm_time, cancel_time | CPOE 医嘱 |
| `pharmacy_review.csv` | review_id, order_id, patient_id, drug_name, dosage, frequency, pharmacist, review_time, result, result_time | 药房审方 |
| `pivas_records.csv` | pivas_id, order_id, patient_id, drug_name, dosage, frequency, receive_time, preparation_start, preparation_end, release_time, status | PIVAS 配液 |
| `nursing_records.csv` | record_id, order_id, patient_id, patient_name, drug_name, dosage, frequency, nurse, execute_time, scan_time, status | 护理执行 |
| `billing_records.csv` | billing_id, order_id, patient_id, drug_name, dosage, frequency, dept, charge_type, bill_time, settle_time, status | HIS 计费 |

**覆盖场景：**
- 正常流转（时间线连续，无异常）
- 药房打回（result=rejected，跳过后续节点）
- PIVAS 延迟（配液时间超阈值）
- 护理漏执行（status=missed）
- 计费延迟（计费时间滞后）
- 节点缺失（某系统无对应记录）

## 阈值配置说明

阈值定义在 `src/config/delay_thresholds.yaml`，控制各节点间最大允许延迟：

```yaml
thresholds:
  cpoe_to_pharmacy: 30       # CPOE确认 → 药房审方（分钟）
  pharmacy_to_pivas: 15       # 药房通过 → PIVAS接收（分钟）
  pivas_preparation: 60       # PIVAS配液时长上限（分钟）
  pivas_to_nursing: 120       # PIVAS放药 → 护理执行（分钟）
  nursing_to_billing: 30      # 护理执行 → 计费开账（分钟）
```

**自定义阈值：**
```bash
# 使用自定义阈值配置
python -m src.cli.main analyze --data-dir data/ --threshold-config my_thresholds.yaml
```

**阈值验证规则：**
- 所有阈值必须为正数
- 节点顺序必须合法（不能配置 CPOE→护理 的跳跃路径）

## 输出文件说明

执行 analyze 命令后，在 `--output-dir`（默认 `data/output/`）生成以下文件：

| 文件 | 说明 |
|------|------|
| `analysis_results.json` | 完整差异分析结果（原始 JSON，含所有 DiscrepancyResult） |
| `discrepancy_summary.json` | 差异统计摘要（各科室数量、严重程度分布、平均延迟） |
| `matched_prescriptions.json` | 匹配成功的处方时间线（含五系统原始记录） |
| `gantt.html` | 交互式甘特图（可选，通过 `--generate-gantt` 生成） |
| `report.xlsx` | Excel 报告（通过 export 命令导出） |

**analysis_results.json 字段说明：**
```json
{
  "prescription_key": "P001+阿司匹林+100mg+QD",
  "node_a": "CPOE",
  "node_b": "PHARMACY",
  "delay_minutes": 45,
  "discrepancy_type": "EXCESSIVE_DELAY",
  "severity": "WARNING",
  "matched_record_a": { ... },
  "matched_record_b": { ... }
}
```

**严重程度定义：**
- `CRITICAL`：超阈值 3 倍以上，或关键节点（CPOE/护理执行）缺失
- `WARNING`：超阈值 1-3 倍
- `INFO`：其他轻微异常

## 完整命令示例

### 1. analyze — 执行全流程分析

```bash
# 基本用法（使用默认 data/ 目录和阈值配置）
python -m src.cli.main analyze

# 指定数据目录和输出目录
python -m src.cli.main analyze --data-dir data/ --output-dir data/output/

# 使用自定义阈值配置，并输出 JSON 结果
python -m src.cli.main analyze --threshold-config custom_thresholds.yaml --output-json results.json

# 启用详细日志
python -m src.cli.main analyze --verbose
```

**输出示例：**
```
[INFO] 开始加载五系统数据...
[INFO] CPOE 加载完成: 100 条记录
[INFO] 药房审方 加载完成: 100 条记录
[INFO] PIVAS 加载完成: 100 条记录
[INFO] 护理执行 加载完成: 100 条记录
[INFO] HIS 计费 加载完成: 100 条记录
[INFO] 处方匹配完成: 85 条匹配成功
[INFO] 延迟分析完成: 发现 23 个差异
[INFO] 差异详情已保存至 data/output/analysis_results.json
```

### 2. query — 查询差异结果

```bash
# 按患者ID查询
python -m src.cli.main query --patient-id P001

# 按药品名称查询
python -m src.cli.main query --drug-name 阿司匹林

# 按科室过滤（支持多科室）
python -m src.cli.main query --dept 心内科

# 按最低严重程度过滤（只显示 WARNING 及以上）
python -m src.cli.main query --min-severity WARNING

# 按日期范围过滤
python -m src.cli.main query --start-date 2024-01-01 --end-date 2024-01-31

# 组合查询
python -m src.cli.main query --dept 心内科 --min-severity CRITICAL --start-date 2024-01-01
```

**输出示例：**
```
处方流转差异查询结果（3 条）

┌─────────────────────────────────────────────────────────────────────────┐
│ 患者ID   │ 药品名称   │ 节点对            │ 延迟(分) │ 类型             │ 严重程度 │
├──────────┼────────────┼───────────────────┼──────────┼──────────────────┼──────────┤
│ P001     │ 阿司匹林   │ CPOE → PHARMACY   │ 45       │ EXCESSIVE_DELAY  │ WARNING  │
│ P003     │ 头孢呋辛   │ NURSING → BILLING │ 180      │ EXCESSIVE_DELAY  │ CRITICAL │
│ P007     │ 奥美拉唑   │ PIVAS → NURSING   │ —        │ MISSING_NODE     │ CRITICAL │
└─────────────────────────────────────────────────────────────────────────┘
```

### 3. export — 导出报告

```bash
# 导出为 Excel（含三个 Sheet）
python -m src.cli.main export --format excel --output report.xlsx

# 导出为 JSON
python -m src.cli.main export --format json --output results.json

# 导出为 CSV（仅差异总览）
python -m src.cli.main export --format csv --output discrepancies.csv

# 导出甘特图 HTML
python -m src.cli.main export --format html --output gantt.html
```

### 4. visualize — 生成甘特图

```bash
# 生成甘特图（使用默认 analysis_results.json）
python -m src.cli.main visualize

# 指定输入结果文件和输出路径
python -m src.cli.main visualize --input data/output/analysis_results.json --output gantt.html

# 生成并自动在浏览器打开
python -m src.cli.main visualize --open-browser
```

**甘特图交互功能：**
- 按科室筛选
- 按严重程度筛选（CRITICAL/WARNING/INFO）
- 悬停显示处方详情
- 红色连线标注超阈值节点对

## 配置说明

延迟阈值在 `src/config/delay_thresholds.yaml` 中定义，可通过 CLI `--threshold-config` 参数覆盖。

## 使用场景

- 医院信息科：监控处方流转异常，定位断点
- 药房审方：发现 PIVAS 配药延迟
- 护理部：追踪执行与计费时间差
- 医保办：分析计费延迟与合规性

## 技术栈

- Python 3.10+
- pandas（数据处理）
- openpyxl（Excel 导出）
- plotly（交互图表）
- PyYAML（配置管理）
- pytest（单元测试）

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
