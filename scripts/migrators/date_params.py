"""
Spark Migration - Date Parameters Migrator

日期参数迁移处理器。
处理 Local Spark 和 DataPilot 之间日期参数的差异。

红线规则：SQL 中的变量命名必须符合 DataPilot 标准
- SQL 不符合 → ERROR，必须修改 SQL 和 Python
- SQL 符合但 Python 不符合 → WARNING，建议修改 Python
- 都符合 → PASS

支持的变量类型（仅以下 6 种，其他需人工处理）：
| 变量命名       | 含义                          | 对应表达式                                                              |
|---------------|-------------------------------|------------------------------------------------------------------------|
| p_hour        | 业务日期的小时(H-1)            | timedelta(hours=-1).strftime('%H')                                     |
| pN_hour       | N小时前的小时                  | timedelta(hours=-N).strftime('%H')                                     |
| p_date        | 业务日期 (T-1), YYYYMMDD       | timedelta(days=-1).strftime('%Y%m%d')                                  |
| pN_date       | N天前日期, YYYYMMDD            | timedelta(days=-N).strftime('%Y%m%d')                                  |
| p_date_iso    | 业务日期 (T-1), YYYY-MM-DD     | timedelta(days=-1).strftime('%Y-%m-%d')                                |
| pN_date_iso   | N天前日期 (ISO), YYYY-MM-DD    | timedelta(days=-N).strftime('%Y-%m-%d')                                |
"""

import re
import datetime
from typing import List, Tuple, Dict, Optional, Set
from pathlib import Path
from .base import BaseMigrator, MigrationIssue


# DataPilot 标准变量名正则模式
DATAPILOT_STANDARD_PATTERNS = {
    # p_hour, p0_hour, p1_hour, p7_hour, ...
    'hour': re.compile(r'^p(\d*)_hour$'),
    # p_date, p0_date, p1_date, p7_date, p30_date, ...
    'date': re.compile(r'^p(\d*)_date$'),
    # p_date_iso, p0_date_iso, p7_date_iso, ...
    'date_iso': re.compile(r'^p(\d*)_date_iso$'),
}


def is_standard_variable(var_name: str) -> bool:
    """判断变量名是否符合 DataPilot 标准"""
    for pattern in DATAPILOT_STANDARD_PATTERNS.values():
        if pattern.match(var_name):
            return True
    return False


def get_standard_variable_type(var_name: str) -> Optional[str]:
    """获取标准变量的类型"""
    for var_type, pattern in DATAPILOT_STANDARD_PATTERNS.items():
        if pattern.match(var_name):
            return var_type
    return None


def infer_standard_name_from_definition(definition: str) -> Optional[str]:
    """
    根据 Python 变量定义推断应该使用的 DataPilot 标准变量名
    """
    # 提取 timedelta 的天数或小时数
    days_match = re.search(r'timedelta\(days=(-?\d+)\)', definition)
    hours_match = re.search(r'timedelta\(hours=(-?\d+)\)', definition)
    
    # 提取 strftime 格式
    format_match = re.search(r"strftime\(['\"]([^'\"]+)['\"]\)", definition)
    date_format = format_match.group(1) if format_match else None
    
    # 匹配小时类型
    if hours_match and date_format == '%H':
        hours = int(hours_match.group(1))
        if hours == -1:
            return 'p_hour'
        elif hours < 0:
            n = abs(hours)
            return f'p{n}_hour'
        elif hours == 0:
            return 'p0_hour'
    
    # 匹配日期类型
    if days_match:
        days = int(days_match.group(1))
        
        if date_format == '%Y%m%d':
            if days == -1:
                return 'p_date'
            elif days < 0:
                n = abs(days)
                return f'p{n}_date'
            elif days == 0:
                return 'p0_date'
        
        elif date_format == '%Y-%m-%d':
            if days == -1:
                return 'p_date_iso'
            elif days < 0:
                n = abs(days)
                return f'p{n}_date_iso'
            elif days == 0:
                return 'p0_date_iso'
    
    return None


