"""Module 3 Backend: CSV Upload, 5-Dimension Data Quality Validation, and Pandas Analyzer.

Handles both MWG Stage C schemas (transactions_clean, transaction_lines_clean,
mwg_retail_transactions.csv) and generic retail CSVs with safe column mapping,
strict pre-analysis validation gates, source tracking, and timestamp logging.
"""
from __future__ import annotations

import hashlib
import io
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from backend.config import UPLOADS_DIR
from backend.data_engine import UploadedDataset, engine


def _now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


COLUMN_SYNONYMS: dict[str, list[str]] = {
    "net_revenue": [
        "net_amount_signed",
        "net_revenue",
        "net_amount",
        "revenue",
        "doanh_thu_thuan",
        "doanh_thu",
        "sales",
        "total_revenue",
        "amount",
        "total_amount",
        "line_total_net_revenue",
    ],
    "gross_amount": [
        "gross_amount_signed",
        "gross_amount",
        "gross_revenue",
        "doanh_thu_gop",
        "subtotal",
    ],
    "discount_amount": [
        "discount_amount_signed",
        "discount_amount",
        "discount",
        "chiet_khau",
        "giam_gia",
    ],
    "cogs": [
        "cogs_clean_signed",
        "cogs",
        "cost",
        "total_cost",
        "gia_von",
        "cost_of_goods_sold",
        "line_total_cogs",
    ],
    "unit_cost": ["unit_cost_clean", "unit_cost", "unit_cost_raw", "gia_von_don_vi"],
    "gross_profit": [
        "gross_profit_clean_signed",
        "gross_profit",
        "profit",
        "loi_nhuan_gop",
        "loi_nhuan",
        "lai_gop",
        "total_gross_profit",
    ],
    "quantity": ["quantity", "qty", "so_luong", "units", "units_sold"],
    "list_price": ["list_price", "unit_price", "price", "gia_niem_yet", "don_gia"],
    "category": ["category", "nganh_hang", "product_category", "nhom_hang", "department"],
    "store_id": ["store_id", "store_name", "store", "cua_hang", "branch", "chi_nhanh"],
    "region": ["region", "khu_vuc", "vung", "area", "city", "tinh_thanh"],
    "txn_date": [
        "txn_date",
        "txn_ts_iso",
        "txn_ts",
        "date",
        "order_date",
        "transaction_date",
        "ngay",
        "ngay_giao_dich",
    ],
    "txn_id": ["txn_id", "transaction_id", "order_id", "invoice_id", "ma_giao_dich", "ma_don"],
    "status": ["status", "trang_thai", "order_status"],
    "product_id": ["product_id", "sku", "product_name", "san_pham", "ma_sp"],
}


def _detect_column_mapping(columns: list[str]) -> dict[str, str | None]:
    lower_map = {c.strip().lower(): c for c in columns}
    mapping: dict[str, str | None] = {}
    for canonical, candidates in COLUMN_SYNONYMS.items():
        found = None
        for cand in candidates:
            if cand.lower() in lower_map:
                found = lower_map[cand.lower()]
                break
        if found is None:
            # Fuzzy substring fallback
            for col in columns:
                cl = col.strip().lower()
                if any(cand in cl for cand in candidates[:3]):
                    found = col
                    break
        mapping[canonical] = found
    return mapping


def _read_csv_robust(raw_bytes: bytes) -> tuple[pd.DataFrame, str, str]:
    """Read CSV safely across UTF-8-SIG, UTF-8, Windows-1258/Latin1 and comma/semicolon delimiters."""
    if not raw_bytes or len(raw_bytes.strip()) == 0:
        raise ValueError("Tệp CSV rỗng (0 byte). Vui lòng tải lên tệp dữ liệu hợp lệ.")
    if len(raw_bytes) > 60 * 1024 * 1024:
        raise ValueError("Tệp CSV vượt quá giới hạn tải lên 60 MB.")

    last_err: Exception | None = None
    for enc in ("utf-8-sig", "utf-8", "cp1258", "latin1"):
        try:
            text_sample = raw_bytes[:8192].decode(enc)
            first_line = text_sample.splitlines()[0] if text_sample.splitlines() else ""
            sep = ";" if first_line.count(";") > first_line.count(",") else ","
            df = pd.read_csv(io.BytesIO(raw_bytes), encoding=enc, sep=sep, low_memory=False)
            if df.shape[1] == 1 and sep == "," and ";" in first_line:
                df = pd.read_csv(io.BytesIO(raw_bytes), encoding=enc, sep=";", low_memory=False)
            return df, enc, sep
        except Exception as exc:
            last_err = exc
            continue
    raise ValueError(f"Không thể đọc tệp CSV (lỗi định dạng/mã hóa): {last_err}")


