#!/usr/bin/env python3
"""
Spark Migration - 阶段 1: 代码迁移

将 Local Spark 的 Python 和 SQL 文件迁移到 EMR Serverless Spark 格式。

使用方式:
    # 使用配置文件（推荐）
    python scripts/1_migrate.py --config /path/to/migration_meta.yaml
    
    # 直接指定文件路径
    python scripts/1_migrate.py --py-file /path/to/task.py --sql-file /path/to/task.sql
    
    # 直接指定文件路径，原地修改
    python scripts/1_migrate.py --py-file /path/to/task.py --sql-file /path/to/task.sql --in-place
    
    # 单任务模式（从 input 目录读取）
    python scripts/1_migrate.py --task dm_risk_dependent
    
    # 批量模式
    python scripts/1_migrate.py --batch input/tasks.txt
    
    # 试运行（不写入文件）
    python scripts/1_migrate.py --config migration_meta.yaml --dry-run
"""

import argparse
import datetime
import io
import json
import sys
import shutil
import glob
from pathlib import Path
from typing import List, Dict, Any, Tuple, Optional

try:
    import yaml
    HAS_YAML = True
except ImportError:
    HAS_YAML = False

# 添加 SKILL 根目录到 Python 路径
SKILL_ROOT = Path(__file__).parent.parent


class TeeOutput:
    """
    同时输出到控制台和日志文件的类
    """
    def __init__(self, log_buffer: io.StringIO):
        self.terminal = sys.stdout
        self.log_buffer = log_buffer
    
    def write(self, message):
        self.terminal.write(message)
        self.log_buffer.write(message)
    
    def flush(self):
        self.terminal.flush()


