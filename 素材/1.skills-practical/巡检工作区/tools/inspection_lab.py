"""P-101 classroom inspection, local monitor, SMTP capture, and schedule replay."""

import argparse
from datetime import datetime, time, timedelta, timezone
from decimal import Decimal
from email.message import EmailMessage
from hashlib import sha256
import json
import operator
from pathlib import Path
import smtplib
import sys
from time import sleep
from xml.sax.saxutils import escape
from zipfile import ZipFile

from mock_server import HTTP_PORT, RECIPIENT, SMTP_PORT, serve_simulation, services
from sources import (ASSET, CONDITION, CUTOFF, POINT, SHIFT_END, SHIFT_START, SITE,
                     query_history, query_monitor, read_csv, read_pdf, read_workbook)


ROOT = Path(__file__).resolve().parent.parent
INPUTS = ROOT / "素材"
LAB_ZONE = timezone(timedelta(hours=8))
SOURCES = ("csv", "excel", "api", "db", "pdf")
COMPARISONS = {">=": operator.ge, "<": operator.lt, ">": operator.gt}
LABELS = {"vibration": "振动", "temperature": "温度", "voltage": "电压", "load": "负载", "pressure": "出水压力"}


def write_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def collect(out, source, port, profile, *, recognize_pdf=None):
    if source == "csv":
        data = read_csv(INPUTS / "监测采样导出.csv")
    elif source == "excel":
        data = read_workbook(INPUTS / "设备管理台账.xlsx")
    elif source == "api":
        data = query_monitor(port, profile)
    elif source == "db":
        data = query_history(INPUTS / "运维事件.sqlite")
    else:
        scan = INPUTS / "现场人工点检回执.pdf"
        data = read_pdf(scan) if recognize_pdf is None else read_pdf(scan, recognize=recognize_pdf)
    write_json(out / f"source-{source}.json", data)


def merge(out):
    source = {kind: read_json(out / f"source-{kind}.json") for kind in SOURCES}
    workbook = source["excel"]
    asset = next(row for row in workbook["设备台账"] if (row["厂区"], row["设备号"]) == (SITE, ASSET))
    if (asset["基准测点"], asset["工况"]) != (POINT, CONDITION):
        raise ValueError("设备台账与本轮测点或工况设定不一致")
    live = source["api"]
    if (live["site"], live["asset"], live["point"]) != (SITE, ASSET, POINT) or live["as_of"] > CUTOFF:
        raise ValueError("监控响应的设备、测点或覆盖截点无效")
    readings, excluded = [], []
    for row in source["csv"]:
        identity = (row["site"], row["asset"], row["point"], row["condition"])
        eligible = identity == (SITE, ASSET, POINT, CONDITION) and SHIFT_START <= row["measured_at"] < SHIFT_END
        (readings if eligible else excluded).append(row)
    rules = [rule for rule in workbook["检测阈值"]
             if (rule["厂区"], rule["设备号"], rule["测点"]) == (SITE, ASSET, POINT)]
    work_orders = [row for row in workbook["维护记录"] if row["工单号"] == "WO-321"
                   and (row["厂区"], row["设备号"]) == (SITE, ASSET) and row["记录时间"] <= CUTOFF]
    if not readings or not rules or not work_orders:
        raise ValueError("目标设备缺有效采样、规则或 WO-321 状态")
    write_json(out / "merged.json", dict(asset=asset, readings=readings, excluded=excluded, rules=rules,
                                         order=max(work_orders, key=lambda row: row["记录时间"]),
                                         monitor=live, history=source["db"], site_checks=source["pdf"]))