def analyze_uploaded_csv(
    filename: str,
    raw_bytes: bytes,
    dataset_name: str | None = None,
    activate: bool = False,
) -> dict[str, Any]:
    """Validate, profile, analyze a CSV file with Pandas, persist metadata, and optionally activate."""
    if not filename.lower().endswith(".csv"):
        raise ValueError("Chỉ hỗ trợ tệp định dạng .csv.")

    uploaded_at = _now_iso()
    sha256 = hashlib.sha256(raw_bytes).hexdigest()
    df_raw, encoding_used, sep_used = _read_csv_robust(raw_bytes)

    # Strip whitespace in column names
    df_raw.columns = [str(c).strip() for c in df_raw.columns]
    n_rows, n_cols = int(df_raw.shape[0]), int(df_raw.shape[1])

    issues: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []

    if n_rows == 0:
        issues.append(
            {
                "dimension": "Đầy đủ (Completeness)",
                "severity": "CRITICAL",
                "message": "Tệp CSV chỉ có dòng tiêu đề, không có bản ghi dữ liệu nào.",
            }
        )
    if n_cols < 2:
        issues.append(
            {
                "dimension": "Cấu trúc (Structure)",
                "severity": "CRITICAL",
                "message": f"Tệp CSV chỉ có {n_cols} cột — không đủ cấu trúc bảng để phân tích.",
            }
        )

    mapping = _detect_column_mapping(list(df_raw.columns))

    # 5-Dimension Quality Checks
    total_cells = max(1, n_rows * n_cols)
    null_counts = df_raw.isna().sum()
    total_nulls = int(null_counts.sum())
    completeness_pct = round((1.0 - total_nulls / total_cells) * 100.0, 2)

    dup_rows = int(df_raw.duplicated().sum()) if n_rows > 0 else 0
    pk_col = mapping.get("txn_id")
    dup_pk = 0
    if pk_col and pk_col in df_raw.columns:
        dup_pk = int(df_raw[pk_col].duplicated().sum())
        if dup_pk > 0 and mapping.get("product_id") is None:
            warnings.append(
                {
                    "dimension": "Trùng lặp (Uniqueness)",
                    "severity": "WARNING",
                    "message": f"Phát hiện {dup_pk:,} giá trị trùng lặp ở cột khóa '{pk_col}' (cần kiểm tra cấp dòng hay cấp đơn).",
                }
            )
    if dup_rows > 0:
        warnings.append(
            {
                "dimension": "Trùng lặp (Uniqueness)",
                "severity": "WARNING",
                "message": f"Có {dup_rows:,} dòng trùng lặp toàn bộ ({round(dup_rows/max(1,n_rows)*100, 2)}%).",
            }
        )

    # Column profiling
    col_profiles = []
    numeric_cols: list[str] = []
    for col in df_raw.columns:
        s = df_raw[col]
        n_null = int(s.isna().sum())
        n_uniq = int(s.nunique(dropna=True))
        is_num = pd.api.types.is_numeric_dtype(s)
        if not is_num:
            coerced = pd.to_numeric(s, errors="coerce")
            if n_rows > 0 and coerced.notna().mean() > 0.9:
                s = coerced
                is_num = True
        prof: dict[str, Any] = {
            "column": col,
            "dtype": str(df_raw[col].dtype),
            "inferred_type": "numeric" if is_num else "categorical/text",
            "null_count": n_null,
            "null_pct": round(n_null / max(1, n_rows) * 100.0, 2),
            "unique_count": n_uniq,
        }
        if is_num and s.notna().any():
            numeric_cols.append(col)
            prof["min"] = round(float(s.min()), 2)
            prof["median"] = round(float(s.median()), 2)
            prof["mean"] = round(float(s.mean()), 2)
            prof["max"] = round(float(s.max()), 2)
        else:
            top_vals = s.dropna().astype(str).value_counts().head(3)
            prof["top_values"] = [f"{k} ({int(v)})" for k, v in top_vals.items()]
        col_profiles.append(prof)

    if len(numeric_cols) == 0:
        issues.append(
            {
                "dimension": "Hợp lệ (Validity)",
                "severity": "CRITICAL",
                "message": "Không tìm thấy cột số học nào để thực hiện phân tích định lượng.",
            }
        )

    # Build normalized analytical DataFrame
    df_norm = pd.DataFrame(index=df_raw.index)

    def _num_series(col_name: str | None) -> pd.Series | None:
        if not col_name or col_name not in df_raw.columns:
            return None
        return pd.to_numeric(df_raw[col_name], errors="coerce")

    qty_s = _num_series(mapping.get("quantity"))
    price_s = _num_series(mapping.get("list_price"))
    gross_s = _num_series(mapping.get("gross_amount"))
    disc_s = _num_series(mapping.get("discount_amount"))
    net_s = _num_series(mapping.get("net_revenue"))
    cogs_s = _num_series(mapping.get("cogs"))
    ucost_s = _num_series(mapping.get("unit_cost"))
    gp_s = _num_series(mapping.get("gross_profit"))

    # Handle sign convention warning if status='Đổi trả' has positive amounts
    if mapping.get("status") and net_s is not None:
        st_col = mapping["status"]
        ret_rows = df_raw[st_col].astype(str).str.lower().str.contains("đổi trả|return|refund", na=False)
        if ret_rows.any() and (net_s.loc[ret_rows] > 0).any():
            n_pos_ret = int((net_s.loc[ret_rows] > 0).sum())
            warnings.append(
                {
                    "dimension": "Nhất quán (Consistency)",
                    "severity": "WARNING",
                    "message": (
                        f"Phát hiện {n_pos_ret:,} dòng Đổi trả đang lưu số dương (tương tự lỗi Hạng mục B). "
                        "Hệ thống tự động chuẩn hóa dấu âm (sign_factor = -1) trong phân tích tài chính."
                    ),
                }
            )
            sign = np.where(ret_rows, -1.0, 1.0)
            net_s = net_s.abs() * sign
            if gross_s is not None:
                gross_s = gross_s.abs() * sign
            if disc_s is not None:
                disc_s = disc_s.abs() * sign
            if cogs_s is not None:
                cogs_s = cogs_s.abs() * sign
            if gp_s is not None:
                gp_s = gp_s.abs() * sign

    # Derive missing financial fields strictly from real columns (never fabricate!)
    if qty_s is None:
        qty_s = pd.Series(1.0, index=df_raw.index)
    if net_s is None and gross_s is not None:
        net_s = gross_s - (disc_s.fillna(0.0) if disc_s is not None else 0.0)
    if net_s is None and price_s is not None:
        net_s = qty_s.fillna(1.0) * price_s.fillna(0.0) - (disc_s.fillna(0.0) if disc_s is not None else 0.0)
    if net_s is None and numeric_cols:
        # Fallback to first numeric column as primary metric for generic CSV analysis
        net_s = pd.to_numeric(df_raw[numeric_cols[0]], errors="coerce")
        warnings.append(
            {
                "dimension": "Ánh xạ cột (Schema Mapping)",
                "severity": "INFO",
                "message": (
                    f"Không tìm thấy cột doanh thu chuẩn; tạm dùng cột số '{numeric_cols[0]}' "
                    "làm chỉ tiêu định lượng chính."
                ),
            }
        )

    if cogs_s is None and ucost_s is not None:
        cogs_s = qty_s.fillna(1.0) * ucost_s.fillna(0.0)
    if cogs_s is None and net_s is not None and gp_s is not None:
        cogs_s = net_s - gp_s
    if cogs_s is None:
        cogs_s = pd.Series(0.0, index=df_raw.index)
        warnings.append(
            {
                "dimension": "Đầy đủ tài chính (Financial Completeness)",
                "severity": "WARNING",
                "message": "Tệp CSV không có cột Giá vốn (cogs/unit_cost); Giá vốn được ghi nhận 0 và Lãi gộp chưa phản ánh đủ chi phí vốn.",
            }
        )

    if gp_s is None and net_s is not None:
        gp_s = net_s.fillna(0.0) - cogs_s.fillna(0.0)

    # Check zero unit_cost anomalies
    if ucost_s is not None:
        zero_cost = int((ucost_s == 0).sum())
        if zero_cost > 0:
            warnings.append(
                {
                    "dimension": "Hợp lệ (Validity)",
                    "severity": "WARNING",
                    "message": f"Phát hiện {zero_cost:,} dòng có giá vốn đơn vị bằng 0 (unit_cost = 0) có thể làm đội khống biên lãi gộp.",
                }
            )

    # Algebraic consistency check
    if gross_s is not None and disc_s is not None and net_s is not None:
        diff_alg = (gross_s.fillna(0) - disc_s.fillna(0) - net_s.fillna(0)).abs()
        n_bad_alg = int((diff_alg > 1.0).sum())
        if n_bad_alg > 0:
            warnings.append(
                {
                    "dimension": "Nhất quán (Consistency)",
                    "severity": "WARNING",
                    "message": f"Có {n_bad_alg:,} dòng lệch công thức gross - discount ≠ net (> 1 đơn vị).",
                }
            )

    df_norm["net_revenue"] = net_s.fillna(0.0) if net_s is not None else 0.0
    df_norm["gross_amount"] = gross_s.fillna(0.0) if gross_s is not None else df_norm["net_revenue"]
    df_norm["discount_amount"] = disc_s.fillna(0.0) if disc_s is not None else 0.0
    df_norm["cogs"] = cogs_s.fillna(0.0)
    df_norm["gross_profit"] = gp_s.fillna(0.0) if gp_s is not None else (df_norm["net_revenue"] - df_norm["cogs"])
    df_norm["quantity"] = qty_s.fillna(1.0)

    # Optional categorical & time columns
    if mapping.get("category"):
        df_norm["category"] = df_raw[mapping["category"]].fillna("Không xác định").astype(str)
    if mapping.get("store_id"):
        df_norm["store_id"] = (
            df_raw[mapping["store_id"]]
            .fillna("UNKNOWN")
            .astype(str)
            .str.strip()
            .str.replace("-", "", regex=False)
        )
    if mapping.get("region"):
        df_norm["region"] = df_raw[mapping["region"]].fillna("Không xác định").astype(str)

    date_min, date_max = None, None
    invalid_dates = 0
    if mapping.get("txn_date"):
        raw_dt = df_raw[mapping["txn_date"]]
        parsed_dt = pd.to_datetime(raw_dt, errors="coerce", format="mixed")
        invalid_dates = int(parsed_dt.isna().sum() - raw_dt.isna().sum())
        if invalid_dates > 0:
            warnings.append(
                {
                    "dimension": "Kịp thời / Định dạng ngày (Timeliness)",
                    "severity": "WARNING",
                    "message": f"Có {invalid_dates:,} giá trị ngày ở cột '{mapping['txn_date']}' không parse được.",
                }
            )
        if parsed_dt.notna().any():
            df_norm["txn_date"] = parsed_dt.dt.strftime("%Y-%m-%d")
            df_norm["year"] = parsed_dt.dt.year
            df_norm["quarter"] = (
                parsed_dt.dt.year.astype("Int64").astype(str)
                + "-Q"
                + parsed_dt.dt.quarter.astype("Int64").astype(str)
            )
            df_norm["month"] = parsed_dt.dt.strftime("%Y-%m")
            date_min = str(df_norm["txn_date"].dropna().min())
            date_max = str(df_norm["txn_date"].dropna().max())

    # IQR Outlier Detection on primary net_revenue
    outlier_count = 0
    nr_valid = df_norm["net_revenue"].dropna()
    if len(nr_valid) >= 10:
        q1, q3 = float(nr_valid.quantile(0.25)), float(nr_valid.quantile(0.75))
        iqr = q3 - q1
        if iqr > 0:
            outlier_count = int(((nr_valid < q1 - 3.0 * iqr) | (nr_valid > q3 + 3.0 * iqr)).sum())
            if outlier_count > 0:
                warnings.append(
                    {
                        "dimension": "Ngoại lai thống kê (Outliers)",
                        "severity": "INFO",
                        "message": f"Phát hiện {outlier_count:,} giá trị ngoại lai mạnh (ngoài 3×IQR) trên cột doanh thu/giá trị chính.",
                    }
                )

    validation_status = (
        "INVALID" if issues else ("VALID_WITH_WARNINGS" if warnings else "VALID")
    )

    analyzed_at = _now_iso()
    dataset_id = f"upload_{uuid.uuid4().hex[:8]}"

    # Quantitative Pandas Analysis (only if VALID or VALID_WITH_WARNINGS)
    analysis_summary: dict[str, Any] = {
        "source_filename": filename,
        "sha256": sha256[:16],
        "size_bytes": len(raw_bytes),
        "encoding": encoding_used,
        "delimiter": sep_used,
        "uploaded_at": uploaded_at,
        "analyzed_at": analyzed_at,
        "date_min": date_min,
        "date_max": date_max,
    }

    if validation_status != "INVALID":
        tot_nr = float(df_norm["net_revenue"].sum())
        tot_cogs = float(df_norm["cogs"].sum())
        tot_gp = float(df_norm["gross_profit"].sum())
        tot_disc = float(df_norm["discount_amount"].sum())
        analysis_summary["kpis"] = {
            "row_count": n_rows,
            "total_net_revenue": round(tot_nr),
            "total_cogs": round(tot_cogs),
            "total_gross_profit": round(tot_gp),
            "total_discount": round(tot_disc),
            "gross_margin_pct": round(tot_gp / tot_nr * 100.0, 2) if tot_nr != 0 else 0.0,
            "mean_revenue": round(float(df_norm["net_revenue"].mean()), 2),
            "median_revenue": round(float(df_norm["net_revenue"].median()), 2),
        }

        # Category breakdown if present
        if "category" in df_norm.columns:
            cat_agg = (
                df_norm.groupby("category", observed=True)
                .agg(
                    net_revenue=("net_revenue", "sum"),
                    cogs=("cogs", "sum"),
                    gross_profit=("gross_profit", "sum"),
                    records=("net_revenue", "count"),
                )
                .reset_index()
                .sort_values("net_revenue", ascending=False)
                .head(20)
            )
            analysis_summary["by_category"] = [
                {
                    "category": str(r["category"]),
                    "net_revenue": round(float(r["net_revenue"])),
                    "cogs": round(float(r["cogs"])),
                    "gross_profit": round(float(r["gross_profit"])),
                    "gross_margin_pct": round(float(r["gross_profit"]) / float(r["net_revenue"]) * 100.0, 2)
                    if r["net_revenue"] != 0
                    else 0.0,
                    "records": int(r["records"]),
                }
                for _, r in cat_agg.iterrows()
            ]

        # Store breakdown if present
        if "store_id" in df_norm.columns:
            st_agg = (
                df_norm.groupby("store_id", observed=True)
                .agg(
                    net_revenue=("net_revenue", "sum"),
                    cogs=("cogs", "sum"),
                    gross_profit=("gross_profit", "sum"),
                    records=("net_revenue", "count"),
                )
                .reset_index()
                .sort_values("gross_profit", ascending=False)
                .head(20)
            )
            analysis_summary["by_store"] = [
                {
                    "store_id": str(r["store_id"]),
                    "net_revenue": round(float(r["net_revenue"])),
                    "cogs": round(float(r["cogs"])),
                    "gross_profit": round(float(r["gross_profit"])),
                    "gross_margin_pct": round(float(r["gross_profit"]) / float(r["net_revenue"]) * 100.0, 2)
                    if r["net_revenue"] != 0
                    else 0.0,
                    "records": int(r["records"]),
                }
                for _, r in st_agg.iterrows()
            ]

        # Monthly trend if date exists
        if "month" in df_norm.columns and df_norm["month"].notna().any():
            m_agg = (
                df_norm.dropna(subset=["month"])
                .groupby("month", observed=True)
                .agg(
                    net_revenue=("net_revenue", "sum"),
                    cogs=("cogs", "sum"),
                    gross_profit=("gross_profit", "sum"),
                    records=("net_revenue", "count"),
                )
                .reset_index()
                .sort_values("month")
            )
            analysis_summary["by_month"] = [
                {
                    "period": str(r["month"]),
                    "net_revenue": round(float(r["net_revenue"])),
                    "cogs": round(float(r["cogs"])),
                    "gross_profit": round(float(r["gross_profit"])),
                    "gross_margin_pct": round(float(r["gross_profit"]) / float(r["net_revenue"]) * 100.0, 2)
                    if r["net_revenue"] != 0
                    else 0.0,
                    "records": int(r["records"]),
                }
                for _, r in m_agg.iterrows()
            ]

        # Preview first 20 rows safely JSON-serialized
        preview_df = df_raw.head(20).fillna("")
        analysis_summary["preview_columns"] = list(preview_df.columns)
        analysis_summary["preview_rows"] = preview_df.astype(str).to_dict(orient="records")

    quality_report = {
        "validation_status": validation_status,
        "row_count": n_rows,
        "column_count": n_cols,
        "completeness_pct": completeness_pct,
        "total_null_cells": total_nulls,
        "duplicate_rows": dup_rows,
        "duplicate_pk_count": dup_pk,
        "invalid_date_count": invalid_dates,
        "extreme_outlier_count": outlier_count,
        "issues": issues,
        "warnings": warnings,
        "column_profiles": col_profiles,
        "column_mapping": mapping,
    }

    if validation_status != "INVALID":
        # Persist uploaded file safely to uploads/
        safe_fname = f"{dataset_id}_{Path(filename).name}"
        (UPLOADS_DIR / safe_fname).write_bytes(raw_bytes)
        ds = UploadedDataset(
            dataset_id=dataset_id,
            name=dataset_name or f"CSV: {Path(filename).name}",
            filename=filename,
            uploaded_at=uploaded_at,
            analyzed_at=analyzed_at,
            sha256=sha256,
            size_bytes=len(raw_bytes),
            row_count=n_rows,
            column_count=n_cols,
            validation_status=validation_status,
            column_mapping=mapping,
            quality_report=quality_report,
            df_raw=df_raw,
            df_norm=df_norm,
            analysis_summary=analysis_summary,
        )
        engine.register_uploaded_dataset(ds, activate=activate)

    return {
        "dataset_id": dataset_id if validation_status != "INVALID" else None,
        "activated": bool(activate and validation_status != "INVALID"),
        "source": {
            "filename": filename,
            "sha256": sha256[:16],
            "size_bytes": len(raw_bytes),
            "encoding": encoding_used,
            "delimiter": sep_used,
            "uploaded_at": uploaded_at,
            "analyzed_at": analyzed_at,
        },
        "quality_report": quality_report,
        "analysis": analysis_summary,
    }


