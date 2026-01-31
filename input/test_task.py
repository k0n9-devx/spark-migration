#!/usr/bin/env python3
"""
测试任务 - SQL 变量不符合 DataPilot 标准（ERROR）
"""

import os
import sys
import datetime

# 自定义时间变量
p_date = (datetime.datetime.now() + datetime.timedelta(days=-1)).strftime('%Y%m%d')
p_date_ = (datetime.datetime.now() + datetime.timedelta(days=-1)).strftime('%Y-%m-%d')
p30_date = (datetime.datetime.now() + datetime.timedelta(days=-30)).strftime('%Y%m%d')

file_name = "test_task.sql"

hive_cmd = "k8s-spark-sql --hivevar p_date='%s' --hivevar p_date_='%s' --hivevar p30_date='%s' -f %s" % (p_date, p_date_, p30_date, file_name)

print(f"执行命令: {hive_cmd}")
os.system(hive_cmd)
