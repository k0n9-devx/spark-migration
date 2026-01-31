# 迁移报告模板

## 任务信息

- **任务名称**: {{ task_name }}
- **迁移时间**: {{ timestamp }}
- **状态**: {{ status }}

## 应用的规则

{{ rules_applied }}

## 需人工审核的项目

{{ manual_review_items }}

## 警告

{{ warnings }}

## 输出文件

- `output/{{ task_name }}/migrated.py`
- `output/{{ task_name }}/migrated.sql`
- `output/{{ task_name }}/migration_log.json`
