"""
Spark Migration - Migrators Module

可插拔的迁移器模块。每个迁移器负责处理一类迁移规则。
"""

from .base import BaseMigrator
from .date_params import DateParamsMigrator

# 注册所有迁移器
# 当添加新的迁移器时，在这里导入并添加到 MIGRATORS 列表

MIGRATORS = [
    DateParamsMigrator(),
    # TableReferenceMigrator(),
    # SetCommandsMigrator(),
]

__all__ = ['BaseMigrator', 'DateParamsMigrator', 'MIGRATORS']
