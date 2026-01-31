#!/usr/bin/env python3
"""
Spark Migration - 阶段 3: 部署到 DataPilot

将验证通过的任务部署到阿里云 DataPilot 平台。

使用方式:
    # 单任务部署
    python scripts/3_deploy.py --task dm_risk_dependent
    
    # 批量部署（仅部署验证通过的任务）
    python scripts/3_deploy.py --batch tmp/validation/batch_result.json --only-passed
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, Any

# 添加项目根目录到 Python 路径
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


def deploy_task(
    task_name: str,
    output_dir: Path,
    tmp_dir: Path
) -> Dict[str, Any]:
    """
    部署单个任务到 DataPilot
    
    Args:
        task_name: 任务名称
        output_dir: 迁移输出目录
        tmp_dir: 临时文件目录
        
    Returns:
        部署报告
    """
    print(f"\n{'='*60}")
    print(f"🚀 开始部署任务: {task_name}")
    print(f"{'='*60}")
    
    # 检查迁移文件
    task_output_dir = output_dir / task_name
    if not task_output_dir.exists():
        print(f"❌ 迁移文件不存在: {task_output_dir}")
        return {'task': task_name, 'status': 'error', 'error': '迁移文件不存在'}
    
    # 检查验证结果
    validation_result_path = tmp_dir / 'validation' / task_name / 'result.json'
    if validation_result_path.exists():
        with open(validation_result_path, 'r', encoding='utf-8') as f:
            validation_result = json.load(f)
        if validation_result.get('status') != 'passed':
            print(f"⚠️  任务验证未通过，跳过部署")
            return {'task': task_name, 'status': 'skipped', 'reason': '验证未通过'}
    else:
        print(f"⚠️  未找到验证结果，建议先执行验证")
    
    # TODO: 实现实际的部署逻辑
    # 这里需要根据你的 DataPilot 部署方式来实现
    # 可能是 API 调用、命令行工具或其他方式
    
    print(f"\n⚠️  部署功能待实现")
    print(f"   请在此处添加 DataPilot 部署逻辑")
    print(f"   或提供你的部署脚本")
    
    # 占位返回
    report = {
        'task': task_name,
        'status': 'pending',
        'message': '部署功能待实现'
    }
    
    print(f"\n{'='*60}")
    print(f"📊 部署状态: {task_name}")
    print(f"   状态: {report['status']}")
    print(f"{'='*60}")
    
    return report


def deploy_batch(
    batch_result_path: Path,
    output_dir: Path,
    tmp_dir: Path,
    only_passed: bool = False
) -> Dict[str, Any]:
    """
    批量部署任务
    
    Args:
        batch_result_path: 批量验证报告路径
        output_dir: 迁移输出目录
        tmp_dir: 临时文件目录
        only_passed: 是否只部署验证通过的任务
        
    Returns:
        批量部署报告
    """
    # 读取批量验证报告
    with open(batch_result_path, 'r', encoding='utf-8') as f:
        batch_result = json.load(f)
    
    tasks = batch_result.get('tasks', {})
    
    # 筛选任务
    if only_passed:
        tasks = {k: v for k, v in tasks.items() if v.get('status') == 'passed'}
    
    print(f"\n{'#'*60}")
    print(f"📦 批量部署: {len(tasks)} 个任务")
    print(f"{'#'*60}")
    
    # 部署每个任务
    results = {}
    success_count = 0
    skipped_count = 0
    error_count = 0
    
    for task_name in tasks:
        report = deploy_task(
            task_name=task_name,
            output_dir=output_dir,
            tmp_dir=tmp_dir
        )
        results[task_name] = report
        
        if report.get('status') == 'success':
            success_count += 1
        elif report.get('status') == 'skipped':
            skipped_count += 1
        else:
            error_count += 1
    
    # 生成批量部署报告
    batch_deploy_result = {
        'total': len(tasks),
        'success': success_count,
        'skipped': skipped_count,
        'error': error_count,
        'tasks': results
    }
    
    # 打印摘要
    print(f"\n{'#'*60}")
    print(f"📊 批量部署完成")
    print(f"   总计: {len(tasks)}")
    print(f"   成功: {success_count}")
    print(f"   跳过: {skipped_count}")
    print(f"   错误: {error_count}")
    print(f"{'#'*60}")
    
    return batch_deploy_result


def main():
    parser = argparse.ArgumentParser(description='Spark Migration - 阶段 3: 部署到 DataPilot')
    
    # 任务选择
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--task', help='单个任务名称')
    group.add_argument('--batch', help='批量验证报告路径')
    
    # 批量选项
    parser.add_argument('--only-passed', action='store_true', help='只部署验证通过的任务')
    
    # 目录选项
    parser.add_argument('--output', default='output', help='迁移输出目录 (默认: output)')
    parser.add_argument('--tmp', default='tmp', help='临时文件目录 (默认: tmp)')
    
    args = parser.parse_args()
    
    output_dir = PROJECT_ROOT / args.output
    tmp_dir = PROJECT_ROOT / args.tmp
    
    if args.task:
        # 单任务部署
        report = deploy_task(
            task_name=args.task,
            output_dir=output_dir,
            tmp_dir=tmp_dir
        )
    else:
        # 批量部署
        report = deploy_batch(
            batch_result_path=Path(args.batch),
            output_dir=output_dir,
            tmp_dir=tmp_dir,
            only_passed=args.only_passed
        )
    
    # 返回状态码
    if report.get('status') == 'error' or report.get('error', 0) > 0:
        sys.exit(1)
    sys.exit(0)


if __name__ == '__main__':
    main()
