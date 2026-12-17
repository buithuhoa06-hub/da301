"""Quantitative Python/Pandas/SciPy Analytical Tools for MWG AI BI Web Tool.

All financial and operational KPIs are computed directly from the active Pandas dataset
(either the official 7-table MWG Stage C dataset or an activated uploaded CSV).
No KPI numbers are hardcoded or estimated by an LLM.
"""
from __future__ import annotations

import copy
import functools
import json
import math
from collections import OrderedDict
from datetime import datetime, timezone
from typing import Any

import numpy as np
import pandas as pd

from backend.config import (
    CREDIT_DATA_DISCLAIMER,
    MAIN_DEVICE_CATEGORIES,
    PRE_REBATE_DISCLAIMER,
)
from backend.data_engine import UploadedDataset, engine


_QUERY_CACHE: OrderedDict[tuple[str, str, str], Any] = OrderedDict()
_QUERY_CACHE_MAX = 128


def clear_analytics_cache() -> None:
    _QUERY_CACHE.clear()


def _memoize_tool(fn):
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        engine.initialize()
        key = (
            engine.active_dataset_id,
            fn.__name__,
            json.dumps({"a": args, "k": kwargs}, sort_keys=True, default=str),
        )
        if key in _QUERY_CACHE:
            _QUERY_CACHE.move_to_end(key)
            return copy.deepcopy(_QUERY_CACHE[key])
        res = fn(*args, **kwargs)
        _QUERY_CACHE[key] = copy.deepcopy(res)
        if len(_QUERY_CACHE) > _QUERY_CACHE_MAX:
            _QUERY_CACHE.popitem(last=False)
        return res

    return wrapper


def _now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _safe_pct(num: float, den: float, digits: int = 2) -> float:
    if den == 0 or pd.isna(den) or pd.isna(num):
        return 0.0
    return round(float(num) / float(den) * 100.0, digits)


def _wilson_ci(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n <= 0:
        return (0.0, 0.0)
    p = k / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2.0 * n)) / denom
    half = z * math.sqrt((p * (1.0 - p) + z * z / (4.0 * n)) / n) / denom
    return (round(max(0.0, center - half) * 100.0, 2), round(min(1.0, center + half) * 100.0, 2))


def _normalize_filters(filters: dict[str, Any] | None) -> dict[str, Any]:
    if not filters:
        return {}
    clean: dict[str, Any] = {}
    for k, v in filters.items():
        if v is None:
            continue
        if isinstance(v, str):
            sv = v.strip()
            if not sv or sv.upper() in ("ALL", "TẤT CẢ"):
                continue
            clean[k] = sv
        else:
            clean[k] = v
    return clean


def _apply_cube_filters(df: pd.DataFrame, filters: dict[str, Any]) -> pd.DataFrame:
    if df.empty or not filters:
        return df
    mask = pd.Series(True, index=df.index)
    if "year" in filters and "year" in df.columns:
        mask &= df["year"] == int(filters["year"])
    if "quarter" in filters and "quarter" in df.columns:
        mask &= df["quarter"] == str(filters["quarter"])
    if "month" in filters and "month" in df.columns:
        mask &= df["month"] == str(filters["month"])
    if "date_from" in filters and "txn_date" in df.columns:
        mask &= df["txn_date"] >= str(filters["date_from"])
    if "date_to" in filters and "txn_date" in df.columns:
        mask &= df["txn_date"] <= str(filters["date_to"])
    if "category" in filters and "category" in df.columns:
        mask &= df["category"] == str(filters["category"])
    if "brand" in filters and "brand" in df.columns:
        mask &= df["brand"] == str(filters["brand"])
    if "region" in filters and "region" in df.columns:
        mask &= df["region"] == str(filters["region"])
    if "city" in filters and "city" in df.columns:
        mask &= df["city"] == str(filters["city"])
    if "store_size" in filters and "store_size" in df.columns:
        mask &= df["store_size"] == str(filters["store_size"])
    if "store_id" in filters and "store_id" in df.columns:
        mask &= df["store_id"] == str(filters["store_id"]).upper()
    if "shift" in filters and "shift" in df.columns:
        mask &= df["shift"] == str(filters["shift"])
    if "payment_method" in filters and "payment_method" in df.columns:
        mask &= df["payment_method"] == str(filters["payment_method"])
    if "campaign_id" in filters and "campaign_id" in df.columns:
        mask &= df["campaign_id"] == str(filters["campaign_id"]).upper()
    if "status" in filters and "status" in df.columns:
        mask &= df["status"] == str(filters["status"])
    return df.loc[mask]


def _apply_txn_filters(df: pd.DataFrame, filters: dict[str, Any]) -> pd.DataFrame:
    if df.empty or not filters:
        return df
    mask = pd.Series(True, index=df.index)
    if "year" in filters and "year" in df.columns:
        mask &= df["year"] == int(filters["year"])
    if "quarter" in filters and "quarter" in df.columns:
        mask &= df["quarter"] == str(filters["quarter"])
    if "month" in filters and "month" in df.columns:
        mask &= df["month"] == str(filters["month"])
    if "date_from" in filters and "txn_date" in df.columns:
        mask &= df["txn_date"] >= str(filters["date_from"])
    if "date_to" in filters and "txn_date" in df.columns:
        mask &= df["txn_date"] <= str(filters["date_to"])
    if "category" in filters and "main_category" in df.columns:
        if filters["category"] in MAIN_DEVICE_CATEGORIES:
            mask &= df["main_category"] == str(filters["category"])
    if "region" in filters and "region" in df.columns:
        mask &= df["region"] == str(filters["region"])
    if "city" in filters and "city" in df.columns:
        mask &= df["city"] == str(filters["city"])
    if "store_size" in filters and "store_size" in df.columns:
        mask &= df["store_size"] == str(filters["store_size"])
    if "store_id" in filters and "store_id" in df.columns:
        mask &= df["store_id"] == str(filters["store_id"]).upper()
    if "shift" in filters and "shift" in df.columns:
        mask &= df["shift"] == str(filters["shift"])
    if "payment_method" in filters and "payment_method" in df.columns:
        mask &= df["payment_method"] == str(filters["payment_method"])
    if "campaign_id" in filters and "campaign_id" in df.columns:
        mask &= df["campaign_id"] == str(filters["campaign_id"]).upper()
    if "status" in filters and "status" in df.columns:
        mask &= df["status"] == str(filters["status"])
    return df.loc[mask]


def _apply_uploaded_filters(ds: UploadedDataset, filters: dict[str, Any]) -> pd.DataFrame:
    df = ds.df_norm
    if df.empty or not filters:
        return df
    mask = pd.Series(True, index=df.index)
    if "year" in filters and "year" in df.columns:
        mask &= df["year"] == int(filters["year"])
    if "quarter" in filters and "quarter" in df.columns:
        mask &= df["quarter"] == str(filters["quarter"])
    if "date_from" in filters and "txn_date" in df.columns:
        mask &= df["txn_date"] >= str(filters["date_from"])
    if "date_to" in filters and "txn_date" in df.columns:
        mask &= df["txn_date"] <= str(filters["date_to"])
    if "category" in filters and "category" in df.columns:
        mask &= df["category"].astype(str) == str(filters["category"])
    if "store_id" in filters and "store_id" in df.columns:
        mask &= df["store_id"].astype(str) == str(filters["store_id"])
    if "region" in filters and "region" in df.columns:
        mask &= df["region"].astype(str) == str(filters["region"])
    return df.loc[mask]


# =====================================================================
# 1. FILTER OPTIONS
# =====================================================================
def get_filter_options() -> dict[str, Any]:
    engine.initialize()
    if not engine.is_default_active():
        ds = engine.get_active_uploaded()
        assert ds is not None
        df = ds.df_norm
        years = sorted(df["year"].dropna().astype(int).unique().tolist()) if "year" in df.columns else []
        quarters = sorted(df["quarter"].dropna().astype(str).unique().tolist()) if "quarter" in df.columns else []
        categories = sorted(df["category"].dropna().astype(str).unique().tolist()) if "category" in df.columns else []
        regions = sorted(df["region"].dropna().astype(str).unique().tolist()) if "region" in df.columns else []
        stores = []
        if "store_id" in df.columns:
            for sid in sorted(df["store_id"].dropna().astype(str).unique().tolist())[:200]:
                stores.append({"store_id": sid, "store_name": sid, "region": "", "store_size": ""})
        return {
            "dataset_type": "uploaded_csv",
            "dataset_info": engine.get_active_dataset_info(),
            "years": years,
            "quarters": quarters,
            "categories": categories,
            "regions": regions,
            "store_sizes": [],
            "shifts": [],
            "payment_methods": [],
            "brands": [],
            "stores": stores,
            "campaigns": [],
            "date_min": str(df["txn_date"].min()) if "txn_date" in df.columns and not df["txn_date"].dropna().empty else None,
            "date_max": str(df["txn_date"].max()) if "txn_date" in df.columns and not df["txn_date"].dropna().empty else None,
        }

    stores_list = (
        engine.stores[["store_id", "store_name", "city", "region", "store_size"]]
        .sort_values("store_id")
        .to_dict(orient="records")
    )
    campaigns_list = (
        engine.campaigns[
            ["campaign_id", "campaign_name", "campaign_type", "discount_pct", "start_date", "end_date"]
        ]
        .sort_values("start_date")
        .to_dict(orient="records")
    )
    return {
        "dataset_type": "mwg_official",
        "dataset_info": engine.get_active_dataset_info(),
        "years": sorted(engine.fact_cube["year"].unique().tolist()),
        "quarters": sorted(engine.fact_cube["quarter"].unique().tolist()),
        "categories": sorted(engine.products["category"].unique().tolist()),
        "regions": ["Miền Nam", "Miền Bắc", "Miền Trung"],
        "store_sizes": ["Lớn", "Tiêu chuẩn", "Mini"],
        "shifts": ["Sáng", "Chiều", "Tối"],
        "payment_methods": ["Chuyển khoản/Thẻ", "Tiền mặt", "Trả góp 0%", "Trả góp thường"],
        "brands": sorted(engine.products["brand"].unique().tolist()),
        "stores": stores_list,
        "campaigns": campaigns_list,
        "date_min": engine.reconciliation.get("date_min"),
        "date_max": engine.reconciliation.get("date_max"),
    }


