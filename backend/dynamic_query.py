"""Sandboxed Read-Only Dynamic Python/Pandas Query Engine for TGDD AI Business Agent.

Allows the AI Agent to answer ANY ad-hoc business question within the TGDD 80-store
(01/01/2024 – 31/12/2025) clean dataset by executing AST-validated, read-only Pandas
analytics over privacy-sanitized in-memory tables (with staff_id / staff_group /
customer PII stripped at the data layer in compliance with Mục 10.1).
"""
from __future__ import annotations

import ast
import math
import time
from typing import Any

import numpy as np
import pandas as pd

from backend.data_engine import engine

_SAFE_FACT_TXN_CACHE: pd.DataFrame | None = None
_SAFE_FACT_TXN_ID: int | None = None

_ROOT_TABLE_NAMES = {
    "fact_cube",
    "fact_txn",
    "stores",
    "products",
    "campaigns",
    "promo_metrics",
    "mba_rules",
    "customer_summary",
    "exact_sku_installment",
}

_FORBIDDEN_AST_NODES = (
    ast.Import,
    ast.ImportFrom,
    ast.Global,
    ast.Nonlocal,
    ast.With,
    ast.AsyncWith,
    ast.Raise,
    ast.ClassDef,
    ast.AsyncFunctionDef,
    ast.Delete,
    ast.Yield,
    ast.YieldFrom,
    ast.Await,
)

_FORBIDDEN_CALL_NAMES = {
    "open",
    "exec",
    "eval",
    "compile",
    "__import__",
    "getattr",
    "setattr",
    "delattr",
    "globals",
    "locals",
    "vars",
    "dir",
    "input",
    "breakpoint",
    "help",
    "type",
    "object",
    "super",
    "memoryview",
    "bytearray",
    "exit",
    "quit",
}

_FORBIDDEN_ATTRS = {
    "to_csv",
    "to_parquet",
    "to_pickle",
    "to_excel",
    "to_json",
    "to_sql",
    "to_html",
    "to_clipboard",
    "to_feather",
    "to_hdf",
    "to_stata",
    "to_xml",
    "read_csv",
    "read_parquet",
    "read_pickle",
    "read_excel",
    "read_sql",
    "read_json",
    "read_html",
    "read_clipboard",
    "eval",
    "exec",
    "query",
    "pipe",
    "system",
    "popen",
}

_SAFE_BUILTINS: dict[str, Any] = {
    "len": len,
    "sum": sum,
    "min": min,
    "max": max,
    "round": round,
    "abs": abs,
    "sorted": sorted,
    "list": list,
    "dict": dict,
    "tuple": tuple,
    "set": set,
    "str": str,
    "int": int,
    "float": float,
    "bool": bool,
    "range": range,
    "enumerate": enumerate,
    "zip": zip,
    "any": any,
    "all": all,
    "isinstance": isinstance,
    "reversed": reversed,
}


def _get_safe_fact_txn() -> pd.DataFrame:
    """Return a cached privacy-safe view of fact_txn with staff_id/staff_group removed (Mục 10.1)."""
    global _SAFE_FACT_TXN_CACHE, _SAFE_FACT_TXN_ID
    cur_id = id(engine.fact_txn)
    if _SAFE_FACT_TXN_CACHE is None or _SAFE_FACT_TXN_ID != cur_id:
        drop_cols = [c for c in ("staff_id", "staff_group", "customer_id") if c in engine.fact_txn.columns]
        _SAFE_FACT_TXN_CACHE = engine.fact_txn.drop(columns=drop_cols)
        _SAFE_FACT_TXN_ID = cur_id
    return _SAFE_FACT_TXN_CACHE


