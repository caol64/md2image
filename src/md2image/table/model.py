"""表格数据模型：Markdown 语法与渲染实现之间的唯一契约。"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum


class Alignment(StrEnum):
    LEFT = "left"
    CENTER = "center"
    RIGHT = "right"


@dataclass(frozen=True, slots=True)
class TextRun:
    """一段同一样式的行内文字。"""

    text: str
    bold: bool = False
    italic: bool = False
    code: bool = False


@dataclass(frozen=True, slots=True)
class Cell:
    content: list[TextRun] = field(default_factory=list)

    @property
    def text(self) -> str:
        return "".join(run.text for run in self.content)

    def is_empty(self) -> bool:
        return not self.text.strip()


@dataclass(frozen=True, slots=True)
class Table:
    headers: list[Cell]
    rows: list[list[Cell]]
    alignments: list[Alignment]

    @property
    def column_count(self) -> int:
        return len(self.headers)

    def column_alignment(self, index: int) -> Alignment:
        return self.alignments[index]
