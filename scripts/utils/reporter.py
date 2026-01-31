"""
Spark Migration - Reporter Utils

报告生成工具。
"""

import json
from typing import Dict, List, Any
from pathlib import Path


def generate_migration_report(
    task_name: str,
    rules_applied: List[str],
    issues: List[Any],
    output_dir: Path
) -> Dict[str, Any]:
    """
    生成迁移报告
    
    Args:
        task_name: 任务名称
        rules_applied: 应用的规则列表
        issues: 发现的问题列表
        output_dir: 输出目录
        
    Returns:
        报告内容
    """
    manual_review_items = [i for i in issues if not i.auto_fixed]
    
    report = {
        'task': task_name,
        'status': 'manual_review' if manual_review_items else 'success',
        'rules_applied': rules_applied,
        'manual_review_items': [
            {
                'rule': i.rule_name,
                'file': i.file_type,
                'line': i.line_number,
                'description': i.description,
                'original': i.original
            }
            for i in manual_review_items
        ],
        'warnings': []
    }
    
    # 保存报告
    report_path = output_dir / 'migration_log.json'
    with open(report_path, 'w', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    
    return report


def generate_validation_report(
    result: Any,
    output_dir: Path
) -> Dict[str, Any]:
    """
    生成验证报告
    
    Args:
        result: 验证结果
        output_dir: 输出目录
        
    Returns:
        报告内容
    """
    report = {
        'task': result.task,
        'status': result.status,
        'row_count_match': result.row_count_match,
        'schema_match': result.schema_match,
        'data_checksum_match': result.data_checksum_match,
        'differences': result.differences
    }
    
    # 保存 JSON 报告
    json_path = output_dir / 'result.json'
    with open(json_path, 'w', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    
    # 生成 Markdown 差异报告
    md_path = output_dir / 'diff_report.md'
    with open(md_path, 'w', encoding='utf-8') as f:
        f.write(f"# 验证报告: {result.task}\n\n")
        f.write(f"## 状态: {result.status}\n\n")
        f.write("## 对比结果\n\n")
        f.write(f"- 行数匹配: {'✅' if result.row_count_match else '❌'}\n")
        f.write(f"- Schema 匹配: {'✅' if result.schema_match else '❌'}\n")
        f.write(f"- 数据校验匹配: {'✅' if result.data_checksum_match else '❌'}\n")
        
        if result.differences:
            f.write("\n## 差异详情\n\n")
            for diff in result.differences:
                f.write(f"### {diff.get('type', 'Unknown')}\n\n")
                f.write(f"```json\n{json.dumps(diff, ensure_ascii=False, indent=2)}\n```\n\n")
    
    return report
