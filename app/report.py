from __future__ import annotations
import csv
import json
from pathlib import Path

BASE_COLUMNS = [
    "platform", "org_or_workspace", "full_name", "visibility", "status", "error",
    "default_branch", "measured_branch", "primary_language", "languages_breakdown",
    "loc_total", "total_commits", "contributors", "merged_prs", "has_tests",
    "license", "first_commit_date", "last_commit_date", "html_url",
    "ai_code_pct", "ai_tools_found",
]
LLM_COLUMNS = ["llm_provider", "llm_repo_type", "llm_industry_domain", "llm_description", "llm_ai_signals"]


def write_csv(rows: list[dict], path: Path, include_llm: bool) -> None:
    columns = BASE_COLUMNS + (LLM_COLUMNS if include_llm else [])
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            out = dict(row)
            if isinstance(out.get("languages_breakdown"), dict):
                out["languages_breakdown"] = json.dumps(out["languages_breakdown"])
            writer.writerow(out)


def write_xlsx(rows: list[dict], path: Path, include_llm: bool) -> None:
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill
    except ImportError:
        return
    columns = BASE_COLUMNS + (LLM_COLUMNS if include_llm else [])
    wb = Workbook()
    ws = wb.active
    ws.title = "summary"
    ws.append(columns)
    for cell in ws[1]:
        cell.font = Font(bold=True)
        cell.fill = PatternFill("solid", fgColor="DDDDDD")
    for row in rows:
        values = []
        for col in columns:
            value = row.get(col)
            if isinstance(value, dict):
                value = json.dumps(value)
            values.append(value)
        ws.append(values)
    for col_cells in ws.columns:
        length = max((len(str(c.value)) for c in col_cells if c.value is not None), default=10)
        ws.column_dimensions[col_cells[0].column_letter].width = min(length + 2, 50)
    wb.save(path)
