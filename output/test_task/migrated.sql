-- 测试任务 SQL
-- 用于验证日期参数迁移逻辑

SET hive.mapred.supports.subdirectories=true;
SET mapred.input.dir.recursive=true;

INSERT OVERWRITE TABLE dw.dm_test_result PARTITION (dt='${p_date}')
SELECT
    user_id,
    order_id,
    create_time,
    '${p_date_iso}' AS business_date,
    '${p30_date}' AS history_date,
    '${p7_date}' AS week_ago_date,
    ${p_hour} AS current_hour
FROM ods_fdm.fdm_cash_loan_order
WHERE dt = '${p_date}'
  AND create_date >= '${p_date_iso}'
  AND history_dt = '${p30_date}'
;
