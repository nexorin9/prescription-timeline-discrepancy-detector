#!/usr/bin/env python3
"""模拟测试数据生成脚本

生成五系统（CPOE、药房审方、PIVAS、护理执行、计费）的 CSV 模拟数据，
覆盖正常流转与多种异常场景。

用法：
    python generate_mock_data.py --count 100 --seed 42 --output-dir data/
"""
import argparse
import csv
import random
import sys
from datetime import datetime, timedelta
from pathlib import Path

# 药品列表
DRUGS = [
    ("注射用头孢呋辛钠", "0.75g", "q8h"),
    ("阿莫西林胶囊", "0.5g", "tid"),
    ("注射用奥美拉唑", "40mg", "qd"),
    ("布洛芬混悬液", "10ml", "q6h"),
    ("注射用氨溴索", "30mg", "qd"),
    ("注射用泮托拉唑钠", "40mg", "qd"),
    ("硫酸沙丁胺醇吸入气雾剂", "100μg", "prn"),
    ("枸橼酸莫沙必利片", "5mg", "tid"),
    ("注射用盐酸氨溴索", "15mg", "qd"),
    ("复方甘草口服溶液", "10ml", "tid"),
]

# 科室列表
DEPTS = ["呼吸内科", "消化内科", "急诊科", "儿科", "心内科", "神经内科", "肾内科"]

# 医生列表
DOCTORS = ["李医生", "王医生", "赵医生", "钱医生", "孙医生", "周医生", "吴医生"]

# 药师列表
PHARMACISTS = ["陈药师", "刘药师", "杨药师", "黄药师"]

# 护士列表
NURSES = ["张护士", "王护士", "李护士", "赵护士"]

# 场景类型
SCENARIO_NORMAL = "normal"
SCENARIO_PHARMACY_REJECT = "pharmacy_reject"
SCENARIO_PIVAS_DELAY = "pivas_delay"
SCENARIO_NURSING_MISS = "nursing_miss"
SCENARIO_BILLING_DELAY = "billing_delay"
SCENARIO_EXCESSIVE_DELAY = "excessive_delay"
SCENARIO_REVERSE_ORDER = "reverse_order"
SCENARIO_MISSING_PIVAS = "missing_pivas"
SCENARIO_MISSING_NURSING = "missing_nursing"
SCENARIO_MISSING_BILLING = "missing_billing"


def parse_args():
    parser = argparse.ArgumentParser(description="生成五系统模拟测试数据")
    parser.add_argument("--count", type=int, default=100, help="生成记录数量（默认100）")
    parser.add_argument("--seed", type=int, default=42, help="随机种子（默认42）")
    parser.add_argument("--output-dir", type=str, default="data", help="输出目录")
    return parser.parse_args()


