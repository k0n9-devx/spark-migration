# [SPARK-MIGRATION] 日期参数已迁移到 DataPilot 标准变量
# 变量映射:
#   p_date (无需修改)
#   p_date_ -> p_date_iso
#   p30_date (无需修改)
#   p7_date (无需修改)
#   p_hour (无需修改)
#
#!/usr/bin/env python3
"""
测试任务 - 用于验证日期参数迁移逻辑
"""

import os
import sys
import datetime

# 自定义时间变量
# [MIGRATED] p_date = (datetime.datetime.now() + datetime.timedelta(days=-1)).strftime('%Y%m%d')  # 已迁移到 DataPilot 标准变量
# [MIGRATED] p_date_ = (datetime.datetime.now() + datetime.timedelta(days=-1)).strftime('%Y-%m-%d')  # 已迁移到 DataPilot 标准变量
# [MIGRATED] p30_date = (datetime.datetime.now() + datetime.timedelta(days=-30)).strftime('%Y%m%d')  # 已迁移到 DataPilot 标准变量
# [MIGRATED] p7_date = (datetime.datetime.now() + datetime.timedelta(days=-7)).strftime('%Y%m%d')  # 已迁移到 DataPilot 标准变量
# [MIGRATED] p_hour = (datetime.datetime.now() + datetime.timedelta(hours=-1)).strftime('%H')  # 已迁移到 DataPilot 标准变量

file_name = "test_task.sql"

hive_cmd = "k8s-spark-sql --hivevar p_date='${p_date}' --hivevar p_date_='${p_date_iso}' --hivevar p30_date='${p30_date}' --hivevar p7_date='${p7_date}' --hivevar p_hour='${p_hour}' -f " + file_name

print(f"执行命令: {hive_cmd}")
os.system(hive_cmd)
