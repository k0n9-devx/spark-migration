---
name: spark-migration
description: |
  将 Local Spark 任务迁移到阿里云 EMR Serverless Spark (v3.4.4, esr-3.3.0)。
  支持 SQL 语法转换、数据验证、DataPilot 部署的完整工作流。
  当用户提到"迁移 Spark"、"Serverless Spark"、"DataPilot"时使用此 Skill。
---

# Spark Migration to EMR Serverless

将 Local Spark 任务迁移到阿里云 EMR Serverless Spark 的完整工作流。

## 目标平台

- **平台**: 阿里云 EMR Serverless Spark
- **Spark 版本**: 3.4.4
- **阿里云版本**: esr-3.3.0
- **官方文档**: https://help.aliyun.com/zh/emr/emr-serverless-spark/

## 完整工作流

```
┌─────────────┐    ┌─────────────┐    ┌─────────────┐    ┌─────────────┐
│  阶段 0     │───▶│   阶段 1    │───▶│   阶段 2    │───▶│   阶段 3    │
│  扫描生成   │    │   代码迁移  │    │   数据验证  │    │   部署上线  │
│  配置文件   │    │             │    │             │    │             │
└─────────────┘    └─────────────┘    └─────────────┘    └─────────────┘
       │                  │                  │                  │
       ▼                  ▼                  ▼                  ▼
migration_meta.yaml   修改后的文件      验证报告         DataPilot
```

---

## 阶段 0: 扫描生成配置文件

扫描指定目录，自动解析 Python 文件及其对应的 SQL 文件，生成 `migration_meta.yaml`。

```bash
# 扫描目录（默认递归扫描所有子目录）
python3 ~/.config/opencode/skills/spark-migration/scripts/0_scan.py \
    --scan-dir /path/to/your/scripts

# 不递归，只扫描当前目录
python3 ~/.config/opencode/skills/spark-migration/scripts/0_scan.py \
    --scan-dir /path/to/your/scripts --no-recursive

# 指定输出路径
python3 ~/.config/opencode/skills/spark-migration/scripts/0_scan.py \
    --scan-dir /path/to/your/scripts \
    --output /path/to/migration_meta.yaml
```

生成的 `migration_meta.yaml` 示例：
```yaml
migration:
  in_place: true

tasks:
  - name: dm_risk_dependent
    py_file: ./scripts/dm_risk_dependent.py
    sql_file: ./scripts/sql/dm_risk_dependent.sql
  
  - name: dm_user_profile
    py_file: ./scripts/dm_user_profile.py
    sql_file: ./scripts/sql/dm_user_profile.sql

skip:
  # 在这里添加不需要迁移的任务名
```

**请检查并编辑配置文件**，确认要迁移的任务后，继续阶段 1。

---

## 阶段 1: 代码迁移

### 方式 1: 使用配置文件（推荐）

```bash
# 试运行（预览结果，不修改文件）
python3 ~/.config/opencode/skills/spark-migration/scripts/1_migrate.py \
    --config /path/to/migration_meta.yaml --dry-run

# 执行迁移（原地修改，会自动备份）
python3 ~/.config/opencode/skills/spark-migration/scripts/1_migrate.py \
    --config /path/to/migration_meta.yaml
```

### 方式 2: 直接指定文件

```bash
# 原地修改文件（会自动备份）
python3 ~/.config/opencode/skills/spark-migration/scripts/1_migrate.py \
    --py-file /path/to/your/task.py \
    --sql-file /path/to/your/task.sql \
    --in-place

# 输出到指定目录
python3 ~/.config/opencode/skills/spark-migration/scripts/1_migrate.py \
    --py-file /path/to/your/task.py \
    --sql-file /path/to/your/task.sql \
    --output /path/to/output
```

---

## 日期参数迁移

### ⚠️ 支持范围

**本 SKILL 仅支持以下 6 种日期变量的自动迁移，其他类型需人工处理：**

| 变量命名 | 含义 | 对应 Python 表达式 |
|---------|------|-------------------|
| `p_hour` | 业务日期的小时(H-1) | `timedelta(hours=-1).strftime('%H')` |
| `pN_hour` | N小时前的小时 | `timedelta(hours=-N).strftime('%H')` |
| `p_date` | 业务日期 (T-1), YYYYMMDD | `timedelta(days=-1).strftime('%Y%m%d')` |
| `pN_date` | N天前日期, YYYYMMDD | `timedelta(days=-N).strftime('%Y%m%d')` |
| `p_date_iso` | 业务日期 (T-1), YYYY-MM-DD | `timedelta(days=-1).strftime('%Y-%m-%d')` |
| `pN_date_iso` | N天前日期 (ISO) | `timedelta(days=-N).strftime('%Y-%m-%d')` |

### 迁移流程

1. **修改 Python 文件**：注释掉原始变量定义，改用 DataPilot 标准变量格式
2. **修改 SQL 文件**：将 `${原变量名}` 替换为 `${标准变量名}`
3. **验证测试**：比较替换前后的 SQL 渲染结果
   - ✅ 一致 → 替换成功
   - ❌ 不一致 → 记录到日志，需人工检查

### 验证失败日志

如果验证失败，会生成日志文件 `<task_name>_migration_validation.log`：

```
============================================================
❌ 验证失败: dm_risk_dependent
============================================================

差异详情:
  行 5:
    原始: WHERE dt = '20250130'
    迁移: WHERE dt = '20250129'

不支持自动迁移的变量: p_date_ts, p_date_time
```

---

## 迁移规则参考

查看 `reference/INDEX.md` 获取所有迁移规则的索引。

- `reference/migration/date-params.md` - 日期参数迁移
- `reference/migration/table-reference.md` - 表引用迁移
- `reference/migration/set-commands.md` - SET 命令迁移
- `reference/migration/known-issues.md` - 已知问题

---

## 反馈循环

当验证失败或发现新问题时：

1. **分析问题** - 查看验证失败日志
2. **更新规则** - 如果是新的迁移规则，更新 `reference/migration/`
3. **重新迁移** - 使用 `--force` 强制重新迁移

---

## 注意事项

- UDF 迁移已完成，本 Skill 不处理 UDF 相关问题
- 原地修改会自动备份为 `.bak` 文件
- 不支持的变量类型会在文件头部添加警告注释
