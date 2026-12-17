"""Vercel-optimized Data Engine: loads pre-verified clean TGDD data_bundle/ (<1.5s cold start)."""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

import pandas as pd

from backend.config import DATA_BUNDLE_DIR
from backend.npz_codec import load_df_npz


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


@dataclass
class UploadedDataset:
    dataset_id: str
    name: str
    filename: str
    uploaded_at: str
    analyzed_at: str
    sha256: str
    size_bytes: int
    row_count: int
    column_count: int
    validation_status: str
    column_mapping: dict[str, str | None]
    quality_report: dict[str, Any]
    df_raw: pd.DataFrame
    df_norm: pd.DataFrame
    analysis_summary: dict[str, Any] = field(default_factory=dict)


class MWGDataEngine:
    def __init__(self) -> None:
        self.initialized: bool = False
        self.active_dataset_id: str = "mwg_default"
        self.uploaded_datasets: dict[str, UploadedDataset] = {}

        self.stores: pd.DataFrame = pd.DataFrame()
        self.staff: pd.DataFrame = pd.DataFrame()
        self.products: pd.DataFrame = pd.DataFrame()
        self.campaigns: pd.DataFrame = pd.DataFrame()
        self.customer_summary: dict[str, Any] = {}
        self.fact_cube: pd.DataFrame = pd.DataFrame()
        self.fact_txn: pd.DataFrame = pd.DataFrame()
        self.promo_metrics: pd.DataFrame = pd.DataFrame()
        self.mba_rules: pd.DataFrame = pd.DataFrame()
        self.exact_sku_installment: dict[str, Any] = {}
        self.oos_samples: pd.DataFrame = pd.DataFrame()
        self.reconciliation: dict[str, Any] = {}

    def initialize(self, force_rebuild: bool = False) -> None:
        if self.initialized and not force_rebuild:
            return
        t0 = time.time()
        self.stores = pd.read_json(DATA_BUNDLE_DIR / "stores.json")
        self.staff = pd.read_json(DATA_BUNDLE_DIR / "staff.json")
        self.products = pd.read_json(DATA_BUNDLE_DIR / "products.json")
        self.campaigns = pd.read_json(DATA_BUNDLE_DIR / "campaigns.json")
        self.promo_metrics = pd.read_json(DATA_BUNDLE_DIR / "promo_metrics.json")
        self.mba_rules = pd.read_json(DATA_BUNDLE_DIR / "mba_rules.json")
        self.oos_samples = pd.read_json(DATA_BUNDLE_DIR / "oos_samples.json")

        self.fact_cube = load_df_npz(DATA_BUNDLE_DIR / "fact_cube")
        self.fact_txn = load_df_npz(DATA_BUNDLE_DIR / "fact_txn")

        self.customer_summary = json.loads((DATA_BUNDLE_DIR / "customer_summary.json").read_text(encoding="utf-8"))
        self.exact_sku_installment = json.loads((DATA_BUNDLE_DIR / "exact_sku_installment.json").read_text(encoding="utf-8"))
        self.reconciliation = json.loads((DATA_BUNDLE_DIR / "reconciliation.json").read_text(encoding="utf-8"))

        self.initialized = True
        self.reconciliation["last_loaded_at"] = _utc_now_iso()
        self.reconciliation["load_seconds"] = round(time.time() - t0, 2)

    def is_default_active(self) -> bool:
        return self.active_dataset_id == "mwg_default"

    @property
    def active_uploaded(self) -> UploadedDataset | None:
        if self.is_default_active():
            return None
        return self.uploaded_datasets.get(self.active_dataset_id)

    def set_active_dataset(self, dataset_id: str) -> dict[str, Any]:
        if dataset_id == "mwg_default":
            self.active_dataset_id = "mwg_default"
            return self.get_active_dataset_info()
        if dataset_id not in self.uploaded_datasets:
            raise KeyError(f"Không tìm thấy tập dữ liệu: {dataset_id}")
        self.active_dataset_id = dataset_id
        return self.get_active_dataset_info()

    def register_uploaded_dataset(self, ds: UploadedDataset, activate: bool = True) -> None:
        self.uploaded_datasets[ds.dataset_id] = ds
        if activate:
            self.active_dataset_id = ds.dataset_id

    def list_datasets(self) -> list[dict[str, Any]]:
        self.initialize()
        items = [
            {
                "dataset_id": "mwg_default",
                "name": "TGDD Chính thức (Hạng mục C — 80 cửa hàng, 2024–2025)",
                "source_type": "official_stage_c",
                "is_active": self.is_default_active(),
                "row_count": self.reconciliation["row_counts"]["total_clean_rows"],
                "txn_count": self.reconciliation["row_counts"]["transactions"],
                "analyzed_at": self.reconciliation.get("last_loaded_at"),
                "reconciliation_status": self.reconciliation["checks"]["status"],
            }
        ]
        for ds in self.uploaded_datasets.values():
            items.append(
                {
                    "dataset_id": ds.dataset_id,
                    "name": ds.name,
                    "source_type": "uploaded_csv",
                    "is_active": self.active_dataset_id == ds.dataset_id,
                    "row_count": ds.row_count,
                    "txn_count": ds.analysis_summary.get("total_txns", ds.row_count),
                    "analyzed_at": ds.analyzed_at,
                    "reconciliation_status": ds.validation_status,
                }
            )
        return items

    def get_active_dataset_info(self) -> dict[str, Any]:
        self.initialize()
        if self.is_default_active():
            return {
                "dataset_id": "mwg_default",
                "name": "TGDD Chính thức (Hạng mục C — 80 cửa hàng, 2024–2025)",
                "source_type": "official_stage_c",
                "source_path": "data_bundle/ (Stage C Clean Marts — Read-Only)",
                "date_range": "01/01/2024 – 31/12/2025",
                "row_count": self.reconciliation["row_counts"]["total_clean_rows"],
                "txn_count": self.reconciliation["row_counts"]["transactions"],
                "line_count": self.reconciliation["row_counts"]["transaction_lines"],
                "store_count": int(len(self.stores)),
                "reconciliation_status": self.reconciliation["checks"]["status"],
                "analyzed_at": self.reconciliation.get("last_loaded_at"),
            }
        ds = self.uploaded_datasets[self.active_dataset_id]
        return {
            "dataset_id": ds.dataset_id,
            "name": ds.name,
            "source_type": "uploaded_csv",
            "source_path": ds.filename,
            "date_range": ds.analysis_summary.get("date_range", "Không xác định"),
            "row_count": ds.row_count,
            "txn_count": ds.analysis_summary.get("total_txns", ds.row_count),
            "line_count": ds.row_count,
            "store_count": ds.analysis_summary.get("store_count", 0),
            "reconciliation_status": ds.validation_status,
            "analyzed_at": ds.analyzed_at,
        }


engine = MWGDataEngine()