def analyze(out):
    data = read_json(out / "merged.json")
    readings = data["readings"]
    hits = []
    for rule in data["rules"]:
        key, limit = rule["指标键"], Decimal(rule["阈值"])
        compare = COMPARISONS[rule["比较符"]]
        matching = [row["id"] for row in readings if compare(Decimal(row[key]), limit)]
        hits.append(dict(rule=rule["规则号"], metric=key, test=rule["比较符"]+str(limit), ids=matching))
    if "Q01" not in [item["rule"] for item in hits] or not all(LABELS.get(item["metric"]) for item in hits):
        raise ValueError("规则表缺少 Q01 或含未知指标")
    live = data["monitor"]
    metrics = {item["metric"]: item for item in live["items"]}
    stale = live["as_of"] < CUTOFF
    repeated = metrics["alarm_state"]["value"] == "仍激活"
    level = "待补实时证据" if stale else "需继续复核" if repeated or any(item["ids"] for item in hits) else "规则范围内"
    history = [row["event_id"] for row in data["history"] if row["kind"] == "振动告警"]
    result = dict(cutoff=CUTOFF, source_asof=live["as_of"], publishable=not stale,
                  conclusion=level, sample_count=len(readings),
                  peak=max(readings, key=lambda row: Decimal(row["vibration"])),
                  excluded=[row["id"] for row in data["excluded"]], threshold_checks=hits,
                  live=metrics, historical_alarm_ids=history, history_count=len(data["history"]),
                  order=data["order"], manual_count=len(data["site_checks"]),
                  rechecks=[item for item in data["site_checks"] if item["id"] in {"R01", "R02"}])
    write_json(out / "analysis.json", result)


def make_report(out):
    result = read_json(out / "analysis.json")
    peak, live, order = result["peak"], result["live"], result["order"]
    tests = [f'{LABELS[item["metric"]]} {item["rule"]} {item["test"]}，{len(item["ids"])} 条'
             for item in result["threshold_checks"]]
    vibration = next(item["ids"] for item in result["threshold_checks"] if item["rule"] == "Q01")
    alarm = f'{live["alarm_started"]["value"]} 告警 {live["alarm_id"]["value"]}，快照状态{live["alarm_state"]["value"]}'
    rechecks = {row["id"]: row for row in result["rechecks"]}
    r1, r2 = rechecks["R01"], rechecks["R02"]
    values = {
        "SCOPE": "F01 动力站 · P-101 循环泵 · B01 驱动端 · 常规供水。2026-10-13 早班，证据截点 12:05（北京时间）。",
        "CONCLUSION": f'{result["conclusion"]}。监控快照截至 {result["source_asof"][-5:]}，B01 振动 {live["vibration"]["value"]} mm/s。{alarm}。维修单 {order["工单号"]} {order["状态"]}（{order["状态记录"]}）。',
        "METRICS": f'同口径有效采样 {result["sample_count"]} 条。峰值 {peak["vibration"]} mm/s（{peak["id"]}，{peak["measured_at"][-5:]}）。' +
                   '。'.join(tests) + '。振动达线编号 ' + '、'.join(vibration) + '。',
        "EVIDENCE": f'现场手写回执扫描件第 {r1["page"]} 页 R01 于 {r1["time"]} 在 {r1["point"]} 复测 {r1["vibration"]} mm/s。R02 的 {r2["temperature"]}°C 取自 {r2["point"]}。' +
                    '运维历史出现同点振动告警 ' + '、'.join(result["historical_alarm_ids"]) + '，供复核参考。',
        "ACTIONS": f'动力站设备员核实 B01 告警、同工况复测并回报。维修协调员跟进 {order["工单号"]} 验收。' +
                   ('班长补齐覆盖至 12:05 的监控快照后复审。' if not result["publishable"] else '班长核对现场测点与记录。'),
        "DELIVERY": "提交课堂模拟收件箱，收件证据为 SMTP 回执与附件。" if result["publishable"] else "待补实时证据，保留草稿。",
    }
    template = ROOT / "模板" / "设备巡检报告模板.docx"
    report = out / "设备巡检报告.docx"
    with ZipFile(template) as src, ZipFile(report, "w") as dst:
        for entry in src.infolist():
            content = src.read(entry)
            if entry.filename == "word/document.xml":
                xml = content.decode("utf-8")
                for key, value in values.items():
                    tag = "{{"+key+"}}"
                    if xml.count(tag) != 1:
                        raise ValueError(f"Word 模板字段异常：{key}")
                    xml = xml.replace(tag, escape(value))
                content = xml.encode("utf-8")
            dst.writestr(entry, content)
    return report


