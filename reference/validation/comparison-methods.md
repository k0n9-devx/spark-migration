# 数据对比方法

## 概述

迁移后需要验证 Local Spark 和 Serverless Spark 的执行结果是否一致。

## 对比维度

<!-- TODO: 请补充你的数据对比方法 -->

### 1. 行数对比

```sql
-- 对比两个表的行数
```

### 2. Schema 对比

```sql
-- 对比表结构
```

### 3. 数据抽样对比

```sql
-- 抽样对比数据内容
```

### 4. 聚合指标对比

```sql
-- 对比关键指标
```

## 对比脚本

<!-- TODO: 请提供你的对比脚本或描述对比逻辑 -->

## 差异阈值

| 对比项 | 允许差异 | 说明 |
|-------|---------|------|
| 行数 | 0 | 必须完全一致 |
| 数值字段 | 0.01% | 允许浮点精度差异 |

## 输出格式

对比结果输出到 `tmp/validation/<task_name>/result.json`:

```json
{
  "task": "task_name",
  "status": "passed" | "failed",
  "row_count_match": true,
  "schema_match": true,
  "data_checksum_match": true,
  "differences": [
    {
      "type": "row_count",
      "local": 1000,
      "serverless": 999,
      "diff": 1
    }
  ]
}
```
