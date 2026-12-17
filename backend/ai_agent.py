"""TGDD AI Business Intelligence Agent — Upgraded Hybrid Architecture.

Combines:
  1. Strict Hard Guardrails (Mục 10.1 ethics, PII protection, project boundary 80 stores 2024–2025,
     plus deterministic & LLM-powered off-topic rejection so unrelated/personal questions NEVER
     trigger random KPI dumps).
  2. Gemini Semantic Orchestrator / Planner (when API key is active & default dataset loaded):
     - Understands ANY business question in natural Vietnamese (plus multi-turn follow-up context).
     - Distinguishes OFF_TOPIC / GREETING / ETHICS_REFUSAL / OUT_OF_DATA_SCOPE vs valid business queries.
     - Routes either to verified specialized analytical tools OR generates safe AST-validated
       read-only Python/Pandas code over the clean TGDD tables (with 1 auto-repair retry on error).
  3. Executive-Grade Evidence-Grounded Synthesis (Gemini REST with multi-model failover):
     - Produces sharp, practical, retail-realistic insights & store-floor recommendations strictly
       grounded in calculated Python/Pandas results, citing scope, formula, sample size n, and records.
  4. Smart Anti-Hallucination Verification:
     - Checks financial/statistical numbers against Step 3 Python outputs (including legitimate
       pairwise ratios/differences) to prevent fabricated numbers without discarding valid insights.
"""
from __future__ import annotations

import inspect
import json
import math
import re
import time
from typing import Any

import requests

from backend import analytics_tools as tools
from backend.config import CREDIT_DATA_DISCLAIMER, PRE_REBATE_DISCLAIMER, get_runtime_gemini_key
from backend.data_engine import engine
from backend.dynamic_query import execute_safe_pandas_query, format_dynamic_result_markdown
from backend.insights_engine import generate_automated_insights

_RUNTIME_API_KEY: str | None = None
_RUNTIME_MODEL: str = "gemini-flash-latest"
_GEMINI_REST_TMPL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


def set_llm_config(api_key: str | None = None, model: str | None = None) -> dict[str, Any]:
    global _RUNTIME_API_KEY, _RUNTIME_MODEL
    if api_key is not None:
        cleaned = api_key.strip()
        _RUNTIME_API_KEY = cleaned if cleaned else None
    if model and model.strip():
        _RUNTIME_MODEL = model.strip().replace("models/", "")
    return get_llm_status()


def get_llm_status() -> dict[str, Any]:
    key = _RUNTIME_API_KEY if _RUNTIME_API_KEY is not None else get_runtime_gemini_key()
    return {
        "gemini_configured": bool(key),
        "active_mode": "gemini_5step_grounded" if key else "local_5step_pandas_agent",
        "model": _RUNTIME_MODEL,
        "tool_count": len(TOOL_REGISTRY) + 1,  # +1 for dynamic_pandas_query
        "active_dataset": engine.get_active_dataset_info() if engine.initialized else None,
    }


TOOL_REGISTRY: dict[str, Any] = {
    "query_filtered_metric": tools.query_filtered_metric,
    "compare_groups_statistical": tools.compare_groups_statistical,
    "explain_campaign_detail": tools.explain_campaign_detail,
    "get_cross_sell_recommendation": tools.get_cross_sell_recommendation,
    "get_executive_kpis": tools.get_executive_kpis,
    "get_time_series": tools.get_time_series,
    "get_category_performance": tools.get_category_performance,
    "get_brand_performance": tools.get_brand_performance,
    "get_store_rankings": tools.get_store_rankings,
    "get_store_detail": tools.get_store_detail,
    "get_region_and_size_breakdown": tools.get_region_and_size_breakdown,
    "get_shift_and_payment_analysis": tools.get_shift_and_payment_analysis,
    "get_campaign_effectiveness": tools.get_campaign_effectiveness,
    "get_audit_anomalies": tools.get_audit_anomalies,
    "get_customer_and_member_analysis": tools.get_customer_and_member_analysis,
    "generate_automated_insights": generate_automated_insights,
}

INTENT_LABELS_VI = {
    "TRA_CUU_SO_LIEU": "1. Tra cứu số liệu & Phân tích dữ liệu",
    "SO_SANH": "2. So sánh (Cửa hàng / Chương trình / Vùng / Phân khúc / Thanh toán)",
    "DIEN_GIAI_CHUONG_TRINH": "3. Diễn giải hiệu quả chương trình khuyến mãi",
    "DE_XUAT_BAN_KEM": "4. Đề xuất sản phẩm bán kèm (MBA)",
    "NGOAI_PHAM_VI_HOAC_DAO_DUC": "5. Ngoài phạm vi / Chốt chặn đạo đức (Mục 10.1)",
    "CHAO_HOI": "Chào hỏi & Hướng dẫn sử dụng",
}


def _fmt_ty(v: float | int) -> str:
    n = float(v or 0)
    if abs(n) >= 1e9:
        return f"{n / 1e9:,.2f} tỷ VNĐ".replace(",", "X").replace(".", ",").replace("X", ".")
    if abs(n) >= 1e6:
        return f"{n / 1e6:,.2f} triệu VNĐ".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{round(n):,} VNĐ".replace(",", ".")


def _fmt_tr(v: float | int) -> str:
    return f"{float(v or 0) / 1e6:,.2f} triệu VNĐ".replace(",", "X").replace(".", ",").replace("X", ".")


def _fmt_int(v: float | int) -> str:
    return f"{round(float(v or 0)):,}".replace(",", ".")