def send_report(out, smtp_port):
    analysis = read_json(out / "analysis.json")
    if not analysis["publishable"]:
        raise ValueError("实时证据未覆盖 12:05，课堂报告仅保留草稿")
    report = out / "设备巡检报告.docx"
    content = report.read_bytes()
    digest = sha256(content).hexdigest()
    receipt = out / "smtp-receipt.json"
    if receipt.exists() and read_json(receipt)["sha256"] == digest:
        return
    message = EmailMessage()
    message["From"] = "duty@lab.invalid"
    message["To"] = RECIPIENT
    message["Subject"] = "P-101 早班巡检报告（课堂模拟）"
    message.set_content("请查收附件中的 P-101 设备巡检报告。")
    message.add_attachment(content, maintype="application", subtype="vnd.openxmlformats-officedocument.wordprocessingml.document",
                           filename=report.name)
    with smtplib.SMTP("127.0.0.1", smtp_port, timeout=6) as smtp:
        smtp.send_message(message)
    write_json(receipt, dict(recipient=RECIPIENT, report=report.name, sha256=digest, status="accepted-by-local-sink"))


def demo(out, profile, trigger="manual"):
    out.mkdir(parents=True, exist_ok=False)
    with services(out / "本地收件箱") as (api_port, smtp_port):
        for source in SOURCES:
            collect(out, source, api_port, profile)
        merge(out)
        analyze(out)
        report = make_report(out)
        if read_json(out / "analysis.json")["publishable"]:
            send_report(out, smtp_port)
        write_json(out / "run.json", dict(trigger=trigger, profile=profile, dataset_date=CUTOFF[:10], evidence_cutoff=CUTOFF,
                                        executed_at=datetime.now(LAB_ZONE).isoformat(timespec="seconds"),
                                        report=report.name, submitted=(out / "smtp-receipt.json").exists()))
    print(out, flush=True)


def schedule(args):
    settings = read_json(ROOT / "调度" / "课上调度.json")
    if settings["dataset_date"] != CUTOFF[:10]:
        raise ValueError("调度回放日期须与课堂素材一致")
    at = time.fromisoformat(settings["daily_at"])
    while True:
        if not args.now:
            now = datetime.now(LAB_ZONE)
            target = datetime.combine(now.date(), at, LAB_ZONE)
            if target <= now:
                target += timedelta(days=1)
            print(f"下次触发 {target.isoformat()}", flush=True)
            sleep((target-now).total_seconds())
        stamp = datetime.now(LAB_ZONE).strftime("%Y%m%d-%H%M%S-%f")
        demo(args.out / f"schedule-{stamp}", settings["profile"], "schedule")
        if args.now or args.once:
            return


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("serve", "collect", "merge", "analyze", "report", "mail", "demo", "schedule"))
    parser.add_argument("--out", type=Path, default=ROOT / "输出")
    parser.add_argument("--source", choices=SOURCES)
    parser.add_argument("--profile", choices=("1130", "1205"), default="1205")
    parser.add_argument("--api-port", type=int, default=HTTP_PORT)
    parser.add_argument("--smtp-port", type=int, default=SMTP_PORT)
    parser.add_argument("--log-http", action="store_true", help="log incoming queries when serving")
    parser.add_argument("--now", action="store_true", help="trigger the classroom schedule once now")
    parser.add_argument("--once", action="store_true", help="stop after the next scheduled run")
    args = parser.parse_args()
    if args.action == "serve":
        serve_simulation(args.out, args.api_port, args.smtp_port, log_requests=args.log_http)
    elif args.action == "collect":
        if not args.source:
            parser.error("collect requires --source")
        collect(args.out, args.source, args.api_port, args.profile)
    elif args.action == "demo":
        stamp = datetime.now(LAB_ZONE).strftime("%Y%m%d-%H%M%S-%f")
        demo(args.out / f"manual-{stamp}", args.profile)
    elif args.action == "schedule":
        schedule(args)
    elif args.action == "mail":
        send_report(args.out, args.smtp_port)
    else:
        {"merge": merge, "analyze": analyze, "report": make_report}[args.action](args.out)


if __name__ == "__main__":
    main()
