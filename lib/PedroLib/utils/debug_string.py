from __future__ import annotations
from typing import Any, Dict


class DebugString:
    """Форматирование отладочных структур и словарей в читаемый вид."""

    @staticmethod
    def format_dict(d: Dict[str, Any], indent: int = 4) -> str:
        pad = " " * indent
        lines = []
        for k, v in d.items():
            if isinstance(v, dict):
                sub = DebugString.format_dict(v, indent + 4)
                lines.append(f"{pad}{k}: {{\n{sub}\n{pad}}}")
            else:
                lines.append(f"{pad}{k}: {v}")
        return "\n".join(lines)
