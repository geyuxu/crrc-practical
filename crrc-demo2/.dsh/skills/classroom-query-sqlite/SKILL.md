---
name: classroom-query-sqlite
description: 只读查询用户指定的 SQLite 数据库，按筛选范围整理可追溯记录。
---
核实表名、参数顺序和查询条件。使用任务给出的 Python，运行 tools/live_db.py <数据库> <输出 JSON> <SQL> <参数...>。
使用只读连接，按占位符传参数，保留主键和时间。汇报查询范围、行数和输出位置。
查询为空时说明范围内未找到记录。查询错误时给出原错误和表名。