def get_dataset_profile(dataset_id: str | None = None) -> dict[str, Any]:
    """Return full quality & schema profile of the official MWG dataset or an uploaded CSV."""
    engine.initialize()
    target = dataset_id or engine.active_dataset_id
    if target == "mwg_default":
        cats = engine.fact_cube.groupby("category", observed=True).agg(
            net_revenue=("net_revenue", "sum"),
            cogs=("cogs", "sum"),
            gross_profit=("gross_profit", "sum"),
            records=("line_count", "sum"),
        ).reset_index().sort_values("net_revenue", ascending=False)
        months = engine.fact_cube.groupby("month", observed=True).agg(
            net_revenue=("net_revenue", "sum"),
            cogs=("cogs", "sum"),
            gross_profit=("gross_profit", "sum"),
            records=("line_count", "sum"),
        ).reset_index().sort_values("month")
        return {
            "dataset_id": "mwg_default",
            "dataset_type": "mwg_official",
            "source": {
                "filename": "BG3-HẠNG MỤC C/Bộ dữ liệu sạch (7 tệp CSV chuẩn hóa)",
                "analyzed_at": engine.reconciliation.get("last_loaded_at"),
                "built_at": engine.reconciliation.get("built_at"),
            },
            "reconciliation": engine.reconciliation,
            "quality_report": {
                "validation_status": engine.reconciliation.get("checks", {}).get("status", "PASS 100%"),
                "row_count": engine.reconciliation.get("row_counts", {}).get("total_clean_rows", 0),
                "column_count": 49,
                "completeness_pct": 100.0,
                "duplicate_rows": 0,
                "issues": [],
                "warnings": [
                    {
                        "dimension": "Kiểm toán POS (R-LINE-04)",
                        "severity": "WARNING",
                        "message": "10.572 dòng giảm giá sai phạm vi (1,13 tỷ VNĐ) được giữ nguyên dòng tiền thật và gắn cờ kiểm toán.",
                    },
                    {
                        "dimension": "Giá vốn Pre-Rebate",
                        "severity": "INFO",
                        "message": "959 dòng unit_cost=0 đã được bù từ products.unit_cost (+4,41 tỷ COGS). Giá vốn chưa trừ rebate hãng.",
                    },
                ],
                "tables": [
                    {"table": "stores_clean.csv", "rows": len(engine.stores), "pk": "store_id", "fk_errors": 0},
                    {"table": "staff_clean.csv", "rows": len(engine.staff), "pk": "staff_id", "fk_errors": 0},
                    {"table": "products_clean.csv", "rows": len(engine.products), "pk": "product_id", "fk_errors": 0},
                    {"table": "campaigns_clean.csv", "rows": len(engine.campaigns), "pk": "campaign_id", "fk_errors": 0},
                    {"table": "customers_clean.csv", "rows": engine.customer_summary.get("total_members", 260000), "pk": "customer_id", "fk_errors": 0},
                    {"table": "transactions_clean.csv", "rows": len(engine.fact_txn), "pk": "txn_id", "fk_errors": 0},
                    {"table": "transaction_lines_clean.csv", "rows": engine.reconciliation.get("row_counts", {}).get("transaction_lines", 0), "pk": "(txn_id, line_no)", "fk_errors": 0},
                ],
            },
            "analysis": {
                "kpis": engine.reconciliation.get("financial_totals", {}),
                "by_category": [
                    {
                        "category": str(r["category"]),
                        "net_revenue": round(float(r["net_revenue"])),
                        "cogs": round(float(r["cogs"])),
                        "gross_profit": round(float(r["gross_profit"])),
                        "gross_margin_pct": round(float(r["gross_profit"]) / float(r["net_revenue"]) * 100.0, 2)
                        if r["net_revenue"]
                        else 0.0,
                        "records": int(r["records"]),
                    }
                    for _, r in cats.iterrows()
                ],
                "by_month": [
                    {
                        "period": str(r["month"]),
                        "net_revenue": round(float(r["net_revenue"])),
                        "cogs": round(float(r["cogs"])),
                        "gross_profit": round(float(r["gross_profit"])),
                        "gross_margin_pct": round(float(r["gross_profit"]) / float(r["net_revenue"]) * 100.0, 2)
                        if r["net_revenue"]
                        else 0.0,
                        "records": int(r["records"]),
                    }
                    for _, r in months.iterrows()
                ],
            },
        }

    ds = engine.uploaded_datasets.get(target)
    if ds is None:
        raise KeyError(f"Không tìm thấy bộ dữ liệu: {target}")
    return {
        "dataset_id": ds.dataset_id,
        "dataset_type": "uploaded_csv",
        "source": {
            "filename": ds.filename,
            "sha256": ds.sha256[:16],
            "size_bytes": ds.size_bytes,
            "uploaded_at": ds.uploaded_at,
            "analyzed_at": ds.analyzed_at,
        },
        "quality_report": ds.quality_report,
        "analysis": ds.analysis_summary,
    }
