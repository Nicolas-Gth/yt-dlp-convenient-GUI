"""Shared visual style for the application's list tables."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QAbstractItemView, QFrame, QTableWidget

TABLE_STYLE = (
    "QTableWidget { border: none; background: palette(base); gridline-color: palette(mid); }"
    "QTableWidget QTableCornerButton::section {"
    "  background: palette(window); border: none;"
    "  border-right: 1px solid palette(mid); border-bottom: 1px solid palette(mid);"
    "}"
    "QHeaderView { background: transparent; font-weight: normal; }"
    "QHeaderView::section {"
    "  border: none; border-right: 1px solid palette(mid); border-bottom: 1px solid palette(mid);"
    "  background: palette(window); font-weight: normal;"
    "}"
)


def apply_table_style(table: QTableWidget, min_section_size: int = 60) -> None:
    """Apply the common grid/header/scroll style to a table."""
    table.setShowGrid(True)
    table.setFrameShape(QFrame.NoFrame)
    table.setStyleSheet(TABLE_STYLE)
    table.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
    table.setWordWrap(False)
    header = table.horizontalHeader()
    header.setMinimumSectionSize(min_section_size)
    header.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
