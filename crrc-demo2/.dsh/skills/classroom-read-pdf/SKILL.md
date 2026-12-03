---
name: classroom-read-pdf
description: 抽取 PDF 原文或扫描页 OCR，保留页码并回查用户指定的字段。
---
使用任务给出的 Python，运行 scripts/live_pdf.py <输入 PDF> <原始输出 JSON>。
有文本层时保留原文。单一底图的扫描页用 OCR，并保留词的坐标。
只抽取任务指定的复核记录，逐项核对页码、记录号、测点、数值和单位。
字段有歧义时显示对应页和 OCR 原文，请讲师对照页图确认后再写结构化结果。
输出本轮确认的记录数组，其中每条包含 id、page、time、point、vibration、temperature 和 ocr_raw。原表未填的值用 null。


