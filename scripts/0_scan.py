#!/usr/bin/env python3
"""
Spark Migration - 阶段 0: 扫描并生成配置文件

扫描指定目录下的 Python 文件，解析出对应的 SQL 文件路径，
生成 migration_meta.yaml 配置文件。

使用方式:
    # 扫描目录（默认递归扫描所有子目录）
    python scripts/0_scan.py --scan-dir /path/to/scripts
    python scripts/0_scan.py --scan-dir ./relative/path
    
    # 不递归，只扫描当前目录
    python scripts/0_scan.py --scan-dir /path/to/scripts --no-recursive
    
    # 指定输出路径
    python scripts/0_scan.py --scan-dir /path/to/scripts --output /path/to/migration_meta.yaml
"""

import argparse
import re
import os
import sys
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple

try:
    import yaml
    HAS_YAML = True
except ImportError:
    HAS_YAML = False


def extract_sql_path_from_python(py_path: Path) -> Optional[Path]:
    """
    从 Python 文件中解析出对应的 SQL 文件路径
    
    支持的模式:
    1. file_name = "%s/sql/%s.sql" % (cur_path, table_name)
    2. file_name = f"{cur_path}/sql/{table_name}.sql"
    3. file_name = os.path.join(cur_path, "sql", f"{table_name}.sql")
    4. file_name = "xxx.sql"
    5. sql_file = "xxx.sql"
    """
    with open(py_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    py_dir = py_path.parent
    py_name = py_path.stem
    
    # 尝试提取 table_name 变量
    table_name = None
    table_name_match = re.search(r'table_name\s*=\s*["\']([^"\']+)["\']', content)
    if table_name_match:
        table_name = table_name_match.group(1)
    
    # 尝试提取 cur_path 变量
    cur_path = None
    cur_path_match = re.search(r'cur_path\s*=\s*os\.path\.dirname\(', content)
    if cur_path_match:
        cur_path = py_dir  # cur_path 通常是脚本所在目录
    
    # 模式 1: file_name = "%s/sql/%s.sql" % (cur_path, table_name)
    pattern1 = r'file_name\s*=\s*["\']%s/([^%]+)/%s\.sql["\']'
    match1 = re.search(pattern1, content)
    if match1 and table_name:
        sub_dir = match1.group(1)
        sql_path = py_dir / sub_dir / f"{table_name}.sql"
        if sql_path.exists():
            return sql_path
    
    # 模式 2: file_name = "%s/sql/%s.sql" % (cur_path, table_name) - 更宽松的匹配
    pattern2 = r'file_name\s*=\s*["\'][^"\']*?([^/]+)\.sql["\']'
    match2 = re.search(pattern2, content)
    if match2:
        sql_name = match2.group(1)
        # 如果是 %s，尝试用 table_name 或 py_name 替换
        if sql_name == '%s':
            sql_name = table_name or py_name
        
        # 尝试在常见位置查找 SQL 文件
        possible_paths = [
            py_dir / f"{sql_name}.sql",
            py_dir / "sql" / f"{sql_name}.sql",
            py_dir.parent / "sql" / f"{sql_name}.sql",
            py_dir / f"{py_name}.sql",
            py_dir / "sql" / f"{py_name}.sql",
        ]
        for path in possible_paths:
            if path.exists():
                return path
    
    # 模式 3: f-string 格式
    pattern3 = r'file_name\s*=\s*f["\']([^"\']+)["\']'
    match3 = re.search(pattern3, content)
    if match3:
        template = match3.group(1)
        # 替换变量
        if table_name:
            template = template.replace('{table_name}', table_name)
        template = template.replace('{cur_path}', str(py_dir))
        template = re.sub(r'\{[^}]+\}', py_name, template)  # 其他变量用 py_name 替换
        
        sql_path = Path(template)
        if not sql_path.is_absolute():
            sql_path = py_dir / sql_path
        if sql_path.exists():
            return sql_path
    
    # 模式 4: 直接指定文件名
    pattern4 = r'(?:file_name|sql_file)\s*=\s*["\']([^"\']+\.sql)["\']'
    match4 = re.search(pattern4, content)
    if match4:
        sql_name = match4.group(1)
        possible_paths = [
            py_dir / sql_name,
            py_dir / "sql" / sql_name,
            py_dir.parent / "sql" / sql_name,
        ]
        for path in possible_paths:
            if path.exists():
                return path
    
    # 模式 5: 同名 SQL 文件
    same_name_sql = py_path.with_suffix('.sql')
    if same_name_sql.exists():
        return same_name_sql
    
    # 模式 6: 在 sql 子目录中查找同名文件
    sql_subdir = py_dir / "sql" / f"{py_name}.sql"
    if sql_subdir.exists():
        return sql_subdir
    
    return None


def is_spark_task_file(py_path: Path) -> bool:
    """判断是否是 Spark 任务文件"""
    try:
        with open(py_path, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # 检查是否包含 Spark 相关的特征
        spark_indicators = [
            'hive_cmd',
            'spark-sql',
            'k8s-spark',
            'spark-submit',
            'pyspark',
            'SparkSession',
            'hivevar',
        ]
        
        return any(indicator in content for indicator in spark_indicators)
    except Exception:
        return False


def scan_directory(
    scan_dir: Path,
    recursive: bool = False
) -> List[Dict[str, Any]]:
    """
    扫描目录，找出所有 Spark 任务文件及其对应的 SQL 文件
    
    Args:
        scan_dir: 扫描目录
        recursive: 是否递归扫描子目录
        
    Returns:
        任务列表
    """
    tasks = []
    found_files = []
    not_found_files = []
    
    # 获取所有 Python 文件
    if recursive:
        py_files = list(scan_dir.rglob('*.py'))
    else:
        py_files = list(scan_dir.glob('*.py'))
    
    print(f"\n📂 扫描目录: {scan_dir}")
    print(f"   找到 {len(py_files)} 个 Python 文件")
    
    for py_path in sorted(py_files):
        # 跳过 __init__.py 等特殊文件
        if py_path.name.startswith('__'):
            continue
        
        # 检查是否是 Spark 任务文件
        if not is_spark_task_file(py_path):
            continue
        
        # 解析 SQL 文件路径
        sql_path = extract_sql_path_from_python(py_path)
        
        if sql_path:
            tasks.append({
                'name': py_path.stem,
                'py_file': str(py_path),
                'sql_file': str(sql_path),
            })
            found_files.append(py_path.name)
        else:
            not_found_files.append(py_path.name)
    
    # 打印结果
    print(f"\n✅ 成功解析 {len(found_files)} 个任务:")
    for name in found_files[:10]:  # 只显示前 10 个
        print(f"   - {name}")
    if len(found_files) > 10:
        print(f"   ... 还有 {len(found_files) - 10} 个")
    
    if not_found_files:
        print(f"\n⚠️  {len(not_found_files)} 个文件未找到对应的 SQL:")
        for name in not_found_files[:5]:
            print(f"   - {name}")
        if len(not_found_files) > 5:
            print(f"   ... 还有 {len(not_found_files) - 5} 个")
    
    return tasks


def generate_migration_meta(
    tasks: List[Dict[str, Any]],
    output_path: Path,
    scan_dir: Path
) -> None:
    """
    生成 migration_meta.yaml 配置文件
    
    Args:
        tasks: 任务列表
        output_path: 输出路径
        scan_dir: 扫描目录（配置文件所在目录）
    """
    # 转换为相对于配置文件所在目录的路径
    for task in tasks:
        py_path = Path(task['py_file'])
        sql_path = Path(task['sql_file'])
        
        try:
            # 相对于配置文件所在目录（即 scan_dir）
            task['py_file'] = './' + str(py_path.relative_to(scan_dir))
            task['sql_file'] = './' + str(sql_path.relative_to(scan_dir))
        except ValueError:
            # 如果无法转换为相对路径，保持绝对路径
            pass
    
    # 手动生成 YAML（不依赖 PyYAML）
    lines = [
        "# Spark Migration 配置文件",
        "# 自动生成，请检查并编辑后再执行迁移",
        "#",
        "# 使用方式:",
        "#   python3 ~/.config/opencode/skills/spark-migration/scripts/1_migrate.py --config migration_meta.yaml",
        "#",
        "# 试运行（不修改文件）:",
        "#   python3 ~/.config/opencode/skills/spark-migration/scripts/1_migrate.py --config migration_meta.yaml --dry-run",
        "#",
        "",
        "migration:",
        "  in_place: true  # 原地修改（会自动备份为 .bak 文件）",
        "  # output_dir: ./migrated  # 如果不想原地修改，取消注释此行并设置 in_place: false",
        "",
        "tasks:",
    ]
    
    for task in tasks:
        lines.append(f"  - name: {task['name']}")
        lines.append(f"    py_file: {task['py_file']}")
        lines.append(f"    sql_file: {task['sql_file']}")
        lines.append("")
    
    lines.extend([
        "skip:",
        "  # 在这里添加不需要迁移的任务名，例如:",
        "  # - dm_already_migrated",
        "  # - dm_no_need_migrate",
    ])
    
    # 写入文件
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))
    
    print(f"\n📄 配置文件已生成: {output_path}")
    print(f"   包含 {len(tasks)} 个任务")
    print(f"\n📝 请检查并编辑配置文件，然后执行迁移:")
    print(f"   python3 ~/.config/opencode/skills/spark-migration/scripts/1_migrate.py --config {output_path}")


