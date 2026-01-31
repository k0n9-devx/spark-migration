#!/usr/bin/env python3
"""
Spark Migration - 阶段 2: 数据验证

对比 Local Spark 和 Serverless Spark 的执行结果。

使用方式:
    # 单任务验证
    python scripts/2_validate.py --task dm_risk_dependent
    
    # 批量验证
    python scripts/2_validate.py --batch output/batch_summary.json
    
    # 只验证成功迁移的任务
    python scripts/2_validate.py --batch output/batch_summary.json --only-success
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, Any

# 添加项目根目录到 Python 路径
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.validators.data_comparison import DataComparisonValidator
from scripts.utils.reporter import generate_validation_report


def validate_task(
    task_name: str,
    output_dir: Path,
    tmp_dir: Path
) -> Dict[str, Any]:
    """
    验证单个任务
    
    Args:
        task_name: 任务名称
        output_dir: 迁移输出目录
        tmp_dir: 临时文件目录
        
    Returns:
        验证报告
    """
    print(f"\n{'='*60}")
    print(f"🔍 开始验证任务: {task_name}")
    print(f"{'='*60}")
    
    # 检查迁移文件是否存在
    task_output_dir = output_dir / task_name
    if not task_output_dir.exists():
        print(f"❌ 迁移文件不存在: {task_output_dir}")
        return {'task': task_name, 'status': 'error', 'error': '迁移文件不存在'}
    
    # 创建验证输出目录
    validation_dir = tmp_dir / 'validation' / task_name
    validation_dir.mkdir(parents=True, exist_ok=True)
    
    # 执行验证
    validator = DataComparisonValidator()
    
    # TODO: 这里需要配置实际的表名和日期
    # 目前使用占位符，需要根据实际情况修改
    result = validator.validate(
        task_name=task_name,
        local_table=f"local_db.{task_name}",      # TODO: 配置实际表名
        serverless_table=f"serverless_db.{task_name}",  # TODO: 配置实际表名
        date="${p_date}"  # TODO: 配置实际日期
    )
    
    # 生成报告
    report = generate_validation_report(result, validation_dir)
    
    # 打印摘要
    print(f"\n{'='*60}")
    print(f"📊 验证完成: {task_name}")
    print(f"   状态: {result.status}")
    print(f"   行数匹配: {'✅' if result.row_count_match else '❌'}")
    print(f"   Schema 匹配: {'✅' if result.schema_match else '❌'}")
    print(f"   数据校验匹配: {'✅' if result.data_checksum_match else '❌'}")
    print(f"   报告路径: {validation_dir}")
    print(f"{'='*60}")
    
    return report


def validate_batch(
    batch_summary_path: Path,
    output_dir: Path,
    tmp_dir: Path,
    only_success: bool = False
) -> Dict[str, Any]:
    """
    批量验证任务
    
    Args:
        batch_summary_path: 批量迁移报告路径
        output_dir: 迁移输出目录
        tmp_dir: 临时文件目录
        only_success: 是否只验证成功迁移的任务
        
    Returns:
        批量验证报告
    """
    # 读取批量迁移报告
    with open(batch_summary_path, 'r', encoding='utf-8') as f:
        batch_summary = json.load(f)
    
    tasks = batch_summary.get('tasks', {})
    
    # 筛选任务
    if only_success:
        tasks = {k: v for k, v in tasks.items() if v.get('status') == 'success'}
    
    print(f"\n{'#'*60}")
    print(f"📦 批量验证: {len(tasks)} 个任务")
    print(f"{'#'*60}")
    
    # 验证每个任务
    results = {}
    passed_count = 0
    failed_count = 0
    error_count = 0
    
    for task_name in tasks:
        report = validate_task(
            task_name=task_name,
            output_dir=output_dir,
            tmp_dir=tmp_dir
        )
        results[task_name] = report
        
        if report.get('status') == 'passed':
            passed_count += 1
        elif report.get('status') == 'failed':
            failed_count += 1
        else:
            error_count += 1
    
    # 生成批量验证报告
    batch_result = {
        'total': len(tasks),
        'passed': passed_count,
        'failed': failed_count,
        'error': error_count,
        'tasks': results
    }
    
    # 保存批量验证报告
    batch_result_path = tmp_dir / 'validation' / 'batch_result.json'
    batch_result_path.parent.mkdir(parents=True, exist_ok=True)
    with open(batch_result_path, 'w', encoding='utf-8') as f:
        json.dump(batch_result, f, ensure_ascii=False, indent=2)
    
    # 打印摘要
    print(f"\n{'#'*60}")
    print(f"📊 批量验证完成")
    print(f"   总计: {len(tasks)}")
    print(f"   通过: {passed_count}")
    print(f"   失败: {failed_count}")
    print(f"   错误: {error_count}")
    print(f"   报告: {batch_result_path}")
    print(f"{'#'*60}")
    
    return batch_result


def main():
    parser = argparse.ArgumentParser(description='Spark Migration - 阶段 2: 数据验证')
    
    # 任务选择
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--task', help='单个任务名称')
    group.add_argument('--batch', help='批量迁移报告路径')
    
    # 批量选项
    parser.add_argument('--only-success', action='store_true', help='只验证成功迁移的任务')
    
    # 目录选项
    parser.add_argument('--output', default='output', help='迁移输出目录 (默认: output)')
    parser.add_argument('--tmp', default='tmp', help='临时文件目录 (默认: tmp)')
    
    args = parser.parse_args()
    
    output_dir = PROJECT_ROOT / args.output
    tmp_dir = PROJECT_ROOT / args.tmp
    
    if args.task:
        # 单任务验证
        report = validate_task(
            task_name=args.task,
            output_dir=output_dir,
            tmp_dir=tmp_dir
        )
    else:
        # 批量验证
        report = validate_batch(
            batch_summary_path=Path(args.batch),
            output_dir=output_dir,
            tmp_dir=tmp_dir,
            only_success=args.only_success
        )
    
    # 返回状态码
    if report.get('status') == 'failed' or report.get('failed', 0) > 0:
        sys.exit(1)
    sys.exit(0)


if __name__ == '__main__':
    main()
