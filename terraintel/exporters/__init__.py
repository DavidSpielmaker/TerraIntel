"""Export system for TerraIntel reports."""

from .base_exporter import BaseExporter
from .markdown_exporter import MarkdownExporter
from .json_exporter import JSONExporter
from .csv_exporter import CSVExporter

# PDF export is optional (requires system libraries like Pango)
try:
    from .pdf_exporter import PDFExporter
    PDF_AVAILABLE = True
    __all__ = [
        'BaseExporter',
        'MarkdownExporter',
        'JSONExporter',
        'CSVExporter',
        'PDFExporter',
    ]
except (ImportError, OSError):
    PDF_AVAILABLE = False
    __all__ = [
        'BaseExporter',
        'MarkdownExporter',
        'JSONExporter',
        'CSVExporter',
    ]
