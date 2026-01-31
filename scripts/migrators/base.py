"""
Spark Migration - Base Migrator

所有迁移器的基类，定义统一的接口。
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import List, Tuple, Optional


@dataclass
class MigrationIssue:
    """迁移问题"""
    rule_name: str          # 规则名称
    file_type: str          # 'py' or 'sql'
    line_number: int        # 行号
    original: str           # 原始内容
    description: str        # 问题描述
    auto_fixed: bool = False    # 是否已自动修复
    fixed_content: Optional[str] = None  # 修复后的内容


class BaseMigrator(ABC):
    """迁移器基类"""
    
    name: str = "Base Migrator"
    description: str = ""
    can_auto_fix: bool = False
    
    @abstractmethod
    def detect(self, py_content: str, sql_content: str) -> List[MigrationIssue]:
        """
        检测需要迁移的内容
        
        Args:
            py_content: Python 文件内容
            sql_content: SQL 文件内容
            
        Returns:
            检测到的问题列表
        """
        pass
    
    @abstractmethod
    def fix(self, py_content: str, sql_content: str) -> Tuple[str, str, List[MigrationIssue]]:
        """
        执行迁移
        
        Args:
            py_content: Python 文件内容
            sql_content: SQL 文件内容
            
        Returns:
            (迁移后的 Python 内容, 迁移后的 SQL 内容, 未能自动修复的问题列表)
        """
        pass
    
    def __repr__(self):
        return f"<{self.__class__.__name__}: {self.name}>"
