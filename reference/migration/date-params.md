# 日期参数迁移

## 红线规则

**SQL 中的变量命名必须符合 DataPilot 标准**

| 检查结果 | 说明 | 处理方式 |
|---------|------|---------|
| ❌ ERROR | SQL 变量不符合标准 | 必须修改 SQL 和 Python |
| ⚠️ WARNING | SQL 符合但 Python 有问题 | 建议修改 Python（记录日志） |
| ✅ PASS | 都符合标准 | 无需处理 |

---

## 支持的变量类型

**本 SKILL 仅支持以下 6 种日期变量：**

| 变量命名 | 含义 | 对应 Python 表达式 |
|---------|------|-------------------|
| `p_hour` | 业务日期的小时(H-1) | `timedelta(hours=-1).strftime('%H')` |
| `pN_hour` | N小时前的小时 | `timedelta(hours=-N).strftime('%H')` |
| `p_date` | 业务日期 (T-1), YYYYMMDD | `timedelta(days=-1).strftime('%Y%m%d')` |
| `pN_date` | N天前日期, YYYYMMDD | `timedelta(days=-N).strftime('%Y%m%d')` |
| `p_date_iso` | 业务日期 (T-1), YYYY-MM-DD | `timedelta(days=-1).strftime('%Y-%m-%d')` |
| `pN_date_iso` | N天前日期 (ISO) | `timedelta(days=-N).strftime('%Y-%m-%d')` |

其他类型（如时间戳、月份等）需人工处理。

---

## 检查流程

```
┌─────────────────────────────────────────────────────────────┐
│                    检查 SQL 变量命名                         │
└─────────────────────────────────────────────────────────────┘
                            │
                            ▼
              ┌─────────────────────────────┐
              │  SQL 变量是否符合标准？      │
              └─────────────────────────────┘
                     │              │
                    否              是
                     │              │
                     ▼              ▼
              ┌──────────┐   ┌─────────────────────────┐
              │  ERROR   │   │  检查 Python 变量定义    │
              │ 必须修改  │   └─────────────────────────┘
              └──────────┘            │
                                      ▼
                        ┌─────────────────────────────┐
                        │  Python 定义是否匹配？       │
                        └─────────────────────────────┘
                               │              │
                              否              是
                               │              │
                               ▼              ▼
                        ┌──────────┐   ┌──────────┐
                        │ WARNING  │   │   PASS   │
                        │ 建议修改  │   │  无需处理 │
                        └──────────┘   └──────────┘
```

---

## 示例

### ERROR 示例 - SQL 变量不符合标准

**原始 SQL:**
```sql
SELECT * FROM table WHERE dt = '${p_date_}'
```

**问题:** `p_date_` 不是 DataPilot 标准变量名

**修复后:**
```sql
SELECT * FROM table WHERE dt = '${p_date_iso}'
```

### WARNING 示例 - SQL 符合但 Python 有问题

**SQL (符合标准):**
```sql
SELECT * FROM table WHERE dt = '${p_date_iso}'
```

**Python (有问题):**
```python
# 定义的是 T-7，但 SQL 中使用的是 p_date_iso (T-1)
wrong_date = (datetime.datetime.now() + datetime.timedelta(days=-7)).strftime('%Y-%m-%d')
hive_cmd = "... --hivevar p_date_iso='%s' ..." % (wrong_date,)
```

**警告:** Python 变量 `wrong_date` 的定义对应 `p7_date_iso`，但 SQL 中使用的是 `p_date_iso`

---

## 输出文件

1. **迁移后的文件** - 修改后的 `.py` 和 `.sql` 文件
2. **备份文件** - 原始文件的 `.bak` 备份
3. **警告日志** - `migration_warnings.log`，记录 WARNING 级别的问题

---

## 常见映射表

| 原变量名 | 标准变量名 | 说明 |
|---------|-----------|------|
| `p_date_` | `p_date_iso` | ISO 格式日期 |
| `p_date_iso` | `p_date_iso` | 已符合标准 |
| `p7_date` | `p7_date` | 已符合标准 |
| `p30_date` | `p30_date` | 已符合标准 |
| `p_hour` | `p_hour` | 已符合标准 |
