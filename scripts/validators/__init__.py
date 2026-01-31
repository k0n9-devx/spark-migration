"""
Spark Migration - Validators Module

数据验证模块。
"""

from .data_comparison import DataComparisonValidator

VALIDATORS = [
    DataComparisonValidator(),
]

__all__ = ['DataComparisonValidator', 'VALIDATORS']
