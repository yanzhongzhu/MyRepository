"""示例处理器：读取 CSV，按配置做去重清洗与数值统计。

参数均来自 config/processing.yaml，演示"处理参数配置化"。
"""
from pathlib import Path
from typing import Any, Dict

import pandas as pd

from app.processors.base import BaseProcessor, registry


@registry.register
class CsvSummaryProcessor(BaseProcessor):
    name = "csv_summary"

    def process(
        self, input_file: Path, params: Dict[str, Any], output_dir: Path
    ) -> Dict[str, Any]:
        delimiter = params.get("delimiter", ",")
        encoding = params.get("encoding", "utf-8")
        summary_columns = params.get("summary_columns", [])

        df = pd.read_csv(input_file, delimiter=delimiter, encoding=encoding)
        cleaned = df.drop_duplicates().dropna(how="all")

        out_csv = output_dir / f"{input_file.stem}_cleaned.csv"
        cleaned.to_csv(out_csv, index=False, encoding="utf-8-sig")

        result: Dict[str, Any] = {
            "rows_original": int(len(df)),
            "rows_cleaned": int(len(cleaned)),
            "columns": list(df.columns),
        }

        if summary_columns:
            result["summary"] = {}
            for col in summary_columns:
                if col not in cleaned.columns:
                    result["summary"][col] = {"error": f"column '{col}' not found"}
                    continue
                s = pd.to_numeric(cleaned[col], errors="coerce")
                result["summary"][col] = {
                    "sum": _round(s.sum()),
                    "mean": _round(s.mean()),
                    "min": _round(s.min()),
                    "max": _round(s.max()),
                }

        result["output_files"] = [out_csv.name]
        return result


def _round(value: Any) -> Any:
    if value is None or (hasattr(value, "isna") and value.isna()):
        return None
    return round(float(value), 4)