def main():
    parser = argparse.ArgumentParser(
        description='Spark Migration - 阶段 0: 扫描并生成配置文件',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  # 扫描目录，生成配置文件
  python 0_scan.py --scan-dir /path/to/scripts
  
  # 递归扫描子目录
  python 0_scan.py --scan-dir /path/to/scripts --recursive
  
  # 指定输出路径
  python 0_scan.py --scan-dir /path/to/scripts --output ./migration_meta.yaml
        """
    )
    
    parser.add_argument('--scan-dir', type=Path, required=True, help='要扫描的目录路径（支持相对路径或绝对路径）')
    parser.add_argument('--output', type=Path, help='输出配置文件路径 (默认: <scan-dir>/migration_meta.yaml)')
    parser.add_argument('--recursive', '-r', action='store_true', default=True, help='递归扫描子目录（默认开启）')
    parser.add_argument('--no-recursive', action='store_true', help='不递归扫描，只扫描当前目录')
    
    args = parser.parse_args()
    
    # 检查目录是否存在
    if not args.scan_dir.exists():
        print(f"❌ 目录不存在: {args.scan_dir}")
        sys.exit(1)
    
    if not args.scan_dir.is_dir():
        print(f"❌ 不是目录: {args.scan_dir}")
        sys.exit(1)
    
    # 扫描目录（默认递归，除非指定 --no-recursive）
    recursive = not args.no_recursive
    tasks = scan_directory(args.scan_dir, recursive)
    
    if not tasks:
        print("\n⚠️  没有找到需要迁移的 Spark 任务")
        sys.exit(0)
    
    # 生成配置文件
    output_path = args.output or (args.scan_dir / 'migration_meta.yaml')
    generate_migration_meta(tasks, output_path, args.scan_dir)
    
    sys.exit(0)


if __name__ == '__main__':
    main()
