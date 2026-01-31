# SET 命令迁移

## 问题描述

Local Spark 中使用的 SET 命令在 EMR Serverless Spark 中可能不支持或语法不同。

## Local Spark 现状

<!-- TODO: 请补充 Local Spark 中常用的 SET 命令 -->

```sql
-- 示例
set hive.mapred.supports.subdirectories=true;
set mapred.input.dir.recursive=true;
```

## Serverless Spark 要求

<!-- TODO: 请补充 Serverless Spark 对 SET 命令的支持情况 -->

```sql
-- 迁移后的配置方式
```

## 迁移规则

<!-- TODO: 请补充具体的迁移规则 -->

| Local Spark SET 命令 | Serverless Spark 处理方式 |
|---------------------|-------------------------|
| `set xxx=yyy` | 删除 / 替换为 / 保留 |

## 示例

### Before

```sql
-- 迁移前
```

### After

```sql
-- 迁移后
```

## 注意事项

<!-- TODO: 请补充注意事项 -->
