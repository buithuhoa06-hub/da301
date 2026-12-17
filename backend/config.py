"""Vercel-ready self-contained configuration (zero absolute local paths)."""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

from dotenv import load_dotenv

APP_ROOT = Path(__file__).resolve().parent.parent


def _resolve_data_bundle_dir() -> Path:
    for cand in (
        APP_ROOT / "data_bundle",
        Path.cwd() / "data_bundle",
        Path("/var/task/data_bundle"),
    ):
        if cand.exists():
            return cand
    return APP_ROOT / "data_bundle"


DATA_BUNDLE_DIR = _resolve_data_bundle_dir()
PUBLIC_DIR = APP_ROOT / "public"
FRONTEND_DIR = PUBLIC_DIR  # compatibility alias
UPLOADS_DIR = Path(tempfile.gettempdir()) / "tgdd_uploads"
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)

load_dotenv(APP_ROOT / ".env", override=False)

MAIN_DEVICE_CATEGORIES = [
    "Điện thoại",
    "Laptop",
    "Máy tính bảng",
    "Đồng hồ thông minh",
]

ADDON_CATEGORIES = [
    "Phụ kiện",
    "Dịch vụ bảo hành",
]

PRE_REBATE_DISCLAIMER = (
    "Lưu ý: Toàn bộ giá vốn (COGS) và lợi nhuận gộp trong hệ thống ghi nhận theo giá vốn bình quân "
    "ghi sổ (Pre-Rebate), chưa bao gồm các khoản hỗ trợ/chiết khấu sau kỳ (Rebate/Sell-out support) từ hãng."
)

CREDIT_DATA_DISCLAIMER = (
    "Lưu ý: Dữ liệu POS nội bộ không chứa biến thu nhập khách hàng hoặc tỷ lệ nợ xấu tín dụng từ công ty tài chính; "
    "mọi nhận định về Trả góp 0% chỉ giới hạn trên hành vi giỏ hàng, Exact-SKU Matching và tỷ lệ đổi trả thực tế."
)


def get_runtime_gemini_key() -> str | None:
    key = os.getenv("GEMINI_API_KEY", "").strip()
    return key if key else None