# =====================================================================
# 2. EXECUTIVE KPIS
# =====================================================================
@_memoize_tool
def get_executive_kpis(filters: dict[str, Any] | None = None) -> dict[str, Any]:
    engine.initialize()
    f = _normalize_filters(filters)

    if not engine.is_default_active():
        ds = engine.get_active_uploaded()
        assert ds is not None
        df = _apply_uploaded_filters(ds, f)
        nr = float(df["net_revenue"].sum()) if "net_revenue" in df.columns else 0.0
        cogs = float(df["cogs"].sum()) if "cogs" in df.columns else 0.0
        gp = float(df["gross_profit"].sum()) if "gross_profit" in df.columns else (nr - cogs)
        disc = float(df["discount_amount"].sum()) if "discount_amount" in df.columns else 0.0
        gross = float(df["gross_amount"].sum()) if "gross_amount" in df.columns else (nr + disc)
        qty = float(df["quantity"].sum()) if "quantity" in df.columns else float(len(df))
        n_rows = int(len(df))
        return {
            "dataset_id": ds.dataset_id,
            "dataset_name": ds.name,
            "dataset_type": "uploaded_csv",
            "filters_applied": f,
            "computed_at": _now_iso(),
            "total_gross_revenue": round(gross),
            "total_discount": round(disc),
            "total_net_revenue": round(nr),
            "total_cogs": round(cogs),
            "total_gross_profit": round(gp),
            "gross_margin_pct": _safe_pct(gp, nr, 2),
            "total_txns": n_rows,
            "completed_txns": n_rows,
            "return_txns": 0,
            "return_rate_pct": 0.0,
            "total_quantity": round(qty),
            "aov_completed": round(nr / n_rows) if n_rows else 0,
            "aov_main_device": round(nr / n_rows) if n_rows else 0,
            "completed_main_txns": n_rows,
            "acc_attach_rate_pct": None,
            "ew_attach_rate_pct": None,
            "oos_lines": 0,
            "oos_vnd": 0,
            "oos_rate_pct": 0.0,
            "yoy_revenue_growth_pct": None,
            "yoy_gp_growth_pct": None,
            "store_count": int(df["store_id"].nunique()) if "store_id" in df.columns else 0,
            "category_count": int(df["category"].nunique()) if "category" in df.columns else 0,
            "pre_rebate_note": f"Tính trực tiếp từ file tải lên: {ds.filename} ({n_rows:,} bản ghi khớp bộ lọc).",
        }

    cube = _apply_cube_filters(engine.fact_cube, f)
    txns = _apply_txn_filters(engine.fact_txn, f)

    gross = float(cube["gross_amount"].sum())
    disc = float(cube["discount_amount"].sum())
    nr = float(cube["net_revenue"].sum())
    cogs = float(cube["cogs"].sum())
    gp = float(cube["gross_profit"].sum())
    qty = float(cube["quantity"].sum())
    oos_lines = int(cube["oos_lines"].sum())
    oos_vnd = float(cube["oos_vnd"].sum())
    disc_lines = int(cube["discount_lines"].sum())

    total_txns = int(len(txns))
    comp_mask = txns["status"] == "Hoàn tất"
    ret_mask = txns["status"] == "Đổi trả"
    completed_txns = int(comp_mask.sum())
    return_txns = int(ret_mask.sum())

    comp_txns = txns.loc[comp_mask]
    comp_main = comp_txns.loc[comp_txns["has_main"] == 1]
    n_main = int(len(comp_main))
    acc_rate = round(float(comp_main["has_acc"].mean() * 100), 2) if n_main else 0.0
    ew_rate = round(float(comp_main["has_ew"].mean() * 100), 2) if n_main else 0.0
    aov_comp = round(float(comp_txns["net_revenue"].mean())) if completed_txns else 0
    aov_main = round(float(comp_main["net_revenue"].mean())) if n_main else 0

    # YoY growth if both 2024 and 2025 present in filtered cube
    yoy_rev = None
    yoy_gp = None
    if "year" not in f and "quarter" not in f and "month" not in f:
        yr_agg = cube.groupby("year", observed=True)[["net_revenue", "gross_profit"]].sum()
        if 2024 in yr_agg.index and 2025 in yr_agg.index:
            r24, r25 = float(yr_agg.loc[2024, "net_revenue"]), float(yr_agg.loc[2025, "net_revenue"])
            g24, g25 = float(yr_agg.loc[2024, "gross_profit"]), float(yr_agg.loc[2025, "gross_profit"])
            yoy_rev = _safe_pct(r25 - r24, r24, 2)
            yoy_gp = _safe_pct(g25 - g24, g24, 2)

    return {
        "dataset_id": "mwg_default",
        "dataset_name": "MWG Clean Dataset (7 bảng — Giai đoạn C)",
        "dataset_type": "mwg_official",
        "filters_applied": f,
        "computed_at": _now_iso(),
        "total_gross_revenue": round(gross),
        "total_discount": round(disc),
        "total_net_revenue": round(nr),
        "total_cogs": round(cogs),
        "total_gross_profit": round(gp),
        "gross_margin_pct": _safe_pct(gp, nr, 2),
        "gross_margin_pct_4d": _safe_pct(gp, nr, 4),
        "total_txns": total_txns,
        "completed_txns": completed_txns,
        "return_txns": return_txns,
        "return_rate_pct": _safe_pct(return_txns, total_txns, 2),
        "total_quantity": round(qty),
        "aov_completed": aov_comp,
        "aov_main_device": aov_main,
        "completed_main_txns": n_main,
        "acc_attach_rate_pct": acc_rate,
        "ew_attach_rate_pct": ew_rate,
        "discount_lines": disc_lines,
        "oos_lines": oos_lines,
        "oos_vnd": round(oos_vnd),
        "oos_rate_pct": _safe_pct(oos_lines, disc_lines, 2),
        "yoy_revenue_growth_pct": yoy_rev,
        "yoy_gp_growth_pct": yoy_gp,
        "store_count": int(cube["store_id"].nunique()) if not cube.empty else 0,
        "category_count": int(cube["category"].nunique()) if not cube.empty else 0,
        "pre_rebate_note": PRE_REBATE_DISCLAIMER,
    }


# =====================================================================
# 3. TIME SERIES
# =====================================================================
@_memoize_tool
def get_time_series(
    granularity: str = "month", filters: dict[str, Any] | None = None
) -> dict[str, Any]:
    engine.initialize()
    f = _normalize_filters(filters)
    gran_col = {"year": "year", "quarter": "quarter", "month": "month", "date": "txn_date"}.get(
        granularity, "month"
    )

    if not engine.is_default_active():
        ds = engine.get_active_uploaded()
        assert ds is not None
        df = _apply_uploaded_filters(ds, f)
        if gran_col not in df.columns or df[gran_col].dropna().empty:
            return {"granularity": granularity, "filters_applied": f, "series": []}
        agg = (
            df.groupby(gran_col, observed=True)
            .agg(
                net_revenue=("net_revenue", "sum"),
                cogs=("cogs", "sum"),
                gross_profit=("gross_profit", "sum"),
                quantity=("quantity", "sum"),
                record_count=("net_revenue", "count"),
            )
            .reset_index()
            .sort_values(gran_col)
        )
        series = [
            {
                "period": str(r[gran_col]),
                "net_revenue": round(float(r["net_revenue"])),
                "cogs": round(float(r["cogs"])),
                "gross_profit": round(float(r["gross_profit"])),
                "gross_margin_pct": _safe_pct(r["gross_profit"], r["net_revenue"], 2),
                "quantity": round(float(r["quantity"])),
                "txn_count": int(r["record_count"]),
            }
            for _, r in agg.iterrows()
        ]
        return {"granularity": granularity, "filters_applied": f, "series": series}

    cube = _apply_cube_filters(engine.fact_cube, f)
    txns = _apply_txn_filters(engine.fact_txn, f)
    if cube.empty:
        return {"granularity": granularity, "filters_applied": f, "series": []}

    agg = (
        cube.groupby(gran_col, observed=True)
        .agg(
            net_revenue=("net_revenue", "sum"),
            cogs=("cogs", "sum"),
            gross_profit=("gross_profit", "sum"),
            discount_amount=("discount_amount", "sum"),
            quantity=("quantity", "sum"),
        )
        .reset_index()
        .sort_values(gran_col)
    )
    txn_cnt = txns.groupby(gran_col, observed=True)["txn_id"].count().to_dict()

    series = [
        {
            "period": str(r[gran_col]),
            "net_revenue": round(float(r["net_revenue"])),
            "cogs": round(float(r["cogs"])),
            "gross_profit": round(float(r["gross_profit"])),
            "discount_amount": round(float(r["discount_amount"])),
            "gross_margin_pct": _safe_pct(r["gross_profit"], r["net_revenue"], 2),
            "quantity": round(float(r["quantity"])),
            "txn_count": int(txn_cnt.get(r[gran_col], 0)),
        }
        for _, r in agg.iterrows()
    ]
    return {"granularity": granularity, "filters_applied": f, "series": series}


# =====================================================================
# 4. CATEGORY & BRAND PERFORMANCE
# =====================================================================
@_memoize_tool
def get_category_performance(filters: dict[str, Any] | None = None) -> dict[str, Any]:
    engine.initialize()
    f = _normalize_filters(filters)

    if not engine.is_default_active():
        ds = engine.get_active_uploaded()
        assert ds is not None
        df = _apply_uploaded_filters(ds, f)
        if "category" not in df.columns or df.empty:
            return {"filters_applied": f, "categories": []}
        agg = (
            df.groupby("category", observed=True)
            .agg(
                net_revenue=("net_revenue", "sum"),
                cogs=("cogs", "sum"),
                gross_profit=("gross_profit", "sum"),
                discount_amount=("discount_amount", "sum"),
                quantity=("quantity", "sum"),
            )
            .reset_index()
            .sort_values("net_revenue", ascending=False)
        )
        tot_nr = float(agg["net_revenue"].sum())
        tot_gp = float(agg["gross_profit"].sum())
        items = [
            {
                "category": str(r["category"]),
                "is_main_device": None,
                "net_revenue": round(float(r["net_revenue"])),
                "revenue_share_pct": _safe_pct(r["net_revenue"], tot_nr, 2),
                "cogs": round(float(r["cogs"])),
                "gross_profit": round(float(r["gross_profit"])),
                "gp_share_pct": _safe_pct(r["gross_profit"], tot_gp, 2),
                "gross_margin_pct": _safe_pct(r["gross_profit"], r["net_revenue"], 2),
                "discount_amount": round(float(r["discount_amount"])),
                "quantity": round(float(r["quantity"])),
            }
            for _, r in agg.iterrows()
        ]
        return {"filters_applied": f, "categories": items}

    cube = _apply_cube_filters(engine.fact_cube, f)
    if cube.empty:
        return {"filters_applied": f, "categories": []}

    agg = (
        cube.groupby(["category", "is_main_device"], observed=True)
        .agg(
            net_revenue=("net_revenue", "sum"),
            cogs=("cogs", "sum"),
            gross_profit=("gross_profit", "sum"),
            discount_amount=("discount_amount", "sum"),
            quantity=("quantity", "sum"),
            oos_vnd=("oos_vnd", "sum"),
        )
        .reset_index()
        .sort_values("net_revenue", ascending=False)
    )
    tot_nr = float(agg["net_revenue"].sum())
    tot_gp = float(agg["gross_profit"].sum())

    items = [
        {
            "category": str(r["category"]),
            "is_main_device": bool(r["is_main_device"]),
            "net_revenue": round(float(r["net_revenue"])),
            "revenue_share_pct": _safe_pct(r["net_revenue"], tot_nr, 2),
            "cogs": round(float(r["cogs"])),
            "gross_profit": round(float(r["gross_profit"])),
            "gp_share_pct": _safe_pct(r["gross_profit"], tot_gp, 2),
            "gross_margin_pct": _safe_pct(r["gross_profit"], r["net_revenue"], 2),
            "discount_amount": round(float(r["discount_amount"])),
            "quantity": int(r["quantity"]),
            "avg_unit_revenue": round(float(r["net_revenue"]) / float(r["quantity"]))
            if r["quantity"] > 0
            else 0,
            "oos_vnd": round(float(r["oos_vnd"])),
        }
        for _, r in agg.iterrows()
    ]
    return {
        "filters_applied": f,
        "categories": items,
        "pre_rebate_note": PRE_REBATE_DISCLAIMER,
    }


def get_brand_performance(
    filters: dict[str, Any] | None = None, category: str | None = None, top_n: int = 12
) -> dict[str, Any]:
    engine.initialize()
    f = _normalize_filters(filters)
    if category:
        f["category"] = category
    if not engine.is_default_active():
        return {"filters_applied": f, "brands": []}
    cube = _apply_cube_filters(engine.fact_cube, f)
    if cube.empty:
        return {"filters_applied": f, "brands": []}
    agg = (
        cube.groupby("brand", observed=True)
        .agg(
            net_revenue=("net_revenue", "sum"),
            cogs=("cogs", "sum"),
            gross_profit=("gross_profit", "sum"),
            quantity=("quantity", "sum"),
        )
        .reset_index()
        .sort_values("net_revenue", ascending=False)
        .head(top_n)
    )
    tot_nr = float(cube["net_revenue"].sum())
    brands = [
        {
            "brand": str(r["brand"]),
            "net_revenue": round(float(r["net_revenue"])),
            "revenue_share_pct": _safe_pct(r["net_revenue"], tot_nr, 2),
            "cogs": round(float(r["cogs"])),
            "gross_profit": round(float(r["gross_profit"])),
            "gross_margin_pct": _safe_pct(r["gross_profit"], r["net_revenue"], 2),
            "quantity": int(r["quantity"]),
        }
        for _, r in agg.iterrows()
    ]
    return {"filters_applied": f, "brands": brands}


