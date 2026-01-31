# Spark Migration SKILL

将 Local Spark 任务迁移到阿里云 EMR Serverless Spark 的完整工作流。

## 目标平台

- **平台**: 阿里云 EMR Serverless Spark
- **Spark 版本**: 3.4.4
- **阿里云版本**: esr-3.3.0

## 目录结构

```
spark-migration/
├── SKILL.md                    # opencode SKILL 入口文件
├── README.md                   # 本文件
├── reference/                  # 迁移规范文档库
│   ├── INDEX.md               # 规范注册表
│   ├── migration/             # 迁移规则
│   │   ├── date-params.md     # 日期参数迁移
│   │   ├── table-reference.md # 表引用迁移
│   │   ├── set-commands.md    # SET 命令迁移
│   │   └── known-issues.md    # 已知问题
│   ├── validation/            # 验证方法
│   │   └── comparison-methods.md
│   └── deployment/            # 部署指南
│       └── datapilot-guide.md
├── scripts/                    # 自动化脚本
│   ├── 1_migrate.py           # 阶段1: 迁移
│   ├── 2_validate.py          # 阶段2: 验证
│   ├── 3_deploy.py            # 阶段3: 部署
│   ├── migrators/             # 迁移器模块
│   ├── validators/            # 验证器模块
│   └── utils/                 # 工具函数
├── assets/                     # 模板和配置
├── input/                      # 待迁移的源文件
├── output/                     # 迁移后的输出
└── tmp/                        # 中间文件
```

## 快速开始

### 1. 准备源文件

将待迁移的 Python 和 SQL 文件放入 `input/` 目录：

```
input/
├── dm_risk_dependent.py
├── dm_risk_dependent.sql
├── dm_user_profile.py
├── dm_user_profile.sql
└── ...
```

### 2. 执行迁移

```bash
# 单任务迁移
python scripts/1_migrate.py --task dm_risk_dependent

# 批量迁移
python scripts/1_migrate.py --batch input/tasks.txt
```

### 3. 执行验证

```bash
# 单任务验证
python scripts/2_validate.py --task dm_risk_dependent

# 批量验证
python scripts/2_validate.py --batch output/batch_summary.json
```

### 4. 部署到 DataPilot

```bash
# 单任务部署
python scripts/3_deploy.py --task dm_risk_dependent

# 批量部署（仅验证通过的任务）
python scripts/3_deploy.py --batch tmp/validation/batch_result.json --only-passed
```

## 添加新迁移规则

1. 在 `reference/migration/` 创建规范文档
2. 在 `scripts/migrators/` 创建处理器（如需自动化）
3. 更新 `reference/INDEX.md` 注册表

详见 `reference/INDEX.md`。

## 在 opencode 中使用

此目录是一个 opencode SKILL，可以通过以下方式使用：

1. 将此目录放入 `.opencode/skills/spark-migration/`
2. 或放入 `~/.config/opencode/skills/spark-migration/`
3. 在 opencode 中，agent 会自动发现并按需加载此 SKILL

## 待完善

- [ ] 补充具体的迁移规则文档
- [ ] 实现迁移器的检测和修复逻辑
- [ ] 实现数据验证逻辑
- [ ] 实现 DataPilot 部署逻辑
