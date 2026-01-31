-- 测试任务 SQL
-- p_date_ 不符合 DataPilot 标准，应该是 p_date_iso

SELECT *
FROM ods_fdm.fdm_cash_loan_order
WHERE dt = '${p_date}'
  AND create_date >= '${p_date_}'
  AND history_date = '${p30_date}'
;