def save_migration_log(log_content: str, output_dir: Path, dry_run: bool = False) -> Optional[Path]:
    """
    保存迁移日志到指定目录
    
    Args:
        log_content: 日志内容
        output_dir: 输出目录
        dry_run: 是否试运行
        
    Returns:
        日志文件路径（如果保存成功）
    """
    if dry_run:
        return None
    
    timestamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    log_filename = f"migration_log_{timestamp}.txt"
    log_path = output_dir / log_filename
    
    try:
        output_dir.mkdir(parents=True, exist_ok=True)
        with open(log_path, 'w', encoding='utf-8') as f:
            f.write(f"# Spark Migration 执行日志\n")
            f.write(f"# 生成时间: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"# 输出目录: {output_dir}\n")
            f.write(f"{'='*60}\n\n")
            f.write(log_content)
        return log_path
    except Exception as e:
        print(f"⚠️  无法保存日志文件: {e}")
        return None


def parse_simple_yaml(content: str) -> Dict[str, Any]:
    """
    简单的 YAML 解析器，专门用于解析 migration_meta.yaml
    不依赖 PyYAML 库
    """
    result = {
        'migration': {},
        'tasks': [],
        'skip': []
    }
    
    lines = content.split('\n')
    current_section = None
    current_task = None
    
    for line in lines:
        # 跳过空行和纯注释行
        if not line.strip() or line.strip().startswith('#'):
            continue
        
        # 去除行内注释
        if '#' in line:
            # 简单处理：找到第一个 # 并截断（不处理引号内的情况）
            comment_pos = line.find('#')
            # 检查 # 前面是否有内容
            before_comment = line[:comment_pos].rstrip()
            if before_comment:
                line = before_comment
        
        stripped = line.strip()
        indent = len(line) - len(line.lstrip())
        
        # 顶级 section
        if indent == 0 and ':' in stripped:
            key = stripped.split(':')[0].strip()
            if key == 'migration':
                current_section = 'migration'
            elif key == 'tasks':
                current_section = 'tasks'
            elif key == 'skip':
                current_section = 'skip'
            continue
        
        # migration section 的子项
        if current_section == 'migration' and indent == 2:
            if ':' in stripped:
                key, value = stripped.split(':', 1)
                key = key.strip()
                value = value.strip()
                if value.lower() == 'true':
                    result['migration'][key] = True
                elif value.lower() == 'false':
                    result['migration'][key] = False
                else:
                    result['migration'][key] = value
        
        # tasks section
        elif current_section == 'tasks':
            if stripped.startswith('- name:'):
                # 新任务开始
                task_name = stripped.split(':', 1)[1].strip()
                current_task = {'name': task_name}
                result['tasks'].append(current_task)
            elif current_task and indent >= 4 and ':' in stripped:
                # 任务的属性
                key, value = stripped.split(':', 1)
                key = key.strip()
                value = value.strip()
                current_task[key] = value
        
        # skip section
        elif current_section == 'skip':
            if stripped.startswith('- '):
                skip_name = stripped[2:].strip()
                result['skip'].append(skip_name)
    
    return result
sys.path.insert(0, str(SKILL_ROOT))

from scripts.migrators import MIGRATORS
from scripts.utils.reporter import generate_migration_report


def read_task_file(task_name: str, input_dir: Path) -> tuple:
    """读取任务的 Python 和 SQL 文件（从 input 目录）"""
    py_path = input_dir / f"{task_name}.py"
    sql_path = input_dir / f"{task_name}.sql"
    
    if not py_path.exists():
        raise FileNotFoundError(f"Python 文件不存在: {py_path}")
    if not sql_path.exists():
        raise FileNotFoundError(f"SQL 文件不存在: {sql_path}")
    
    with open(py_path, 'r', encoding='utf-8') as f:
        py_content = f.read()
    with open(sql_path, 'r', encoding='utf-8') as f:
        sql_content = f.read()
    
    return py_content, sql_content


def read_files_by_path(py_path: Path, sql_path: Path) -> Tuple[str, str]:
    """直接通过路径读取文件"""
    if not py_path.exists():
        raise FileNotFoundError(f"Python 文件不存在: {py_path}")
    if not sql_path.exists():
        raise FileNotFoundError(f"SQL 文件不存在: {sql_path}")
    
    with open(py_path, 'r', encoding='utf-8') as f:
        py_content = f.read()
    with open(sql_path, 'r', encoding='utf-8') as f:
        sql_content = f.read()
    
    return py_content, sql_content


def load_migration_config(config_path: Path) -> Dict[str, Any]:
    """加载迁移配置文件"""
    if not config_path.exists():
        raise FileNotFoundError(f"配置文件不存在: {config_path}")
    
    with open(config_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # 优先使用 PyYAML（如果可用）
    if HAS_YAML:
        return yaml.safe_load(content)
    
    # 否则使用简单解析器
    return parse_simple_yaml(content)


def resolve_tasks_from_config(config: Dict[str, Any], config_dir: Path) -> List[Dict[str, Any]]:
    """从配置文件解析任务列表"""
    tasks = []
    skip_list = config.get('skip', [])
    
    for task_config in config.get('tasks', []):
        task_name = task_config.get('name', '')
        
        # 跳过已标记的任务
        if task_name in skip_list:
            print(f"⏭️  跳过任务: {task_name}")
            continue
        
        # 方式 1: 直接指定 py 和 sql 文件
        if 'py_file' in task_config and 'sql_file' in task_config:
            py_path = config_dir / task_config['py_file']
            sql_path = config_dir / task_config['sql_file']
            tasks.append({
                'name': task_name or py_path.stem,
                'py_path': py_path,
                'sql_path': sql_path
            })
        
        # 方式 2: 指定目录
        elif 'dir' in task_config:
            dir_path = config_dir / task_config['dir']
            py_files = list(dir_path.glob(f"{task_name}.py"))
            if py_files:
                py_path = py_files[0]
                sql_path = py_path.with_suffix('.sql')
                if sql_path.exists():
                    tasks.append({
                        'name': task_name,
                        'py_path': py_path,
                        'sql_path': sql_path
                    })
        
        # 方式 3: 使用通配符
        elif 'pattern' in task_config:
            pattern = config_dir / task_config['pattern']
            for py_path in glob.glob(str(pattern)):
                py_path = Path(py_path)
                sql_path = py_path.with_suffix('.sql')
                if sql_path.exists():
                    tasks.append({
                        'name': py_path.stem,
                        'py_path': py_path,
                        'sql_path': sql_path
                    })
    
    return tasks


def check_migration_needed(
    py_path: Path,
    sql_path: Path
) -> Dict[str, Any]:
    """
    预检查：判断文件是否需要迁移
    
    红线规则：SQL 中的变量命名必须符合 DataPilot 标准
    - SQL 不符合 → ERROR，必须修改
    - SQL 符合但 Python 不符合 → WARNING，建议修改
    - 都符合 → PASS
    
    Args:
        py_path: Python 文件路径
        sql_path: SQL 文件路径
        
    Returns:
        检查结果
    """
    task_name = py_path.stem
    
    # 读取源文件
    try:
        with open(py_path, 'r', encoding='utf-8') as f:
            py_content = f.read()
        with open(sql_path, 'r', encoding='utf-8') as f:
            sql_content = f.read()
    except FileNotFoundError as e:
        return {
            'task': task_name,
            'status': 'error',
            'error': str(e),
            'needs_migration': False
        }
    
    # 检查是否已经迁移过
    if '# [SPARK-MIGRATION]' in py_content:
        return {
            'task': task_name,
            'status': 'migrated',
            'needs_migration': False,
            'reason': '已迁移过（文件包含 [SPARK-MIGRATION] 标记）'
        }
    
    # 使用迁移器检测
    from scripts.migrators.date_params import DateParamsMigrator
    
    migrator = DateParamsMigrator()
    issues = migrator.detect(py_content, sql_content)
    summary = migrator.get_check_summary()
    
    # 判断状态
    if summary['error'] > 0:
        # 有 ERROR，必须修改
        return {
            'task': task_name,
            'status': 'error',
            'needs_migration': True,
            'summary': summary,
            'check_log': migrator.get_check_log(),
            'py_path': str(py_path),
            'sql_path': str(sql_path)
        }
    elif summary['warning'] > 0:
        # 有 WARNING，建议修改
        return {
            'task': task_name,
            'status': 'warning',
            'needs_migration': False,  # SQL 已符合标准，不强制修改
            'summary': summary,
            'check_log': migrator.get_check_log(),
            'py_path': str(py_path),
            'sql_path': str(sql_path)
        }
    elif summary['pass'] > 0:
        # 全部 PASS
        return {
            'task': task_name,
            'status': 'pass',
            'needs_migration': False,
            'summary': summary,
            'reason': '所有变量都符合 DataPilot 标准'
        }
    else:
        # 没有检测到日期变量
        return {
            'task': task_name,
            'status': 'pass',
            'needs_migration': False,
            'reason': '没有检测到需要检查的日期变量'
        }


def print_migration_preview(check_results: List[Dict[str, Any]], scan_dir: str = "") -> Tuple[List[Dict], List[Dict], List[Dict]]:
    """
    打印迁移预览
    
    Returns:
        (需要迁移的任务列表, 有警告的任务列表, 通过的任务列表)
    """
    needs_migration = []  # ERROR - 必须修改
    has_warnings = []     # WARNING - 建议修改
    passed = []           # PASS - 无需修改
    errors = []           # 文件错误
    
    for result in check_results:
        if result.get('error') and result['status'] == 'error' and 'summary' not in result:
            errors.append(result)
            continue
        
        if result['status'] == 'error' and 'summary' in result:
            needs_migration.append(result)
        elif result['status'] == 'warning':
            has_warnings.append(result)
        elif result['status'] == 'migrated':
            passed.append(result)
        else:
            passed.append(result)
    
    # ========== 1. 日期迁移摘要 ==========
    print(f"\n{'='*60}")
    print(f"📊 1. 日期迁移摘要")
    print(f"{'='*60}")
    if scan_dir:
        print(f"   扫描目录: {scan_dir}")
    print(f"   总计任务: {len(check_results)}")
    print(f"   ✅ 无需修改: {len(passed)}")
    print(f"   ❌ 需修改（SQL日期非标准）: {len(needs_migration)}")
    print(f"   ⚠️  建议修改（Python日期非标准）: {len(has_warnings)}")
    if errors:
        print(f"   💥 文件错误: {len(errors)}")
    
    # ========== 2. 无需修改 ==========
    if passed:
        print(f"\n{'='*60}")
        print(f"✅ 2. 无需修改（{len(passed)} 个）")
        print(f"{'='*60}")
        for result in passed:
            reason = result.get('reason', '符合 DataPilot 标准')
            print(f"   • {result['task']}")
            print(f"     └─ {reason}")
    
    # ========== 3. 需修改 ==========
    if needs_migration:
        print(f"\n{'='*60}")
        print(f"❌ 3. 需修改（{len(needs_migration)} 个）- SQL 日期变量不符合标准")
        print(f"{'='*60}")
        for result in needs_migration:
            print(f"\n   📄 {result['task']}")
            print(f"      Python: {result.get('py_path', '?')}")
            print(f"      SQL: {result.get('sql_path', '?')}")
            
            # 显示具体的变量替换
            summary = result.get('summary', {})
            for check in summary.get('results', []):
                if check.get('status') == 'ERROR':
                    var = check.get('variable', '?')
                    suggested = check.get('suggested_name', '?')
                    print(f"      ❌ ${{{var}}} → ${{{suggested}}}")
    
    # ========== 4. 建议修改 ==========
    if has_warnings:
        print(f"\n{'='*60}")
        print(f"⚠️  4. 建议修改（{len(has_warnings)} 个）- SQL 符合标准但 Python 有问题")
        print(f"{'='*60}")
        for result in has_warnings:
            print(f"\n   📄 {result['task']}")
            print(f"      Python: {result.get('py_path', '?')}")
            print(f"      SQL: {result.get('sql_path', '?')}")
            
            # 显示警告详情
            summary = result.get('summary', {})
            for check in summary.get('results', []):
                if check.get('status') == 'WARNING':
                    print(f"      ⚠️  {check.get('warning_message', '')}")
    
    # ========== 文件错误 ==========
    if errors:
        print(f"\n{'='*60}")
        print(f"💥 文件错误（{len(errors)} 个）")
        print(f"{'='*60}")
        for result in errors:
            print(f"   • {result['task']}: {result.get('error', '未知错误')}")
    
    return needs_migration, has_warnings, passed


def migrate_by_path(
    py_path: Path,
    sql_path: Path,
    in_place: bool = False,
    output_dir: Optional[Path] = None,
    dry_run: bool = False,
    skip_check: bool = False
) -> Dict[str, Any]:
    """
    通过文件路径迁移任务
    
    Args:
        py_path: Python 文件路径
        sql_path: SQL 文件路径
        in_place: 是否原地修改
        output_dir: 输出目录（in_place=False 时使用）
        dry_run: 是否试运行
        skip_check: 是否跳过预检查（内部使用）
        
    Returns:
        迁移报告
    """
    task_name = py_path.stem
    
    # 预检查：判断是否需要迁移
    if not skip_check:
        check_result = check_migration_needed(py_path, sql_path)
        
        if check_result.get('error') and check_result['status'] == 'error':
            print(f"❌ {check_result['error']}")
            return {'task': task_name, 'status': 'error', 'error': check_result['error']}
        
        if not check_result['needs_migration']:
            reason = check_result.get('reason', '没有检测到需要迁移的内容')
            print(f"\n✅ {task_name}: 不需要迁移 - {reason}")
            return {
                'task': task_name,
                'status': 'skipped',
                'reason': reason,
                'py_path': str(py_path),
                'sql_path': str(sql_path)
            }
    
    print(f"\n{'='*60}")
    print(f"🚀 开始迁移文件:")
    print(f"   Python: {py_path}")
    print(f"   SQL: {sql_path}")
    print(f"{'='*60}")
    
    # 读取源文件
    try:
        py_content, sql_content = read_files_by_path(py_path, sql_path)
    except FileNotFoundError as e:
        print(f"❌ {e}")
        return {'task': task_name, 'status': 'error', 'error': str(e)}
    
    # 保存原始内容用于验证
    original_py = py_content
    original_sql = sql_content
    
    # 使用迁移器
    from scripts.migrators.date_params import DateParamsMigrator
    
    migrator = DateParamsMigrator()
    issues = migrator.detect(py_content, sql_content)
    summary = migrator.get_check_summary()
    
    # 只有 ERROR 状态才需要修改
    if summary['error'] == 0:
        print(f"\n✅ {task_name}: SQL 已符合 DataPilot 标准，无需修改")
        return {
            'task': task_name,
            'status': 'skipped',
            'reason': 'SQL 已符合标准',
            'py_path': str(py_path),
            'sql_path': str(sql_path)
        }
    
    print(f"\n📋 运行迁移器: {migrator.name}")
    print(f"   发现 {summary['error']} 个 ERROR（必须修改）")
    
    # 执行修复
    print(f"   🔧 执行自动修复...")
    migrated_py, migrated_sql, unfixed = migrator.fix(py_content, sql_content)
    
    # 验证迁移结果
    print(f"   🧪 验证迁移结果...")
    validation_result = migrator.validate_migration(
        original_py, original_sql,
        migrated_py, migrated_sql,
        task_name
    )
    
    if validation_result['success']:
        print(f"   ✅ 验证通过: {validation_result['message']}")
    else:
        print(f"   ❌ 验证失败: {validation_result['message']}")
    
    # 输出结果
    if not dry_run:
        if in_place:
            # 原地修改：先备份，再覆盖
            backup_py = py_path.with_suffix('.py.bak')
            backup_sql = sql_path.with_suffix('.sql.bak')
            
            shutil.copy(py_path, backup_py)
            shutil.copy(sql_path, backup_sql)
            print(f"\n📦 已备份原文件:")
            print(f"   {backup_py}")
            print(f"   {backup_sql}")
            
            with open(py_path, 'w', encoding='utf-8') as f:
                f.write(migrated_py)
            with open(sql_path, 'w', encoding='utf-8') as f:
                f.write(migrated_sql)
            
            print(f"\n✅ 已原地修改文件:")
            print(f"   {py_path}")
            print(f"   {sql_path}")
        else:
            # 输出到指定目录
            if output_dir is None:
                output_dir = py_path.parent / 'migrated'
            
            task_output_dir = output_dir / task_name
            task_output_dir.mkdir(parents=True, exist_ok=True)
            
            with open(task_output_dir / 'migrated.py', 'w', encoding='utf-8') as f:
                f.write(migrated_py)
            with open(task_output_dir / 'migrated.sql', 'w', encoding='utf-8') as f:
                f.write(migrated_sql)
            
            print(f"\n📁 输出目录: {task_output_dir}")
            
            # 生成报告
            generate_migration_report(
                task_name=task_name,
                rules_applied=[migrator.name],
                issues=issues,
                output_dir=task_output_dir
            )
    else:
        print("\n🔍 试运行模式，不写入文件")
        print("\n--- 迁移后的 Python 文件预览 ---")
        print(migrated_py[:500] + "..." if len(migrated_py) > 500 else migrated_py)
        print("\n--- 迁移后的 SQL 文件预览 ---")
        print(migrated_sql[:500] + "..." if len(migrated_sql) > 500 else migrated_sql)
    
    # 构建报告
    manual_review_items = [i for i in issues if not i.auto_fixed]
    report = {
        'task': task_name,
        'status': 'manual_review' if manual_review_items else 'success',
        'rules_applied': [migrator.name],
        'manual_review_items': len(manual_review_items),
        'py_path': str(py_path),
        'sql_path': str(sql_path),
        'in_place': in_place
    }
    
    # 打印摘要
    print(f"\n{'='*60}")
    print(f"📊 迁移完成: {task_name}")
    print(f"   状态: {report['status']}")
    print(f"   应用规则: {migrator.name}")
    print(f"   需人工审核: {len(manual_review_items)} 项")
    print(f"{'='*60}")
    
    return report


def migrate_task(
    task_name: str,
    input_dir: Path,
    output_dir: Path,
    force: bool = False,
    dry_run: bool = False
) -> Dict[str, Any]:
    """
    迁移单个任务
    
    Args:
        task_name: 任务名称
        input_dir: 输入目录
        output_dir: 输出目录
        force: 是否强制重新迁移
        dry_run: 是否试运行
        
    Returns:
        迁移报告
    """
    print(f"\n{'='*60}")
    print(f"🚀 开始迁移任务: {task_name}")
    print(f"{'='*60}")
    
    # 检查是否已迁移
    task_output_dir = output_dir / task_name
    if task_output_dir.exists() and not force:
        print(f"⚠️  任务已迁移，使用 --force 强制重新迁移")
        # 读取已有报告
        report_path = task_output_dir / 'migration_log.json'
        if report_path.exists():
            with open(report_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        return {'task': task_name, 'status': 'skipped'}
    
    # 读取源文件
    try:
        py_content, sql_content = read_task_file(task_name, input_dir)
    except FileNotFoundError as e:
        print(f"❌ {e}")
        return {'task': task_name, 'status': 'error', 'error': str(e)}
    
    # 应用迁移规则
    all_issues = []
    rules_applied = []
    migrated_py = py_content
    migrated_sql = sql_content
    
    for migrator in MIGRATORS:
        print(f"\n📋 运行迁移器: {migrator.name}")
        
        # 检测问题
        issues = migrator.detect(migrated_py, migrated_sql)
        if issues:
            print(f"   发现 {len(issues)} 个问题")
            all_issues.extend(issues)
            rules_applied.append(migrator.name)
            
            # 尝试自动修复
            if migrator.can_auto_fix:
                print(f"   🔧 尝试自动修复...")
                migrated_py, migrated_sql, unfixed = migrator.fix(migrated_py, migrated_sql)
                fixed_count = len(issues) - len(unfixed)
                print(f"   ✅ 自动修复 {fixed_count} 个，剩余 {len(unfixed)} 个需人工处理")
    
    if not MIGRATORS:
        print("\n⚠️  没有注册任何迁移器，请在 scripts/migrators/__init__.py 中注册")
    
    # 输出结果
    if not dry_run:
        task_output_dir.mkdir(parents=True, exist_ok=True)
        
        # 写入迁移后的文件
        with open(task_output_dir / 'migrated.py', 'w', encoding='utf-8') as f:
            f.write(migrated_py)
        with open(task_output_dir / 'migrated.sql', 'w', encoding='utf-8') as f:
            f.write(migrated_sql)
        
        print(f"\n📁 输出目录: {task_output_dir}")
    else:
        print("\n🔍 试运行模式，不写入文件")
    
    # 生成报告
    report = generate_migration_report(
        task_name=task_name,
        rules_applied=rules_applied,
        issues=all_issues,
        output_dir=task_output_dir if not dry_run else Path('/tmp')
    )
    
    # 打印摘要
    print(f"\n{'='*60}")
    print(f"📊 迁移完成: {task_name}")
    print(f"   状态: {report['status']}")
    print(f"   应用规则: {', '.join(rules_applied) if rules_applied else '无'}")
    print(f"   需人工审核: {len(report['manual_review_items'])} 项")
    print(f"{'='*60}")
    
    return report


def migrate_batch(
    tasks_file: Path,
    input_dir: Path,
    output_dir: Path,
    start: int = 0,
    count: int = None,
    force: bool = False,
    dry_run: bool = False
) -> Dict[str, Any]:
    """
    批量迁移任务
    
    Args:
        tasks_file: 任务列表文件
        input_dir: 输入目录
        output_dir: 输出目录
        start: 起始索引
        count: 处理数量
        force: 是否强制重新迁移
        dry_run: 是否试运行
        
    Returns:
        批量迁移报告
    """
    # 读取任务列表
    with open(tasks_file, 'r', encoding='utf-8') as f:
        tasks = [line.strip() for line in f if line.strip() and not line.startswith('#')]
    
    # 分批处理
    if count:
        tasks = tasks[start:start + count]
    else:
        tasks = tasks[start:]
    
    print(f"\n{'#'*60}")
    print(f"📦 批量迁移: {len(tasks)} 个任务")
    print(f"{'#'*60}")
    
    # 迁移每个任务
    results = {}
    success_count = 0
    manual_review_count = 0
    error_count = 0
    
    for task_name in tasks:
        report = migrate_task(
            task_name=task_name,
            input_dir=input_dir,
            output_dir=output_dir,
            force=force,
            dry_run=dry_run
        )
        results[task_name] = report
        
        if report.get('status') == 'success':
            success_count += 1
        elif report.get('status') == 'manual_review':
            manual_review_count += 1
        else:
            error_count += 1
    
    # 生成批量报告
    batch_report = {
        'total': len(tasks),
        'success': success_count,
        'manual_review': manual_review_count,
        'error': error_count,
        'tasks': results
    }
    
    # 保存批量报告
    if not dry_run:
        batch_summary_path = output_dir / 'batch_summary.json'
        with open(batch_summary_path, 'w', encoding='utf-8') as f:
            json.dump(batch_report, f, ensure_ascii=False, indent=2)
        print(f"\n📄 批量报告: {batch_summary_path}")
    
    # 打印摘要
    print(f"\n{'#'*60}")
    print(f"📊 批量迁移完成")
    print(f"   总计: {len(tasks)}")
    print(f"   成功: {success_count}")
    print(f"   需人工审核: {manual_review_count}")
    print(f"   错误: {error_count}")
    print(f"{'#'*60}")
    
    return batch_report


def migrate_from_config(
    config_path: Path,
    dry_run: bool = False,
    auto_confirm: bool = False
) -> Dict[str, Any]:
    """
    基于配置文件批量迁移
    
    Args:
        config_path: 配置文件路径 (migration_meta.yaml)
        dry_run: 是否试运行
        auto_confirm: 是否自动确认（跳过用户确认）
        
    Returns:
        批量迁移报告
    """
    config = load_migration_config(config_path)
    config_dir = config_path.parent
    
    # 解析配置
    migration_config = config.get('migration', {})
    in_place = migration_config.get('in_place', True)
    output_dir = migration_config.get('output_dir')
    if output_dir:
        output_dir = config_dir / output_dir
    
    # 解析任务列表
    tasks = resolve_tasks_from_config(config, config_dir)
    
    if not tasks:
        print("⚠️  没有找到需要迁移的任务")
        return {'total': 0, 'success': 0, 'error': 0, 'skipped': 0, 'warning': 0, 'tasks': {}}
    
    print(f"\n{'#'*60}")
    print(f"🔍 Spark Migration - 日期参数检查")
    print(f"{'#'*60}")
    
    # 阶段 1: 预检查所有任务
    check_results = []
    for task in tasks:
        result = check_migration_needed(task['py_path'], task['sql_path'])
        check_results.append(result)
    
    # 打印预检查结果
    needs_migration, has_warnings, passed = print_migration_preview(
        check_results, 
        scan_dir=str(config_dir)
    )
    
    # 写入警告日志
    warning_log_path = None
    if has_warnings:
        warning_log_path = config_dir / 'migration_warnings.log'
        with open(warning_log_path, 'w', encoding='utf-8') as f:
            f.write("# Spark Migration - 警告日志\n")
            f.write("# SQL 符合 DataPilot 标准，但 Python 有以下问题建议修改\n")
            f.write(f"# 生成时间: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
            for result in has_warnings:
                f.write(f"{'='*60}\n")
                f.write(f"任务: {result['task']}\n")
                f.write(f"Python: {result.get('py_path', '?')}\n")
                f.write(f"SQL: {result.get('sql_path', '?')}\n\n")
                f.write(result.get('check_log', ''))
                f.write("\n\n")
    
    # ========== 5. 配置文件和日志 ==========
    print(f"\n{'='*60}")
    print(f"📁 5. 配置文件和日志")
    print(f"{'='*60}")
    print(f"   配置文件: {config_path}")
    if warning_log_path:
        print(f"   警告日志: {warning_log_path}")
    else:
        print(f"   警告日志: 无（没有 WARNING 级别的问题）")
    
    # 如果没有需要迁移的任务
    if not needs_migration:
        print(f"\n{'#'*60}")
        print(f"✅ 检查完成 - 所有任务的 SQL 都符合 DataPilot 标准")
        if has_warnings:
            print(f"⚠️  有 {len(has_warnings)} 个任务的 Python 建议优化")
            print(f"   详见: {warning_log_path}")
        print(f"{'#'*60}")
        
        return {
            'total': len(tasks),
            'success': 0,
            'skipped': len(passed),
            'warning': len(has_warnings),
            'error': 0,
            'tasks': {r['task']: {'status': r['status'], 'reason': r.get('reason', '')} for r in check_results}
        }
    
    # 阶段 2: 确认迁移
    if not dry_run and not auto_confirm:
        print(f"\n{'='*60}")
        print(f"📋 迁移确认")
        print(f"{'='*60}")
        print(f"   即将修改 {len(needs_migration)} 个任务的 SQL 和 Python 文件")
        print(f"   原地修改: {'是（会自动备份 .bak）' if in_place else '否（输出到新目录）'}")
    
    # 阶段 3: 执行迁移（只迁移 ERROR 状态的任务）
    print(f"\n{'#'*60}")
    print(f"🚀 执行迁移")
    print(f"{'#'*60}")
    
    results = {}
    success_count = 0
    manual_review_count = 0
    error_count = 0
    skipped_count = len(passed)
    warning_count = len(has_warnings)
    
    # 记录不需要迁移的任务
    for result in passed:
        results[result['task']] = {
            'status': 'skipped',
            'reason': result.get('reason', '符合标准')
        }
    
    # 记录有警告的任务
    for result in has_warnings:
        results[result['task']] = {
            'status': 'warning',
            'reason': 'SQL 符合标准但 Python 有问题'
        }
    
    # 迁移需要迁移的任务（ERROR 状态）
    for result in needs_migration:
        task_name = result['task']
        py_path = Path(result['py_path'])
        sql_path = Path(result['sql_path'])
        
        report = migrate_by_path(
            py_path=py_path,
            sql_path=sql_path,
            in_place=in_place,
            output_dir=output_dir,
            dry_run=dry_run,
            skip_check=True  # 已经预检查过了
        )
        results[task_name] = report
        
        if report.get('status') == 'success':
            success_count += 1
        elif report.get('status') == 'manual_review':
            manual_review_count += 1
        elif report.get('status') == 'skipped':
            skipped_count += 1
        else:
            error_count += 1
    
    # 生成批量报告
    batch_report = {
        'total': len(tasks),
        'success': success_count,
        'manual_review': manual_review_count,
        'skipped': skipped_count,
        'warning': warning_count,
        'error': error_count,
        'tasks': results
    }
    
    # ========== 最终摘要 ==========
    print(f"\n{'#'*60}")
    print(f"📊 迁移完成摘要")
    print(f"{'#'*60}")
    print(f"   总计任务: {len(tasks)}")
    print(f"   ✅ 成功迁移: {success_count}")
    print(f"   ⏭️  跳过（已符合标准）: {skipped_count}")
    print(f"   ⚠️  有警告（Python 建议优化）: {warning_count}")
    print(f"   🔧 需人工审核: {manual_review_count}")
    print(f"   ❌ 错误: {error_count}")
    
    if warning_log_path and has_warnings:
        print(f"\n   📝 警告日志: {warning_log_path}")
    
    print(f"{'#'*60}")
    
    return batch_report


def main():
    parser = argparse.ArgumentParser(
        description='Spark Migration - 阶段 1: 代码迁移',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  # 使用配置文件（推荐）
  python 1_migrate.py --config /path/to/migration_meta.yaml
  
  # 直接指定文件路径，原地修改
  python 1_migrate.py --py-file /path/to/task.py --sql-file /path/to/task.sql --in-place
  
  # 直接指定文件路径，输出到指定目录
  python 1_migrate.py --py-file /path/to/task.py --sql-file /path/to/task.sql --output /path/to/output
  
  # 单任务模式（从 input 目录读取）
  python 1_migrate.py --task dm_risk_dependent
  
  # 批量模式
  python 1_migrate.py --batch tasks.txt
        """
    )
    
    # 配置文件模式（推荐）
    parser.add_argument('--config', type=Path, help='配置文件路径 (migration_meta.yaml)')
    
    # 直接指定文件路径
    parser.add_argument('--py-file', type=Path, help='Python 文件路径')
    parser.add_argument('--sql-file', type=Path, help='SQL 文件路径')
    parser.add_argument('--in-place', action='store_true', help='原地修改文件（会先备份）')
    
    # 任务选择（与直接指定文件互斥）
    parser.add_argument('--task', help='单个任务名称（从 input 目录读取）')
    parser.add_argument('--batch', help='任务列表文件路径')
    
    # 批量选项
    parser.add_argument('--start', type=int, default=0, help='批量处理起始索引')
    parser.add_argument('--count', type=int, help='批量处理数量')
    
    # 其他选项
    parser.add_argument('--input', default='input', help='输入目录 (默认: input)')
    parser.add_argument('--output', type=Path, help='输出目录')
    parser.add_argument('--force', action='store_true', help='强制重新迁移')
    parser.add_argument('--dry-run', action='store_true', help='试运行，不写入文件')
    parser.add_argument('--no-log', action='store_true', help='不保存执行日志')
    
    args = parser.parse_args()
    
    # 设置日志捕获
    log_buffer = io.StringIO()
    original_stdout = sys.stdout
    sys.stdout = TeeOutput(log_buffer)
    
    # 确定日志输出目录
    log_output_dir = None
    
    try:
        # 模式判断
        if args.config:
            # 配置文件模式 - 日志输出到配置文件所在目录
            log_output_dir = args.config.parent
            report = migrate_from_config(
                config_path=args.config,
                dry_run=args.dry_run
            )
        elif args.py_file and args.sql_file:
            # 直接指定文件路径模式 - 日志输出到 Python 文件所在目录
            log_output_dir = args.py_file.parent
            report = migrate_by_path(
                py_path=args.py_file,
                sql_path=args.sql_file,
                in_place=args.in_place,
                output_dir=args.output,
                dry_run=args.dry_run
            )
        elif args.task:
            # 单任务模式
            input_dir = Path(args.input) if args.input.startswith('/') else SKILL_ROOT / args.input
            output_dir = args.output if args.output else SKILL_ROOT / 'output'
            log_output_dir = input_dir
            
            report = migrate_task(
                task_name=args.task,
                input_dir=input_dir,
                output_dir=output_dir,
                force=args.force,
                dry_run=args.dry_run
            )
        elif args.batch:
            # 批量模式
            input_dir = Path(args.input) if args.input.startswith('/') else SKILL_ROOT / args.input
            output_dir = args.output if args.output else SKILL_ROOT / 'output'
            log_output_dir = input_dir
            
            report = migrate_batch(
                tasks_file=Path(args.batch),
                input_dir=input_dir,
                output_dir=output_dir,
                start=args.start,
                count=args.count,
                force=args.force,
                dry_run=args.dry_run
            )
        else:
            parser.print_help()
            print("\n❌ 请指定 --config，或 --py-file 和 --sql-file，或 --task，或 --batch")
            sys.stdout = original_stdout
            sys.exit(1)
        
        # 保存执行日志
        if not args.no_log and not args.dry_run and log_output_dir:
            sys.stdout = original_stdout  # 恢复标准输出以便打印日志路径
            log_content = log_buffer.getvalue()
            log_path = save_migration_log(log_content, log_output_dir, args.dry_run)
            if log_path:
                print(f"\n📝 执行日志已保存: {log_path}")
        else:
            sys.stdout = original_stdout
        
        # 返回状态码
        if report.get('status') == 'error' or report.get('error', 0) > 0:
            sys.exit(1)
        sys.exit(0)
        
    except Exception as e:
        sys.stdout = original_stdout
        print(f"\n❌ 执行出错: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == '__main__':
    main()