def validate_pandas_ast(code: str) -> None:
    """Strictly validate generated Pandas analysis code before execution."""
    if not code or not code.strip():
        raise ValueError("Mã phân tích trống.")
    if len(code) > 4000:
        raise ValueError("Mã phân tích vượt quá giới hạn độ dài cho phép (4.000 ký tự).")

    lowered = code.lower()
    for forbidden_col in ("staff_id", "staff_group", "customer_id", "__"):
        if forbidden_col in lowered:
            raise ValueError(f"Vi phạm quy tắc bảo mật/đạo đức Mục 10.1: không được truy cập '{forbidden_col}'.")

    try:
        tree = ast.parse(code, mode="exec")
    except SyntaxError as exc:
        raise ValueError(f"Lỗi cú pháp Python: {exc}") from exc

    for node in ast.walk(tree):
        if isinstance(node, _FORBIDDEN_AST_NODES):
            raise ValueError(f"Không cho phép cấu trúc '{type(node).__name__}' trong truy vấn phân tích.")

        if isinstance(node, ast.Attribute):
            if node.attr.startswith("_") or node.attr in _FORBIDDEN_ATTRS:
                raise ValueError(f"Không cho phép thuộc tính/phương thức '{node.attr}'.")

        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in _FORBIDDEN_CALL_NAMES:
                raise ValueError(f"Không cho phép hàm '{node.func.id}'.")
            for kw in node.keywords:
                if kw.arg == "inplace" and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                    raise ValueError("Không cho phép inplace=True để bảo vệ dữ liệu gốc chỉ đọc.")

        if isinstance(node, (ast.Assign, ast.AugAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for t in targets:
                if isinstance(t, ast.Subscript) and isinstance(t.value, ast.Name) and t.value.id in _ROOT_TABLE_NAMES:
                    raise ValueError(f"Không được chỉnh sửa trực tiếp bảng gốc '{t.value.id}'.")
                if isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name) and t.value.id in _ROOT_TABLE_NAMES:
                    raise ValueError(f"Không được chỉnh sửa thuộc tính bảng gốc '{t.value.id}'.")
                if isinstance(t, ast.Name) and t.id in _ROOT_TABLE_NAMES:
                    raise ValueError(f"Không được ghi đè tên bảng gốc '{t.id}'.")


def _to_json_safe(obj: Any, max_rows: int = 25) -> Any:
    if obj is None or isinstance(obj, bool):
        return obj
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    if isinstance(obj, (int, np.integer)):
        return int(obj)
    if isinstance(obj, (float, np.floating)):
        v = float(obj)
        if math.isnan(v) or math.isinf(v):
            return None
        return round(v, 4)
    if isinstance(obj, (pd.Timestamp,)):
        return obj.strftime("%Y-%m-%d")
    if isinstance(obj, str):
        return obj
    if isinstance(obj, pd.DataFrame):
        sub = obj.head(max_rows).copy()
        for c in sub.columns:
            if pd.api.types.is_categorical_dtype(sub[c]):
                sub[c] = sub[c].astype(str)
        return [_to_json_safe(row, max_rows=max_rows) for row in sub.to_dict(orient="records")]
    if isinstance(obj, pd.Series):
        return {str(k): _to_json_safe(v, max_rows=max_rows) for k, v in obj.head(max_rows).items()}
    if isinstance(obj, dict):
        out: dict[str, Any] = {}
        for k, v in obj.items():
            ks = str(k)
            if ks.lower() in ("staff_id", "staff_group", "customer_id"):
                continue
            out[ks] = _to_json_safe(v, max_rows=max_rows)
        return out
    if isinstance(obj, (list, tuple, set)):
        return [_to_json_safe(x, max_rows=max_rows) for x in list(obj)[:max_rows]]
    return str(obj)


def execute_safe_pandas_query(code: str) -> dict[str, Any]:
    """Validate and execute read-only Pandas code against clean TGDD tables."""
    engine.initialize()
    cleaned_code = code.strip()
    if cleaned_code.startswith("```"):
        cleaned_code = cleaned_code.strip("`")
        if cleaned_code.lower().startswith("python"):
            cleaned_code = cleaned_code[6:].strip()

    validate_pandas_ast(cleaned_code)

    t0 = time.perf_counter()
    env: dict[str, Any] = {
        "__builtins__": _SAFE_BUILTINS,
        "pd": pd,
        "np": np,
        "math": math,
        "fact_cube": engine.fact_cube,
        "fact_txn": _get_safe_fact_txn(),
        "stores": engine.stores,
        "products": engine.products,
        "campaigns": engine.campaigns,
        "promo_metrics": engine.promo_metrics,
        "mba_rules": engine.mba_rules,
        "customer_summary": engine.customer_summary,
        "exact_sku_installment": engine.exact_sku_installment,
    }
    local_vars: dict[str, Any] = {}

    exec(compile(cleaned_code, "<tgdd_dynamic_query>", "exec"), env, local_vars)  # noqa: S102
    dur_ms = round((time.perf_counter() - t0) * 1000.0, 1)

    raw_res = local_vars.get("result")
    if raw_res is None:
        raise ValueError("Mã phân tích không gán biến đầu ra `result`.")

    safe_res = _to_json_safe(raw_res)
    if not isinstance(safe_res, dict):
        safe_res = {"table": safe_res if isinstance(safe_res, list) else [{"value": safe_res}]}

    # Guard against empty query outputs (e.g., wrong filter value or bitwise ~ on int 0/1 flags)
    tbl = safe_res.get("table")
    mets = safe_res.get("metrics")
    has_table = isinstance(tbl, list) and len(tbl) > 0
    has_nonempty_metrics = isinstance(mets, dict) and any(
        v not in (None, {}, [], "") for v in mets.values()
    )
    if not has_table and not has_nonempty_metrics:
        raise ValueError(
            "Truy vấn trả về kết quả rỗng (không có dòng dữ liệu hoặc metrics đều là {}). "
            "Lưu ý: is_member, has_main, has_acc, has_ew, has_campaign có kiểu int 0/1 — phải lọc == 1 hoặc == 0, không dùng ~."
        )

    safe_res.setdefault("scope", {"period": "01/01/2024 – 31/12/2025", "stores": "80 cửa hàng thí điểm TGDD"})
    safe_res.setdefault("formula", "Tính trực tiếp từ dữ liệu sạch TGDD bằng Python/Pandas (Pre-Rebate)")
    safe_res["duration_ms"] = dur_ms
    return safe_res


def format_dynamic_result_markdown(res: dict[str, Any], title: str = "Kết quả Phân tích Dữ liệu Thực tế (TGDD)") -> str:
    """Build a crisp deterministic Markdown fallback from any dynamic Pandas query result."""
    lines = [f"### 📊 {title}\n"]

    scope = res.get("scope")
    if isinstance(scope, dict) and scope:
        scope_txt = " · ".join(f"{k}={v}" for k, v in scope.items())
        lines.append(f"- **Phạm vi dữ liệu:** `{scope_txt}`")
    elif isinstance(scope, str) and scope:
        lines.append(f"- **Phạm vi dữ liệu:** {scope}")

    if res.get("sample_size_n") is not None:
        try:
            n_val = f"{int(round(float(res['sample_size_n']))):,}".replace(",", ".")
            lines.append(f"- **Cỡ mẫu:** **n = {n_val}**")
        except Exception:
            lines.append(f"- **Cỡ mẫu:** {res['sample_size_n']}")

    metrics = res.get("metrics")
    if isinstance(metrics, dict) and metrics:
        lines.append("")
        for k, v in metrics.items():
            lines.append(f"- **{k}:** **{v}**")

    table = res.get("table")
    if isinstance(table, list) and table and isinstance(table[0], dict):
        cols = list(table[0].keys())
        lines.append("")
        lines.append("| " + " | ".join(str(c) for c in cols) + " |")
        lines.append("|" + "|".join(["---"] * len(cols)) + "|")
        for row in table[:20]:
            vals = []
            for c in cols:
                v = row.get(c, "")
                if isinstance(v, float):
                    vals.append(f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."))
                elif isinstance(v, int) and abs(v) >= 10000:
                    vals.append(f"{v:,}".replace(",", "."))
                else:
                    vals.append(str(v))
            lines.append("| " + " | ".join(vals) + " |")

    samples = res.get("sample_records")
    if isinstance(samples, list) and samples:
        lines.append("\n**Trích mẫu bản ghi gốc đối chứng:**")
        for sr in samples[:3]:
            if isinstance(sr, dict):
                parts = [f"{k}: {v}" for k, v in sr.items()]
                lines.append(f"- `{' · '.join(parts)}`")
            else:
                lines.append(f"- `{sr}`")

    if res.get("formula"):
        lines.append(f"\n- **Công thức / Phương pháp:** {res['formula']}")
    return "\n".join(lines)
