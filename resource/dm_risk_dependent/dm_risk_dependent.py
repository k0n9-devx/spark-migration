# -*- coding:utf-8 -*-
import argparse
import os
import datetime
import logging
from task.odsdata.ods_all.exception import TaskError

if __name__ == '__main__':
    p_date = (datetime.datetime.now() + datetime.timedelta(days=-1)).strftime('%Y%m%d')
    parse = argparse.ArgumentParser()
    parse.add_argument("-d", "--date", default=p_date)
    args = parse.parse_args()
    table_name = "dm_risk_dependent"
    cur_path = os.path.dirname(__file__)

    # 导入HIVE表中
    file_name = "%s/sql/%s.sql" % (cur_path, table_name)
    logger = logging.getLogger(table_name)
    logger.setLevel(logging.DEBUG)
    hive_cmd = "hive -hivevar p_date='%s' -f %s" % (args.date, file_name)
    logger.info(hive_cmd)
    status = os.system(hive_cmd)
    if status == 0:
        logger.info("%s exec succeed" % file_name)
    else:
        logger.error("%s exec failed!" % file_name)
        raise TaskError("%s exec failed!" % file_name)
    logger.info("all step done!")