class CheckResult:
    """检查结果"""
    PASS = 'PASS'
    WARNING = 'WARNING'
    ERROR = 'ERROR'


class DateParamsMigrator(BaseMigrator):
    """日期参数迁移器"""
    
    name = "日期参数迁移"
    description = "检查日期参数是否符合 DataPilot 标准（红线：SQL 变量命名）"
    can_auto_fix = True
    
    def __init__(self):
        self.variable_mappings: Dict[str, str] = {}  # 原变量名 -> DataPilot 标准变量名
        self.variable_definitions: Dict[str, str] = {}  # 变量名 -> 赋值逻辑
        self.sql_variables: Set[str] = set()  # SQL 中使用的变量
        self.check_results: List[Dict] = []  # 检查结果
        self.unsupported_vars: List[str] = []  # 不支持自动迁移的变量
    
    def detect(self, py_content: str, sql_content: str) -> List[MigrationIssue]:
        """检测日期参数相关的迁移问题"""
        issues = []
        self.check_results = []
        self.unsupported_vars = []
        
        # 步骤 1: 提取 SQL 中的所有变量
        self.sql_variables = self._extract_sql_variables_set(sql_content)
        
        # 步骤 2: 提取 Python 中的变量定义
        self._trace_variable_definitions(py_content)
        
        # 步骤 3: 提取 hive_cmd 中的变量映射
        hive_cmd_vars = self._extract_hive_cmd_vars(py_content)
        
        # 步骤 4: 检查每个 SQL 变量
        for sql_var in self.sql_variables:
            result = self._check_variable(sql_var, hive_cmd_vars, py_content)
            self.check_results.append(result)
            
            if result['status'] == CheckResult.ERROR:
                # SQL 变量不符合标准，需要修改
                issues.append(MigrationIssue(
                    rule_name=self.name,
                    file_type='sql',
                    line_number=result.get('sql_line', 0),
                    original=f"${{{sql_var}}}",
                    description=f"❌ ERROR: SQL 变量 {sql_var} 不符合 DataPilot 标准，应改为 {result.get('suggested_name', '?')}",
                    auto_fixed=True,
                    fixed_content=f"${{{result.get('suggested_name', sql_var)}}}"
                ))
                
                # 记录映射关系
                if result.get('suggested_name'):
                    self.variable_mappings[sql_var] = result['suggested_name']
            
            elif result['status'] == CheckResult.WARNING:
                # SQL 符合但 Python 不符合
                issues.append(MigrationIssue(
                    rule_name=self.name,
                    file_type='py',
                    line_number=result.get('py_line', 0),
                    original=result.get('py_definition', ''),
                    description=f"⚠️ WARNING: Python 变量定义建议优化 - {result.get('warning_message', '')}",
                    auto_fixed=False
                ))
        
        return issues
    
    def _check_variable(self, sql_var: str, hive_cmd_vars: Dict[str, str], py_content: str) -> Dict:
        """
        检查单个变量
        
        返回检查结果：
        - PASS: SQL 和 Python 都符合标准
        - WARNING: SQL 符合但 Python 有问题
        - ERROR: SQL 不符合标准
        """
        result = {
            'variable': sql_var,
            'status': CheckResult.PASS,
            'sql_line': self._find_sql_variable_line(sql_var),
        }
        
        # 检查 1: SQL 变量名是否符合 DataPilot 标准
        if is_standard_variable(sql_var):
            result['sql_standard'] = True
            
            # SQL 符合标准，检查 Python
            py_var = hive_cmd_vars.get(sql_var)
            if py_var and py_var in self.variable_definitions:
                definition = self.variable_definitions[py_var]
                inferred_name = infer_standard_name_from_definition(definition)
                
                if inferred_name and inferred_name != sql_var:
                    # Python 定义与 SQL 变量名不匹配
                    result['status'] = CheckResult.WARNING
                    result['warning_message'] = f"Python 变量 {py_var} 的定义对应 {inferred_name}，但 SQL 中使用的是 {sql_var}"
                    result['py_var'] = py_var
                    result['py_definition'] = definition
                    result['py_line'] = self._find_line_number(py_content, py_var)
                elif not inferred_name:
                    # 无法推断，可能是不支持的类型
                    if any(kw in definition for kw in ['datetime', 'timedelta', 'strftime']):
                        result['status'] = CheckResult.WARNING
                        result['warning_message'] = f"Python 变量 {py_var} 的定义不在支持的 6 种类型中，请人工确认"
                        result['py_var'] = py_var
                        result['py_definition'] = definition
                        result['py_line'] = self._find_line_number(py_content, py_var)
                        self.unsupported_vars.append(py_var)
        else:
            # SQL 变量名不符合标准 - ERROR
            result['sql_standard'] = False
            result['status'] = CheckResult.ERROR
            
            # 尝试推断应该使用的标准变量名
            py_var = hive_cmd_vars.get(sql_var)
            if py_var and py_var in self.variable_definitions:
                definition = self.variable_definitions[py_var]
                suggested_name = infer_standard_name_from_definition(definition)
                
                if suggested_name:
                    result['suggested_name'] = suggested_name
                    result['py_var'] = py_var
                    result['py_definition'] = definition
                else:
                    # 无法推断
                    result['suggested_name'] = None
                    result['error_message'] = f"无法自动推断 {sql_var} 的标准变量名，请人工处理"
                    self.unsupported_vars.append(sql_var)
            else:
                # 在 Python 中找不到对应的变量定义
                result['suggested_name'] = None
                result['error_message'] = f"在 Python 中找不到变量 {sql_var} 的定义"
        
        return result
    
    def fix(self, py_content: str, sql_content: str) -> Tuple[str, str, List[MigrationIssue]]:
        """执行日期参数迁移"""
        unfixed_issues = []
        
        # 先执行检测，确保 check_results 已填充
        if not self.check_results:
            issues = self.detect(py_content, sql_content)
            unfixed_issues = [i for i in issues if not i.auto_fixed]
        
        migrated_py = py_content
        migrated_sql = sql_content
        
        # 只处理 ERROR 状态的变量（SQL 不符合标准）
        error_results = [r for r in self.check_results if r['status'] == CheckResult.ERROR]
        
        if not error_results:
            # 没有需要修改的，返回原内容
            return py_content, sql_content, unfixed_issues
        
        # 执行 SQL 替换
        for result in error_results:
            original_var = result['variable']
            suggested_name = result.get('suggested_name')
            
            if suggested_name:
                # 替换 ${var} 格式
                migrated_sql = re.sub(
                    rf'\$\{{{original_var}\}}',
                    f'${{{suggested_name}}}',
                    migrated_sql
                )
        
        # 执行 Python 替换
        migrated_py = self._migrate_python_file(migrated_py, error_results)
        
        return migrated_py, migrated_sql, unfixed_issues
    
    def _extract_sql_variables_set(self, sql_content: str) -> Set[str]:
        """提取 SQL 中的所有变量"""
        var_pattern = r'\$\{(\w+)\}'
        return set(re.findall(var_pattern, sql_content))
    
    def _find_sql_variable_line(self, var_name: str) -> int:
        """查找 SQL 变量所在行号（需要在 detect 时保存 sql_content）"""
        return 0  # 简化处理
    
    def _extract_hive_cmd_vars(self, py_content: str) -> Dict[str, str]:
        """
        从 hive_cmd 中提取变量映射
        
        返回: {hive_var_name: python_var_name}
        """
        result = {}
        
        # 匹配 hive_cmd 赋值语句
        hive_cmd_pattern_double = r'hive_cmd\s*=\s*"([^"]+)"\s*%\s*\(([^)]+)\)'
        hive_cmd_pattern_single = r"hive_cmd\s*=\s*'([^']+)'\s*%\s*\(([^)]+)\)"
        
        match = re.search(hive_cmd_pattern_double, py_content, re.DOTALL)
        if not match:
            match = re.search(hive_cmd_pattern_single, py_content, re.DOTALL)
        
        if match:
            cmd_template = match.group(1)
            params_str = match.group(2)
            
            # 提取 --hivevar 参数名
            hivevar_pattern = r'--hivevar\s+(\w+)='
            hive_vars = re.findall(hivevar_pattern, cmd_template)
            
            # 提取 Python 变量名
            py_vars = [v.strip() for v in params_str.split(',')]
            
            # 建立映射
            hive_var_index = 0
            for py_var in py_vars:
                if hive_var_index >= len(hive_vars):
                    break
                if py_var.startswith('file') or py_var == 'file_name':
                    continue
                result[hive_vars[hive_var_index]] = py_var
                hive_var_index += 1
        
        return result
    
    def _trace_variable_definitions(self, py_content: str) -> None:
        """追溯变量的赋值逻辑"""
        lines = py_content.split('\n')
        
        for line in lines:
            assign_pattern = r'^(\w+)\s*=\s*(.+)$'
            match = re.match(assign_pattern, line.strip())
            
            if match:
                var_name = match.group(1)
                var_value = match.group(2)
                
                if any(keyword in var_value for keyword in ['datetime', 'timedelta', 'strftime', 'timestamp']):
                    self.variable_definitions[var_name] = var_value
    
    def _find_line_number(self, content: str, search_str: str) -> int:
        """查找字符串所在行号"""
        lines = content.split('\n')
        for i, line in enumerate(lines, 1):
            if search_str in line:
                return i
        return 0
    
    def _migrate_python_file(self, py_content: str, error_results: List[Dict]) -> str:
        """迁移 Python 文件"""
        migrated = py_content
        
        # 收集需要修改的变量映射
        mappings = {}
        for result in error_results:
            if result.get('suggested_name') and result.get('py_var'):
                mappings[result['variable']] = result['suggested_name']
        
        if not mappings:
            return py_content
        
        self.variable_mappings = mappings
        
        # 1. 注释掉自定义时间变量的定义
        for result in error_results:
            py_var = result.get('py_var')
            if py_var and py_var in self.variable_definitions:
                pattern = rf'^(\s*)({py_var}\s*=\s*.+datetime.+)$'
                migrated = re.sub(
                    pattern,
                    r'\1# [MIGRATED] \2  # 已迁移到 DataPilot 标准变量',
                    migrated,
                    flags=re.MULTILINE
                )
        
        # 2. 重写 hive_cmd
        hive_cmd_pattern = r'(hive_cmd\s*=\s*)"([^"]+)"\s*%\s*\([^)]+\)'
        match = re.search(hive_cmd_pattern, migrated)
        
        if match:
            prefix = match.group(1)
            cmd_template = match.group(2)
            
            new_cmd = cmd_template
            for original_var, standard_var in mappings.items():
                new_cmd = re.sub(
                    rf"--hivevar\s+{original_var}='%s'",
                    f"--hivevar {original_var}='${{{standard_var}}}'",
                    new_cmd
                )
            
            new_cmd = re.sub(r'\s+-f\s+%s\s*$', '', new_cmd)
            new_hive_cmd = f'{prefix}"{new_cmd} -f " + file_name'
            migrated = re.sub(hive_cmd_pattern, new_hive_cmd, migrated)
        
        # 3. 添加迁移说明注释
        if mappings:
            migration_comment = self._generate_migration_comment()
            if '# [SPARK-MIGRATION]' not in migrated:
                migrated = migration_comment + '\n' + migrated
        
        return migrated
    
    def _generate_migration_comment(self) -> str:
        """生成迁移说明注释"""
        lines = [
            "# [SPARK-MIGRATION] 日期参数已迁移到 DataPilot 标准变量",
            "# 变量映射:",
        ]
        for original, standard in self.variable_mappings.items():
            if original != standard:
                lines.append(f"#   {original} -> {standard}")
            else:
                lines.append(f"#   {original} (无需修改)")
        
        if self.unsupported_vars:
            lines.append("#")
            lines.append("# ⚠️ 以下变量不支持自动迁移，需人工处理:")
            for var in self.unsupported_vars:
                lines.append(f"#   - {var}")
        
        lines.append("#")
        return '\n'.join(lines)
    
    def get_check_summary(self) -> Dict:
        """获取检查摘要"""
        pass_count = sum(1 for r in self.check_results if r['status'] == CheckResult.PASS)
        warning_count = sum(1 for r in self.check_results if r['status'] == CheckResult.WARNING)
        error_count = sum(1 for r in self.check_results if r['status'] == CheckResult.ERROR)
        
        return {
            'total': len(self.check_results),
            'pass': pass_count,
            'warning': warning_count,
            'error': error_count,
            'results': self.check_results
        }
    
    def get_check_log(self) -> str:
        """获取检查日志"""
        lines = []
        
        summary = self.get_check_summary()
        lines.append(f"检查结果: PASS={summary['pass']}, WARNING={summary['warning']}, ERROR={summary['error']}")
        lines.append("")
        
        # ERROR 项
        errors = [r for r in self.check_results if r['status'] == CheckResult.ERROR]
        if errors:
            lines.append("=" * 60)
            lines.append("❌ ERROR - SQL 变量不符合 DataPilot 标准（必须修改）:")
            lines.append("=" * 60)
            for r in errors:
                lines.append(f"  变量: {r['variable']}")
                if r.get('suggested_name'):
                    lines.append(f"  建议: 改为 {r['suggested_name']}")
                if r.get('error_message'):
                    lines.append(f"  说明: {r['error_message']}")
                lines.append("")
        
        # WARNING 项
        warnings = [r for r in self.check_results if r['status'] == CheckResult.WARNING]
        if warnings:
            lines.append("=" * 60)
            lines.append("⚠️ WARNING - SQL 符合标准但 Python 有问题（建议修改）:")
            lines.append("=" * 60)
            for r in warnings:
                lines.append(f"  变量: {r['variable']}")
                if r.get('warning_message'):
                    lines.append(f"  问题: {r['warning_message']}")
                if r.get('py_var'):
                    lines.append(f"  Python 变量: {r['py_var']}")
                if r.get('py_definition'):
                    lines.append(f"  定义: {r['py_definition']}")
                lines.append("")
        
        # PASS 项
        passes = [r for r in self.check_results if r['status'] == CheckResult.PASS]
        if passes:
            lines.append("=" * 60)
            lines.append("✅ PASS - 符合 DataPilot 标准:")
            lines.append("=" * 60)
            for r in passes:
                lines.append(f"  - {r['variable']}")
        
        return '\n'.join(lines)
    
    def validate_migration(
        self, 
        original_py: str, 
        original_sql: str,
        migrated_py: str, 
        migrated_sql: str,
        task_name: str = "unknown"
    ) -> Dict:
        """验证迁移结果"""
        # 检查迁移后的 SQL 是否都符合标准
        migrated_vars = self._extract_sql_variables_set(migrated_sql)
        non_standard = [v for v in migrated_vars if not is_standard_variable(v)]
        
        if non_standard:
            return {
                'success': False,
                'task_name': task_name,
                'message': f"迁移后仍有非标准变量: {', '.join(non_standard)}"
            }
        
        return {
            'success': True,
            'task_name': task_name,
            'message': "所有 SQL 变量都符合 DataPilot 标准"
        }