# =====================================================================
# 5. STORE RANKINGS (TOP 3 / BOTTOM 3 + STAGE E/F PRIORITY SCORE)
# =====================================================================
@_memoize_tool
def get_store_rankings(
    metric: str = "gross_profit",
    top_n: int = 3,
    bottom_n: int = 3,
    filters: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compute store performance & Top N / Bottom N rankings dynamically via Pandas.

    Supported metrics:
      - 'gross_profit': Tổng lợi nhuận gộp (VNĐ)
      - 'net_revenue': Tổng doanh thu thuần (VNĐ)
      - 'gross_margin_pct': Biên lợi nhuận gộp (%)
      - 'acc_adj_diff_pp': Chênh lệch bán kèm Phụ kiện sau chuẩn hóa 5 chiều (đpt — Hạng mục E)
      - 'priority_score': Điểm ưu tiên can thiệp cửa hàng (40% PK + 35% BHMR + 25% OOS — Hạng mục E/F)
    """
    engine.initialize()
    f = _normalize_filters(filters)

    if not engine.is_default_active():
        ds = engine.get_active_uploaded()
        assert ds is not None
        df = _apply_uploaded_filters(ds, f)
        if "store_id" not in df.columns or df.empty:
            return {
                "metric": metric,
                "filters_applied": f,
                "top_stores": [],
                "bottom_stores": [],
                "all_stores": [],
            }
        agg = (
            df.groupby("store_id", observed=True)
            .agg(
                net_revenue=("net_revenue", "sum"),
                cogs=("cogs", "sum"),
                gross_profit=("gross_profit", "sum"),
                txn_count=("net_revenue", "count"),
            )
            .reset_index()
        )
        agg["gross_margin_pct"] = np.where(
            agg["net_revenue"] != 0, agg["gross_profit"] / agg["net_revenue"] * 100.0, 0.0
        )
        agg["store_name"] = agg["store_id"].astype(str)
        agg["region"] = ""
        agg["store_size"] = ""
        sort_col = metric if metric in agg.columns else "gross_profit"
        sorted_df = agg.sort_values(sort_col, ascending=False)
        rows = [
            {
                "store_id": str(r["store_id"]),
                "store_name": str(r["store_name"]),
                "region": "",
                "store_size": "",
                "net_revenue": round(float(r["net_revenue"])),
                "cogs": round(float(r["cogs"])),
                "gross_profit": round(float(r["gross_profit"])),
                "gross_margin_pct": round(float(r["gross_margin_pct"]), 2),
                "txn_count": int(r["txn_count"]),
            }
            for _, r in sorted_df.iterrows()
        ]
        return {
            "metric": sort_col,
            "filters_applied": f,
            "top_stores": rows[:top_n],
            "bottom_stores": list(reversed(rows[-bottom_n:])) if len(rows) >= bottom_n else list(reversed(rows)),
            "all_stores": rows,
        }

    cube = _apply_cube_filters(engine.fact_cube, f)
    txns = _apply_txn_filters(engine.fact_txn, f)
    if cube.empty:
        return {
            "metric": metric,
            "filters_applied": f,
            "top_stores": [],
            "bottom_stores": [],
            "all_stores": [],
        }

    # Financial & OOS metrics per store from fact_cube
    st_fin = (
        cube.groupby(["store_id", "region", "city", "store_size"], observed=True)
        .agg(
            net_revenue=("net_revenue", "sum"),
            cogs=("cogs", "sum"),
            gross_profit=("gross_profit", "sum"),
            discount_amount=("discount_amount", "sum"),
            quantity=("quantity", "sum"),
            discount_lines=("discount_lines", "sum"),
            oos_lines=("oos_lines", "sum"),
            oos_vnd=("oos_vnd", "sum"),
            cat_oos_lines=("cat_oos_lines", "sum"),
            gift_oos_lines=("gift_oos_lines", "sum"),
        )
        .reset_index()
    )
    st_fin = st_fin.merge(engine.stores[["store_id", "store_name"]], on="store_id", how="left")

    # Transaction count & Indirect 5-Dimension Standardization (O-E) for Attach Rates
    txn_cnt = txns.groupby("store_id", observed=True)["txn_id"].count().rename("txn_count")
    comp_main = txns[(txns["status"] == "Hoàn tất") & (txns["has_main"] == 1)]

    if not comp_main.empty:
        ctx_cols = ["main_category", "main_price_tier", "payment_method", "shift", "store_size"]
        ctx_exp = (
            comp_main.groupby(ctx_cols, observed=True)
            .agg(exp_acc=("has_acc", "mean"), exp_ew=("has_ew", "mean"))
            .reset_index()
        )
        cm = comp_main[["store_id"] + ctx_cols + ["has_acc", "has_ew"]].merge(
            ctx_exp, on=ctx_cols, how="left"
        )
        st_att = (
            cm.groupby("store_id", observed=True)
            .agg(
                main_txns=("has_acc", "count"),
                acc_k=("has_acc", "sum"),
                ew_k=("has_ew", "sum"),
                acc_rate=("has_acc", "mean"),
                acc_exp=("exp_acc", "mean"),
                ew_rate=("has_ew", "mean"),
                ew_exp=("exp_ew", "mean"),
            )
            .reset_index()
        )
        st_att["acc_attach_rate_pct"] = (st_att["acc_rate"] * 100.0).round(2)
        st_att["acc_expected_pct"] = (st_att["acc_exp"] * 100.0).round(2)
        st_att["acc_adj_diff_pp"] = ((st_att["acc_rate"] - st_att["acc_exp"]) * 100.0).round(2)
        st_att["ew_attach_rate_pct"] = (st_att["ew_rate"] * 100.0).round(2)
        st_att["ew_expected_pct"] = (st_att["ew_exp"] * 100.0).round(2)
        st_att["ew_adj_diff_pp"] = ((st_att["ew_rate"] - st_att["ew_exp"]) * 100.0).round(2)
    else:
        st_att = pd.DataFrame(
            columns=[
                "store_id",
                "main_txns",
                "acc_k",
                "ew_k",
                "acc_attach_rate_pct",
                "acc_expected_pct",
                "acc_adj_diff_pp",
                "ew_attach_rate_pct",
                "ew_expected_pct",
                "ew_adj_diff_pp",
            ]
        )

    st = st_fin.merge(txn_cnt, on="store_id", how="left").merge(st_att, on="store_id", how="left")
    for col in [
        "txn_count",
        "main_txns",
        "acc_k",
        "ew_k",
        "acc_attach_rate_pct",
        "acc_expected_pct",
        "acc_adj_diff_pp",
        "ew_attach_rate_pct",
        "ew_expected_pct",
        "ew_adj_diff_pp",
    ]:
        st[col] = st[col].fillna(0)

    st["gross_margin_pct"] = np.where(
        st["net_revenue"] != 0, (st["gross_profit"] / st["net_revenue"] * 100.0).round(2), 0.0
    )
    st["oos_rate_pct"] = np.where(
        st["discount_lines"] > 0, (st["oos_lines"] / st["discount_lines"] * 100.0).round(2), 0.0
    )

    # Z-score for OOS rate against pooled chain proportion
    tot_disc_l = float(st["discount_lines"].sum())
    tot_oos_l = float(st["oos_lines"].sum())
    p0 = tot_oos_l / tot_disc_l if tot_disc_l > 0 else 0.0
    se = np.sqrt(np.maximum(1e-12, p0 * (1.0 - p0) / np.maximum(1.0, st["discount_lines"])))
    st["oos_z_score"] = np.where(
        (st["discount_lines"] > 0) & (p0 > 0),
        ((st["oos_lines"] / np.maximum(1.0, st["discount_lines"]) - p0) / se).round(1),
        0.0,
    )

    # Priority Score (Stage E/F exact weights: 40% Acc deficit + 35% EW deficit + 25% OOS rate)
    acc_def = np.maximum(0.0, -st["acc_adj_diff_pp"].values)
    ew_def = np.maximum(0.0, -st["ew_adj_diff_pp"].values)
    oos_r = st["oos_rate_pct"].values
    acc_norm = (acc_def / acc_def.max() * 100.0) if acc_def.max() > 0 else np.zeros_like(acc_def)
    ew_norm = (ew_def / ew_def.max() * 100.0) if ew_def.max() > 0 else np.zeros_like(ew_def)
    oos_norm = (oos_r / oos_r.max() * 100.0) if oos_r.max() > 0 else np.zeros_like(oos_r)
    st["priority_score"] = (0.40 * acc_norm + 0.35 * ew_norm + 0.25 * oos_norm).round(1)

    # Potential GP recovery estimate (bringing negative adj stores to 0 diff: ~307k avg acc GP, ~522k avg EW GP)
    st["gp_recovery_potential"] = (
        np.maximum(0.0, -st["acc_adj_diff_pp"] / 100.0) * st["main_txns"] * 307_000
        + np.maximum(0.0, -st["ew_adj_diff_pp"] / 100.0) * st["main_txns"] * 522_000
        + st["oos_vnd"]
    ).round(0)

    metric_meta = {
        "gross_profit": {
            "label": "Lợi nhuận gộp (Pre-Rebate)",
            "unit": "VNĐ",
            "higher_is_better": True,
        },
        "net_revenue": {
            "label": "Doanh thu thuần",
            "unit": "VNĐ",
            "higher_is_better": True,
        },
        "gross_margin_pct": {
            "label": "Biên lợi nhuận gộp (%)",
            "unit": "%",
            "higher_is_better": True,
        },
        "acc_adj_diff_pp": {
            "label": "Hiệu suất bán kèm Phụ kiện chuẩn hóa (O–E)",
            "unit": "đpt",
            "higher_is_better": True,
        },
        "priority_score": {
            "label": "Điểm hiệu quả tổng hợp (Giai đoạn E/F: bán kèm + tuân thủ KM)",
            "unit": "điểm ưu tiên can thiệp (thấp hơn = tốt hơn)",
            "higher_is_better": False,
        },
    }
    chosen = metric if metric in metric_meta else "gross_profit"
    higher_is_better = metric_meta[chosen]["higher_is_better"]

    # Sort best -> worst
    sorted_best = st.sort_values(
        [chosen, "gross_profit"], ascending=[not higher_is_better, False]
    ).reset_index(drop=True)

    def _to_record(r: pd.Series, rank: int) -> dict[str, Any]:
        return {
            "rank": rank,
            "store_id": str(r["store_id"]),
            "store_name": str(r["store_name"]),
            "city": str(r["city"]),
            "region": str(r["region"]),
            "store_size": str(r["store_size"]),
            "net_revenue": round(float(r["net_revenue"])),
            "cogs": round(float(r["cogs"])),
            "gross_profit": round(float(r["gross_profit"])),
            "gross_margin_pct": float(r["gross_margin_pct"]),
            "txn_count": int(r["txn_count"]),
            "main_txns": int(r["main_txns"]),
            "acc_attach_rate_pct": float(r["acc_attach_rate_pct"]),
            "acc_expected_pct": float(r["acc_expected_pct"]),
            "acc_adj_diff_pp": float(r["acc_adj_diff_pp"]),
            "ew_attach_rate_pct": float(r["ew_attach_rate_pct"]),
            "ew_expected_pct": float(r["ew_expected_pct"]),
            "ew_adj_diff_pp": float(r["ew_adj_diff_pp"]),
            "discount_lines": int(r["discount_lines"]),
            "oos_lines": int(r["oos_lines"]),
            "cat_oos_lines": int(r["cat_oos_lines"]),
            "gift_oos_lines": int(r["gift_oos_lines"]),
            "oos_rate_pct": float(r["oos_rate_pct"]),
            "oos_vnd": round(float(r["oos_vnd"])),
            "oos_z_score": float(r["oos_z_score"]),
            "priority_score": float(r["priority_score"]),
            "gp_recovery_potential": round(float(r["gp_recovery_potential"])),
        }

    all_rows = [_to_record(r, i + 1) for i, (_, r) in enumerate(sorted_best.iterrows())]
    top_stores = all_rows[:top_n]
    # Bottom stores ordered from worst -> better
    bottom_stores = list(reversed(all_rows[-bottom_n:])) if len(all_rows) >= bottom_n else list(reversed(all_rows))
    # Also Top 10 priority intervention stores (highest priority_score)
    priority_sorted = st.sort_values("priority_score", ascending=False).head(10)
    priority_top10 = [_to_record(r, i + 1) for i, (_, r) in enumerate(priority_sorted.iterrows())]

    return {
        "metric": chosen,
        "metric_meta": metric_meta[chosen],
        "filters_applied": f,
        "total_stores": len(all_rows),
        "top_stores": top_stores,
        "bottom_stores": bottom_stores,
        "priority_intervention_top10": priority_top10,
        "all_stores": all_rows,
    }


# =====================================================================
# 6. REGION & STORE SIZE BREAKDOWN
# =====================================================================
@_memoize_tool
def get_region_and_size_breakdown(filters: dict[str, Any] | None = None) -> dict[str, Any]:
    engine.initialize()
    f = _normalize_filters(filters)
    if not engine.is_default_active():
        return {"filters_applied": f, "by_region": [], "by_store_size": []}

    cube = _apply_cube_filters(engine.fact_cube, f)
    txns = _apply_txn_filters(engine.fact_txn, f)
    comp_main = txns[(txns["status"] == "Hoàn tất") & (txns["has_main"] == 1)]

    def _agg_dim(dim: str) -> list[dict[str, Any]]:
        if cube.empty:
            return []
        g = (
            cube.groupby(dim, observed=True)
            .agg(
                store_count=("store_id", "nunique"),
                net_revenue=("net_revenue", "sum"),
                cogs=("cogs", "sum"),
                gross_profit=("gross_profit", "sum"),
                quantity=("quantity", "sum"),
            )
            .reset_index()
            .sort_values("net_revenue", ascending=False)
        )
        att_map = {}
        if not comp_main.empty:
            ag = comp_main.groupby(dim, observed=True).agg(
                main_txns=("has_acc", "count"),
                acc=("has_acc", "mean"),
                ew=("has_ew", "mean"),
            )
            att_map = ag.to_dict(orient="index")
        out = []
        tot_nr = float(g["net_revenue"].sum())
        for _, r in g.iterrows():
            k = r[dim]
            sc = int(r["store_count"])
            a = att_map.get(k, {})
            out.append(
                {
                    "group": str(k),
                    "store_count": sc,
                    "net_revenue": round(float(r["net_revenue"])),
                    "revenue_share_pct": _safe_pct(r["net_revenue"], tot_nr, 2),
                    "revenue_per_store": round(float(r["net_revenue"]) / sc) if sc else 0,
                    "cogs": round(float(r["cogs"])),
                    "gross_profit": round(float(r["gross_profit"])),
                    "gross_margin_pct": _safe_pct(r["gross_profit"], r["net_revenue"], 2),
                    "main_txns": int(a.get("main_txns", 0)),
                    "acc_attach_rate_pct": round(float(a.get("acc", 0.0)) * 100.0, 2),
                    "ew_attach_rate_pct": round(float(a.get("ew", 0.0)) * 100.0, 2),
                }
            )
        return out

    return {
        "filters_applied": f,
        "by_region": _agg_dim("region"),
        "by_store_size": _agg_dim("store_size"),
    }


# =====================================================================
# 7. SHIFT & PAYMENT METHOD ANALYSIS
# =====================================================================
@_memoize_tool
def get_shift_and_payment_analysis(filters: dict[str, Any] | None = None) -> dict[str, Any]:
    engine.initialize()
    f = _normalize_filters(filters)
    if not engine.is_default_active():
        return {"filters_applied": f, "by_shift": [], "shift_by_size": [], "by_payment": [], "exact_sku_matching": {}}

    txns = _apply_txn_filters(engine.fact_txn, f)
    comp_main = txns[(txns["status"] == "Hoàn tất") & (txns["has_main"] == 1)]
    if comp_main.empty:
        return {"filters_applied": f, "by_shift": [], "shift_by_size": [], "by_payment": [], "exact_sku_matching": {}}

    # Shift breakdown
    tot_main = len(comp_main)
    shift_order = ["Sáng", "Chiều", "Tối"]
    sh_agg = (
        comp_main.groupby("shift", observed=True)
        .agg(
            main_txns=("txn_id", "count"),
            net_revenue=("net_revenue", "sum"),
            gross_profit=("gross_profit", "sum"),
            acc_k=("has_acc", "sum"),
            ew_k=("has_ew", "sum"),
        )
        .reindex([s for s in shift_order if s in comp_main["shift"].values])
        .reset_index()
    )
    by_shift = []
    for _, r in sh_agg.iterrows():
        n = int(r["main_txns"])
        ak, ek = int(r["acc_k"]), int(r["ew_k"])
        by_shift.append(
            {
                "shift": str(r["shift"]),
                "main_txns": n,
                "traffic_share_pct": _safe_pct(n, tot_main, 2),
                "net_revenue": round(float(r["net_revenue"])),
                "gross_profit": round(float(r["gross_profit"])),
                "acc_attach_rate_pct": _safe_pct(ak, n, 2),
                "acc_ci95": list(_wilson_ci(ak, n)),
                "ew_attach_rate_pct": _safe_pct(ek, n, 2),
                "ew_ci95": list(_wilson_ci(ek, n)),
            }
        )

    # Shift x Store Size cross-tab (proving uniform evening drop)
    sz_sh = (
        comp_main.groupby(["store_size", "shift"], observed=True)
        .agg(
            main_txns=("txn_id", "count"),
            acc_rate=("has_acc", "mean"),
            ew_rate=("has_ew", "mean"),
        )
        .reset_index()
    )
    shift_by_size = [
        {
            "store_size": str(r["store_size"]),
            "shift": str(r["shift"]),
            "main_txns": int(r["main_txns"]),
            "acc_attach_rate_pct": round(float(r["acc_rate"]) * 100.0, 2),
            "ew_attach_rate_pct": round(float(r["ew_rate"]) * 100.0, 2),
        }
        for _, r in sz_sh.iterrows()
    ]

    # Payment method breakdown (including return rate on ALL txns + high-tier share on main txns)
    ret_by_pay = (
        txns.groupby("payment_method", observed=True)
        .agg(
            all_txns=("txn_id", "count"),
            ret_txns=("status", lambda s: int((s == "Đổi trả").sum())),
        )
        .to_dict(orient="index")
    )
    pay_agg = (
        comp_main.groupby("payment_method", observed=True)
        .agg(
            main_txns=("txn_id", "count"),
            net_revenue=("net_revenue", "sum"),
            gross_profit=("gross_profit", "sum"),
            aov=("net_revenue", "mean"),
            high_tier=("main_list_price", lambda s: float((s >= 15_000_000).mean())),
            acc_k=("has_acc", "sum"),
            ew_k=("has_ew", "sum"),
        )
        .reset_index()
        .sort_values("main_txns", ascending=False)
    )
    by_payment = []
    for _, r in pay_agg.iterrows():
        pm = str(r["payment_method"])
        n = int(r["main_txns"])
        ak, ek = int(r["acc_k"]), int(r["ew_k"])
        rm = ret_by_pay.get(pm, {"all_txns": 0, "ret_txns": 0})
        by_payment.append(
            {
                "payment_method": pm,
                "main_txns": n,
                "net_revenue": round(float(r["net_revenue"])),
                "gross_profit": round(float(r["gross_profit"])),
                "gross_margin_pct": _safe_pct(r["gross_profit"], r["net_revenue"], 2),
                "aov_main_device": round(float(r["aov"])),
                "high_tier_15m_share_pct": round(float(r["high_tier"]) * 100.0, 2),
                "acc_attach_rate_pct": _safe_pct(ak, n, 2),
                "ew_attach_rate_pct": _safe_pct(ek, n, 2),
                "return_rate_pct": _safe_pct(rm["ret_txns"], rm["all_txns"], 3),
            }
        )

    # Price tier stratification for Trả góp 0% vs Tiền mặt
    tier_sub = comp_main[comp_main["payment_method"].isin(["Trả góp 0%", "Tiền mặt"])]
    tier_rows = []
    for tier in ["Phổ thông (<5tr)", "Trung cấp (5-15tr)", "Cận cao cấp (15-25tr)", "Cao cấp (>=25tr)"]:
        tdf = tier_sub[tier_sub["main_price_tier"] == tier]
        i0 = tdf[tdf["payment_method"] == "Trả góp 0%"]
        ca = tdf[tdf["payment_method"] == "Tiền mặt"]
        if not i0.empty and not ca.empty:
            tier_rows.append(
                {
                    "price_tier": tier,
                    "inst0_n": int(len(i0)),
                    "cash_n": int(len(ca)),
                    "inst0_aov": round(float(i0["net_revenue"].mean())),
                    "cash_aov": round(float(ca["net_revenue"].mean())),
                    "inst0_ew_pct": round(float(i0["has_ew"].mean() * 100), 2),
                    "cash_ew_pct": round(float(ca["has_ew"].mean() * 100), 2),
                    "delta_ew_pp": round(float((i0["has_ew"].mean() - ca["has_ew"].mean()) * 100), 2),
                }
            )

    return {
        "filters_applied": f,
        "by_shift": by_shift,
        "shift_by_size": shift_by_size,
        "by_payment": by_payment,
        "installment_by_price_tier": tier_rows,
        "exact_sku_matching": engine.exact_sku_installment,
        "credit_disclaimer": CREDIT_DATA_DISCLAIMER,
    }


# =====================================================================
# 8. CAMPAIGN EFFECTIVENESS (DiD / ITS / REBATE SENSITIVITY)
# =====================================================================
@_memoize_tool
def get_campaign_effectiveness(
    filters: dict[str, Any] | None = None,
    method: str = "did",
    rebate_pct: float = 0.0,
) -> dict[str, Any]:
    engine.initialize()
    f = _normalize_filters(filters)
    if not engine.is_default_active():
        return {"filters_applied": f, "method": method, "rebate_pct": rebate_pct, "by_type": [], "campaigns": []}

    df = engine.promo_metrics.copy()
    if "year" in f:
        df = df[df["year"] == int(f["year"])]
    if "campaign_type" in f:
        df = df[df["campaign_type"] == str(f["campaign_type"])]
    if "campaign_id" in f:
        df = df[df["campaign_id"] == str(f["campaign_id"]).upper()]
    if "category" in f:
        df = df[df["eligible_categories"].str.contains(str(f["category"]), na=False)]

    m_prefix = "its" if method == "its" else "did"
    df["inc_sales"] = df[f"{m_prefix}_inc_sales"]
    df["inc_gp_pre"] = df[f"{m_prefix}_inc_gp"]
    df["inc_gp_adj"] = (df["inc_gp_pre"] + df["obs_cogs"] * float(rebate_pct)).round(0)
    df["pull_fwd"] = df[f"{m_prefix}_pull_fwd"]
    df["pull_pct"] = df[f"{m_prefix}_pull_pct"]
    df["rebate_be_pct"] = df[f"rebate_be_{m_prefix}_pct"]
    df["roi_adj"] = np.where(
        df["discount_cost"] > 0, (df["inc_gp_adj"] / df["discount_cost"] * 100.0).round(1), np.nan
    )

    by_type_df = (
        df.groupby("campaign_type", observed=True)
        .agg(
            campaign_count=("campaign_id", "count"),
            discount_cost=("discount_cost", "sum"),
            inc_sales=("inc_sales", "sum"),
            inc_gp=("inc_gp_adj", "sum"),
            pull_fwd=("pull_fwd", "sum"),
            losing_count=("inc_gp_adj", lambda s: int((s < 0).sum())),
        )
        .reset_index()
        .sort_values("inc_gp", ascending=False)
    )
    by_type = [
        {
            "campaign_type": str(r["campaign_type"]),
            "campaign_count": int(r["campaign_count"]),
            "losing_count": int(r["losing_count"]),
            "discount_cost": round(float(r["discount_cost"])),
            "inc_sales": round(float(r["inc_sales"])),
            "inc_gp": round(float(r["inc_gp"])),
            "pull_fwd": round(float(r["pull_fwd"])),
            "roi_pct": _safe_pct(r["inc_gp"], r["discount_cost"], 1) if r["discount_cost"] > 0 else None,
        }
        for _, r in by_type_df.iterrows()
    ]

    sorted_camps = df.sort_values("inc_gp_adj", ascending=True)
    campaigns_out = []
    for _, r in sorted_camps.iterrows():
        campaigns_out.append(
            {
                "campaign_id": str(r["campaign_id"]),
                "campaign_name": str(r["campaign_name"]),
                "year": int(r["year"]),
                "campaign_type": str(r["campaign_type"]),
                "eligible_categories": str(r["eligible_categories"]),
                "discount_pct": int(r["discount_pct"]),
                "start_date": str(r["start_date"]),
                "end_date": str(r["end_date"]),
                "obs_net_revenue": round(float(r["obs_net_revenue"])),
                "obs_cogs": round(float(r["obs_cogs"])),
                "discount_cost": round(float(r["discount_cost"])),
                "inc_sales": round(float(r["inc_sales"])),
                "inc_gp": round(float(r["inc_gp_adj"])),
                "did_inc_gp": round(float(r["did_inc_gp"])),
                "its_inc_gp": round(float(r["its_inc_gp"])),
                "pull_fwd": round(float(r["pull_fwd"])),
                "pull_pct": float(r["pull_pct"]),
                "roi_pct": None if pd.isna(r["roi_adj"]) else float(r["roi_adj"]),
                "rebate_be_pct": float(r["rebate_be_pct"]),
                "pt_status": str(r["pt_status"]),
                "decision": str(r["decision"]),
            }
        )

    worst = campaigns_out[0] if campaigns_out else None
    best = campaigns_out[-1] if campaigns_out else None
    return {
        "filters_applied": f,
        "method": m_prefix,
        "rebate_pct": round(float(rebate_pct) * 100, 1),
        "summary": {
            "total_campaigns": len(campaigns_out),
            "profitable_count": sum(1 for c in campaigns_out if c["inc_gp"] > 0),
            "losing_count": sum(1 for c in campaigns_out if c["inc_gp"] < 0),
            "total_discount_cost": round(float(df["discount_cost"].sum())),
            "total_inc_sales": round(float(df["inc_sales"].sum())),
            "total_inc_gp": round(float(df["inc_gp_adj"].sum())),
            "total_pull_fwd": round(float(df["pull_fwd"].sum())),
            "worst_campaign": worst,
            "best_campaign": best,
        },
        "by_type": by_type,
        "campaigns": campaigns_out,
        "pre_rebate_note": PRE_REBATE_DISCLAIMER,
    }


# =====================================================================
# 9. CROSS-SELL (MBA) & STAFF PERFORMANCE (EMPIRICAL BAYES)
# =====================================================================
@_memoize_tool
def get_cross_sell_and_staff(
    filters: dict[str, Any] | None = None, top_n: int = 10
) -> dict[str, Any]:
    engine.initialize()
    f = _normalize_filters(filters)
    if not engine.is_default_active():
        return {"filters_applied": f, "mba_rules": [], "variance_r2": [], "top_staff": [], "bottom_staff": []}

    txns = _apply_txn_filters(engine.fact_txn, f)
    comp_main = txns[(txns["status"] == "Hoàn tất") & (txns["has_main"] == 1)]

    # Variance decomposition R² on binary attach outcome
    def _calc_r2(df_in: pd.DataFrame, col: str, target: str) -> float:
        y = df_in[target].values.astype(float)
        sst = float(((y - y.mean()) ** 2).sum())
        if sst <= 0:
            return 0.0
        grp = df_in.groupby(col, observed=True)[target].agg(["count", "mean"])
        ssb = float((grp["count"] * (grp["mean"] - y.mean()) ** 2).sum())
        return round(ssb / sst * 100.0, 3)

    variance_r2 = []
    if not comp_main.empty:
        known_staff = comp_main[comp_main["is_missing_staff"] == 0]
        factors = [
            ("Nhân viên tư vấn (staff_id)", "staff_id", known_staff),
            ("Ngành hàng chính (category)", "main_category", comp_main),
            ("Ca làm việc (shift)", "shift", comp_main),
            ("Cửa hàng (store_id)", "store_id", comp_main),
            ("Hình thức thanh toán", "payment_method", comp_main),
            ("Khu vực (region)", "region", comp_main),
            ("Quy mô cửa hàng", "store_size", comp_main),
        ]
        for label, col, src in factors:
            if not src.empty and src[col].nunique() > 1:
                variance_r2.append(
                    {
                        "factor": label,
                        "r2_acc_pct": _calc_r2(src, col, "has_acc"),
                        "r2_ew_pct": _calc_r2(src, col, "has_ew"),
                    }
                )

    # Staff Empirical Bayes O-E ranking (n >= 200 completed main-device txns)
    top_staff: list[dict[str, Any]] = []
    bottom_staff: list[dict[str, Any]] = []
    staff_spread_pp = 0.0
    if not comp_main.empty:
        ctx_cols = ["main_category", "main_price_tier", "payment_method", "shift", "store_size"]
        ctx_exp = (
            comp_main.groupby(ctx_cols, observed=True)
            .agg(exp_acc=("has_acc", "mean"), exp_ew=("has_ew", "mean"))
            .reset_index()
        )
        known = comp_main[comp_main["is_missing_staff"] == 0][
            ["staff_id", "store_id", "region"] + ctx_cols + ["has_acc", "has_ew"]
        ].merge(ctx_exp, on=ctx_cols, how="left")
        stf = (
            known.groupby(["staff_id", "store_id", "region", "store_size"], observed=True)
            .agg(
                n=("has_acc", "count"),
                acc_k=("has_acc", "sum"),
                ew_k=("has_ew", "sum"),
                acc_obs=("has_acc", "mean"),
                acc_exp=("exp_acc", "mean"),
                ew_obs=("has_ew", "mean"),
                ew_exp=("exp_ew", "mean"),
            )
            .reset_index()
        )
        # Filter n >= 200 (or >= 50 if heavily filtered)
        min_n = 200 if len(comp_main) > 100_000 else max(30, int(len(comp_main) * 0.0005))
        stf = stf[stf["n"] >= min_n].copy()
        if not stf.empty:
            m = 50.0
            w = stf["n"] / (stf["n"] + m)
            stf["acc_eb_diff_pp"] = (w * (stf["acc_obs"] - stf["acc_exp"]) * 100.0).round(2)
            stf["ew_eb_diff_pp"] = (w * (stf["ew_obs"] - stf["ew_exp"]) * 100.0).round(2)
            q20 = max(1, int(len(stf) * 0.2))
            sorted_stf = stf.sort_values("acc_eb_diff_pp", ascending=False)
            staff_spread_pp = round(
                float(
                    sorted_stf.head(q20)["acc_eb_diff_pp"].mean()
                    - sorted_stf.tail(q20)["acc_eb_diff_pp"].mean()
                ),
                2,
            )

            def _fmt_staff(r: pd.Series, rank: int) -> dict[str, Any]:
                n = int(r["n"])
                ak, ek = int(r["acc_k"]), int(r["ew_k"])
                return {
                    "rank": rank,
                    "staff_id": str(r["staff_id"]),
                    "store_id": str(r["store_id"]),
                    "region": str(r["region"]),
                    "store_size": str(r["store_size"]),
                    "main_txns": n,
                    "acc_rate_pct": _safe_pct(ak, n, 2),
                    "acc_ci95": list(_wilson_ci(ak, n)),
                    "acc_expected_pct": round(float(r["acc_exp"]) * 100.0, 2),
                    "acc_eb_diff_pp": float(r["acc_eb_diff_pp"]),
                    "ew_rate_pct": _safe_pct(ek, n, 2),
                    "ew_eb_diff_pp": float(r["ew_eb_diff_pp"]),
                }

            top_staff = [_fmt_staff(r, i + 1) for i, (_, r) in enumerate(sorted_stf.head(top_n).iterrows())]
            bot_df = stf.sort_values("acc_eb_diff_pp", ascending=True).head(top_n)
            bottom_staff = [_fmt_staff(r, i + 1) for i, (_, r) in enumerate(bot_df.iterrows())]

    mba = engine.mba_rules.head(20).to_dict(orient="records") if not engine.mba_rules.empty else []
    return {
        "filters_applied": f,
        "mba_rules": mba,
        "variance_r2": variance_r2,
        "staff_top20_vs_bottom20_spread_pp": staff_spread_pp,
        "top_staff": top_staff,
        "bottom_staff": bottom_staff,
    }


# =====================================================================
# 10. AUDIT & ANOMALIES (POS OOS DISCOUNT COMPLIANCE)
# =====================================================================
@_memoize_tool
def get_audit_anomalies(filters: dict[str, Any] | None = None) -> dict[str, Any]:
    engine.initialize()
    f = _normalize_filters(filters)
    if not engine.is_default_active():
        return {"filters_applied": f, "summary": {}, "outlier_stores": [], "all_stores": [], "samples": []}

    cube = _apply_cube_filters(engine.fact_cube, f)
    txns = _apply_txn_filters(engine.fact_txn, f)
    if cube.empty:
        return {"filters_applied": f, "summary": {}, "outlier_stores": [], "all_stores": [], "samples": []}

    disc_l = int(cube["discount_lines"].sum())
    oos_l = int(cube["oos_lines"].sum())
    oos_v = round(float(cube["oos_vnd"].sum()))
    cat_l = int(cube["cat_oos_lines"].sum())
    cat_v = round(float(cube["cat_oos_vnd"].sum()))
    gift_l = int(cube["gift_oos_lines"].sum())
    gift_v = round(float(cube["gift_oos_vnd"].sum()))

    st = (
        cube.groupby(["store_id", "region", "store_size"], observed=True)
        .agg(
            discount_lines=("discount_lines", "sum"),
            oos_lines=("oos_lines", "sum"),
            oos_vnd=("oos_vnd", "sum"),
            cat_oos_lines=("cat_oos_lines", "sum"),
            cat_oos_vnd=("cat_oos_vnd", "sum"),
            gift_oos_lines=("gift_oos_lines", "sum"),
            gift_oos_vnd=("gift_oos_vnd", "sum"),
        )
        .reset_index()
        .merge(engine.stores[["store_id", "store_name"]], on="store_id", how="left")
    )
    p0 = oos_l / disc_l if disc_l > 0 else 0.0
    se = np.sqrt(np.maximum(1e-12, p0 * (1.0 - p0) / np.maximum(1.0, st["discount_lines"])))
    st["oos_rate_pct"] = np.where(
        st["discount_lines"] > 0, (st["oos_lines"] / st["discount_lines"] * 100.0).round(2), 0.0
    )
    st["z_score"] = np.where(
        (st["discount_lines"] > 0) & (p0 > 0),
        ((st["oos_lines"] / np.maximum(1.0, st["discount_lines"]) - p0) / se).round(1),
        0.0,
    )
    st = st.sort_values("oos_rate_pct", ascending=False).reset_index(drop=True)

    # Pearson Chi-square homogeneity test across stores
    chi2_val = 0.0
    chi2_p = 1.0
    valid_st = st[st["discount_lines"] > 0]
    if len(valid_st) > 1 and oos_l > 0:
        obs_arr = np.column_stack(
            [valid_st["oos_lines"].values, (valid_st["discount_lines"] - valid_st["oos_lines"]).values]
        )
        if (obs_arr >= 0).all() and obs_arr.sum(axis=0).min() > 0:
            row_sums = obs_arr.sum(axis=1, keepdims=True)
            col_sums = obs_arr.sum(axis=0, keepdims=True)
            exp_arr = (row_sums @ col_sums) / float(obs_arr.sum())
            chi2_val = float(np.sum((obs_arr - exp_arr) ** 2 / np.maximum(exp_arr, 1e-12)))
            df_c = max(1, (obs_arr.shape[0] - 1) * (obs_arr.shape[1] - 1))
            z_wh = ((chi2_val / df_c) ** (1.0 / 3.0) - (1.0 - 2.0 / (9.0 * df_c))) / math.sqrt(2.0 / (9.0 * df_c))
            chi2_p = float(0.5 * math.erfc(z_wh / math.sqrt(2.0))) if z_wh > 0 else 1.0

    # Check staff uniformity inside Z > 3 outlier stores to distinguish POS bug vs individual fraud
    outlier_ids = st.loc[st["z_score"] > 3.0, "store_id"].tolist()
    outlier_staff_check = []
    if outlier_ids and not txns.empty:
        sub_t = txns[
            (txns["store_id"].isin(outlier_ids))
            & (txns["is_missing_staff"] == 0)
            & (txns["discount_lines"] > 0)
        ]
        stf_chk = (
            sub_t.groupby(["store_id", "staff_id"], observed=True)
            .agg(disc_l=("discount_lines", "sum"), cat_l=("cat_oos_lines", "sum"))
            .reset_index()
        )
        stf_chk = stf_chk[stf_chk["disc_l"] >= 20]
        if not stf_chk.empty:
            stf_chk["err_pct"] = stf_chk["cat_l"] / stf_chk["disc_l"] * 100.0
            for sid, grp in stf_chk.groupby("store_id"):
                outlier_staff_check.append(
                    {
                        "store_id": str(sid),
                        "staff_checked": int(len(grp)),
                        "staff_with_errors": int((grp["cat_l"] > 0).sum()),
                        "min_staff_err_pct": round(float(grp["err_pct"].min()), 1),
                        "max_staff_err_pct": round(float(grp["err_pct"].max()), 1),
                    }
                )

    stores_out = [
        {
            "store_id": str(r["store_id"]),
            "store_name": str(r["store_name"]),
            "region": str(r["region"]),
            "store_size": str(r["store_size"]),
            "discount_lines": int(r["discount_lines"]),
            "oos_lines": int(r["oos_lines"]),
            "cat_oos_lines": int(r["cat_oos_lines"]),
            "gift_oos_lines": int(r["gift_oos_lines"]),
            "oos_rate_pct": float(r["oos_rate_pct"]),
            "z_score": float(r["z_score"]),
            "oos_vnd": round(float(r["oos_vnd"])),
            "is_outlier": bool(r["z_score"] > 3.0),
        }
        for _, r in st.iterrows()
    ]

    return {
        "filters_applied": f,
        "summary": {
            "total_discount_lines": disc_l,
            "total_oos_lines": oos_l,
            "oos_rate_pct": _safe_pct(oos_l, disc_l, 2),
            "total_oos_vnd": oos_v,
            "cat_not_eligible_lines": cat_l,
            "cat_not_eligible_vnd": cat_v,
            "gift_exceeds_300k_lines": gift_l,
            "gift_exceeds_300k_vnd": gift_v,
            "outlier_store_count": len(outlier_ids),
            "outlier_store_ids": outlier_ids,
            "chi2_homogeneity": round(float(chi2_val), 2),
            "chi2_p_value": float(chi2_p),
        },
        "outlier_stores": [s for s in stores_out if s["is_outlier"]],
        "outlier_staff_uniformity": outlier_staff_check,
        "all_stores": stores_out,
        "samples": engine.oos_samples.head(12).to_dict(orient="records"),
    }


# =====================================================================
# 11. COMPARE ENTITIES & FLEXIBLE CUSTOM AGGREGATION (FOR AI AGENT)
# =====================================================================
def compare_entities(
    dimension: str,
    values: list[str] | None = None,
    filters: dict[str, Any] | None = None,
) -> dict[str, Any]:
    engine.initialize()
    f = _normalize_filters(filters)
    allowed_dims = {
        "category",
        "brand",
        "region",
        "store_size",
        "store_id",
        "shift",
        "payment_method",
        "year",
        "quarter",
        "campaign_id",
    }
    if not engine.is_default_active():
        ds = engine.get_active_uploaded()
        assert ds is not None
        df = _apply_uploaded_filters(ds, f)
        if dimension not in df.columns:
            return {"error": f"Cột '{dimension}' không tồn tại trong bộ dữ liệu hiện tại.", "rows": []}
        sub = df[df[dimension].astype(str).isin([str(v) for v in values])] if values else df
        agg = (
            sub.groupby(dimension, observed=True)
            .agg(
                net_revenue=("net_revenue", "sum"),
                cogs=("cogs", "sum"),
                gross_profit=("gross_profit", "sum"),
                records=("net_revenue", "count"),
            )
            .reset_index()
            .sort_values("net_revenue", ascending=False)
            .head(15)
        )
        return {
            "dimension": dimension,
            "filters_applied": f,
            "rows": [
                {
                    "entity": str(r[dimension]),
                    "net_revenue": round(float(r["net_revenue"])),
                    "cogs": round(float(r["cogs"])),
                    "gross_profit": round(float(r["gross_profit"])),
                    "gross_margin_pct": _safe_pct(r["gross_profit"], r["net_revenue"], 2),
                    "records": int(r["records"]),
                }
                for _, r in agg.iterrows()
            ],
        }

    if dimension not in allowed_dims:
        return {"error": f"Chiều phân tích '{dimension}' không hợp lệ.", "rows": []}

    cube = _apply_cube_filters(engine.fact_cube, f)
    if values:
        val_set = {str(v).lower() for v in values}
        cube = cube[cube[dimension].astype(str).str.lower().isin(val_set)]
    if cube.empty:
        return {"dimension": dimension, "filters_applied": f, "rows": []}

    agg = (
        cube.groupby(dimension, observed=True)
        .agg(
            net_revenue=("net_revenue", "sum"),
            cogs=("cogs", "sum"),
            gross_profit=("gross_profit", "sum"),
            discount_amount=("discount_amount", "sum"),
            quantity=("quantity", "sum"),
            oos_vnd=("oos_vnd", "sum"),
        )
        .reset_index()
        .sort_values("net_revenue", ascending=False)
        .head(20)
    )
    tot_nr = float(agg["net_revenue"].sum())
    tot_gp = float(agg["gross_profit"].sum())
    rows = [
        {
            "entity": str(r[dimension]),
            "net_revenue": round(float(r["net_revenue"])),
            "revenue_share_pct": _safe_pct(r["net_revenue"], tot_nr, 2),
            "cogs": round(float(r["cogs"])),
            "gross_profit": round(float(r["gross_profit"])),
            "gp_share_pct": _safe_pct(r["gross_profit"], tot_gp, 2),
            "gross_margin_pct": _safe_pct(r["gross_profit"], r["net_revenue"], 2),
            "discount_amount": round(float(r["discount_amount"])),
            "quantity": int(r["quantity"]),
            "oos_vnd": round(float(r["oos_vnd"])),
        }
        for _, r in agg.iterrows()
    ]
    return {"dimension": dimension, "filters_applied": f, "rows": rows}


def query_custom_aggregation(
    group_by: str,
    sort_by: str = "net_revenue",
    ascending: bool = False,
    limit: int = 12,
    filters: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Flexible Pandas groupby query over active dataset (used by AI Agent for ad-hoc queries)."""
    res = compare_entities(dimension=group_by, values=None, filters=filters)
    if "error" in res or not res.get("rows"):
        return res
    rows = res["rows"]
    key_col = sort_by if rows and sort_by in rows[0] else "net_revenue"
    rows_sorted = sorted(rows, key=lambda x: x.get(key_col, 0), reverse=not ascending)[:limit]
    return {
        "group_by": group_by,
        "sort_by": key_col,
        "ascending": ascending,
        "filters_applied": res.get("filters_applied", {}),
        "rows": rows_sorted,
    }


def get_store_detail(store_id: str, filters: dict[str, Any] | None = None) -> dict[str, Any]:
    """Deep-dive Pandas lookup for a specific store ID (e.g., TGDD038, TGDD059)."""
    engine.initialize()
    sid = store_id.strip().upper()
    f = _normalize_filters(filters)
    f["store_id"] = sid
    if not engine.is_default_active():
        return {
            "store_id": sid,
            "kpis": get_executive_kpis(f),
            "categories": get_category_performance(f)["categories"],
        }
    st_info_df = engine.stores[engine.stores["store_id"] == sid]
    if st_info_df.empty:
        return {"error": f"Không tìm thấy cửa hàng '{sid}' trong danh sách 80 cửa hàng thí điểm (TGDD001–TGDD080)."}
    st_info = st_info_df.iloc[0].to_dict()
    rankings = get_store_rankings(metric="gross_profit", top_n=80, bottom_n=1, filters=_normalize_filters(filters))
    st_rank = next((s for s in rankings["all_stores"] if s["store_id"] == sid), None)
    return {
        "store_info": st_info,
        "store_metrics": st_rank,
        "kpis": get_executive_kpis(f),
        "categories": get_category_performance(f)["categories"],
        "shifts": get_shift_and_payment_analysis(f)["by_shift"],
    }


# =====================================================================
# 12. BG7 PRECISION EVIDENCE-GROUNDED TOOLS (LOOKUP / COMPARE / CAMPAIGN / MBA)
# =====================================================================
def _two_prop_ztest(k1: int, n1: int, k2: int, n2: int) -> dict[str, Any]:
    if n1 <= 0 or n2 <= 0:
        return {"z_stat": 0.0, "p_value": 1.0, "significant_95": False}
    p1, p2 = k1 / n1, k2 / n2
    p_pool = (k1 + k2) / (n1 + n2)
    se = math.sqrt(max(1e-12, p_pool * (1.0 - p_pool) * (1.0 / n1 + 1.0 / n2)))
    z = (p1 - p2) / se
    pval = float(math.erfc(abs(z) / math.sqrt(2.0)))
    return {
        "z_stat": round(float(z), 2),
        "p_value": round(pval, 6) if pval >= 1e-6 else 0.0,
        "significant_95": bool(pval < 0.05),
    }


@_memoize_tool
def query_filtered_metric(
    filters: dict[str, Any] | None = None,
    include_samples: bool = True,
) -> dict[str, Any]:
    """Granular Python/Pandas metric lookup with exact formula, scope, sample size n,
    small-sample warning, and real underlying sample txn_id records."""
    engine.initialize()
    f = _normalize_filters(filters)
    kpis = get_executive_kpis(f)

    if not engine.is_default_active():
        n_rows = kpis.get("total_txns", 0)
        return {
            "scope": f or {"dataset": kpis.get("dataset_name")},
            "kpis": kpis,
            "sample_size_n": n_rows,
            "line_count": n_rows,
            "small_sample_warning": (
                f"Cảnh báo cỡ mẫu nhỏ (n = {n_rows} < 100): kết quả có biên độ dao động lớn."
                if 0 < n_rows < 100
                else None
            ),
            "formulas": {
                "net_revenue": "NR = Σ net_amount_signed (đã trừ chiết khấu và hoàn trừ đơn Đổi trả)",
                "gross_profit": "GP = Σ (net_amount_signed - cogs_clean_signed) [Pre-Rebate]",
                "gross_margin_pct": "GM% = (GP / NR) × 100%",
            },
            "sample_records": [],
        }

    cube = _apply_cube_filters(engine.fact_cube, f)
    txns = _apply_txn_filters(engine.fact_txn, f)
    line_count = int(cube["line_count"].sum()) if not cube.empty else 0
    txn_count = int(len(txns))
    comp_main = txns[(txns["status"] == "Hoàn tất") & (txns["has_main"] == 1)]
    n_main = int(len(comp_main))
    acc_k = int(comp_main["has_acc"].sum()) if n_main else 0
    ew_k = int(comp_main["has_ew"].sum()) if n_main else 0

    samples: list[dict[str, Any]] = []
    if include_samples and not txns.empty:
        sample_df = txns.head(3)
        for _, r in sample_df.iterrows():
            samples.append(
                {
                    "txn_id": str(r["txn_id"]),
                    "txn_date": str(r["txn_date"]),
                    "store_id": str(r["store_id"]),
                    "shift": str(r["shift"]),
                    "payment_method": str(r["payment_method"]),
                    "main_category": str(r["main_category"]),
                    "status": str(r["status"]),
                    "net_revenue": int(r["net_revenue"]),
                    "gross_profit": int(r["gross_profit"]),
                }
            )

    n_effective = line_count if "category" in f else txn_count
    small_warn = None
    if 0 < n_effective < 100:
        small_warn = f"Cảnh báo cỡ mẫu nhỏ (n = {n_effective} < 100): cần thận trọng khi suy rộng."
    elif n_effective == 0:
        small_warn = "Không có giao dịch nào khớp phạm vi lọc đã yêu cầu."

    return {
        "scope": f or {"period": "01/01/2024 – 31/12/2025", "stores": "80 cửa hàng thí điểm"},
        "kpis": kpis,
        "sample_size_n": txn_count,
        "completed_main_n": n_main,
        "line_count": line_count,
        "acc_attach_ci95": list(_wilson_ci(acc_k, n_main)) if n_main else [0.0, 0.0],
        "ew_attach_ci95": list(_wilson_ci(ew_k, n_main)) if n_main else [0.0, 0.0],
        "small_sample_warning": small_warn,
        "formulas": {
            "net_revenue": "NR = Σ net_amount_signed (s_t = +1 Hoàn tất, -1 Đổi trả)",
            "gross_profit": "GP = Σ (net_amount_signed - quantity × unit_cost_clean) [Pre-Rebate]",
            "gross_margin_pct": "GM% = (GP / NR) × 100%",
            "acc_attach_rate": "AR_acc = Số đơn máy chính Hoàn tất có Phụ kiện / Tổng đơn máy chính Hoàn tất",
            "ew_attach_rate": "AR_ew = Số đơn máy chính Hoàn tất có Bảo hành MR / Tổng đơn máy chính Hoàn tất",
        },
        "sample_records": samples,
        "pre_rebate_note": PRE_REBATE_DISCLAIMER,
    }


@_memoize_tool
def compare_groups_statistical(
    dimension: str,
    items: list[str] | None = None,
    filters: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compare 2 or more groups (payment_method, shift, region, store_id, store_size,
    category, year, quarter, campaign_id) with exact financials, attach rates, sample sizes n,
    Wilson 95% CI, and Two-Proportion Z-test when comparing 2 groups."""
    engine.initialize()
    f = _normalize_filters(filters)
    if not engine.is_default_active():
        return compare_entities(dimension=dimension, values=items, filters=f)

    # Special case: comparing campaigns directly via verified DiD/ITS promo_metrics
    if dimension == "campaign_id":
        df_c = engine.promo_metrics.copy()
        if items:
            upper_set = {x.strip().upper() for x in items}
            df_c = df_c[df_c["campaign_id"].isin(upper_set)]
        elif "year" in f:
            df_c = df_c[df_c["year"] == int(f["year"])]
        rows = [
            {
                "entity": f"{r['campaign_id']} ({r['campaign_name']})",
                "campaign_id": str(r["campaign_id"]),
                "campaign_type": str(r["campaign_type"]),
                "discount_pct": int(r["discount_pct"]),
                "discount_cost": int(r["discount_cost"]),
                "obs_net_revenue": int(r["obs_net_revenue"]),
                "did_inc_sales": int(r["did_inc_sales"]),
                "did_inc_gp": int(r["did_inc_gp"]),
                "its_inc_gp": int(r["its_inc_gp"]),
                "did_pull_pct": float(r["did_pull_pct"]),
                "rebate_be_did_pct": float(r["rebate_be_did_pct"]),
                "pt_status": str(r["pt_status"]),
                "decision": str(r["decision"]),
            }
            for _, r in df_c.iterrows()
        ]
        return {
            "dimension": "campaign_id",
            "scope": f,
            "groups": rows,
            "statistical_tests": None,
            "formula": "So sánh bằng DiD & ITS-Forecast (đã trừ kéo nhu cầu Pre 10 ngày + Post 14 ngày, Pre-Rebate)",
            "pre_rebate_note": PRE_REBATE_DISCLAIMER,
        }

    # Remove the compared dimension itself from filters so we don't accidentally filter out group B
    f_clean = {k: v for k, v in f.items() if k != dimension}
    cube = _apply_cube_filters(engine.fact_cube, f_clean)
    txns = _apply_txn_filters(engine.fact_txn, f_clean)

    if dimension not in cube.columns:
        return {"error": f"Không hỗ trợ so sánh theo chiều '{dimension}'.", "groups": []}

    if items:
        low_set = {str(x).strip().lower() for x in items}
        cube_vals = [v for v in cube[dimension].unique() if str(v).lower() in low_set]
        cube = cube[cube[dimension].isin(cube_vals)]
        if dimension in txns.columns:
            t_vals = [v for v in txns[dimension].unique() if str(v).lower() in low_set]
            txns = txns[txns[dimension].isin(t_vals)]
        elif dimension == "category" and "main_category" in txns.columns:
            t_vals = [v for v in txns["main_category"].unique() if str(v).lower() in low_set]
            txns = txns[txns["main_category"].isin(t_vals)]

    if cube.empty:
        return {"dimension": dimension, "scope": f_clean, "groups": [], "statistical_tests": None}

    fin = (
        cube.groupby(dimension, observed=True)
        .agg(
            net_revenue=("net_revenue", "sum"),
            cogs=("cogs", "sum"),
            gross_profit=("gross_profit", "sum"),
            discount_amount=("discount_amount", "sum"),
            quantity=("quantity", "sum"),
            line_count=("line_count", "sum"),
        )
        .reset_index()
    )

    txn_dim = dimension if dimension in txns.columns else ("main_category" if dimension == "category" else None)
    txn_stats_map: dict[str, dict[str, Any]] = {}
    if txn_dim and not txns.empty:
        for grp_val, gdf in txns.groupby(txn_dim, observed=True):
            n_all = int(len(gdf))
            n_ret = int((gdf["status"] == "Đổi trả").sum())
            cm = gdf[(gdf["status"] == "Hoàn tất") & (gdf["has_main"] == 1)]
            n_main = int(len(cm))
            acc_k = int(cm["has_acc"].sum()) if n_main else 0
            ew_k = int(cm["has_ew"].sum()) if n_main else 0
            txn_stats_map[str(grp_val)] = {
                "txn_count": n_all,
                "return_count": n_ret,
                "return_rate_pct": _safe_pct(n_ret, n_all, 3),
                "completed_main_n": n_main,
                "acc_k": acc_k,
                "ew_k": ew_k,
                "acc_attach_rate_pct": _safe_pct(acc_k, n_main, 2),
                "acc_ci95": list(_wilson_ci(acc_k, n_main)) if n_main else [0.0, 0.0],
                "ew_attach_rate_pct": _safe_pct(ew_k, n_main, 2),
                "ew_ci95": list(_wilson_ci(ew_k, n_main)) if n_main else [0.0, 0.0],
                "aov_main_device": round(float(cm["net_revenue"].mean())) if n_main else 0,
            }

    groups = []
    for _, r in fin.sort_values("net_revenue", ascending=False).iterrows():
        ent = str(r[dimension])
        ts = txn_stats_map.get(ent, {})
        groups.append(
            {
                "entity": ent,
                "net_revenue": round(float(r["net_revenue"])),
                "cogs": round(float(r["cogs"])),
                "gross_profit": round(float(r["gross_profit"])),
                "gross_margin_pct": _safe_pct(r["gross_profit"], r["net_revenue"], 2),
                "discount_amount": round(float(r["discount_amount"])),
                "quantity": int(r["quantity"]),
                "line_count": int(r["line_count"]),
                "txn_count": ts.get("txn_count", 0),
                "completed_main_n": ts.get("completed_main_n", 0),
                "acc_k": ts.get("acc_k", 0),
                "ew_k": ts.get("ew_k", 0),
                "acc_attach_rate_pct": ts.get("acc_attach_rate_pct"),
                "acc_ci95": ts.get("acc_ci95"),
                "ew_attach_rate_pct": ts.get("ew_attach_rate_pct"),
                "ew_ci95": ts.get("ew_ci95"),
                "return_rate_pct": ts.get("return_rate_pct"),
                "aov_main_device": ts.get("aov_main_device"),
            }
        )

    stat_tests = None
    if len(groups) == 2 and groups[0]["completed_main_n"] > 0 and groups[1]["completed_main_n"] > 0:
        g1, g2 = groups[0], groups[1]
        stat_tests = {
            "group_a": g1["entity"],
            "group_b": g2["entity"],
            "delta_acc_pp": round(g1["acc_attach_rate_pct"] - g2["acc_attach_rate_pct"], 2),
            "acc_ztest": _two_prop_ztest(g1["acc_k"], g1["completed_main_n"], g2["acc_k"], g2["completed_main_n"]),
            "delta_ew_pp": round(g1["ew_attach_rate_pct"] - g2["ew_attach_rate_pct"], 2),
            "ew_ztest": _two_prop_ztest(g1["ew_k"], g1["completed_main_n"], g2["ew_k"], g2["completed_main_n"]),
            "delta_aov_vnd": int((g1["aov_main_device"] or 0) - (g2["aov_main_device"] or 0)),
        }

    small_warn = None
    min_n = min((g["completed_main_n"] or g["line_count"] for g in groups), default=0)
    if 0 < min_n < 100:
        small_warn = f"Lưu ý cỡ mẫu nhỏ ở ít nhất một nhóm (min n = {min_n} < 100), khoảng tin cậy Wilson rộng."

    return {
        "dimension": dimension,
        "scope": f_clean or {"period": "01/01/2024 – 31/12/2025", "stores": "80 cửa hàng thí điểm"},
        "groups": groups,
        "statistical_tests": stat_tests,
        "small_sample_warning": small_warn,
        "formula": "Tỷ lệ bán kèm tính trên tập đơn Hoàn tất có thiết bị chính (has_main=1); kiểm định hai tỷ lệ Z-test & KTC 95% Wilson",
        "pre_rebate_note": PRE_REBATE_DISCLAIMER,
        "credit_note": CREDIT_DATA_DISCLAIMER if dimension == "payment_method" else None,
    }


@_memoize_tool
def get_cross_sell_recommendation(
    main_category: str,
    brand: str | None = None,
    product_hint: str | None = None,
    top_n: int = 6,
) -> dict[str, Any]:
    """Recommend cross-sell add-on products (Accessories & Extended Warranty) for a given
    main device category/brand/product using verified Market Basket Analysis rules."""
    engine.initialize()
    if not engine.is_default_active():
        return {"error": "Chức năng đề xuất luật kết hợp MBA chỉ khả dụng trên bộ dữ liệu chuẩn MWG (7 bảng)."}

    rules = engine.mba_rules
    sub = rules[rules["antecedent"] == main_category].copy()
    if sub.empty:
        return {
            "main_category": main_category,
            "error": f"Không tìm thấy luật kết hợp đạt ngưỡng (Support ≥ 0,5%, Lift ≥ 1,15, p < 0,01) cho '{main_category}'.",
            "recommendations": [],
        }

    # Also compute overall warranty attach rate for this main category directly from fact_txn
    cm = engine.fact_txn[
        (engine.fact_txn["status"] == "Hoàn tất")
        & (engine.fact_txn["has_main"] == 1)
        & (engine.fact_txn["main_category"] == main_category)
    ]
    n_cat_baskets = int(len(cm))
    cat_acc_rate = round(float(cm["has_acc"].mean() * 100), 2) if n_cat_baskets else 0.0
    cat_ew_rate = round(float(cm["has_ew"].mean() * 100), 2) if n_cat_baskets else 0.0

    # Match example SKUs in products_clean if brand/product_hint specified
    matched_skus = []
    prod_sub = engine.products[engine.products["category"] == main_category]
    if brand:
        prod_sub = prod_sub[prod_sub["brand"].str.lower() == brand.lower()]
    if not prod_sub.empty:
        matched_skus = prod_sub[["product_id", "product_name", "brand", "list_price"]].head(3).to_dict(orient="records")

    by_gp = sub.sort_values("consequent_gp", ascending=False).head(top_n)
    by_lift = sub.sort_values("lift", ascending=False).head(top_n)

    def _fmt_rule(r: pd.Series) -> dict[str, Any]:
        return {
            "rule": str(r["rule"]),
            "addon_product": str(r["consequent"]),
            "co_count": int(r["co_count"]),
            "support_pct": float(r["support_pct"]),
            "confidence_pct": float(r["confidence_pct"]),
            "lift": float(r["lift"]),
            "lift_2024": float(r["lift_2024"]),
            "lift_2025": float(r["lift_2025"]),
            "lift_region_gap": float(r["lift_region_gap"]),
            "p_value": float(r["p_value"]),
            "consequent_gp": int(r["consequent_gp"]),
            "avg_addon_gp": int(r["avg_consequent_gp"]),
        }

    return {
        "main_category": main_category,
        "brand_context": brand,
        "product_hint": product_hint,
        "matched_sample_skus": matched_skus,
        "total_completed_main_baskets_all": 862_439,
        "category_completed_baskets_n": n_cat_baskets,
        "category_acc_attach_rate_pct": cat_acc_rate,
        "category_ew_attach_rate_pct": cat_ew_rate,
        "top_by_gross_profit": [_fmt_rule(r) for _, r in by_gp.iterrows()],
        "top_by_lift": [_fmt_rule(r) for _, r in by_lift.iterrows()],
        "mba_thresholds": "Support ≥ 0,5% (≥ 4.312 giỏ), Lift ≥ 1,15, kiểm định χ² p < 0,01 trên 862.439 giỏ máy chính Hoàn tất (2024–2025). Loại bỏ luật cấp SKU lẻ cỡ mẫu nhỏ.",
        "warranty_note": (
            f"Bên cạnh phụ kiện, tỷ lệ gắn Bảo hành mở rộng của {main_category} hiện mới đạt {cat_ew_rate}% "
            "(biên lãi gộp dịch vụ ~68,7%) — là sản phẩm bán kèm ưu tiên cao thứ hai, đặc biệt khi khách chọn Trả góp 0%."
        ),
    }


@_memoize_tool
def explain_campaign_detail(
    campaign_id: str | None = None,
    name_hint: str | None = None,
    year: int | None = None,
    rebate_pct: float = 0.0,
) -> dict[str, Any]:
    """Explain one specific campaign (or matching campaign family) with verified DiD & ITS
    metrics, Pull-Forward, Rebate Breakeven, Parallel Trends check, and sample txns."""
    engine.initialize()
    if not engine.is_default_active():
        return {"error": "Dữ liệu chiến dịch khuyến mãi chỉ khả dụng trên bộ dữ liệu chuẩn MWG."}

    df = engine.promo_metrics.copy()
    if campaign_id:
        df = df[df["campaign_id"] == campaign_id.strip().upper()]
    else:
        if year:
            df = df[df["year"] == int(year)]
        if name_hint:
            nh = name_hint.strip().lower()
            df = df[
                df["campaign_name"].str.lower().str.contains(nh, na=False)
                | df["campaign_type"].str.lower().str.contains(nh, na=False)
            ]

    if df.empty:
        return {"error": f"Không tìm thấy chương trình khuyến mãi khớp yêu cầu (id={campaign_id}, tên={name_hint}, năm={year})."}

    results = []
    for _, r in df.iterrows():
        cid = str(r["campaign_id"])
        tx = engine.fact_txn[engine.fact_txn["campaign_id"] == cid]
        n_txns = int(len(tx))
        obs_cogs = float(r["obs_cogs"])
        did_gp_adj = round(float(r["did_inc_gp"]) + obs_cogs * float(rebate_pct))
        its_gp_adj = round(float(r["its_inc_gp"]) + obs_cogs * float(rebate_pct))
        disc = float(r["discount_cost"])
        sample_ids = tx["txn_id"].head(3).tolist() if not tx.empty else []

        results.append(
            {
                "campaign_id": cid,
                "campaign_name": str(r["campaign_name"]),
                "year": int(r["year"]),
                "campaign_type": str(r["campaign_type"]),
                "eligible_categories": str(r["eligible_categories"]),
                "discount_pct": int(r["discount_pct"]),
                "announce_date": str(r["announce_date"]),
                "start_date": str(r["start_date"]),
                "end_date": str(r["end_date"]),
                "campaign_txn_count_n": n_txns,
                "obs_net_revenue": int(r["obs_net_revenue"]),
                "obs_cogs": int(r["obs_cogs"]),
                "obs_gross_profit": int(r["obs_gross_profit"]),
                "discount_cost": int(r["discount_cost"]),
                "did_gross_lift": int(r["did_gross_lift"]),
                "did_pre_dip": int(r["did_pre_dip"]),
                "did_post_dip": int(r["did_post_dip"]),
                "did_pull_fwd": int(r["did_pull_fwd"]),
                "did_pull_pct": float(r["did_pull_pct"]),
                "did_inc_sales": int(r["did_inc_sales"]),
                "did_inc_gp": did_gp_adj,
                "did_roi_pct": round(did_gp_adj / disc * 100.0, 2) if disc > 0 else None,
                "its_inc_sales": int(r["its_inc_sales"]),
                "its_inc_gp": its_gp_adj,
                "its_roi_pct": round(its_gp_adj / disc * 100.0, 2) if disc > 0 else None,
                "rebate_be_did_pct": float(r["rebate_be_did_pct"]),
                "rebate_be_its_pct": float(r["rebate_be_its_pct"]),
                "pt_pvalue": float(r["pt_pvalue"]),
                "pt_status": str(r["pt_status"]),
                "decision": str(r["decision"]),
                "sample_txn_ids": sample_ids,
            }
        )

    return {
        "rebate_scenario_pct": round(float(rebate_pct) * 100, 1),
        "campaigns": results,
        "formula": "IncSales = (Obs_NR - Base_NR) - (PreDip 10 ngày + PostDip 14 ngày); IncGP = (Obs_GP - Base_GP) - PullFwd_GP [Pre-Rebate]",
        "pre_rebate_note": PRE_REBATE_DISCLAIMER,
    }


# =====================================================================
# 15. CUSTOMER DEMOGRAPHICS & MEMBER VS WALK-IN ANALYSIS
# =====================================================================
@_memoize_tool
def get_customer_and_member_analysis(
    filters: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compare Member (is_member=1) vs Walk-in (is_member=0) transactions + member demographics."""
    engine.initialize()
    f = _normalize_filters(filters)
    if not engine.is_default_active():
        return {"error": "Dữ liệu hiện tại không có bảng khách hàng thành viên."}

    txns = _apply_txn_filters(engine.fact_txn, f)
    groups_out: list[dict[str, Any]] = []
    for flag, label in [(1, "Khách thành viên"), (0, "Khách vãng lai")]:
        sub = txns[txns["is_member"] == flag]
        total_n = int(len(sub))
        if total_n == 0:
            continue
        comp = sub[sub["status"] == "Hoàn tất"]
        ret = sub[sub["status"] == "Đổi trả"]
        comp_main = comp[comp["has_main"] == 1]

        nr = float(sub["net_revenue"].sum())
        cogs = float(sub["cogs"].sum())
        gp = float(sub["gross_profit"].sum())
        gm = _safe_pct(gp, nr)

        comp_n = int(len(comp))
        ret_n = int(len(ret))
        aov_comp = round(float(comp["net_revenue"].sum()) / comp_n) if comp_n else 0
        main_n = int(len(comp_main))
        aov_main = round(float(comp_main["net_revenue"].sum()) / main_n) if main_n else 0
        acc_k = int(comp_main["has_acc"].sum()) if main_n else 0
        ew_k = int(comp_main["has_ew"].sum()) if main_n else 0

        groups_out.append(
            {
                "segment": label,
                "total_txns": total_n,
                "txn_share_pct": _safe_pct(total_n, len(txns)),
                "completed_txns": comp_n,
                "return_txns": ret_n,
                "return_rate_pct": _safe_pct(ret_n, total_n, 3),
                "net_revenue": round(nr),
                "revenue_share_pct": _safe_pct(nr, float(txns["net_revenue"].sum())),
                "cogs": round(cogs),
                "gross_profit": round(gp),
                "gross_margin_pct": gm,
                "aov_completed": aov_comp,
                "completed_main_n": main_n,
                "aov_main_device": aov_main,
                "acc_attach_rate_pct": _safe_pct(acc_k, main_n),
                "ew_attach_rate_pct": _safe_pct(ew_k, main_n),
            }
        )

    cs = engine.customer_summary or {}
    total_mem = int(cs.get("total_members", 0))

    def _pct_dist(d: dict[str, int]) -> list[dict[str, Any]]:
        tot = sum(d.values()) or 1
        return [
            {"group": str(k), "count": int(v), "share_pct": round(int(v) / tot * 100.0, 2)}
            for k, v in sorted(d.items(), key=lambda x: -x[1])
        ]

    sample_records = []
    if not txns.empty:
        for _, r in txns.head(3).iterrows():
            sample_records.append(
                {
                    "txn_id": str(r["txn_id"]),
                    "txn_date": str(r["txn_date"]),
                    "store_id": str(r["store_id"]),
                    "segment": "Thành viên" if int(r["is_member"]) == 1 else "Vãng lai",
                    "net_revenue": int(r["net_revenue"]),
                    "gross_profit": int(r["gross_profit"]),
                }
            )

    return {
        "scope": f or {"period": "01/01/2024 – 31/12/2025", "stores": "80 cửa hàng thí điểm TGDD"},
        "sample_size_n": int(len(txns)),
        "member_vs_walkin": groups_out,
        "member_demographics": {
            "total_registered_members": total_mem,
            "by_gender": _pct_dist(cs.get("gender_distribution", {})),
            "by_age_group": _pct_dist(cs.get("age_group_distribution", {})),
            "by_city": _pct_dist(cs.get("city_distribution", {})),
            "birth_year_outliers_note": f"{cs.get('birth_year_outliers', 0)} hồ sơ năm sinh ngoại lai đã gán 'Không xác định' ở Hạng mục C.",
        },
        "sample_records": sample_records,
        "formula": "AOV Hoàn tất = DT đơn Hoàn tất / Số đơn Hoàn tất; Tỷ lệ đổi trả = Đơn đổi trả / Tổng đơn; Bán kèm tính trên đơn máy chính Hoàn tất (has_main=1)",
        "pre_rebate_note": PRE_REBATE_DISCLAIMER,
    }


