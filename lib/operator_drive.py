"""
Eternity Control Hub 2.0 — Псевдоним модуля управления относительно оператора.
"""
from field_centric import (
    OperatorDrive,
    FieldCentricDrive,
    calculate_operator_vector,
    calculate_operator_vector_rad,
    field_centric_transform,
    operator_relative_transform,
)

__all__ = [
    "OperatorDrive",
    "FieldCentricDrive",
    "calculate_operator_vector",
    "calculate_operator_vector_rad",
    "field_centric_transform",
    "operator_relative_transform",
]
