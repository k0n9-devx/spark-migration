# Spark Migration Rules Index

迁移规则注册表。当发现新的迁移问题时，添加到此索引。

## 已支持的迁移规则

| 规范名称 | 文档 | 脚本 | 优先级 | 状态 |
|---------|------|------|--------|------|
| 日期参数迁移 | [date-params.md](migration/date-params.md) | `migrators/date_params.py` | P0 | 📝 待完善 |
| 表引用迁移 | [table-reference.md](migration/table-reference.md) | `migrators/table_reference.py` | P0 | 📝 待完善 |
| SET 命令迁移 | [set-commands.md](migration/set-commands.md) | `migrators/set_commands.py` | P1 | 📝 待完善 |
| 已知问题 | [known-issues.md](migration/known-issues.md) | - | - | 📝 待完善 |

## 验证方法

| 方法名称 | 文档 | 脚本 |
|---------|------|------|
| 数据对比方法 | [comparison-methods.md](validation/comparison-methods.md) | `validators/data_comparison.py` |

## 部署指南

| 指南名称 | 文档 | 脚本 |
|---------|------|------|
| DataPilot 部署 | [datapilot-guide.md](deployment/datapilot-guide.md) | `3_deploy.py` |

---

## 如何添加新规范

### 步骤 1: 创建规范文档

在 `reference/migration/` 目录下创建新的 `.md` 文件：

```markdown
# <规则名称>

## 问题描述

描述 Local Spark 和 Serverless Spark 之间的差异。

## Local Spark 现状

```sql
-- 示例代码
```

## Serverless Spark 要求

```sql
-- 迁移后的代码
```

## 迁移规则

1. 规则 1
2. 规则 2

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

- 注意点 1
- 注意点 2
```

### 步骤 2: 创建自动化脚本（可选）

如果规则可以自动化处理，在 `scripts/migrators/` 创建处理器：

```python
# scripts/migrators/new_rule.py
from .base import BaseMigrator

class NewRuleMigrator(BaseMigrator):
    name = "新规则迁移"
    can_auto_fix = True
    
    def detect(self, py_content: str, sql_content: str) -> list:
        """检测需要迁移的内容"""
        issues = []
        # 检测逻辑
        return issues
    
    def fix(self, py_content: str, sql_content: str) -> tuple:
        """执行迁移"""
        # 迁移逻辑
        return migrated_py, migrated_sql, unfixed_issues
```

### 步骤 3: 注册新规则

1. 更新本文件（INDEX.md）的规则表
2. 在 `scripts/migrators/__init__.py` 中导入新的迁移器

### 步骤 4: 测试

```bash
# 使用测试任务验证新规则
python scripts/1_migrate.py --task test_task --dry-run
```

---

## 规则优先级说明

- **P0**: 必须处理，否则任务无法运行
- **P1**: 重要，影响性能或结果正确性
- **P2**: 建议处理，优化或规范化

## 状态说明

- ✅ 完成: 规范文档和脚本都已完成
- 🚧 进行中: 正在开发
- 📝 待完善: 已创建占位文件，需要补充内容