def get_scenario(rng: random.Random, idx: int) -> tuple[str, float]:
    """根据索引和随机种子分配场景，确保可复现"""
    # 使用确定性的场景分配，确保每次运行相同索引得到相同场景
    scenarios = [
        SCENARIO_NORMAL,           # 60%
        SCENARIO_NORMAL,
        SCENARIO_NORMAL,
        SCENARIO_NORMAL,
        SCENARIO_NORMAL,
        SCENARIO_NORMAL,
        SCENARIO_EXCESSIVE_DELAY,  # 10%
        SCENARIO_EXCESSIVE_DELAY,
        SCENARIO_PHARMACY_REJECT,  # 5%
        SCENARIO_PIVAS_DELAY,      # 5%
        SCENARIO_NURSING_MISS,     # 5%
        SCENARIO_BILLING_DELAY,    # 5%
        SCENARIO_REVERSE_ORDER,    # 5%
        SCENARIO_MISSING_PIVAS,    # 5%
        SCENARIO_MISSING_NURSING,  # 5%
        SCENARIO_MISSING_BILLING,  # 5%
    ]
    scenario = scenarios[idx % len(scenarios)]
    return scenario, (idx // len(scenarios)) * 10  # 基础时间递增


def generate_cpoe_records(count: int, base_time: datetime, rng: random.Random) -> list[dict]:
    """生成 CPOE 订单记录"""
    records = []
    for i in range(count):
        scenario, time_offset = get_scenario(rng, i)
        drug_name, dosage, frequency = DRUGS[i % len(DRUGS)]
        dept = DEPTS[i % len(DEPTS)]
        doctor = DOCTORS[i % len(DOCTORS)]

        order_time = base_time + timedelta(hours=time_offset, minutes=rng.randint(0, 59))
        confirm_time = order_time + timedelta(minutes=rng.randint(5, 20))

        status = "confirmed"
        cancel_time = ""

        # 取消场景
        if scenario == SCENARIO_PHARMACY_REJECT and i % 20 == 0:
            cancel_time = (order_time + timedelta(hours=rng.randint(1, 4))).strftime("%Y-%m-%d %H:%M:%S")
            status = "canceled"

        records.append({
            "order_id": f"ORD{i+1:03d}",
            "patient_id": f"P{i+1:03d}",
            "patient_name": f"患者{i+1}",
            "drug_name": drug_name,
            "dosage": dosage,
            "frequency": frequency,
            "doctor": doctor,
            "dept": dept,
            "order_time": order_time.strftime("%Y-%m-%d %H:%M:%S"),
            "confirm_time": confirm_time.strftime("%Y-%m-%d %H:%M:%S") if status == "confirmed" else "",
            "cancel_time": cancel_time,
        })
    return records


def generate_pharmacy_records(cpoe_records: list[dict], base_time: datetime, rng: random.Random) -> list[dict]:
    """生成药房审方记录"""
    records = []
    for i, cpoe in enumerate(cpoe_records):
        if cpoe["cancel_time"]:
            # 取消的处方跳过
            continue

        scenario, _ = get_scenario(rng, i)
        review_time = datetime.strptime(cpoe["confirm_time"], "%Y-%m-%d %H:%M:%S") + timedelta(minutes=rng.randint(5, 25))

        result = "approved"
        result_time = ""

        if scenario == SCENARIO_PHARMACY_REJECT:
            result = "rejected"
            result_time = (review_time + timedelta(minutes=5)).strftime("%Y-%m-%d %H:%M:%S")
        else:
            result = "approved"
            result_time = (review_time + timedelta(minutes=rng.randint(1, 10))).strftime("%Y-%m-%d %H:%M:%S")

        records.append({
            "review_id": f"REV{i+1:03d}",
            "order_id": cpoe["order_id"],
            "patient_id": cpoe["patient_id"],
            "drug_name": cpoe["drug_name"],
            "dosage": cpoe["dosage"],
            "frequency": cpoe["frequency"],
            "pharmacist": PHARMACISTS[i % len(PHARMACISTS)],
            "review_time": review_time.strftime("%Y-%m-%d %H:%M:%S"),
            "result": result,
            "result_time": result_time,
        })
    return records


def generate_pivas_records(cpoe_records: list[dict], base_time: datetime, rng: random.Random) -> list[dict]:
    """生成 PIVAS 静配记录"""
    records = []
    for i, cpoe in enumerate(cpoe_records):
        if cpoe["cancel_time"]:
            continue

        scenario, _ = get_scenario(rng, i)

        # 跳过某些缺失场景
        if scenario == SCENARIO_MISSING_PIVAS and i % 3 == 0:
            continue

        pharmacy_time = datetime.strptime(cpoe["confirm_time"], "%Y-%m-%d %H:%M:%S")
        receive_time = pharmacy_time + timedelta(minutes=rng.randint(10, 25))

        # 正常配置时间
        preparation_start = receive_time + timedelta(minutes=rng.randint(5, 15))
        preparation_end = preparation_start + timedelta(minutes=rng.randint(30, 55))
        release_time = preparation_end + timedelta(minutes=rng.randint(5, 15))

        # 延迟场景
        if scenario == SCENARIO_PIVAS_DELAY:
            preparation_start = receive_time + timedelta(minutes=rng.randint(60, 90))
            preparation_end = preparation_start + timedelta(minutes=rng.randint(60, 90))
            release_time = preparation_end + timedelta(minutes=rng.randint(30, 60))

        # 超长延迟
        if scenario == SCENARIO_EXCESSIVE_DELAY:
            preparation_start = receive_time + timedelta(minutes=rng.randint(120, 180))
            preparation_end = preparation_start + timedelta(minutes=rng.randint(120, 180))
            release_time = preparation_end + timedelta(minutes=rng.randint(60, 120))

        status = "released"

        records.append({
            "pivas_id": f"PIV{i+1:03d}",
            "order_id": cpoe["order_id"],
            "patient_id": cpoe["patient_id"],
            "drug_name": cpoe["drug_name"],
            "dosage": cpoe["dosage"],
            "frequency": cpoe["frequency"],
            "receive_time": receive_time.strftime("%Y-%m-%d %H:%M:%S"),
            "preparation_start": preparation_start.strftime("%Y-%m-%d %H:%M:%S"),
            "preparation_end": preparation_end.strftime("%Y-%m-%d %H:%M:%S"),
            "release_time": release_time.strftime("%Y-%m-%d %H:%M:%S"),
            "status": status,
        })
    return records


def generate_nursing_records(cpoe_records: list[dict], base_time: datetime, rng: random.Random) -> list[dict]:
    """生成护理执行记录"""
    records = []
    for i, cpoe in enumerate(cpoe_records):
        if cpoe["cancel_time"]:
            continue

        scenario, _ = get_scenario(rng, i)

        # 跳过某些缺失场景
        if scenario == SCENARIO_MISSING_NURSING and i % 4 == 0:
            continue

        execute_time = datetime.strptime(cpoe["confirm_time"], "%Y-%m-%d %H:%M:%S") + timedelta(minutes=rng.randint(30, 120))
        scan_time = execute_time + timedelta(minutes=rng.randint(1, 5))

        # 延迟场景
        if scenario == SCENARIO_NURSING_MISS:
            execute_time = datetime.strptime(cpoe["confirm_time"], "%Y-%m-%d %H:%M:%S") + timedelta(hours=rng.randint(4, 8))
            scan_time = execute_time + timedelta(minutes=1)
            status = "missed"
        elif scenario == SCENARIO_EXCESSIVE_DELAY:
            execute_time = datetime.strptime(cpoe["confirm_time"], "%Y-%m-%d %H:%M:%S") + timedelta(hours=rng.randint(5, 10))
            scan_time = execute_time + timedelta(minutes=1)
            status = "missed"
        else:
            status = "executed"

        records.append({
            "record_id": f"NUR{i+1:03d}",
            "order_id": cpoe["order_id"],
            "patient_id": cpoe["patient_id"],
            "patient_name": cpoe["patient_name"],
            "drug_name": cpoe["drug_name"],
            "dosage": cpoe["dosage"],
            "frequency": cpoe["frequency"],
            "nurse": NURSES[i % len(NURSES)],
            "execute_time": execute_time.strftime("%Y-%m-%d %H:%M:%S"),
            "scan_time": scan_time.strftime("%Y-%m-%d %H:%M:%S"),
            "status": status,
        })
    return records


def generate_billing_records(cpoe_records: list[dict], base_time: datetime, rng: random.Random) -> list[dict]:
    """生成 HIS 计费记录"""
    records = []
    for i, cpoe in enumerate(cpoe_records):
        if cpoe["cancel_time"]:
            continue

        scenario, _ = get_scenario(rng, i)

        # 跳过某些缺失场景
        if scenario == SCENARIO_MISSING_BILLING and i % 5 == 0:
            continue

        bill_time = datetime.strptime(cpoe["confirm_time"], "%Y-%m-%d %H:%M:%S") + timedelta(minutes=rng.randint(20, 60))
        settle_time = bill_time + timedelta(minutes=rng.randint(10, 30))

        # 延迟场景
        if scenario == SCENARIO_BILLING_DELAY:
            bill_time = datetime.strptime(cpoe["confirm_time"], "%Y-%m-%d %H:%M:%S") + timedelta(hours=rng.randint(3, 6))
            settle_time = bill_time + timedelta(minutes=rng.randint(30, 60))

        # 超长延迟
        if scenario == SCENARIO_EXCESSIVE_DELAY:
            bill_time = datetime.strptime(cpoe["confirm_time"], "%Y-%m-%d %H:%M:%S") + timedelta(hours=rng.randint(8, 15))
            settle_time = bill_time + timedelta(minutes=rng.randint(60, 120))

        status = "settled"

        records.append({
            "billing_id": f"BIL{i+1:03d}",
            "order_id": cpoe["order_id"],
            "patient_id": cpoe["patient_id"],
            "drug_name": cpoe["drug_name"],
            "dosage": cpoe["dosage"],
            "frequency": cpoe["frequency"],
            "dept": cpoe["dept"],
            "charge_type": "药品费",
            "bill_time": bill_time.strftime("%Y-%m-%d %H:%M:%S"),
            "settle_time": settle_time.strftime("%Y-%m-%d %H:%M:%S"),
            "status": status,
        })
    return records


def write_csv(filepath: Path, fieldnames: list[str], records: list[dict]):
    """写入 CSV 文件"""
    filepath.parent.mkdir(parents=True, exist_ok=True)
    with open(filepath, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(records)
    print(f"  生成 {filepath} ({len(records)} 条记录)")


def main():
    args = parse_args()
    rng = random.Random(args.seed)
    output_dir = Path(args.output_dir)

    print(f"生成模拟数据: count={args.count}, seed={args.seed}, output={output_dir}")

    # 基础时间
    base_time = datetime(2024, 6, 1, 8, 0, 0)

    # 生成各系统数据
    print("\n生成 CPOE 订单...")
    cpoe_records = generate_cpoe_records(args.count, base_time, rng)

    print("生成药房审方记录...")
    pharmacy_records = generate_pharmacy_records(cpoe_records, base_time, rng)

    print("生成 PIVAS 静配记录...")
    pivas_records = generate_pivas_records(cpoe_records, base_time, rng)

    print("生成护理执行记录...")
    nursing_records = generate_nursing_records(cpoe_records, base_time, rng)

    print("生成 HIS 计费记录...")
    billing_records = generate_billing_records(cpoe_records, base_time, rng)

    # 写入 CSV
    print("\n写入 CSV 文件...")
    write_csv(output_dir / "cpoe_orders.csv", [
        "order_id", "patient_id", "patient_name", "drug_name", "dosage",
        "frequency", "doctor", "dept", "order_time", "confirm_time", "cancel_time"
    ], cpoe_records)

    write_csv(output_dir / "pharmacy_review.csv", [
        "review_id", "order_id", "patient_id", "drug_name", "dosage",
        "frequency", "pharmacist", "review_time", "result", "result_time"
    ], pharmacy_records)

    write_csv(output_dir / "pivas_records.csv", [
        "pivas_id", "order_id", "patient_id", "drug_name", "dosage",
        "frequency", "receive_time", "preparation_start", "preparation_end",
        "release_time", "status"
    ], pivas_records)

    write_csv(output_dir / "nursing_records.csv", [
        "record_id", "order_id", "patient_id", "patient_name", "drug_name",
        "dosage", "frequency", "nurse", "execute_time", "scan_time", "status"
    ], nursing_records)

    write_csv(output_dir / "billing_records.csv", [
        "billing_id", "order_id", "patient_id", "drug_name", "dosage",
        "frequency", "dept", "charge_type", "bill_time", "settle_time", "status"
    ], billing_records)

    # 统计
    print(f"\n数据生成完成！")
    print(f"  CPOE: {len(cpoe_records)} 条")
    print(f"  药房: {len(pharmacy_records)} 条")
    print(f"  PIVAS: {len(pivas_records)} 条")
    print(f"  护理: {len(nursing_records)} 条")
    print(f"  计费: {len(billing_records)} 条")

    # 场景统计
    scenario_counts = {}
    for i in range(args.count):
        scenario, _ = get_scenario(rng, i)
        scenario_counts[scenario] = scenario_counts.get(scenario, 0) + 1

    print(f"\n场景分布:")
    for s, c in sorted(scenario_counts.items()):
        print(f"  {s}: {c}")


if __name__ == "__main__":
    main()