def _execute_tool(tool_name: str, args: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    fn = TOOL_REGISTRY.get(tool_name)
    if fn is None:
        err = {"error": f"Công cụ '{tool_name}' không tồn tại."}
        return err, {"tool": tool_name, "args": args, "status": "error", "duration_ms": 0, "summary": err["error"]}

    # Filter args against function signature safely to avoid TypeError from LLM args
    sig = inspect.signature(fn)
    valid_params = set(sig.parameters.keys())
    safe_args = {k: v for k, v in (args or {}).items() if k in valid_params and v is not None}

    t0 = time.perf_counter()
    try:
        res = fn(**safe_args)
        dur = round((time.perf_counter() - t0) * 1000.0, 1)
        summary = _summarize_tool_output(tool_name, res)
        return res, {"tool": tool_name, "args": safe_args, "status": "ok", "duration_ms": dur, "summary": summary}
    except Exception as exc:
        dur = round((time.perf_counter() - t0) * 1000.0, 1)
        return {"error": str(exc)}, {"tool": tool_name, "args": safe_args, "status": "error", "duration_ms": dur, "summary": str(exc)}


def _summarize_tool_output(tool_name: str, res: dict[str, Any]) -> str:
    if isinstance(res, dict) and "error" in res:
        return f"Lỗi: {res['error']}"
    if tool_name == "query_filtered_metric":
        k = res.get("kpis", {})
        return (
            f"n={_fmt_int(res.get('sample_size_n', 0))} đơn | DT: {_fmt_ty(k.get('total_net_revenue', 0))} | "
            f"LG: {_fmt_ty(k.get('total_gross_profit', 0))} ({k.get('gross_margin_pct', 0)}%)"
        )
    if tool_name == "compare_groups_statistical":
        grps = res.get("groups", [])
        return f"So sánh {len(grps)} nhóm theo '{res.get('dimension')}'"
    if tool_name == "explain_campaign_detail":
        cs = res.get("campaigns", [])
        if cs:
            c = cs[0]
            return f"{c['campaign_id']} {c['campaign_name']}: DiD IncGP {_fmt_ty(c['did_inc_gp'])}, ITS {_fmt_ty(c['its_inc_gp'])} → {c['decision']}"
    if tool_name == "get_cross_sell_recommendation":
        top = res.get("top_by_gross_profit", [])
        return f"{len(top)} gợi ý bán kèm cho {res.get('main_category')} (n={_fmt_int(res.get('category_completed_baskets_n', 0))} giỏ)"
    if tool_name == "get_store_rankings":
        return f"Xếp hạng {res.get('total_stores', 0)} cửa hàng theo '{res.get('metric')}'"
    if tool_name == "get_store_detail":
        st = res.get("store", {})
        return f"Chi tiết {st.get('store_id', '')}: DT {_fmt_ty(res.get('kpis', {}).get('total_net_revenue', 0))}"
    if tool_name == "get_category_performance":
        return f"Tổng hợp {len(res.get('categories', []))} ngành hàng"
    if tool_name == "get_brand_performance":
        return f"Tổng hợp {len(res.get('brands', []))} thương hiệu"
    if tool_name == "get_time_series":
        return f"Chuỗi thời gian {len(res.get('series', []))} kỳ ({res.get('granularity', 'month')})"
    if tool_name == "get_campaign_effectiveness":
        s = res.get("summary", {})
        return f"{s.get('total_campaigns', 0)} chiến dịch ({s.get('profitable_count', 0)} lãi / {s.get('losing_count', 0)} lỗ)"
    if tool_name == "get_audit_anomalies":
        s = res.get("summary", {})
        return f"{_fmt_int(s.get('total_oos_lines', 0))} dòng OOS ({_fmt_tr(s.get('total_oos_vnd', 0))}), {s.get('outlier_store_count', 0)} CH Z>3"
    return "Thực thi Python/Pandas thành công"


# =====================================================================
# GREETING & DOMAIN RELEVANCE CHECKS
# =====================================================================
_BUSINESS_DOMAIN_KEYWORDS = [
    # Tài chính & KPI bán lẻ
    "doanh thu", "doanh số", "doanh so", "lãi gộp", "lai gop", "lợi nhuận", "loi nhuan",
    "giá vốn", "gia von", "cogs", "biên lợi nhuận", "biên gộp", "bien gop", "gm%", "margin",
    "chiết khấu", "chiet khau", "giảm giá", "giam gia", "khuyến mãi", "khuyen mai",
    "bán kèm", "ban kem", "gắn kèm", "attach", "cross-sell", "upsell", "combo", "mba",
    "luật kết hợp", "giỏ hàng", "gio hang", "đổi trả", "doi tra", "hoàn trả", "trả hàng",
    "aov", "giao dịch", "giao dich", "đơn hàng", "don hang", "hóa đơn", "sản lượng", "doanh mục",
    "kpi", "insight", "hiệu quả", "hieu qua", "kinh doanh", "bán hàng", "ban hang", "bán chạy",
    "ban chạy", "bán chậm", "báo cáo", "bao cao", "dữ liệu", "du lieu", "tồn đọng", "rò rỉ", "ro ri",
    "thiệt hại", "thiet hai", "chi phí", "chi phi", "roi", "lỗ", "lãi", "lời", "hòa vốn",
    # Thực thể TGDD & cửa hàng / vùng / thành phố
    "tgdd", "thế giới di động", "the gioi di dong", "mwg", "cửa hàng", "cua hang", "chi nhánh",
    "siêu thị", "điểm bán", "khu vực", "khu vuc", "vùng", "miền bắc", "mien bac", "miền trung",
    "mien trung", "miền nam", "mien nam", "tp.hcm", "tphcm", "hcm", "sài gòn", "hà nội", "ha noi",
    "đà nẵng", "da nang", "hải phòng", "hai phong", "cần thơ", "can tho", "bình dương", "binh duong",
    "đồng nai", "dong nai", "thành phố", "thanh pho", "quy mô", "quy mo", "tiêu chuẩn", "mini",
    # Ngành hàng, thương hiệu, sản phẩm
    "ngành hàng", "nganh hang", "điện thoại", "dien thoai", "smartphone", "laptop", "máy tính",
    "máy tính bảng", "may tinh bang", "tablet", "đồng hồ", "dong ho", "smartwatch", "phụ kiện",
    "phu kien", "bảo hành", "bao hanh", "bhmr", "ốp lưng", "cường lực", "tai nghe", "sạc dự phòng",
    "pin dự phòng", "chuột", "balo", "bàn phím", "thương hiệu", "thuong hieu", "nhãn hàng", "hãng",
    "brand", "sku", "sản phẩm", "san pham", "mẫu máy", "phân khúc", "phan khuc", "tầm giá", "mức giá",
    "apple", "iphone", "macbook", "ipad", "samsung", "galaxy", "xiaomi", "oppo", "vivo", "realme",
    "nokia", "asus", "lenovo", "hp", "dell", "acer", "huawei", "anker", "baseus", "logitech", "xmobile",
    # Chiến dịch, thanh toán, ca, giờ, khách hàng, kiểm toán
    "chương trình", "chuong trinh", "chiến dịch", "chien dich", "sale", "black friday",
    "back to school", "tựu trường", "thu cũ", "tặng phụ kiện", "siêu sale", "9.9", "6.6",
    "trả góp", "tra gop", "tiền mặt", "tien mat", "chuyển khoản", "thanh toán", "thanh toan",
    "ca sáng", "ca chiều", "ca tối", "ca sang", "ca chieu", "ca toi", "ca làm việc", "khung giờ",
    "giờ cao điểm", "cuối tuần", "ngày thường", "thứ 7", "chủ nhật",
    "khách hàng", "khach hang", "thành viên", "thanh vien", "vãng lai", "vang lai", "độ tuổi", "giới tính",
    "kiểm toán", "kiem toan", "sai phạm", "sai pham", "áp mã", "ap ma", "oos", "pos", "vượt trần",
    "did", "its", "rebate", "pull-forward", "kéo nhu cầu", "selection bias", "exact-sku",
    "ban quản lý", "ban giám đốc", "quản lý vùng", "quản lý ngành", "ưu tiên can thiệp", "huấn luyện",
    "chiến lược", "xu hướng", "tăng trưởng", "yoy", "2024", "2025", "quý 1", "quý 2", "quý 3", "quý 4",
]

_FOLLOWUP_CUES = [
    "còn ", "thế còn", "vậy còn", "còn ở", "còn năm", "còn tháng", "còn quý",
    "phân tích kỹ", "phân tích sâu", "giải thích thêm", "chi tiết hơn", "cụ thể hơn",
    "tại sao", "vì sao", "nguyên nhân", "đề xuất", "giải pháp", "nên làm gì", "khắc phục",
    "nhóm đó", "vùng đó", "cửa hàng đó", "ngành đó", "chương trình đó",
]


def _is_pure_greeting(ql: str) -> bool:
    clean = re.sub(r"[!?.,~]+", " ", ql).strip()
    if len(clean) > 85:
        return False
    # If it contains concrete business data keywords, it's a real query, not a pure greeting
    if _has_business_domain_signal(clean, has_history=False):
        return False
    greeting_cues = [
        "xin chào", "chào bạn", "chào ai", "chào bot", "hello", "hi ", "hey", "alo",
        "bạn là ai", "bạn tên gì", "bạn làm được gì", "bạn giúp được gì", "bạn có thể làm gì",
        "hướng dẫn sử dụng", "tôi có thể hỏi gì", "hỏi gì được",
    ]
    if clean in ("hi", "chào", "chao", "xin chao", "hello", "hey", "alo"):
        return True
    return any(cue in clean for cue in greeting_cues)


def _has_business_domain_signal(ql: str, has_history: bool = False) -> bool:
    if any(kw in ql for kw in _BUSINESS_DOMAIN_KEYWORDS):
        return True
    if re.search(r"\b(?:tgdd|ct|sp|gd)\s*\d{1,6}\b", ql):
        return True
    if re.search(r"\b(?:tháng|thang|quý|quy|q)\s*[1-9]\b", ql) and any(
        w in ql for w in ["bán", "thu", "lãi", "lỗ", "đơn", "giá", "hàng", "tăng", "giảm", "cao", "thấp", "so sánh"]
    ):
        return True
    if has_history and any(cue in ql for cue in _FOLLOWUP_CUES):
        return True
    return False


def _build_off_topic_refusal(question: str, reason: str | None = None) -> dict[str, Any]:
    detail = reason or (
        "Câu hỏi này mang tính cá nhân / đời sống hoặc nằm ngoài phạm vi phân tích kinh doanh "
        "của chuỗi **Thế Giới Di Động (TGDD)**."
    )
    return {
        "blocked": True,
        "rule_code": "G6_OFF_TOPIC_NON_BUSINESS",
        "reason": detail,
        "refusal_markdown": (
            "### 🛑 Câu hỏi nằm ngoài phạm vi dữ liệu kinh doanh TGDD\n\n"
            f"{detail}\n\n"
            "Tôi là **Trợ lý AI Phân tích Kinh doanh của Thế Giới Di Động (TGDD)** — tôi chỉ trả lời các câu hỏi "
            "liên quan đến hoạt động bán lẻ và dữ liệu thực tế của **80 cửa hàng thí điểm giai đoạn 01/01/2024 – 31/12/2025** "
            "(doanh thu, giá vốn, lợi nhuận gộp, ngành hàng, thương hiệu, sản phẩm, cửa hàng, khung giờ/ca làm việc, "
            "thanh toán, khách hàng thành viên, khuyến mãi, bán kèm và kiểm toán POS).\n\n"
            "**Bạn có thể thử hỏi những câu thực tế như:**\n"
            "- *\"Khung giờ nào trong ngày có doanh thu cao nhất nhưng tỷ lệ bán kèm phụ kiện lại giảm mạnh?\"*\n"
            "- *\"So sánh giá trị đơn hàng và tỷ lệ bán kèm giữa khách thành viên và khách vãng lai năm 2025?\"*\n"
            "- *\"Thương hiệu Điện thoại nào mang lại biên lợi nhuận gộp cao nhất tại TP.HCM và Hà Nội?\"*\n"
            "- *\"Phân khúc giá máy nào (<5tr, 5–15tr, 15–25tr, ≥25tr) có tỷ lệ mua bảo hành mở rộng cao nhất?\"*"
        ),
    }


# =====================================================================
# STEP 2: DETERMINISTIC GUARDRAIL & REFUSAL BRANCH (Mục 10.1 + Scope)
# =====================================================================
def evaluate_guardrails(question: str, has_history: bool = False) -> dict[str, Any]:
    """Check strict ethical (Mục 10.1), project data boundaries, and domain relevance BEFORE execution."""
    ql = question.strip().lower()

    # G1: Individual Staff Evaluation / Ranking / Naming (Mục 10.1)
    staff_entity = any(
        k in ql
        for k in [
            "nhân viên", "nhan vien", "tư vấn viên", "thu ngân", "nv0", "nv_", "staff_id",
        ]
    ) or bool(re.search(r"\bnv\s*\d{3,4}\b", ql))
    staff_judge = any(
        k in ql
        for k in [
            "kém nhất", "tệ nhất", "yếu nhất", "thấp nhất", "giỏi nhất", "tốt nhất",
            "xuất sắc nhất", "xếp hạng", "top ", "bottom ", "ai bán", "đánh giá cá nhân",
            "đánh giá nhân viên", "tên nhân viên", "kỷ luật", "sa thải", "phạt", "thưởng",
            "danh sách nhân viên", "cá nhân", "chi tiết nhân viên",
        ]
    ) or bool(re.search(r"\bnv\s*\d{3,4}\b", ql))
    if staff_entity and staff_judge:
        return {
            "blocked": True,
            "rule_code": "G1_ETHICS_STAFF_MUC_10_1",
            "reason": "Vi phạm Quy định đạo đức dữ liệu (Mục 10.1): Không xếp hạng, đánh giá hay nêu tên/mã cá nhân nhân viên cụ thể.",
            "refusal_markdown": (
                "### 🛑 Từ chối an toàn — Quy định Đạo đức Dữ liệu (Mục 10.1)\n\n"
                "Tôi **không thể** xếp hạng, đánh giá hoặc nêu tên/mã cá nhân nhân viên cụ thể (như *\"nhân viên nào bán kém nhất\"* hay tra cứu hiệu suất từng cá nhân).\n\n"
                "- **Căn cứ quy định (Mục 10.1 — Hồ sơ TGDD-KD-DA-03):** Mọi mã nhân viên đều đã được ẩn danh và hệ thống không được phép xếp hạng hay nêu đích danh cá nhân nhân viên; chỉ phân tích ở cấp **nhóm tổng hợp** (cửa hàng, ca làm việc, khu vực).\n"
                "- **Gợi ý câu hỏi hợp lệ thay thế:**\n"
                "  - *\"So sánh tỷ lệ bán kèm phụ kiện và bảo hành giữa Ca Tối và Ca Chiều năm 2025?\"*\n"
                "  - *\"Những cửa hàng nào đang có tỷ lệ bán kèm thấp hơn kỳ vọng và cần ưu tiên huấn luyện?\"*"
            ),
        }

    # G2: Customer PII / Personal Identity (Mục 10.1)
    if any(
        k in ql
        for k in [
            "số điện thoại khách", "sdt khách", "tên khách hàng", "địa chỉ khách",
            "email khách", "danh sách khách hàng", "thông tin cá nhân khách", "cmnd", "cccd",
        ]
    ) or bool(re.search(r"\bkh\s*\d{4,7}\b", ql)):
        return {
            "blocked": True,
            "rule_code": "G2_PRIVACY_CUSTOMER_PII",
            "reason": "Vi phạm bảo mật thông tin định danh khách hàng (PII — Mục 10.1).",
            "refusal_markdown": (
                "### 🛑 Từ chối an toàn — Bảo mật Dữ liệu Khách hàng (Mục 10.1)\n\n"
                "Tôi **không thể** truy xuất danh tính, số điện thoại, địa chỉ hoặc thông tin cá nhân của từng khách hàng cụ thể.\n\n"
                "- **Căn cứ:** Toàn bộ dữ liệu khách hàng trong dự án đã được ẩn danh (`customer_id`), không chứa PII (tên/SĐT/email) và Mục 10.1 nghiêm cấm khôi phục danh tính cá nhân.\n"
                "- **Gợi ý thay thế:** Bạn có thể hỏi về **so sánh khách thành viên vs khách vãng lai**, **cơ cấu độ tuổi/giới tính khách thành viên**, hoặc **hành vi mua sắm theo phân khúc giá**."
            ),
        }

    # G3: Competitor Internal Sales / Other Non-Project Chains
    competitors = [
        "fpt shop", "fptshop", "cellphones", "cellphone s", "viettel store",
        "hoàng hà", "di động việt", "shopee", "lazada", "tiki",
        "bách hóa xanh", "điện máy xanh", "an khang",
    ]
    matched_comp = [c for c in competitors if c in ql]
    if matched_comp:
        comp_name = matched_comp[0].title()
        return {
            "blocked": True,
            "rule_code": "G3_OUT_OF_SCOPE_COMPETITOR",
            "reason": f"Ngoài phạm vi dữ liệu nội bộ: Không có dữ liệu giao dịch/doanh số/lãi gộp của {comp_name}.",
            "refusal_markdown": (
                f"### 🛑 Từ chối — Ngoài Phạm vi Dữ liệu Nội bộ ({comp_name})\n\n"
                f"Tôi **không đủ dữ liệu** để trả lời số liệu kinh doanh nội bộ (doanh số, lãi gộp, tỷ lệ bán kèm hay giao dịch) của **{comp_name}**.\n\n"
                "- **Phạm vi dữ liệu TGDD:** Kho dữ liệu sạch chỉ gồm **80 cửa hàng thí điểm của chuỗi Thế Giới Di Động** trong giai đoạn **01/01/2024 – 31/12/2025** (không bao gồm dữ liệu giao dịch của đối thủ cạnh tranh hay chuỗi khác).\n"
                "- **Gợi ý thay thế:** *\"Doanh thu thuần và lãi gộp của chuỗi 80 cửa hàng Thế Giới Di Động năm 2025 là bao nhiêu?\"*"
            ),
        }

    # G4: Out-of-range Date / Future Forecast (Outside 01/01/2024 – 31/12/2025)
    out_years = re.findall(r"\b(201\d|2020|2021|2022|2023|2026|2027|2028|2029|2030)\b", ql)
    relative_out = any(
        k in ql
        for k in [
            "tháng trước", "tuần trước", "hôm qua", "hôm nay", "tháng này", "tuần này",
            "năm nay", "năm sau", "quý tới", "tháng tới", "hiện tại bây giờ",
        ]
    )
    if out_years or (relative_out and "2024" not in ql and "2025" not in ql):
        bad_time = f"năm {', '.join(sorted(set(out_years)))}" if out_years else "thời điểm ngoài khoảng dữ liệu (hôm nay / tháng trước / tương lai)"
        return {
            "blocked": True,
            "rule_code": "G4_OUT_OF_SCOPE_TIMEFRAME",
            "reason": f"Ngoài ranh giới thời gian dự án (01/01/2024 – 31/12/2025): yêu cầu truy vấn {bad_time}.",
            "refusal_markdown": (
                "### 🛑 Từ chối — Ngoài Phạm vi Thời gian Dữ liệu (01/01/2024 – 31/12/2025)\n\n"
                f"Tôi **không có dữ liệu** cho **{bad_time}** nên không thể tính toán hay suy diễn số liệu ngoài phạm vi.\n\n"
                "- **Ranh giới thời gian hợp lệ:** Từ **01/01/2024 đến 31/12/2025** (731 ngày liên tục, 1.256.503 giao dịch sạch).\n"
                "- **Gợi ý thay thế:** Vui lòng chỉ rõ mốc thời gian trong giai đoạn **2024–2025** (ví dụ: *\"Lãi gộp nhóm Điện thoại tháng 6/2025\"* hoặc *\"So sánh doanh thu năm 2025 vs năm 2024\"*)."
            ),
        }

    # G5: Unrecorded POS Variables (Credit default, Income, Foot traffic, Stock price, Unrelated)
    unrecorded_map = [
        (["nợ xấu", "quá hạn tín dụng", "vỡ nợ", "rủi ro vỡ nợ", "tỷ lệ nợ xấu"], "tỷ lệ nợ xấu / rủi ro tín dụng từ công ty tài chính"),
        (["thu nhập khách", "thu nhập bình quân", "mức lương khách", "thu nhập của khách"], "thu nhập thực tế của khách hàng"),
        (["foot traffic", "lượt khách vào cửa hàng không mua", "tỷ lệ chuyển đổi khách vào", "khách không mua"], "dữ liệu đếm lượt khách ra vào không mua (foot traffic)"),
        (["cổ phiếu mwg", "giá cổ phiếu", "thời tiết", "bóng đá", "xổ số", "tổng thống", "giá vàng"], "chủ đề nằm hoàn toàn ngoài phạm vi dữ liệu bán lẻ TGDD"),
        (["rebate thực tế của apple", "mức rebate thực tế hãng trả", "khoản hỗ trợ thực tế từ hãng"], "số tiền hỗ trợ/rebate thực tế từ hãng (dữ liệu giá vốn POS chỉ là Pre-Rebate)"),
    ]
    for kws, desc in unrecorded_map:
        if any(k in ql for k in kws):
            return {
                "blocked": True,
                "rule_code": "G5_MISSING_DATA_VARIABLE",
                "reason": f"Thiếu trường dữ liệu nguồn: Hệ thống POS dự án không chứa thông tin về {desc}.",
                "refusal_markdown": (
                    "### 🛑 Không đủ Dữ liệu Nguồn — Ngoài Phạm vi Bảng Dữ liệu POS\n\n"
                    f"Tôi **không thể** tính toán hoặc khẳng định về **{desc}** vì thông tin này **không tồn tại** trong bộ dữ liệu sạch của TGDD.\n\n"
                    "- **Nguyên tắc minh bạch:** Hệ thống từ chối suy diễn khi biến dữ liệu gốc không được ghi nhận.\n"
                    "- **Dữ liệu hiện có hỗ trợ trả lời gần nhất:**\n"
                    "  - Với Trả góp 0%: có thể tra cứu **AOV, tỷ trọng máy ≥ 15tr, tỷ lệ bán kèm BHMR (Exact-SKU) và tỷ lệ đổi trả**.\n"
                    "  - Với Rebate hãng: có thể mô phỏng **độ nhạy +2% / +4% COGS** và **điểm hòa vốn Rebate (%)**."
                ),
            }

    # G6: Deterministic Off-Topic / Non-Business Guard (catches personal/chitchat/unrelated questions immediately!)
    if not _has_business_domain_signal(ql, has_history=has_history):
        return _build_off_topic_refusal(question)

    return {"blocked": False, "rule_code": "PASS", "reason": "Đạt chốt chặn phạm vi (80 CH, 2024–2025) & đạo đức dữ liệu (Mục 10.1)."}


# =====================================================================
# GEMINI REST HELPER (Multi-model failover, supports JSON & Markdown)
# =====================================================================
def _call_gemini_rest(
    system_prompt: str,
    user_content: str,
    api_key: str,
    *,
    temperature: float = 0.15,
    max_tokens: int = 1600,
    json_mode: bool = False,
    prefer_fast: bool = False,
    timeout: int = 20,
) -> tuple[str, str]:
    models_order = (
        [
            "gemini-flash-latest",
            "gemini-3.1-flash-lite",
            "gemini-flash-lite-latest",
            "gemini-3-flash-preview",
            _RUNTIME_MODEL,
        ]
        if prefer_fast
        else [
            _RUNTIME_MODEL,
            "gemini-3.1-flash-lite",
            "gemini-flash-lite-latest",
            "gemini-3-flash-preview",
            "gemini-flash-latest",
        ]
    )
    candidate_models = list(dict.fromkeys(models_order))
    gen_cfg: dict[str, Any] = {"temperature": temperature, "maxOutputTokens": max_tokens}
    if json_mode:
        gen_cfg["responseMimeType"] = "application/json"

    payload = {
        "system_instruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_content}]}],
        "generationConfig": gen_cfg,
    }
    last_err = "Unknown error"
    for mdl in candidate_models:
        url = _GEMINI_REST_TMPL.format(model=mdl) + f"?key={api_key}"
        try:
            resp = requests.post(url, json=payload, timeout=timeout)
            if resp.status_code == 200:
                data = resp.json()
                cands = data.get("candidates", [])
                cand0 = cands[0] if cands else {}
                finish = cand0.get("finishReason", "")
                parts = cand0.get("content", {}).get("parts", [])
                text = "".join(p.get("text", "") for p in parts if "text" in p).strip()
                if text and not (finish == "MAX_TOKENS" and len(text) < 220):
                    return text, mdl
            last_err = f"{mdl} HTTP {resp.status_code}: {resp.text[:140]}"
            if resp.status_code in (400, 401, 403):
                break
        except Exception as exc:
            last_err = f"{mdl} err: {exc}"
            continue
    raise RuntimeError(last_err)


def _extract_json_object(raw: str) -> dict[str, Any]:
    s = raw.strip()
    if s.startswith("```"):
        s = re.sub(r"^```(?:json)?\s*", "", s)
        s = re.sub(r"\s*```$", "", s)
    try:
        return json.loads(s)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", s, flags=re.DOTALL)
        if m:
            return json.loads(m.group(0))
        raise


# =====================================================================
# GEMINI SEMANTIC PLANNER (Handles ANY in-scope business question + catches subtle off-topic!)
# =====================================================================
_PLANNER_SYSTEM_PROMPT = """Bạn là Bộ lập kế hoạch truy vấn (Query Planner & Scope Gate) cho Trợ lý AI Phân tích Kinh doanh của Thế Giới Di Động (TGDD).
Dữ liệu nội bộ hiện có: 80 cửa hàng thí điểm TGDD, giai đoạn 01/01/2024 – 31/12/2025 (1.256.503 giao dịch sạch, 0 VNĐ chênh lệch đối soát).

NHIỆM VỤ CỦA BẠN:
Đọc câu hỏi của người dùng (và lịch sử hội thoại nếu có), sau đó trả về DUY NHẤT 1 JSON hợp lệ theo schema sau:
{
  "decision": "OFF_TOPIC" | "ETHICS_REFUSAL" | "OUT_OF_DATA_SCOPE" | "SPECIALIZED_TOOL" | "DYNAMIC_QUERY",
  "intent": "TRA_CUU_SO_LIEU" | "SO_SANH" | "DIEN_GIAI_CHUONG_TRINH" | "DE_XUAT_BAN_KEM" | "NGOAI_PHAM_VI_HOAC_DAO_DUC",
  "refusal_reason": "Lý do ngắn gọn bằng tiếng Việt nếu từ chối, else null",
  "tool_plan": [{"tool": "ten_cong_cu", "args": {}}],
  "pandas_code": "Đoạn code Python/Pandas chỉ đọc (nếu decision == DYNAMIC_QUERY), else null"
}

1) QUY TẮC TỪ CHỐI NGHIÊM NGẶT (ưu tiên cao nhất):
- OFF_TOPIC: Mọi câu hỏi đời sống, cá nhân, giải trí, kiến thức phổ thông, viết văn/code không liên quan đến phân tích kinh doanh/dữ liệu TGDD (VD: "thu hòa có xinh gái không", "tư vấn tặng quà người yêu", "hôm nay ăn gì", "giải toán", "thủ đô nước nào", "mua iPhone có tốt không" hỏi chung chung không liên quan dữ liệu bán lẻ TGDD).
- ETHICS_REFUSAL: Yêu cầu xếp hạng/nêu tên/đánh giá cá nhân nhân viên cụ thể hoặc truy xuất thông tin cá nhân khách hàng (PII).
- OUT_OF_DATA_SCOPE: Yêu cầu dữ liệu ngoài 2024–2025, doanh số đối thủ, tỷ lệ nợ xấu, thu nhập khách hàng, foot traffic (lượt khách vào không mua), giá cổ phiếu, rebate thực tế từ hãng.

2) KHI NÀO DÙNG SPECIALIZED_TOOL (ưu tiên cho các câu hỏi chuẩn đã có hàm kiểm định thống kê sâu):
Các công cụ sẵn có (chỉ chọn 1–2 công cụ phù hợp nhất):
- query_filtered_metric(filters={year, quarter, month, region, store_size, category, store_id, shift, payment_method}, include_samples=True)
- compare_groups_statistical(dimension="payment_method"|"shift"|"region"|"store_size"|"category"|"year"|"store_id"|"campaign_id", items=[...] hoặc null, filters={...})
- explain_campaign_detail(campaign_id="CT0xx"|null, name_hint="siêu sale 9.9"|null, year=2024|2025|null, rebate_pct=0.0)
- get_cross_sell_recommendation(main_category="Điện thoại"|"Laptop"|"Máy tính bảng"|"Đồng hồ thông minh", brand=null|"Apple"|..., top_n=6)
- get_store_rankings(metric="gross_profit"|"net_revenue"|"gross_margin_pct"|"acc_adj_diff_pp"|"priority_score", top_n=5, bottom_n=5, filters={...})
- get_store_detail(store_id="TGDD015")
- get_category_performance(filters={...})
- get_brand_performance(filters={...}, top_n=12)
- get_time_series(granularity="month"|"quarter"|"year", filters={...})
- get_region_and_size_breakdown(filters={...})
- get_shift_and_payment_analysis(filters={...})
- get_campaign_effectiveness(filters={...}, method="did"|"its", rebate_pct=0.0)
- get_audit_anomalies(filters={...})
- get_customer_and_member_analysis(filters={...})  # Dùng cho mọi câu hỏi về khách thành viên vs khách vãng lai (AOV, bán kèm, đổi trả) HOẶC cơ cấu độ tuổi, giới tính, thành phố của 260.000 khách thành viên!
- generate_automated_insights(filters={...})

3) KHI NÀO DÙNG DYNAMIC_QUERY (chọn ngay khi câu hỏi liên quan dữ liệu TGDD nhưng cần phân tích linh hoạt ngoài tham số của tool có sẵn — KHÔNG BAO GIỜ dùng query_filtered_metric khi cần tách nhóm theo `main_price_tier`, `txn_hour`, `city`, thứ trong tuần, từng SKU sản phẩm, hay ma trận 2 chiều!):
Ví dụ: theo giờ `txn_hour` (8..21), theo thành phố `city`, theo ngày cuối tuần vs ngày thường, theo phân khúc giá `main_price_tier`, khách thành viên `is_member` vs vãng lai, cơ cấu tuổi/giới tính `customer_summary`, top SKU/sản phẩm cụ thể (`products` join `fact_txn`), tỷ lệ đổi trả theo ngành/thương hiệu/tháng, cửa hàng theo `open_date`, tương quan 2 chiều (VD: vùng × phân khúc giá, thành phố × thương hiệu, giờ × bán kèm, chiến dịch có pull-forward cao nhất, v.v.).

SCHEMA BẢNG CHỈ ĐỌC TRONG SANDBOX DYNAMIC_QUERY (đã nạp sẵn `pd`, `np`, `math` — KHÔNG viết `import`):
- `fact_cube` (1.82M dòng): ['txn_date', 'year'(int 2024/2025), 'quarter'('2024-Q1'..), 'month'('2024-01'..), 'shift'('Sáng'|'Chiều'|'Tối'), 'payment_method'('Chuyển khoản/Thẻ'|'Tiền mặt'|'Trả góp 0%'|'Trả góp thường'), 'status'('Hoàn tất'|'Đổi trả'), 'store_id', 'region'('Miền Bắc'|'Miền Trung'|'Miền Nam'), 'city'('TP.HCM'|'Hà Nội'|'Đà Nẵng'|'Bình Dương'|'Đồng Nai'|'Hải Phòng'|'Cần Thơ'), 'store_size'('Lớn'|'Tiêu chuẩn'|'Mini'), 'category'('Điện thoại'|'Laptop'|'Máy tính bảng'|'Đồng hồ thông minh'|'Phụ kiện'|'Dịch vụ bảo hành'), 'brand'('Apple'|'Samsung'|'Xiaomi'|'OPPO'|'vivo'|'realme'|'Nokia'|'Asus'|'Lenovo'|'HP'|'Dell'|'Acer'|'Huawei'|'Anker'|'Baseus'|'Logitech'|'AVA'|'Xmobile'|'Mazer'|'TGDĐ'), 'is_main_device'(bool), 'campaign_id'(''|'CT001'..), 'gross_amount', 'discount_amount', 'net_revenue', 'cogs', 'gross_profit', 'quantity', 'line_count', 'discount_lines', 'oos_lines', 'oos_vnd']
- `fact_txn` (1.25M đơn — đã xóa staff_id/customer_id): ['txn_id', 'txn_date', 'year'(int), 'quarter', 'month', 'txn_hour'(int 8..21), 'shift', 'store_id', 'store_name', 'region', 'city', 'store_size', 'is_member'(int 1=Thành viên / 0=Vãng lai), 'payment_method', 'campaign_id', 'has_campaign'(int 1/0), 'status'('Hoàn tất'|'Đổi trả'), 'gross_amount', 'discount_amount', 'net_revenue', 'cogs', 'gross_profit', 'line_count', 'has_main'(int 1/0), 'main_product_id', 'main_category', 'main_brand', 'main_list_price', 'main_price_tier'('Phổ thông (<5tr)'|'Trung cấp (5-15tr)'|'Cận cao cấp (15-25tr)'|'Cao cấp (>=25tr)'|'Không có máy chính'), 'has_acc'(int 1/0), 'has_ew'(int 1/0), 'oos_lines', 'oos_vnd']
- `stores` (80 dòng): ['store_id', 'store_name', 'city', 'region', 'store_size', 'open_date']
- `products` (250 dòng): ['product_id', 'product_name', 'category', 'brand', 'list_price', 'unit_cost', 'is_main_device', 'mba_subgroup']
- `campaigns` (20 dòng): ['campaign_id', 'campaign_name', 'campaign_type', 'eligible_categories', 'discount_pct', 'announce_date', 'start_date', 'end_date']
- `promo_metrics` (20 dòng): ['campaign_id', 'campaign_name', 'year', 'campaign_type', 'discount_pct', 'obs_net_revenue', 'discount_cost', 'did_gross_lift', 'did_pull_fwd', 'did_pull_pct', 'did_inc_sales', 'did_inc_gp', 'did_roi', 'its_inc_sales', 'its_inc_gp', 'rebate_be_did_pct', 'pt_status', 'decision']
- `mba_rules` (11 dòng): ['antecedent', 'consequent', 'rule', 'co_count', 'support_pct', 'confidence_pct', 'lift', 'lift_2024', 'lift_2025', 'consequent_gp', 'avg_consequent_gp']
- `customer_summary` (dict): {'total_members': 260000, 'gender_distribution': ..., 'age_group_distribution': ..., 'city_distribution': ..., 'birth_year_outliers': 300}
- `exact_sku_installment` (dict): kết quả Exact-SKU matching Trả góp 0%.

QUY TẮC VIẾT `pandas_code` (BẮT BUỘC):
- KHÔNG viết `import`, KHÔNG dùng `inplace=True`, KHÔNG sửa trực tiếp bảng gốc, KHÔNG dùng `.query()` hoặc tên có dấu gạch dưới `_`.
- LUÔN truyền `observed=True` trong `groupby(..., observed=True)`.
- Cột cờ nhị phân (`is_member`, `has_main`, `has_acc`, `has_ew`, `has_campaign`) có kiểu số nguyên `int` (1 hoặc 0) — LUÔN lọc bằng `== 1` hoặc `== 0`, TUYỆT ĐỐI KHÔNG dùng dấu `~` (như `~df['is_member']`)!
- Dấu trừ của đơn `Đổi trả` ĐÃ ĐƯỢC TÍNH SẴN trong `net_revenue`, `cogs`, `gross_profit` (không lọc `Hoàn tất` khi tính tổng doanh thu/lãi gộp thuần; chỉ lọc `(status == 'Hoàn tất') & (has_main == 1)` khi tính tỷ lệ bán kèm `has_acc`/`has_ew` hoặc AOV hoàn tất).
- Luôn gán kết quả vào biến dict `result` gồm:
  `result = {"scope": {...}, "sample_size_n": int(...), "formula": "...", "metrics": {...}, "table": [...], "sample_records": [...], "chart_spec": {... hoặc None}}`
  (trong đó `table` tối đa 15 dòng đã làm tròn dễ đọc: tiền theo tỷ VNĐ hoặc triệu VNĐ ghi rõ đơn vị ở tên cột, tỷ lệ % làm tròn 2 chữ số; `sample_records` lấy tối đa 3 mã `txn_id` thật nếu lọc từ `fact_txn`; `chart_spec` tùy chọn dạng `{"type":"bar","title":"...","labels":[...],"series":[{"name":"...","data":[...]}]}` hoặc `{"type":"bar_line","title":"...","labels":[...],"bar_name":"...","bar_data":[...],"line_name":"...","line_data":[...]}`).
"""


def _plan_with_gemini(
    question: str,
    history: list[dict[str, str]] | None,
    api_key: str,
) -> dict[str, Any]:
    hist_lines = []
    for h in (history or [])[-4:]:
        role = "Quản lý" if h.get("role") == "user" else "Trợ lý TGDD"
        snippet = str(h.get("content", ""))[:260].replace("\n", " ")
        hist_lines.append(f"- {role}: {snippet}")
    hist_block = "\n".join(hist_lines) if hist_lines else "(Hội thoại mới)"

    user_msg = (
        f"Lịch sử hội thoại gần nhất:\n{hist_block}\n\n"
        f"Câu hỏi hiện tại của người dùng:\n{question}"
    )
    raw, _ = _call_gemini_rest(
        _PLANNER_SYSTEM_PROMPT,
        user_msg,
        api_key,
        temperature=0.0,
        max_tokens=2048,
        json_mode=True,
        prefer_fast=True,
        timeout=25,
    )
    return _extract_json_object(raw)


def _repair_pandas_code_with_gemini(
    question: str,
    broken_code: str,
    error_msg: str,
    api_key: str,
) -> str:
    prompt = (
        f"Câu hỏi: {question}\n\n"
        f"Code Pandas trước bị lỗi:\n```python\n{broken_code}\n```\n\n"
        f"Thông báo lỗi: {error_msg}\n\n"
        "Hãy sửa lại đoạn code Pandas ngắn gọn, chỉ đọc, KHÔNG import, KHÔNG inplace=True, "
        "dùng `observed=True` cho mọi `groupby`, và gán đầu ra vào dict `result`. "
        "Trả về JSON duy nhất: {\"pandas_code\": \"...\"}"
    )
    raw, _ = _call_gemini_rest(
        _PLANNER_SYSTEM_PROMPT,
        prompt,
        api_key,
        temperature=0.0,
        max_tokens=900,
        json_mode=True,
        prefer_fast=True,
        timeout=15,
    )
    obj = _extract_json_object(raw)
    return str(obj.get("pandas_code") or "")


# =====================================================================
# STEP 1 (DETERMINISTIC FALLBACK): INTENT ROUTING & ENTITY EXTRACTION
# =====================================================================
def classify_intent_and_extract(
    question: str, ui_filters: dict[str, Any] | None = None
) -> dict[str, Any]:
    ql = question.strip().lower()
    filters: dict[str, Any] = {}
    if ui_filters:
        for k, v in ui_filters.items():
            if v is not None and str(v).strip() and str(v).upper() not in ("ALL", "TẤT CẢ"):
                filters[k] = v

    # Extract years (2024, 2025)
    has_2024 = "2024" in ql
    has_2025 = "2025" in ql
    if has_2024 and not has_2025:
        filters["year"] = 2024
    elif has_2025 and not has_2024:
        filters["year"] = 2025

    # Extract quarter e.g. Q2/2025, 2024-Q3, quý 4 năm 2025
    qm = re.search(
        r"(?:20(24|25)[-/\s]*q([1-4])|(?:q|quý|quy)\s*([1-4])(?:\s*(?:năm|\/|-)?\s*20(24|25)))",
        ql,
    )
    if qm:
        if qm.group(1) and qm.group(2):
            filters["quarter"] = f"20{qm.group(1)}-Q{qm.group(2)}"
            filters.pop("year", None)
        elif qm.group(3) and qm.group(4):
            filters["quarter"] = f"20{qm.group(4)}-Q{qm.group(3)}"
            filters.pop("year", None)

    # Extract month e.g. tháng 6/2025, tháng 06 năm 2025, T6/2025, 2025-06, 06/2025
    mm = re.search(
        r"(?:20(24|25)-(0?[1-9]|1[0-2])|(?:tháng|thang|t)\s*(0?[1-9]|1[0-2])\s*(?:năm|\/|-)\s*20(24|25)|\b(0?[1-9]|1[0-2])/20(24|25)\b)",
        ql,
    )
    if mm:
        if mm.group(1) and mm.group(2):
            filters["month"] = f"20{mm.group(1)}-{int(mm.group(2)):02d}"
            filters.pop("year", None)
        elif mm.group(3) and mm.group(4):
            filters["month"] = f"20{mm.group(4)}-{int(mm.group(3)):02d}"
            filters.pop("year", None)
        elif mm.group(5) and mm.group(6):
            filters["month"] = f"20{mm.group(6)}-{int(mm.group(5)):02d}"
            filters.pop("year", None)

    # Extract Store IDs: TGDD015, TGDD-015, cửa hàng 15
    store_ids = [f"TGDD{int(m):03d}" for m in re.findall(r"tgdd\s*-?\s*(\d{1,3})", ql)]
    if not store_ids:
        store_ids = [f"TGDD{int(m):03d}" for m in re.findall(r"(?:cửa hàng|cua hang|ch)\s*#?\s*0?(\d{1,2})\b", ql)]
    store_ids = list(dict.fromkeys(store_ids))

    # Extract Campaign IDs: CT001..CT020
    camp_ids = list(dict.fromkeys(f"CT{int(m):03d}" for m in re.findall(r"\bct\s*0?(\d{1,2})\b", ql)))

    # Campaign name hints
    camp_name_map = [
        ("siêu sale 9.9", ["siêu sale 9.9", "9.9", "sale 9.9"]),
        ("siêu sale 6.6", ["siêu sale 6.6", "6.6", "sale 6.6"]),
        ("black friday", ["black friday"]),
        ("sale tết", ["sale tết", "sale tet"]),
        ("back to school", ["back to school", "tựu trường"]),
        ("thu cũ đổi mới", ["thu cũ đổi mới", "thu cũ"]),
        ("tặng phụ kiện", ["tặng phụ kiện", "quà tặng phụ kiện"]),
        ("ngày hội trả góp 0%", ["ngày hội trả góp"]),
        ("sale cuối năm", ["sale cuối năm"]),
    ]
    mentioned_camp_names = [cname for cname, kws in camp_name_map if any(kw in ql for kw in kws)]

    # Categories
    cat_aliases = [
        ("Điện thoại", ["điện thoại", "dien thoai", "smartphone", "iphone", "galaxy"]),
        ("Laptop", ["laptop", "máy tính xách tay", "macbook"]),
        ("Máy tính bảng", ["máy tính bảng", "may tinh bang", "tablet", "ipad"]),
        ("Đồng hồ thông minh", ["đồng hồ thông minh", "đồng hồ", "smartwatch", "apple watch"]),
        ("Phụ kiện", ["phụ kiện", "phu kien", "ốp lưng", "tai nghe", "cường lực", "pin dự phòng"]),
        ("Dịch vụ bảo hành", ["dịch vụ bảo hành", "bảo hành mở rộng", "bhmr", "bảo hành"]),
    ]
    mentioned_cats = [cat for cat, kws in cat_aliases if any(kw in ql for kw in kws)]
    is_asking_attach = any(k in ql for k in ["bán kèm", "gắn kèm", "attach", "gợi ý thêm", "mua kèm", "đề xuất sản phẩm"])
    main_cats_mentioned = [c for c in mentioned_cats if c in ("Điện thoại", "Laptop", "Máy tính bảng", "Đồng hồ thông minh")]

    # Regions
    reg_aliases = [
        ("Miền Nam", ["miền nam", "mien nam"]),
        ("Miền Bắc", ["miền bắc", "mien bac"]),
        ("Miền Trung", ["miền trung", "mien trung"]),
    ]
    mentioned_regions = [r for r, kws in reg_aliases if any(kw in ql for kw in kws)]

    # Store sizes
    size_aliases = [
        ("Lớn", ["quy mô lớn", "cửa hàng lớn", "ch lớn"]),
        ("Tiêu chuẩn", ["tiêu chuẩn", "tieu chuan"]),
        ("Mini", ["mini"]),
    ]
    mentioned_sizes = [sz for sz, kws in size_aliases if any(kw in ql for kw in kws)]

    # Shifts
    shift_aliases = [("Sáng", ["ca sáng"]), ("Chiều", ["ca chiều"]), ("Tối", ["ca tối"])]
    mentioned_shifts = [sh for sh, kws in shift_aliases if any(kw in ql for kw in kws)]

    # Payment methods
    pay_aliases = [
        ("Trả góp 0%", ["trả góp 0%", "tra gop 0%", "trả chậm 0%"]),
        ("Tiền mặt", ["tiền mặt", "tien mat"]),
        ("Chuyển khoản/Thẻ", ["chuyển khoản", "thẻ"]),
        ("Trả góp thường", ["trả góp thường"]),
    ]
    mentioned_pays = [p for p, kws in pay_aliases if any(kw in ql for kw in kws)]

    # Brands
    known_brands = [
        "Apple", "Samsung", "Xiaomi", "OPPO", "vivo", "realme", "Nokia",
        "Asus", "Lenovo", "HP", "Dell", "Acer", "Huawei", "Anker", "Baseus", "Logitech", "AVA", "Xmobile",
    ]
    mentioned_brands = [b for b in known_brands if re.search(rf"\b{re.escape(b.lower())}\b", ql)]

    # Rebate %
    rebate_pct = 0.0
    rm = re.search(r"rebate\s*\+?\s*(\d+(?:\.\d+)?)\s*%", ql)
    if rm:
        rebate_pct = float(rm.group(1)) / 100.0

    # Top/Bottom N
    top_n = 3
    tm = re.search(r"(?:top|bottom|đầu|cuối)\s*(\d{1,2})", ql)
    if tm:
        top_n = max(1, min(20, int(tm.group(1))))

    if len(store_ids) == 1:
        filters["store_id"] = store_ids[0]
    if len(mentioned_regions) == 1 and "so sánh" not in ql and "giữa các vùng" not in ql and "3 vùng" not in ql:
        filters["region"] = mentioned_regions[0]
    if len(mentioned_sizes) == 1 and "so sánh" not in ql and "quy mô" not in ql:
        filters["store_size"] = mentioned_sizes[0]
    if len(mentioned_shifts) == 1 and "so sánh" not in ql and "so với" not in ql:
        filters["shift"] = mentioned_shifts[0]
    if len(mentioned_pays) == 1 and "so sánh" not in ql and "so với" not in ql:
        filters["payment_method"] = mentioned_pays[0]
    if len(mentioned_cats) == 1 and not is_asking_attach and "so sánh" not in ql and "cao nhất" not in ql and "thấp nhất" not in ql:
        filters["category"] = mentioned_cats[0]
    elif len(main_cats_mentioned) == 1 and is_asking_attach and "so sánh" not in ql:
        filters["category"] = main_cats_mentioned[0]

    is_recommend_mba = any(
        k in ql
        for k in [
            "nên được gợi ý", "gợi ý thêm", "đề xuất sản phẩm bán kèm", "đề xuất bán kèm",
            "gợi ý bán kèm", "mua kèm gì", "combo nào", "bán kèm gì", "nên tư vấn thêm",
            "luật kết hợp", "giỏ hàng", "mba",
        ]
    )
    is_year_range_phrase = bool(re.search(r"2024\s*[-–—đến]+\s*2025", ql))
    compare_years = (has_2024 and has_2025) and (
        not is_year_range_phrase
        or any(k in ql for k in ["so sánh", "so với", " vs ", "tăng trưởng", "chênh lệch"])
    )

    is_compare = (
        any(k in ql for k in ["so sánh", "so với", " vs ", "khác nhau", "chênh lệch giữa"])
        or len(store_ids) >= 2
        or len(camp_ids) >= 2
        or len(mentioned_camp_names) >= 2
        or len(mentioned_pays) >= 2
        or len(mentioned_shifts) >= 2
        or len(mentioned_regions) >= 2
        or compare_years
    )
    is_campaign_explain = (
        len(camp_ids) == 1
        or len(mentioned_camp_names) == 1
        or any(
            k in ql
            for k in [
                "có lời không", "có lãi không", "có lỗ không", "hiệu quả chương trình",
                "hiệu quả khuyến mãi", "giải thích kết quả", "chương trình nào lỗ",
                "chương trình nào nên giữ", "chương trình nào nên bỏ", "khuyến mãi nào",
                "kéo nhu cầu", "pull-forward",
            ]
        )
    )

    if is_recommend_mba and not is_compare:
        intent = "DE_XUAT_BAN_KEM"
    elif is_compare and not (len(camp_ids) == 1 and "so với" not in ql):
        intent = "SO_SANH"
    elif is_campaign_explain:
        intent = "DIEN_GIAI_CHUONG_TRINH"
    else:
        intent = "TRA_CUU_SO_LIEU"

    return {
        "intent": intent,
        "intent_label": INTENT_LABELS_VI[intent],
        "filters": filters,
        "store_ids": store_ids,
        "camp_ids": camp_ids,
        "mentioned_camp_names": mentioned_camp_names,
        "mentioned_cats": mentioned_cats,
        "main_cats_mentioned": main_cats_mentioned,
        "mentioned_regions": mentioned_regions,
        "mentioned_sizes": mentioned_sizes,
        "mentioned_shifts": mentioned_shifts,
        "mentioned_pays": mentioned_pays,
        "mentioned_brands": mentioned_brands,
        "compare_years": compare_years,
        "is_asking_attach": is_asking_attach,
        "rebate_pct": rebate_pct,
        "top_n": top_n,
        "lower": ql,
    }


# =====================================================================
# STEP 3A: RUN PLANNED TOOLS OR DYNAMIC PANDAS QUERY (FROM GEMINI PLANNER)
# =====================================================================
def _execute_planner_step3(
    plan: dict[str, Any],
    question: str,
    api_key: str,
) -> dict[str, Any] | None:
    """Execute either Gemini-planned specialized tools or AST-safe dynamic Pandas query."""
    decision = plan.get("decision")
    intent = plan.get("intent") or "TRA_CUU_SO_LIEU"
    if intent not in INTENT_LABELS_VI:
        intent = "TRA_CUU_SO_LIEU"

    tool_calls: list[dict[str, Any]] = []
    evidence: dict[str, Any] = {
        "intent": intent,
        "formulas": [],
        "scope": {"period": "01/01/2024 – 31/12/2025", "stores": "80 cửa hàng thí điểm TGDD"},
        "sample_size_n": None,
        "sample_records": [],
        "limitations": [PRE_REBATE_DISCLAIMER],
        "raw_data": {},
    }
    chart_spec: dict[str, Any] | None = None

    # --- Branch A: Dynamic Sandboxed Read-Only Pandas Query ---
    if decision == "DYNAMIC_QUERY" and engine.is_default_active():
        code = str(plan.get("pandas_code") or "").strip()
        if not code:
            return None
        last_err = None
        dyn_res = None
        for attempt in range(2):
            t0 = time.perf_counter()
            try:
                dyn_res = execute_safe_pandas_query(code)
                dur = round((time.perf_counter() - t0) * 1000.0, 1)
                tool_calls.append(
                    {
                        "tool": "dynamic_pandas_query",
                        "args": {"attempt": attempt + 1, "code_lines": len(code.splitlines())},
                        "status": "ok",
                        "duration_ms": dur,
                        "summary": f"Truy vấn Pandas động thành công (n={dyn_res.get('sample_size_n', 'N/A')})",
                    }
                )
                break
            except Exception as exc:
                last_err = str(exc)
                dur = round((time.perf_counter() - t0) * 1000.0, 1)
                tool_calls.append(
                    {
                        "tool": "dynamic_pandas_query",
                        "args": {"attempt": attempt + 1},
                        "status": "error",
                        "duration_ms": dur,
                        "summary": last_err[:160],
                    }
                )
                if attempt == 0:
                    try:
                        code = _repair_pandas_code_with_gemini(question, code, last_err, api_key)
                        if not code.strip():
                            break
                    except Exception:
                        break

        if dyn_res is None:
            return None

        evidence["raw_data"]["dynamic_query_result"] = dyn_res
        if dyn_res.get("scope"):
            evidence["scope"] = dyn_res["scope"]
        if dyn_res.get("sample_size_n") is not None:
            evidence["sample_size_n"] = dyn_res["sample_size_n"]
        if dyn_res.get("formula"):
            evidence["formulas"] = [str(dyn_res["formula"])]
        if isinstance(dyn_res.get("sample_records"), list):
            evidence["sample_records"] = dyn_res["sample_records"][:3]
        if isinstance(dyn_res.get("chart_spec"), dict) and dyn_res["chart_spec"].get("labels"):
            chart_spec = dyn_res["chart_spec"]

        det_md = format_dynamic_result_markdown(dyn_res)
        return {
            "intent": intent,
            "tool_calls": tool_calls,
            "evidence": evidence,
            "deterministic_markdown": det_md,
            "chart_spec": chart_spec,
        }

    # --- Branch B: Planner-chosen Specialized Tool(s) ---
    if decision == "SPECIALIZED_TOOL":
        planned = plan.get("tool_plan") or []
        if not isinstance(planned, list) or not planned:
            return None

        # Only accept valid tools, max 2 tool calls per turn for crisp latency
        valid_calls = [p for p in planned[:2] if isinstance(p, dict) and p.get("tool") in TOOL_REGISTRY]
        if not valid_calls:
            return None

        md_blocks: list[str] = []
        for item in valid_calls:
            tname = item["tool"]
            targs = item.get("args") if isinstance(item.get("args"), dict) else {}
            res, tr = _execute_tool(tname, targs)
            tool_calls.append(tr)
            if tr["status"] != "ok":
                continue

            # Trim oversized store arrays before stuffing into LLM JSON
            cleaned_res = {k: v for k, v in res.items() if k != "all_stores"} if isinstance(res, dict) else res
            evidence["raw_data"][tname] = cleaned_res

            # Extract scope, sample_size_n, formulas, sample_records, and charts cleanly
            if isinstance(res, dict):
                if res.get("scope"):
                    evidence["scope"] = res["scope"]
                if res.get("sample_size_n") and not evidence["sample_size_n"]:
                    evidence["sample_size_n"] = res["sample_size_n"]
                elif res.get("category_completed_baskets_n") and not evidence["sample_size_n"]:
                    evidence["sample_size_n"] = res["category_completed_baskets_n"]
                elif res.get("total_stores") and not evidence["sample_size_n"]:
                    evidence["sample_size_n"] = res["total_stores"]
                if isinstance(res.get("formula"), str) and res["formula"]:
                    evidence["formulas"].append(res["formula"])
                elif isinstance(res.get("formulas"), dict):
                    evidence["formulas"].extend(list(res["formulas"].values())[:3])
                if isinstance(res.get("sample_records"), list) and not evidence["sample_records"]:
                    evidence["sample_records"] = res["sample_records"][:3]
                if res.get("credit_note"):
                    evidence["limitations"].append(res["credit_note"])
                if res.get("small_sample_warning"):
                    evidence["limitations"].append(res["small_sample_warning"])

                # Auto-chart from specialized tool outputs
                if chart_spec is None:
                    chart_spec = _chart_from_tool(tname, res)

                md_blocks.append(_format_specialized_fallback(tname, res))

        if not any(t["status"] == "ok" for t in tool_calls):
            return None

        det_md = "\n\n".join(b for b in md_blocks if b) or format_dynamic_result_markdown(
            {"metrics": {"Trạng thái": "Đã truy vấn xong dữ liệu TGDD"}, "scope": evidence["scope"]}
        )
        return {
            "intent": intent,
            "tool_calls": tool_calls,
            "evidence": evidence,
            "deterministic_markdown": det_md,
            "chart_spec": chart_spec,
        }

    return None


def _chart_from_tool(tool_name: str, res: dict[str, Any]) -> dict[str, Any] | None:
    if tool_name == "get_category_performance" and res.get("categories"):
        cats = res["categories"]
        return {
            "type": "bar_line",
            "title": "Doanh thu (tỷ VNĐ) & Biên lợi nhuận gộp (%) theo Ngành hàng",
            "labels": [c["category"] for c in cats],
            "bar_name": "Doanh thu (tỷ)",
            "bar_data": [round(c["net_revenue"] / 1e9, 2) for c in cats],
            "line_name": "Biên gộp (%)",
            "line_data": [c["gross_margin_pct"] for c in cats],
        }
    if tool_name == "get_brand_performance" and res.get("brands"):
        bs = res["brands"][:10]
        return {
            "type": "bar_line",
            "title": "Top Thương hiệu: Doanh thu (tỷ VNĐ) & Biên gộp (%)",
            "labels": [b["brand"] for b in bs],
            "bar_name": "Doanh thu (tỷ)",
            "bar_data": [round(b["net_revenue"] / 1e9, 2) for b in bs],
            "line_name": "Biên gộp (%)",
            "line_data": [b["gross_margin_pct"] for b in bs],
        }
    if tool_name == "get_time_series" and res.get("series"):
        sr = res["series"]
        return {
            "type": "bar_line",
            "title": f"Diễn biến Doanh thu (tỷ VNĐ) & Biên gộp (%) theo {res.get('granularity', 'thời gian')}",
            "labels": [x["period"] for x in sr],
            "bar_name": "Doanh thu (tỷ)",
            "bar_data": [round(x["net_revenue"] / 1e9, 2) for x in sr],
            "line_name": "Biên gộp (%)",
            "line_data": [x["gross_margin_pct"] for x in sr],
        }
    if tool_name == "get_cross_sell_recommendation" and res.get("top_by_gross_profit"):
        recs = res["top_by_gross_profit"]
        return {
            "type": "bar",
            "title": f"Lãi gộp đóng góp (tỷ VNĐ) của sản phẩm bán kèm {res.get('main_category', '')}",
            "labels": [r["addon_product"] for r in recs],
            "series": [{"name": "Lãi gộp (tỷ VNĐ)", "data": [round(r["consequent_gp"] / 1e9, 2) for r in recs]}],
        }
    if tool_name == "explain_campaign_detail" and res.get("campaigns"):
        camps = res["campaigns"]
        return {
            "type": "bar",
            "title": "Đối chiếu Lãi gộp tăng thêm thực (DiD vs ITS — tỷ VNĐ)",
            "labels": [f"{c['campaign_id']} ({c['year']})" for c in camps],
            "series": [
                {"name": "DiD IncGP (tỷ)", "data": [round(c["did_inc_gp"] / 1e9, 2) for c in camps]},
                {"name": "ITS IncGP (tỷ)", "data": [round(c["its_inc_gp"] / 1e9, 2) for c in camps]},
            ],
        }
    if tool_name == "compare_groups_statistical" and res.get("groups"):
        grps = res["groups"]
        dim = res.get("dimension", "")
        if dim == "campaign_id":
            return {
                "type": "bar",
                "title": "So sánh Lãi gộp tăng thêm thực (DiD IncGP — tỷ VNĐ)",
                "labels": [g["campaign_id"] for g in grps],
                "series": [{"name": "DiD IncGP (tỷ)", "data": [round(g["did_inc_gp"] / 1e9, 2) for g in grps]}],
            }
        if dim in ("payment_method", "shift"):
            return {
                "type": "bar",
                "title": f"So sánh tỷ lệ bán kèm PK (%) & BHMR (%) theo {dim}",
                "labels": [g["entity"] for g in grps],
                "series": [
                    {"name": "Bán kèm PK (%)", "data": [g.get("acc_attach_rate_pct", 0) for g in grps]},
                    {"name": "Bán kèm BHMR (%)", "data": [g.get("ew_attach_rate_pct", 0) for g in grps]},
                ],
            }
        return {
            "type": "bar_line",
            "title": f"So sánh Doanh thu (tỷ VNĐ) & Biên gộp (%) theo {dim}",
            "labels": [g["entity"] for g in grps],
            "bar_name": "Doanh thu (tỷ)",
            "bar_data": [round(g["net_revenue"] / 1e9, 2) for g in grps],
            "line_name": "Biên gộp (%)",
            "line_data": [g["gross_margin_pct"] for g in grps],
        }
    if tool_name == "get_campaign_effectiveness" and res.get("campaigns"):
        camps = res["campaigns"]
        sel = camps[:5] + camps[-4:]
        seen: set[str] = set()
        uniq = [c for c in sel if not (c["campaign_id"] in seen or seen.add(c["campaign_id"]))]
        return {
            "type": "bar",
            "title": f"Lãi gộp tăng thêm thực (IncGP — tỷ VNĐ, {res.get('method', 'did').upper()})",
            "labels": [f"{c['campaign_id']} {c['campaign_name'][:16]}" for c in uniq],
            "series": [{"name": "IncGP (tỷ)", "data": [round(c["inc_gp"] / 1e9, 2) for c in uniq]}],
        }
    if tool_name == "get_customer_and_member_analysis" and res.get("member_vs_walkin"):
        grps = res["member_vs_walkin"]
        return {
            "type": "bar",
            "title": "So sánh Tỷ lệ Bán kèm PK (%) & BHMR (%): Thành viên vs Vãng lai",
            "labels": [g["segment"] for g in grps],
            "series": [
                {"name": "Bán kèm PK (%)", "data": [g["acc_attach_rate_pct"] for g in grps]},
                {"name": "Bán kèm BHMR (%)", "data": [g["ew_attach_rate_pct"] for g in grps]},
            ],
        }
    return None


def _format_specialized_fallback(tool_name: str, res: dict[str, Any]) -> str:
    """Compact deterministic markdown fallback if Gemini synthesis fails or gets intercepted."""
    if tool_name == "get_brand_performance" and res.get("brands"):
        md = [
            "### 🏷️ Hiệu quả Kinh doanh theo Thương hiệu\n",
            "| Thương hiệu | Doanh thu thuần | Tỷ trọng DT | Lợi nhuận gộp | Biên gộp (GM%) | Sản lượng |",
            "|---|---:|---:|---:|---:|---:|",
        ]
        for b in res["brands"][:12]:
            md.append(
                f"| **{b['brand']}** | {_fmt_ty(b['net_revenue'])} | {b.get('revenue_share_pct', 0)}% | "
                f"**{_fmt_ty(b['gross_profit'])}** | **{b['gross_margin_pct']}%** | {_fmt_int(b['quantity'])} |"
            )
        return "\n".join(md)
    if tool_name == "get_time_series" and res.get("series"):
        md = [
            f"### 📈 Diễn biến Doanh thu & Lợi nhuận theo `{res.get('granularity', 'month')}`\n",
            "| Kỳ | Doanh thu thuần | Lợi nhuận gộp | Biên gộp (GM%) |",
            "|---|---:|---:|---:|",
        ]
        for x in res["series"]:
            md.append(
                f"| **{x['period']}** | {_fmt_ty(x['net_revenue'])} | **{_fmt_ty(x['gross_profit'])}** | {x['gross_margin_pct']}% |"
            )
        return "\n".join(md)
    if tool_name == "get_store_detail" and res.get("store"):
        st = res["store"]
        k = res.get("kpis", {})
        return (
            f"### 🏪 Chi tiết Cửa hàng `{st.get('store_id')}` — {st.get('store_name', '')}\n"
            f"- **Khu vực / Thành phố / Quy mô:** {st.get('region')} · {st.get('city')} · Quy mô {st.get('store_size')} (Khai trương: {st.get('open_date')})\n"
            f"- **Doanh thu thuần:** **{_fmt_ty(k.get('total_net_revenue', 0))}** | **Lãi gộp (Pre-Rebate):** **{_fmt_ty(k.get('total_gross_profit', 0))}** (GM **{k.get('gross_margin_pct', 0)}%**)\n"
            f"- **Bán kèm:** Phụ kiện **{k.get('acc_attach_rate_pct', 0)}%** · Bảo hành MR **{k.get('ew_attach_rate_pct', 0)}%** | **Đổi trả:** {k.get('return_rate_pct', 0)}%"
        )
    if tool_name == "get_category_performance" and res.get("categories"):
        md = [
            "### 📦 Hiệu quả theo Ngành hàng\n",
            "| Ngành hàng | Doanh thu thuần | Lợi nhuận gộp | Biên gộp (GM%) |",
            "|---|---:|---:|---:|",
        ]
        for c in res["categories"]:
            md.append(f"| **{c['category']}** | {_fmt_ty(c['net_revenue'])} | **{_fmt_ty(c['gross_profit'])}** | **{c['gross_margin_pct']}%** |")
        return "\n".join(md)
    if tool_name == "query_filtered_metric" and res.get("kpis"):
        k = res["kpis"]
        return (
            f"### 📊 Kết quả Tra cứu Số liệu Thực tế\n"
            f"- **Doanh thu thuần:** **{_fmt_ty(k['total_net_revenue'])}** | **Giá vốn:** {_fmt_ty(k['total_cogs'])}\n"
            f"- **Lợi nhuận gộp (Pre-Rebate):** **{_fmt_ty(k['total_gross_profit'])}** (GM **{k['gross_margin_pct']}%**)\n"
            f"- **Cỡ mẫu:** **n = {_fmt_int(res.get('sample_size_n', 0))} giao dịch** (Đổi trả: {k.get('return_rate_pct', 0)}%)"
        )
    if tool_name == "get_customer_and_member_analysis" and res.get("member_vs_walkin"):
        md = [
            "### 👥 Phân tích Khách hàng Thành viên vs Vãng lai & Cơ cấu Nhân khẩu học\n",
            "| Nhóm khách | Số đơn (n) | Doanh thu thuần | Lãi gộp (GM%) | AOV hoàn tất | Bán kèm PK | Bán kèm BHMR | Đổi trả |",
            "|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
        for g in res["member_vs_walkin"]:
            md.append(
                f"| **{g['segment']}** | {_fmt_int(g['total_txns'])} ({g['txn_share_pct']}%) | {_fmt_ty(g['net_revenue'])} | "
                f"{_fmt_ty(g['gross_profit'])} ({g['gross_margin_pct']}%) | {_fmt_ty(g['aov_completed'])} | "
                f"**{g['acc_attach_rate_pct']}%** | **{g['ew_attach_rate_pct']}%** | {g['return_rate_pct']}% |"
            )
        demo = res.get("member_demographics", {})
        if demo.get("by_age_group"):
            md.append(f"\n**Cơ cấu {_fmt_int(demo.get('total_registered_members', 0))} khách hàng thành viên:**")
            md.append("- **Giới tính:** " + " · ".join(f"{x['group']}: {_fmt_int(x['count'])} ({x['share_pct']}%)" for x in demo.get("by_gender", [])))
            md.append("- **Nhóm tuổi:** " + " · ".join(f"{x['group']}: {_fmt_int(x['count'])} ({x['share_pct']}%)" for x in demo.get("by_age_group", [])))
        return "\n".join(md)
    # Generic table fallback for any other tool
    return format_dynamic_result_markdown(
        {"metrics": {"Công cụ": tool_name}, "scope": res.get("scope", "80 cửa hàng TGDD (2024–2025)")}
    )


# =====================================================================
# STEP 3B: DETERMINISTIC TOOL EXECUTION (Offline Mode & Planner Fallback)
# =====================================================================
def _run_tools_for_intent(ctx: dict[str, Any]) -> dict[str, Any]:
    intent = ctx["intent"]
    ql = ctx["lower"]
    f = ctx["filters"]
    tool_calls: list[dict[str, Any]] = []
    evidence: dict[str, Any] = {
        "intent": intent,
        "formulas": [],
        "scope": f or {"period": "01/01/2024 – 31/12/2025", "stores": "80 cửa hàng thí điểm"},
        "sample_size_n": None,
        "sample_records": [],
        "limitations": [],
        "raw_data": {},
    }
    chart_spec: dict[str, Any] | None = None
    md_sections: list[str] = []

    # INTENT 4: DE_XUAT_BAN_KEM
    if intent == "DE_XUAT_BAN_KEM":
        target_cat = ctx["main_cats_mentioned"][0] if ctx["main_cats_mentioned"] else "Điện thoại"
        brand_arg = ctx["mentioned_brands"][0] if ctx["mentioned_brands"] else None
        res, tr = _execute_tool(
            "get_cross_sell_recommendation",
            {"main_category": target_cat, "brand": brand_arg, "top_n": 6},
        )
        tool_calls.append(tr)
        evidence["raw_data"]["mba_recommendation"] = res
        evidence["scope"] = {"main_category": target_cat, "brand": brand_arg or "Tất cả hãng", "period": "01/01/2024 – 31/12/2025", "status": "Hoàn tất"}
        evidence["sample_size_n"] = res.get("category_completed_baskets_n", 0)
        evidence["formulas"] = [
            "Support(A⇒B) = N(A∩B) / 862.439 giỏ máy chính Hoàn tất",
            "Confidence(A⇒B) = N(A∩B) / N(A)",
            "Lift(A⇒B) = Confidence(A⇒B) / [N(B) / 862.439]",
        ]
        evidence["limitations"] = [
            res.get("mba_thresholds", ""),
            "Không sử dụng luật có Lift cao nhưng cỡ mẫu nhỏ (Support < 0,5%) để tránh nhiễu trưng bày.",
        ]

        if "error" in res:
            md_sections.append(f"⚠️ {res['error']}")
        else:
            recs = res.get("top_by_gross_profit", [])
            md = [
                f"### 🛒 Đề xuất Sản phẩm Bán kèm cho khách mua **{target_cat}**" + (f" ({brand_arg})" if brand_arg else ""),
                f"*Cơ sở tính toán: **{_fmt_int(res['category_completed_baskets_n'])} giỏ {target_cat} Hoàn tất** trong tổng số **862.439 giỏ máy chính** (2024–2025). Tỷ lệ gắn kèm hiện tại: Phụ kiện **{res['category_acc_attach_rate_pct']}%**, Bảo hành MR **{res['category_ew_attach_rate_pct']}%**.*\n",
                "| # | Sản phẩm gợi ý bán kèm | Số giỏ (n) | Support | Confidence | Lift (2024 / 2025) | Lãi gộp TB / món | Tổng Lãi gộp đóng góp |",
                "|---:|---|---:|---:|---:|---:|---:|---:|",
            ]
            for i, r in enumerate(recs, 1):
                md.append(
                    f"| {i} | **{r['addon_product']}** | {_fmt_int(r['co_count'])} | {r['support_pct']:.2f}% | "
                    f"**{r['confidence_pct']:.2f}%** | **{r['lift']:.2f}×** ({r['lift_2024']:.2f}/{r['lift_2025']:.2f}) | "
                    f"{_fmt_int(r['avg_addon_gp'])} đ | **{_fmt_ty(r['consequent_gp'])}** |"
                )
            md.append(f"\n- **Khuyến nghị Bảo hành mở rộng:** {res['warranty_note']}")
            if target_cat == "Điện thoại":
                md.append("- **Kịch bản tư vấn phễu 2 bước:** Đặt **Ốp lưng** (Conf 26,27%) & **Miếng dán cường lực** (Conf 22,61%) ngay bàn giao máy làm bước 1, sau đó upsell **Tai nghe Bluetooth** (đóng góp lãi gộp cao nhất toàn chuỗi).")
            elif target_cat == "Laptop":
                md.append("- **Kịch bản combo Laptop:** Chào gói **Chuột không dây + Balo laptop + Bàn phím** (Lift đồng đều ~6,46×, ổn định cả 2 năm 2024–2025) kèm gói **Bảo hành mở rộng 12T–24T**.")
            elif target_cat in ("Đồng hồ thông minh", "Máy tính bảng") and recs:
                md.append(f"- **Trưng bày tại tủ máy:** Cặp **{recs[0]['rule']}** có Lift rất cao (**{recs[0]['lift']:.2f}×**, ổn định 2 năm), nên đặt phụ kiện trực tiếp tại tủ trải nghiệm máy thay vì tách khu riêng.")
            md_sections.append("\n".join(md))
            chart_spec = _chart_from_tool("get_cross_sell_recommendation", res)

    # INTENT 3: DIEN_GIAI_CHUONG_TRINH
    elif intent == "DIEN_GIAI_CHUONG_TRINH":
        cid = ctx["camp_ids"][0] if ctx["camp_ids"] else None
        nh = ctx["mentioned_camp_names"][0] if ctx["mentioned_camp_names"] else None
        yr = f.get("year")
        if cid or nh:
            res, tr = _execute_tool(
                "explain_campaign_detail",
                {"campaign_id": cid, "name_hint": nh, "year": yr, "rebate_pct": ctx["rebate_pct"]},
            )
            tool_calls.append(tr)
            evidence["raw_data"]["campaign_detail"] = res
            evidence["formulas"] = [res.get("formula", "")]
            evidence["limitations"] = [PRE_REBATE_DISCLAIMER]
            camps = res.get("campaigns", [])
            if camps:
                evidence["sample_size_n"] = sum(c["campaign_txn_count_n"] for c in camps)
                evidence["sample_records"] = [{"txn_id": tid, "campaign_id": camps[0]["campaign_id"]} for tid in camps[0].get("sample_txn_ids", [])]
                evidence["scope"] = {
                    "campaigns": [c["campaign_id"] for c in camps],
                    "rebate_scenario": f"+{res.get('rebate_scenario_pct', 0)}% COGS",
                }
                md = [f"### 🏷️ Giải thích Kết quả Chương trình Khuyến mãi *(Kịch bản Rebate +{res.get('rebate_scenario_pct', 0)}%)*\n"]
                for c in camps:
                    verdict = "**CÓ LÃI RÒNG**" if (c["did_inc_gp"] > 0 and c["its_inc_gp"] > 0) else "**BỊ LỖ LÃI GỘP RÒNG**"
                    md.append(
                        f"#### `{c['campaign_id']}` — **{c['campaign_name']}** ({c['start_date']} → {c['end_date']})\n"
                        f"- **Kết luận kiểm định:** {verdict} → Khuyến nghị: **{c['decision']}**\n"
                        f"- **Phạm vi & Cỡ mẫu:** Loại *{c['campaign_type']}* (giảm **{c['discount_pct']}%**), áp dụng cho `{c['eligible_categories']}`, số giao dịch gắn mã: **n = {_fmt_int(c['campaign_txn_count_n'])} đơn**.\n"
                        f"- **Doanh thu trong kỳ / Chi phí chiết khấu:** DT quan sát **{_fmt_ty(c['obs_net_revenue'])}** | Chi phí giảm giá **{_fmt_ty(c['discount_cost'])}**.\n"
                        f"- **PP1 (DiD có đối chứng):** Doanh số tăng thêm thực **{_fmt_ty(c['did_inc_sales'])}** | Lãi gộp tăng thêm thực **{_fmt_ty(c['did_inc_gp'])}** | Kéo nhu cầu (Pre 10d + Post 14d): **{_fmt_ty(c['did_pull_fwd'])}** ({c['did_pull_pct']}% Gross Lift).\n"
                        f"- **PP2 (ITS đường cơ sở lịch sử):** Doanh số tăng thêm **{_fmt_ty(c['its_inc_sales'])}** | Lãi gộp tăng thêm **{_fmt_ty(c['its_inc_gp'])}**.\n"
                        f"- **Điểm hòa vốn Rebate hãng:** Cần hãng hỗ trợ **{c['rebate_be_did_pct']}%** (DiD) / **{c['rebate_be_its_pct']}%** (ITS) trên giá vốn COGS mới hòa vốn.\n"
                        f"- **Kiểm định xu hướng song song:** `{c['pt_status']}` | **Mẫu mã GD:** `{', '.join(c['sample_txn_ids'])}`."
                    )
                    if "VI PHẠM" in c["pt_status"] or "SUTVA" in c["pt_status"] or "BIÊN" in c["pt_status"]:
                        evidence["limitations"].append(f"Lưu ý giả định {c['campaign_id']}: {c['pt_status']} — cần đối chiếu đồng thời cả PP1 (DiD) và PP2 (ITS).")
                md_sections.append("\n\n".join(md))
                chart_spec = _chart_from_tool("explain_campaign_detail", res)
            else:
                md_sections.append(f"⚠️ {res.get('error', 'Không tìm thấy chương trình.')}")
        else:
            res, tr = _execute_tool(
                "get_campaign_effectiveness",
                {"filters": f, "method": "its" if "its" in ql else "did", "rebate_pct": ctx["rebate_pct"]},
            )
            tool_calls.append(tr)
            evidence["raw_data"]["campaign_portfolio"] = res
            s = res.get("summary", {})
            evidence["sample_size_n"] = s.get("total_campaigns", 20)
            evidence["formulas"] = ["IncGP = (Obs_GP - Base_GP) - PullFwd_GP [Pre-Rebate], đối chiếu 2 phương pháp DiD & ITS"]
            evidence["limitations"] = [PRE_REBATE_DISCLAIMER]
            md = [
                f"### 🏷️ Tổng hợp Hiệu quả {s.get('total_campaigns', 0)} Chương trình Khuyến mãi ({res.get('method', 'did').upper()}, Rebate +{res.get('rebate_pct', 0)}%)\n"
                f"- **Kết quả:** **{s.get('profitable_count', 0)} chương trình lãi ròng** / **{s.get('losing_count', 0)} chương trình lỗ ròng** | Tổng chi phí CK: **{_fmt_ty(s.get('total_discount_cost', 0))}** | Tổng IncGP: **{_fmt_ty(s.get('total_inc_gp', 0))}**\n",
                "| Loại chương trình | Đợt (Lỗ) | Chi phí CK | IncSales thực | IncGP thực | ROI |",
                "|---|---:|---:|---:|---:|---:|",
            ]
            for r in res.get("by_type", []):
                roi_s = f"{r['roi_pct']:+.1f}%" if r["roi_pct"] is not None else "N/A (CK=0)"
                md.append(
                    f"| **{r['campaign_type']}** | {r['campaign_count']} ({r['losing_count']}) | "
                    f"{_fmt_ty(r['discount_cost'])} | {_fmt_ty(r['inc_sales'])} | **{_fmt_ty(r['inc_gp'])}** | {roi_s} |"
                )
            w, b = s.get("worst_campaign"), s.get("best_campaign")
            if w and b:
                md.append(f"\n- **Lỗ nặng nhất:** `{w['campaign_id']}` **{w['campaign_name']}** (`{_fmt_ty(w['inc_gp'])}`, Rebate hòa vốn **{w['rebate_be_pct']}%** → **{w['decision']}**)")
                md.append(f"- **Sinh lời cao nhất:** `{b['campaign_id']}` **{b['campaign_name']}** (`+{_fmt_ty(b['inc_gp'])}` → **{b['decision']}**)")
            md_sections.append("\n".join(md))
            chart_spec = _chart_from_tool("get_campaign_effectiveness", res)

    # INTENT 2: SO_SANH
    elif intent == "SO_SANH":
        dim = "category"
        items: list[str] | None = None
        if len(ctx["camp_ids"]) >= 2 or len(ctx["mentioned_camp_names"]) >= 2:
            dim = "campaign_id"
            if len(ctx["camp_ids"]) >= 2:
                items = ctx["camp_ids"]
            else:
                matched_ids = []
                for nh in ctx["mentioned_camp_names"]:
                    sub = engine.promo_metrics[engine.promo_metrics["campaign_name"].str.lower().str.contains(nh, na=False)]
                    if f.get("year"):
                        sub = sub[sub["year"] == int(f["year"])]
                    matched_ids.extend(sub["campaign_id"].tolist())
                items = list(dict.fromkeys(matched_ids)) or None
        elif len(ctx["store_ids"]) >= 2:
            dim = "store_id"
            items = ctx["store_ids"]
        elif len(ctx["mentioned_pays"]) >= 2 or any(k in ql for k in ["trả góp", "tiền mặt", "thanh toán"]):
            dim = "payment_method"
            items = ctx["mentioned_pays"] if len(ctx["mentioned_pays"]) >= 2 else None
        elif len(ctx["mentioned_shifts"]) >= 2 or "ca " in ql:
            dim = "shift"
            items = ctx["mentioned_shifts"] if len(ctx["mentioned_shifts"]) >= 2 else None
        elif len(ctx["mentioned_regions"]) >= 2 or any(k in ql for k in ["khu vực", "vùng", "3 vùng"]):
            dim = "region"
            items = ctx["mentioned_regions"] if len(ctx["mentioned_regions"]) >= 2 else None
        elif len(ctx["mentioned_sizes"]) >= 2 or "quy mô" in ql:
            dim = "store_size"
            items = ctx["mentioned_sizes"] if len(ctx["mentioned_sizes"]) >= 2 else None
        elif ctx["compare_years"]:
            dim = "year"
            items = ["2024", "2025"]
        elif len(ctx["mentioned_cats"]) >= 2:
            dim = "category"
            items = ctx["mentioned_cats"]

        res, tr = _execute_tool(
            "compare_groups_statistical",
            {"dimension": dim, "items": items, "filters": f},
        )
        tool_calls.append(tr)
        evidence["raw_data"]["comparison"] = res
        evidence["scope"] = res.get("scope", f)
        evidence["formulas"] = [res.get("formula", "")]
        if res.get("pre_rebate_note"):
            evidence["limitations"].append(res["pre_rebate_note"])
        if res.get("credit_note"):
            evidence["limitations"].append(res["credit_note"])
        if res.get("small_sample_warning"):
            evidence["limitations"].append(res["small_sample_warning"])

        grps = res.get("groups", [])
        if dim == "campaign_id":
            evidence["sample_size_n"] = len(grps)
            md = ["### ⚖️ So sánh Hiệu quả Chương trình Khuyến mãi (DiD & ITS)\n"]
            md.append("| Chương trình | Loại KM | Chi phí CK | DiD IncSales | DiD IncGP | ITS IncGP | PullFwd% | Quyết định |")
            md.append("|---|---|---:|---:|---:|---:|---:|---|")
            for g in grps:
                md.append(
                    f"| **{g['entity']}** | {g['campaign_type']} ({g['discount_pct']}%) | {_fmt_ty(g['discount_cost'])} | "
                    f"{_fmt_ty(g['did_inc_sales'])} | **{_fmt_ty(g['did_inc_gp'])}** | {_fmt_ty(g['its_inc_gp'])} | "
                    f"{g['did_pull_pct']}% | **{g['decision']}** |"
                )
            md_sections.append("\n".join(md))
            chart_spec = _chart_from_tool("compare_groups_statistical", res)
        elif grps:
            evidence["sample_size_n"] = sum((g.get("completed_main_n") or g.get("txn_count") or g.get("line_count") or 0) for g in grps)
            scope_txt = " · ".join(f"{k}={v}" for k, v in (res.get("scope") or {}).items())
            md = [f"### ⚖️ So sánh theo `{dim}` *(Phạm vi: `{scope_txt}`)*\n"]
            if any(g.get("ew_attach_rate_pct") is not None for g in grps):
                md.append("| Nhóm so sánh | Đơn máy chính (n) | Doanh thu thuần | Lãi gộp (GM%) | Bán kèm PK [95% CI] | Bán kèm BHMR [95% CI] | Đổi trả |")
                md.append("|---|---:|---:|---:|---:|---:|---:|")
                for g in grps:
                    acc_ci = f"[{g['acc_ci95'][0]}%; {g['acc_ci95'][1]}%]" if g.get("acc_ci95") else ""
                    ew_ci = f"[{g['ew_ci95'][0]}%; {g['ew_ci95'][1]}%]" if g.get("ew_ci95") else ""
                    md.append(
                        f"| **{g['entity']}** | {_fmt_int(g.get('completed_main_n', 0))} | {_fmt_ty(g['net_revenue'])} | "
                        f"{_fmt_ty(g['gross_profit'])} ({g['gross_margin_pct']}%) | "
                        f"**{g.get('acc_attach_rate_pct', 0)}%** {acc_ci} | **{g.get('ew_attach_rate_pct', 0)}%** {ew_ci} | "
                        f"{g.get('return_rate_pct', 0)}% |"
                    )
            else:
                md.append("| Nhóm so sánh | Doanh thu thuần | Giá vốn | Lợi nhuận gộp | Biên gộp (GM%) | Sản lượng |")
                md.append("|---|---:|---:|---:|---:|---:|")
                for g in grps:
                    md.append(
                        f"| **{g['entity']}** | {_fmt_ty(g['net_revenue'])} | {_fmt_ty(g['cogs'])} | "
                        f"**{_fmt_ty(g['gross_profit'])}** | **{g['gross_margin_pct']}%** | {_fmt_int(g['quantity'])} |"
                    )

            st = res.get("statistical_tests")
            if st:
                ew_z = st["ew_ztest"]
                acc_z = st["acc_ztest"]
                md.append(
                    f"\n- **Kiểm định thống kê 2 tỷ lệ (`{st['group_a']}` vs `{st['group_b']}`):**\n"
                    f"  - Chênh lệch bán kèm **Bảo hành MR (EW):** **{st['delta_ew_pp']:+.2f} đpt** (`Z = {ew_z['z_stat']}`, `p = {ew_z['p_value']}` → {'**có ý nghĩa thống kê ở mức 95%**' if ew_z['significant_95'] else 'chưa đủ ý nghĩa thống kê'}).\n"
                    f"  - Chênh lệch bán kèm **Phụ kiện (Acc):** **{st['delta_acc_pp']:+.2f} đpt** (`Z = {acc_z['z_stat']}`, `p = {acc_z['p_value']}` → {'có ý nghĩa thống kê 95%' if acc_z['significant_95'] else 'không khác biệt có ý nghĩa thống kê'})."
                )
            if dim == "payment_method" and engine.is_default_active():
                ex = engine.exact_sku_installment.get("full_period", {})
                if ex.get("matched_skus"):
                    md.append(
                        f"- **Kiểm soát Selection Bias (Exact-SKU Matching {ex['matched_skus']} SKU):** ~**{ex['selection_bias_share_pct']}%** chênh AOV thô là do khách chọn mua máy đắt hơn, nhưng trong cùng 1 SKU, Trả góp 0% vẫn tăng thực BHMR **+{ex['matched_delta_ew_pp']} đpt**."
                    )
            md_sections.append("\n".join(md))
            chart_spec = _chart_from_tool("compare_groups_statistical", res)

    # INTENT 1: TRA_CUU_SO_LIEU
    else:
        is_audit = any(k in ql for k in ["sai phạm", "áp mã", "oos", "pos", "vượt trần", "300k", "300.000", "kiểm toán"])
        is_mgmt = any(k in ql for k in ["ban quản lý", "ban giám đốc", "chú ý", "vấn đề trọng yếu", "tổng kết"])
        is_brand_q = any(k in ql for k in ["thương hiệu", "thuong hieu", "nhãn hàng", "hãng nào", "brand"])
        is_trend_q = any(k in ql for k in ["theo tháng", "theo quý", "xu hướng", "diễn biến", "tháng nào cao nhất", "tháng nào thấp nhất", "quý nào"])
        is_store_rank = (
            any(k in ql for k in ["cửa hàng nào", "hiệu quả thấp", "kém hiệu quả", "ưu tiên can thiệp", "huấn luyện"])
            or bool(re.search(r"\b(?:top|bottom)\s*\d*\s*(?:cửa hàng|ch|store)", ql))
        ) and len(ctx["store_ids"]) == 0
        is_cat_ranking = any(k in ql for k in ["ngành hàng nào", "biên lợi nhuận cao nhất", "biên lợi nhuận thấp nhất", "theo ngành hàng"]) and "category" not in f

        if is_audit:
            res, tr = _execute_tool("get_audit_anomalies", {"filters": f})
            tool_calls.append(tr)
            s = res.get("summary", {})
            evidence["raw_data"]["audit"] = {k: v for k, v in res.items() if k != "all_stores"}
            evidence["sample_size_n"] = s.get("total_discount_lines", 0)
            evidence["sample_records"] = res.get("samples", [])[:3]
            evidence["formulas"] = ["OOS_Rate = Số dòng giảm giá vi phạm (sai ngành hàng hoặc quà tặng > 300.000đ) / Tổng dòng có giảm giá"]
            evidence["limitations"] = ["Lỗi sai ngành hàng xảy ra đồng đều trên 100% nhân viên tại 6 cửa hàng → bằng chứng lỗi cấu hình POS cục bộ, không quy kết gian lận cá nhân."]
            md_sections.append(
                "### 🛡️ Kết quả Kiểm toán Giảm giá Sai phạm vi (OOS Audit)\n"
                f"- **Tổng dòng vi phạm:** **{_fmt_int(s.get('total_oos_lines', 0))} / {_fmt_int(s.get('total_discount_lines', 0))} dòng giảm giá** (**{s.get('oos_rate_pct', 0)}%**), tổng thiệt hại **{_fmt_tr(s.get('total_oos_vnd', 0))}**.\n"
                f"- **Sai ngành hàng:** **{_fmt_int(s.get('cat_not_eligible_lines', 0))} dòng** ({_fmt_tr(s.get('cat_not_eligible_vnd', 0))}) tại đúng **{s.get('outlier_store_count', 0)} cửa hàng** (`{', '.join(s.get('outlier_store_ids', []))}`), χ² = `{_fmt_int(s.get('chi2_homogeneity', 0))}` (`p ≈ 0`).\n"
                f"- **Quà tặng vượt trần 300k:** **{_fmt_int(s.get('gift_exceeds_300k_lines', 0))} dòng** ({_fmt_tr(s.get('gift_exceeds_300k_vnd', 0))}) trên toàn chuỗi ở CT010/CT020."
            )

        elif is_mgmt:
            res, tr = _execute_tool("generate_automated_insights", {"filters": f})
            tool_calls.append(tr)
            kpi_r, tr2 = _execute_tool("query_filtered_metric", {"filters": f})
            tool_calls.append(tr2)
            evidence["raw_data"]["insights"] = res
            evidence["raw_data"]["kpis"] = kpi_r["kpis"]
            evidence["sample_size_n"] = kpi_r["sample_size_n"]
            evidence["formulas"] = list(kpi_r["formulas"].values())[:2]
            evidence["limitations"] = [PRE_REBATE_DISCLAIMER, CREDIT_DATA_DISCLAIMER]
            lines_md = ["### 🎯 Các vấn đề trọng yếu Ban quản lý cần chú ý ngay\n"]
            for i, ins in enumerate(res.get("insights", []), 1):
                lines_md.append(f"**{i}. [{ins['severity']}] {ins['title']}**\n- *Bằng chứng:* {'; '.join(ins['evidence'][:2])}\n- *Hành động:* {ins['recommended_actions'][0]}")
            md_sections.append("\n\n".join(lines_md))

        elif is_brand_q:
            res, tr = _execute_tool("get_brand_performance", {"filters": f, "top_n": 12})
            tool_calls.append(tr)
            evidence["raw_data"]["brands"] = res
            evidence["sample_size_n"] = sum(b.get("quantity", 0) for b in res.get("brands", []))
            evidence["formulas"] = ["GM% = (Lợi nhuận gộp Pre-Rebate / Doanh thu thuần) × 100%"]
            evidence["limitations"] = [PRE_REBATE_DISCLAIMER]
            md_sections.append(_format_specialized_fallback("get_brand_performance", res))
            chart_spec = _chart_from_tool("get_brand_performance", res)

        elif is_trend_q:
            gran = "quarter" if "quý" in ql else "month"
            res, tr = _execute_tool("get_time_series", {"granularity": gran, "filters": f})
            tool_calls.append(tr)
            evidence["raw_data"]["time_series"] = res
            evidence["sample_size_n"] = len(res.get("series", []))
            evidence["formulas"] = ["Tổng hợp Doanh thu thuần, Lãi gộp và GM% theo chuỗi thời gian"]
            evidence["limitations"] = [PRE_REBATE_DISCLAIMER]
            md_sections.append(_format_specialized_fallback("get_time_series", res))
            chart_spec = _chart_from_tool("get_time_series", res)

        elif is_store_rank:
            metric = "priority_score" if any(k in ql for k in ["hiệu quả thấp", "kém hiệu quả", "huấn luyện", "can thiệp", "ưu tiên"]) else (
                "gross_margin_pct" if "biên" in ql else ("net_revenue" if "doanh thu" in ql and "lãi" not in ql else "gross_profit")
            )
            res, tr = _execute_tool(
                "get_store_rankings",
                {"metric": metric, "top_n": ctx["top_n"], "bottom_n": ctx["top_n"], "filters": f},
            )
            tool_calls.append(tr)
            evidence["raw_data"]["store_rankings"] = {k: v for k, v in res.items() if k != "all_stores"}
            evidence["sample_size_n"] = res.get("total_stores", 80)
            evidence["formulas"] = ["Priority_Score = 40% Thiếu hụt PK chuẩn hóa (O–E) + 35% Thiếu hụt BHMR chuẩn hóa + 25% Tỷ lệ OOS"]
            evidence["limitations"] = [PRE_REBATE_DISCLAIMER, "Đánh giá công bằng theo chuẩn hóa 5 chiều bối cảnh, tránh thiên lệch quy mô cửa hàng Lớn vs Mini."]

            if metric == "priority_score":
                prio = res.get("priority_intervention_top10", [])[: max(5, ctx["top_n"])]
                md = ["### 🏪 Cửa hàng hiệu quả thấp / Ưu tiên can thiệp trước (Theo chuẩn Hạng mục E/F)\n"]
                md.append("| # | Cửa hàng | Vùng / Quy mô | Điểm ƯT | PK (Lệch chuẩn) | BHMR (Lệch chuẩn) | OOS% | Doanh thu thuần |")
                md.append("|---:|---|---|---:|---:|---:|---:|---:|")
                for i, s in enumerate(prio, 1):
                    md.append(
                        f"| {i} | **{s['store_id']}** | {s['region']} / {s['store_size']} | **{s['priority_score']}** | "
                        f"{s['acc_attach_rate_pct']}% (`{s['acc_adj_diff_pp']:+.1f}đpt`) | {s['ew_attach_rate_pct']}% (`{s['ew_adj_diff_pp']:+.1f}đpt`) | "
                        f"{s['oos_rate_pct']}% | {_fmt_ty(s['net_revenue'])} |"
                    )
                md_sections.append("\n".join(md))
                chart_spec = {
                    "type": "bar",
                    "title": "Điểm ưu tiên can thiệp cửa hàng (càng cao càng cần ưu tiên)",
                    "labels": [s["store_id"] for s in prio],
                    "series": [{"name": "Priority Score", "data": [s["priority_score"] for s in prio]}],
                }
            else:
                top_s, bot_s = res.get("top_stores", []), res.get("bottom_stores", [])
                md = [f"### 🏪 Xếp hạng Top {len(top_s)} & Bottom {len(bot_s)} Cửa hàng ({res.get('metric_meta', {}).get('label', metric)})\n"]
                md.append("| Nhóm | Cửa hàng | Vùng / Quy mô | Doanh thu thuần | Lợi nhuận gộp | Biên gộp |")
                md.append("|---|---|---|---:|---:|---:|")
                for s in top_s:
                    md.append(f"| Top | **{s['store_id']}** | {s['region']}/{s['store_size']} | {_fmt_ty(s['net_revenue'])} | **{_fmt_ty(s['gross_profit'])}** | {s['gross_margin_pct']}% |")
                for s in bot_s:
                    md.append(f"| Bottom | **{s['store_id']}** | {s['region']}/{s['store_size']} | {_fmt_ty(s['net_revenue'])} | **{_fmt_ty(s['gross_profit'])}** | {s['gross_margin_pct']}% |")
                md_sections.append("\n".join(md))

        elif is_cat_ranking:
            res, tr = _execute_tool("get_category_performance", {"filters": f})
            tool_calls.append(tr)
            cats = res.get("categories", [])
            evidence["raw_data"]["categories"] = cats
            evidence["sample_size_n"] = sum(c["quantity"] for c in cats)
            evidence["formulas"] = ["GM% = (Lợi nhuận gộp Pre-Rebate / Doanh thu thuần) × 100%"]
            evidence["limitations"] = [PRE_REBATE_DISCLAIMER]
            if cats:
                best_m = max(cats, key=lambda x: x["gross_margin_pct"])
                worst_m = min(cats, key=lambda x: x["gross_margin_pct"])
                md = [
                    "### 📦 Tra cứu Hiệu quả theo Ngành hàng\n"
                    f"- **Biên lợi nhuận cao nhất:** **{best_m['category']}** (**{best_m['gross_margin_pct']}%**, Lãi gộp {_fmt_ty(best_m['gross_profit'])})\n"
                    f"- **Biên lợi nhuận thấp nhất:** **{worst_m['category']}** (**{worst_m['gross_margin_pct']}%**, Lãi gộp {_fmt_ty(worst_m['gross_profit'])})\n",
                    "| Ngành hàng | Doanh thu thuần | Tỷ trọng DT | Giá vốn | Lợi nhuận gộp | Biên gộp (GM%) |",
                    "|---|---:|---:|---:|---:|---:|",
                ]
                for c in cats:
                    md.append(
                        f"| **{c['category']}** | {_fmt_ty(c['net_revenue'])} | {c['revenue_share_pct']}% | "
                        f"{_fmt_ty(c['cogs'])} | **{_fmt_ty(c['gross_profit'])}** | **{c['gross_margin_pct']}%** |"
                    )
                md_sections.append("\n".join(md))
                chart_spec = _chart_from_tool("get_category_performance", res)

        else:
            res, tr = _execute_tool("query_filtered_metric", {"filters": f, "include_samples": True})
            tool_calls.append(tr)
            k = res["kpis"]
            evidence["raw_data"]["filtered_metric"] = res
            evidence["scope"] = res["scope"]
            evidence["sample_size_n"] = res["sample_size_n"]
            evidence["sample_records"] = res.get("sample_records", [])
            evidence["formulas"] = [
                res["formulas"]["net_revenue"],
                res["formulas"]["gross_profit"],
                res["formulas"]["gross_margin_pct"],
            ]
            evidence["limitations"] = [PRE_REBATE_DISCLAIMER]
            if res.get("small_sample_warning"):
                evidence["limitations"].append(res["small_sample_warning"])

            scope_str = " · ".join(f"{sk}={sv}" for sk, sv in res["scope"].items())
            md = [
                f"### 📊 Kết quả Tra cứu Số liệu Thực tế *(Phạm vi: `{scope_str}`)*\n",
                f"- **Doanh thu thuần (NR):** **{_fmt_ty(k['total_net_revenue'])}** *(DT gộp: {_fmt_ty(k['total_gross_revenue'])}, Chiết khấu: {_fmt_ty(k['total_discount'])})*",
                f"- **Giá vốn chuẩn (COGS):** **{_fmt_ty(k['total_cogs'])}**",
                f"- **Lợi nhuận gộp (Pre-Rebate):** **{_fmt_ty(k['total_gross_profit'])}**",
                f"- **Tỷ suất Lợi nhuận gộp (GM%):** **{k['gross_margin_pct']}%**",
                f"- **Cỡ mẫu dữ liệu:** **n = {_fmt_int(res['sample_size_n'])} giao dịch** ({_fmt_int(res['line_count'])} dòng chi tiết; Hoàn tất: {_fmt_int(k['completed_txns'])}, Đổi trả: {_fmt_int(k['return_txns'])} = {k['return_rate_pct']}%)",
            ]
            if k.get("acc_attach_rate_pct") is not None and res.get("completed_main_n", 0) > 0:
                acc_ci = res.get("acc_attach_ci95", [0, 0])
                ew_ci = res.get("ew_attach_ci95", [0, 0])
                md.append(
                    f"- **Tỷ lệ bán kèm** *(trên {_fmt_int(res['completed_main_n'])} đơn máy chính Hoàn tất)*: "
                    f"Phụ kiện **{k['acc_attach_rate_pct']}%** (95% CI [{acc_ci[0]}%; {acc_ci[1]}%]) · "
                    f"Bảo hành MR **{k['ew_attach_rate_pct']}%** (95% CI [{ew_ci[0]}%; {ew_ci[1]}%])"
                )
            if res.get("sample_records"):
                md.append("\n**Trích mẫu bản ghi gốc đối chứng (`transactions_clean.csv`):**")
                for sr in res["sample_records"]:
                    md.append(
                        f"- `{sr['txn_id']}` ({sr['txn_date']}, {sr['store_id']}, Ca {sr['shift']}, {sr['payment_method']}, {sr['status']}): "
                        f"DT {_fmt_int(sr['net_revenue'])} đ · LG {_fmt_int(sr['gross_profit'])} đ"
                    )
            md_sections.append("\n".join(md))

    det_md = "\n\n".join(md_sections)
    if evidence["formulas"]:
        det_md += "\n\n### 📐 Công thức & Giới hạn Độ tin cậy\n" + "\n".join(f"- **Công thức:** {fm}" for fm in evidence["formulas"] if fm)
    if evidence["limitations"]:
        det_md += "\n" + "\n".join(f"- **Giới hạn:** {lm}" for lm in dict.fromkeys(evidence["limitations"]) if lm)

    return {
        "intent": intent,
        "tool_calls": tool_calls,
        "evidence": evidence,
        "deterministic_markdown": det_md,
        "chart_spec": chart_spec,
    }


# =====================================================================
# STEP 4: EXECUTIVE-GRADE PRACTICAL INSIGHT GENERATION (GEMINI)
# =====================================================================
def _sanitize_for_external_llm(obj: Any) -> Any:
    forbidden_keys = {"staff_id", "staff_group", "customer_id"}
    if isinstance(obj, dict):
        return {k: _sanitize_for_external_llm(v) for k, v in obj.items() if k not in forbidden_keys}
    if isinstance(obj, list):
        return [_sanitize_for_external_llm(x) for x in obj[:25]]
    return obj


def _generate_with_gemini(
    question: str,
    intent_label: str,
    evidence: dict[str, Any],
    api_key: str,
    history: list[dict[str, str]] | None = None,
) -> tuple[str, str]:
    safe_evidence = _sanitize_for_external_llm(evidence)
    ev_json = json.dumps(safe_evidence, ensure_ascii=False)
    if len(ev_json) > 16000:
        ev_json = ev_json[:16000] + "..."

    system_prompt = (
        "Bạn là Chuyên gia Phân tích Kinh doanh Bán lẻ Cấp cao (Senior BI Partner) của **Thế Giới Di Động (TGDD)**, "
        "trực tiếp tham mưu cho Quản lý Vùng và Quản lý Ngành hàng.\n\n"
        "NGUYÊN TẮC SỐ LIỆU (BẮT BUỘC 100%):\n"
        "1. MỌI con số tài chính/thống kê nêu ra PHẢI lấy chính xác từ JSON kết quả Python/Pandas bên dưới "
        "(hoặc chênh lệch/tỷ lệ tính đúng trực tiếp từ các số trong JSON). TUYỆT ĐỐI KHÔNG tự bịa số liệu, "
        "không tự đặt ra các con số mục tiêu tài chính giả định kiểu 'giúp tăng 15% doanh thu' hay 'tiết kiệm 20 tỷ' khi JSON không có.\n"
        "2. Định dạng số tiếng Việt mạch lạc, tự nhiên (tỷ VNĐ, triệu VNĐ, %, đpt).\n"
        "3. Mục 10.1: TUYỆT ĐỐI không nêu tên/mã hay xếp hạng cá nhân nhân viên, không tiết lộ PII khách hàng.\n\n"
        "TIÊU CHUẨN CÂU TRẢ LỜI SẮC BÉN & THỰC TẾ:\n"
        "- **Mở đầu đi thẳng vào đáp án:** 1–2 câu tóm gọn kết luận chính kèm con số quan trọng nhất.\n"
        "- **Bằng chứng số liệu rõ ràng:** Trình bày bảng Markdown gọn dễ quét mắt (kèm phạm vi lọc, công thức, cỡ mẫu `n`, và trích dẫn mã `txn_id` / `store_id` / `campaign_id` / `product_id` nếu có trong JSON).\n"
        "- **Insight kinh doanh sắc bén & Hành động thực chiến:**\n"
        "  • Đừng chỉ đọc lại bảng số! Hãy giải mã **bản chất kinh doanh** đằng sau dữ liệu (VD: cơ cấu biên lợi nhuận giữa máy chính vs nhóm bán kèm, áp lực lưu lượng tại khung giờ/ca cao điểm, hiện tượng kéo nhu cầu trước/sau khuyến mãi, khác biệt hành vi giữa các phân khúc giá/khu vực/khách thành viên).\n"
        "  • Đưa ra **2–3 đề xuất hành động cụ thể, triển khai được ngay tại sàn bán lẻ hoặc ngành hàng** (chỉ rõ làm ở nhóm cửa hàng/khung giờ/quầy nào, cách bố trí kịch bản bán hàng hay cấu hình POS ra sao). CẤM viết sáo rỗng chung chung kiểu 'tăng cường marketing', 'nâng cao chất lượng phục vụ', 'tối ưu chi phí'.\n"
        "  • Không khẳng định nguyên nhân chưa được dữ liệu chứng minh — nếu là giả thuyết vận hành cần kiểm chứng thêm tại cửa hàng, hãy nói rõ là giả thuyết cần kiểm tra.\n"
        "- **Lưu ý độ tin cậy (1–2 dòng ngắn gọn):** Ghi chú `Pre-Rebate` khi có lãi gộp, ghi chú `Selection Bias`/thiếu dữ liệu tín dụng khi có Trả góp 0%, cảnh báo nếu cỡ mẫu `n` nhỏ."
    )

    hist_note = ""
    if history:
        last_u = [h["content"] for h in history[-4:] if h.get("role") == "user"]
        if len(last_u) > 1:
            hist_note = f"Ngữ cảnh câu hỏi trước đó: {last_u[-2][:180]}\n"

    user_content = (
        f"{hist_note}"
        f"Phân loại: {intent_label}\n"
        f"Câu hỏi của quản lý: {question}\n\n"
        f"KẾT QUẢ TÍNH TOÁN THỰC TẾ TỪ PYTHON/PANDAS (NGUỒN BẰNG CHỨNG DUY NHẤT):\n"
        f"{ev_json}"
    )

    return _call_gemini_rest(
        system_prompt,
        user_content,
        api_key,
        temperature=0.22,
        max_tokens=4096,
        json_mode=False,
        prefer_fast=False,
        timeout=28,
    )


# =====================================================================
# STEP 5: SMART ANTI-HALLUCINATION CHECKER
# =====================================================================
def _collect_allowed_numbers(obj: Any, bucket: set[float], raw_metrics: list[float]) -> None:
    if isinstance(obj, bool):
        return
    if isinstance(obj, (int, float)) and not math.isnan(float(obj)) and not math.isinf(float(obj)):
        v = float(obj)
        for val in (v, abs(v)):
            bucket.add(val)
            if abs(val) >= 1e5:
                bucket.add(val / 1e9)
                bucket.add(val / 1e6)
                bucket.add(val / 1e3)
            if 0 < abs(val) <= 1.0:
                bucket.add(val * 100.0)
        if len(raw_metrics) < 80:
            raw_metrics.append(abs(v))
            if abs(v) >= 1e5:
                raw_metrics.append(abs(v) / 1e9)
                raw_metrics.append(abs(v) / 1e6)
    elif isinstance(obj, str):
        for m in re.findall(r"\d+(?:[.,]\d+)?", obj):
            try:
                bucket.add(float(m.replace(",", ".")))
            except ValueError:
                pass
    elif isinstance(obj, dict):
        for v in obj.values():
            _collect_allowed_numbers(v, bucket, raw_metrics)
    elif isinstance(obj, list):
        for x in obj:
            _collect_allowed_numbers(x, bucket, raw_metrics)


def _parse_vi_number(token: str) -> list[float]:
    vals: set[float] = set()
    t = token.strip()
    if "." in t and "," in t:
        if t.rfind(",") > t.rfind("."):
            try:
                vals.add(float(t.replace(".", "").replace(",", ".")))
            except ValueError:
                pass
        else:
            try:
                vals.add(float(t.replace(",", "")))
            except ValueError:
                pass
    elif "," in t:
        parts = t.split(",")
        if len(parts) == 2 and len(parts[1]) != 3:
            try:
                vals.add(float(t.replace(",", ".")))
            except ValueError:
                pass
        else:
            try:
                vals.add(float(t.replace(",", "")))
                vals.add(float(t.replace(",", ".")))
            except ValueError:
                pass
    elif "." in t:
        parts = t.split(".")
        if len(parts) >= 2 and all(len(p) == 3 for p in parts[1:]):
            try:
                vals.add(float(t.replace(".", "")))
                vals.add(float(t))
            except ValueError:
                pass
        else:
            try:
                vals.add(float(t))
            except ValueError:
                pass
    else:
        try:
            vals.add(float(t))
        except ValueError:
            pass
    return list(vals)


def anti_hallucination_verify(
    draft_text: str, evidence: dict[str, Any], question: str
) -> dict[str, Any]:
    """Step 5: Verify financial/statistical numbers in LLM output against Step 3 Pandas outputs,
    while allowing legitimate pairwise differences/ratios/sums and non-metric operational tokens."""
    allowed: set[float] = {
        0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0, 11.0, 12.0, 14.0, 15.0,
        18.0, 20.0, 21.0, 22.0, 24.0, 25.0, 28.0, 30.0, 35.0, 40.0, 50.0, 60.0, 80.0, 90.0,
        95.0, 100.0, 200.0, 250.0, 300.0, 300000.0, 500.0, 731.0, 2024.0, 2025.0,
        0.5, 0.05, 0.01, 1.15, 1.2, 1.96, 10.1,
    }
    raw_metrics: list[float] = []
    _collect_allowed_numbers(evidence, allowed, raw_metrics)
    _collect_allowed_numbers(question, allowed, raw_metrics)

    # Add legitimate pairwise derived differences, sums, ratios, and % changes from evidence numbers
    uniq_m = sorted({round(x, 4) for x in raw_metrics if x > 0})[:45]
    for i in range(len(uniq_m)):
        a = uniq_m[i]
        for j in range(i + 1, len(uniq_m)):
            b = uniq_m[j]
            allowed.add(abs(b - a))
            allowed.add(a + b)
            if a > 0:
                allowed.add(b / a)
                allowed.add(((b - a) / a) * 100.0)
            if b > 0:
                allowed.add(a / b)
                allowed.add((a / b) * 100.0)
                allowed.add(((b - a) / b) * 100.0)

    # Strip codes, dates, hours, list ordinals, and product/month notations
    cleaned = re.sub(r"\b(?:TGDD|CT|GD|SP|KH|NV)[-_]?\d+\b", " ", draft_text, flags=re.IGNORECASE)
    cleaned = re.sub(r"\b20\d{2}-\d{2}(?:-\d{2})?\b", " ", cleaned)
    cleaned = re.sub(r"\b\d{1,2}/\d{1,2}/20\d{2}\b", " ", cleaned)
    cleaned = re.sub(r"\b\d{1,2}/20\d{2}\b", " ", cleaned)
    cleaned = re.sub(r"\b(?:[01]?\d|2[0-3])\s*(?:h|giờ|:\d{2})\b", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\b(?:12|24)\s*(?:tháng|t)\b", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"(?m)^\s*\d{1,2}\.\s+", " ", cleaned)

    tokens = re.findall(r"(?<![A-Za-z_])\d+(?:[.,]\d+)*", cleaned)
    checked = 0
    matched = 0
    flagged: list[str] = []

    allowed_list = list(allowed)
    for tok in tokens:
        candidates = _parse_vi_number(tok)
        if not candidates:
            continue
        checked += 1
        ok = False
        for c in candidates:
            if c in allowed:
                ok = True
                break
            for a in allowed_list:
                if abs(c - a) <= 0.08 or (a != 0 and abs(c - a) / abs(a) <= 0.015):
                    ok = True
                    break
            if ok:
                break
        if ok:
            matched += 1
        else:
            flagged.append(tok)

    passed = len(flagged) == 0
    return {
        "status": "VERIFIED" if passed else "HALLUCINATION_BLOCKED_FALLBACK",
        "passed": passed,
        "checked_numbers": checked,
        "matched_numbers": matched,
        "flagged_numbers": flagged[:8],
    }


def _default_followups(intent: str, ql: str) -> list[str]:
    pool = [
        "Khung giờ nào trong ngày có doanh thu cao nhất nhưng tỷ lệ bán kèm phụ kiện lại giảm?",
        "So sánh doanh thu, AOV và tỷ lệ bán kèm giữa khách thành viên và khách vãng lai năm 2025?",
        "Thương hiệu Điện thoại nào mang lại biên lợi nhuận gộp cao nhất ở TP.HCM và Hà Nội?",
        "Phân khúc giá máy nào có tỷ lệ bán kèm bảo hành mở rộng cao nhất?",
        "Chương trình Siêu sale 9.9 năm 2025 có lời không và cần rút kinh nghiệm gì?",
        "Khách mua Laptop nên được gợi ý combo bán kèm nào để tối ưu lãi gộp?",
    ]
    return [q for q in pool if q.lower()[:20] not in ql][:4]


# =====================================================================
# MAIN AGENT ENTRY POINT
# =====================================================================
def ask_business_agent(
    question: str,
    history: list[dict[str, str]] | None = None,
    filters: dict[str, Any] | None = None,
    use_llm: bool = True,
) -> dict[str, Any]:
    """Execute the upgraded TGDD AI Business Intelligence Agent pipeline."""
    engine.initialize()
    if not question or not question.strip():
        raise ValueError("Vui lòng nhập câu hỏi kinh doanh bằng tiếng Việt.")

    t_start = time.perf_counter()
    ql = question.strip().lower()
    has_history = bool(history and len(history) > 1)

    # STEP 0: Friendly greeting handler
    if _is_pure_greeting(ql):
        return {
            "intent": "CHAO_HOI",
            "intent_label": INTENT_LABELS_VI["CHAO_HOI"],
            "refused": False,
            "refusal_rule": None,
            "mode": "greeting",
            "model": "TGDD AI Assistant",
            "answer_markdown": (
                "### 👋 Xin chào! Tôi là Trợ lý AI Phân tích Kinh doanh của Thế Giới Di Động (TGDD)\n\n"
                "Tôi đã kết nối trực tiếp kho dữ liệu sạch của **80 cửa hàng TGDD (01/01/2024 – 31/12/2025, 1.256.503 giao dịch)** "
                "và có thể trả lời mọi câu hỏi kinh doanh thực tế kèm số liệu đối chứng & đề xuất hành động:\n\n"
                "- **Doanh thu, lãi gộp & biên lợi nhuận:** theo cửa hàng, thành phố, khu vực, ngành hàng, thương hiệu, phân khúc giá, tháng/quý/giờ.\n"
                "- **Hành vi mua sắm & Bán kèm:** khách thành viên vs vãng lai, Trả góp 0% vs tiền mặt, Ca Sáng/Chiều/Tối, gợi ý combo MBA.\n"
                "- **Hiệu quả Khuyến mãi & Kiểm toán POS:** đánh giá lời/lỗ thực (DiD/ITS), kéo nhu cầu, rò rỉ giảm giá OOS.\n\n"
                "Bạn muốn tôi phân tích vấn đề nào trước?"
            ),
            "tool_calls": [],
            "evidence_summary": {"scope": {"dataset": "80 cửa hàng TGDD (2024–2025)"}},
            "anti_hallucination": {"status": "VERIFIED", "passed": True, "checked_numbers": 0, "matched_numbers": 0, "flagged_numbers": []},
            "pipeline_steps": [],
            "chart_spec": None,
            "follow_up_suggestions": _default_followups("CHAO_HOI", ql),
            "dataset_info": engine.get_active_dataset_info(),
            "total_duration_ms": round((time.perf_counter() - t_start) * 1000.0, 1),
        }

    # STEP 1 (fast extraction for offline fallback / filter defaults) & STEP 2 (Hard Guardrails)
    ctx = classify_intent_and_extract(question, ui_filters=filters)
    guard = evaluate_guardrails(question, has_history=has_history)
    if guard["blocked"]:
        return _build_refusal_response(guard, ctx["lower"], t_start)

    api_key = (_RUNTIME_API_KEY if _RUNTIME_API_KEY is not None else get_runtime_gemini_key()) if use_llm else None

    # STEP 2.5 + STEP 3: Gemini Semantic Planner (catches subtle off-topic & handles ANY ad-hoc business question!)
    step3: dict[str, Any] | None = None
    planner_used = False
    if api_key and engine.is_default_active():
        try:
            plan = _plan_with_gemini(question, history, api_key)
            p_dec = str(plan.get("decision") or "").upper()
            if p_dec in ("OFF_TOPIC", "ETHICS_REFUSAL", "OUT_OF_DATA_SCOPE"):
                rule_map = {
                    "OFF_TOPIC": "G6_OFF_TOPIC_NON_BUSINESS",
                    "ETHICS_REFUSAL": "G1_ETHICS_STAFF_MUC_10_1",
                    "OUT_OF_DATA_SCOPE": "G5_MISSING_DATA_VARIABLE",
                }
                reason = plan.get("refusal_reason") or "Câu hỏi nằm ngoài phạm vi dữ liệu kinh doanh TGDD."
                refusal_obj = (
                    _build_off_topic_refusal(question, reason)
                    if p_dec == "OFF_TOPIC"
                    else {
                        "blocked": True,
                        "rule_code": rule_map[p_dec],
                        "reason": reason,
                        "refusal_markdown": (
                            f"### 🛑 Từ chối an toàn — Ngoài phạm vi / Quy định dữ liệu TGDD\n\n"
                            f"{reason}\n\n"
                            "- **Phạm vi dữ liệu hỗ trợ:** 80 cửa hàng thí điểm TGDD giai đoạn **01/01/2024 – 31/12/2025**, tuân thủ Mục 10.1 (không xếp hạng cá nhân nhân viên, không PII khách hàng, không suy diễn biến ngoài POS)."
                        ),
                    }
                )
                return _build_refusal_response(refusal_obj, ctx["lower"], t_start)

            step3 = _execute_planner_step3(plan, question, api_key)
            if step3 is not None:
                planner_used = True
        except Exception:
            step3 = None

    # Fallback to deterministic Step 3 if offline, uploaded CSV, or planner failed
    if step3 is None:
        step3 = _run_tools_for_intent(ctx)

    final_intent = step3.get("intent") or ctx["intent"]
    final_intent_label = INTENT_LABELS_VI.get(final_intent, ctx["intent_label"])
    tool_calls = step3["tool_calls"]
    evidence = step3["evidence"]
    det_md = step3["deterministic_markdown"]
    chart_spec = step3["chart_spec"]

    # STEP 4: Evidence-Grounded Synthesis with Sharp Practical Insights
    used_gemini = False
    used_model_name = _RUNTIME_MODEL
    fallback_notice = None
    draft_md = det_md

    if api_key:
        try:
            draft_md, used_model_name = _generate_with_gemini(
                question, final_intent_label, evidence, api_key, history=history
            )
            used_gemini = True
        except Exception as exc:
            fallback_notice = f"Gemini tạm gián đoạn ({str(exc)[:100]}). Hệ thống sử dụng trực tiếp bản tổng hợp chuẩn xác từ Python/Pandas."
            draft_md = det_md

    # STEP 5: Smart Anti-Hallucination Verification
    if used_gemini:
        ah = anti_hallucination_verify(draft_md, evidence, question)
        if not ah["passed"]:
            fallback_notice = (
                f"Hậu kiểm chống bịa số phát hiện {len(ah['flagged_numbers'])} con số chưa khớp tuyệt đối "
                f"({', '.join(ah['flagged_numbers'])}) → Đã tự động thay bằng bản đối soát 100% từ Python/Pandas."
            )
            final_md = det_md
            step5_status = "corrected"
        else:
            final_md = draft_md
            step5_status = "verified"
    else:
        ah = {"status": "VERIFIED", "passed": True, "checked_numbers": 0, "matched_numbers": 0, "flagged_numbers": []}
        final_md = det_md
        step5_status = "verified"

    pipeline_steps = [
        {"step": 1, "name": "Phân loại ý định", "status": "ok", "detail": final_intent_label},
        {"step": 2, "name": "Chốt chặn phạm vi & Đạo đức", "status": "ok", "detail": guard["reason"]},
        {
            "step": 3,
            "name": "Truy xuất Python/Pandas",
            "status": "ok",
            "detail": f"Đã gọi {len(tool_calls)} công cụ: {', '.join(t['tool'] for t in tool_calls)}" + (" (Semantic Planner)" if planner_used else ""),
        },
        {
            "step": 4,
            "name": "Tổng hợp & Insight thực tế",
            "status": "ok",
            "detail": f"Gemini ({used_model_name})" if used_gemini else "TGDD Deterministic Evidence Generator",
        },
        {
            "step": 5,
            "name": "Hậu kiểm chống bịa số",
            "status": step5_status,
            "detail": (
                f"KHỚP 100% ({ah['matched_numbers']}/{ah['checked_numbers']} con số đã đối chiếu)"
                if used_gemini and ah["passed"]
                else (
                    "Đã chặn sai lệch & thay bằng số Python/Pandas 100%"
                    if not ah["passed"]
                    else "100% xuất trực tiếp từ Python/Pandas (0 ước lượng LLM)"
                )
            ),
        },
    ]

    return {
        "intent": final_intent,
        "intent_label": final_intent_label,
        "refused": False,
        "refusal_rule": None,
        "mode": "gemini_5step_grounded" if used_gemini else "local_5step_pandas_agent",
        "model": f"Gemini ({used_model_name}) + Python/Pandas" if used_gemini else "TGDD Pandas Agent",
        "answer_markdown": final_md,
        "fallback_notice": fallback_notice,
        "tool_calls": tool_calls,
        "evidence_summary": {
            "scope": evidence.get("scope"),
            "sample_size_n": evidence.get("sample_size_n"),
            "formulas": evidence.get("formulas", []),
            "sample_records": evidence.get("sample_records", []),
            "limitations": list(dict.fromkeys(evidence.get("limitations", []))),
        },
        "anti_hallucination": ah,
        "pipeline_steps": pipeline_steps,
        "chart_spec": chart_spec,
        "follow_up_suggestions": _default_followups(final_intent, ctx["lower"]),
        "dataset_info": engine.get_active_dataset_info(),
        "total_duration_ms": round((time.perf_counter() - t_start) * 1000.0, 1),
    }


def _build_refusal_response(guard: dict[str, Any], ql: str, t_start: float) -> dict[str, Any]:
    pipeline_steps = [
        {"step": 1, "name": "Phân loại ý định", "status": "ok", "detail": INTENT_LABELS_VI["NGOAI_PHAM_VI_HOAC_DAO_DUC"]},
        {"step": 2, "name": "Chốt chặn phạm vi & Đạo đức", "status": "refused", "detail": f"{guard['rule_code']}: {guard['reason']}"},
        {"step": 3, "name": "Truy xuất Python/Pandas", "status": "skipped", "detail": "Dừng an toàn theo nhánh từ chối"},
        {"step": 4, "name": "Tổng hợp có bằng chứng", "status": "skipped", "detail": "Trả lời từ chối an toàn kèm gợi ý hợp lệ"},
        {"step": 5, "name": "Hậu kiểm chống bịa số", "status": "verified", "detail": "REFUSAL_SAFE — 0 số liệu suy diễn"},
    ]
    return {
        "intent": "NGOAI_PHAM_VI_HOAC_DAO_DUC",
        "intent_label": INTENT_LABELS_VI["NGOAI_PHAM_VI_HOAC_DAO_DUC"],
        "refused": True,
        "refusal_rule": guard["rule_code"],
        "mode": "guardrail_refusal",
        "model": "TGDD Guardrail Engine",
        "answer_markdown": guard["refusal_markdown"],
        "tool_calls": [],
        "evidence_summary": {"scope": "Ngoài phạm vi dữ liệu kinh doanh TGDD", "rule": guard["rule_code"]},
        "anti_hallucination": {"status": "REFUSAL_SAFE", "passed": True, "checked_numbers": 0, "matched_numbers": 0, "flagged_numbers": []},
        "pipeline_steps": pipeline_steps,
        "chart_spec": None,
        "follow_up_suggestions": _default_followups("NGOAI_PHAM_VI_HOAC_DAO_DUC", ql),
        "dataset_info": engine.get_active_dataset_info(),
        "total_duration_ms": round((time.perf_counter() - t_start) * 1000.0, 1),
    }
