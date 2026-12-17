# Hướng dẫn Đẩy Web TGDD AI Business Intelligence lên Vercel

Thư mục **`TGDD_VERCEL_DEPLOY`** đã được tối ưu và đóng gói độc lập hoàn toàn cho **Vercel Python Serverless**:
- **Đã loại bỏ `scipy` & `pyarrow`** (thay bằng công thức chuẩn `math`/`numpy` và định dạng nén không mất dữ liệu `.npz` siêu gọn: toàn bộ thư mục chỉ ~18,4 MB, tệp lớn nhất `fact_txn.npz` chỉ 9,64 MB — **nhỏ hơn rất nhiều ngưỡng 25 MB của GitHub Web UI và 250 MB của Vercel Serverless**).
- **Tách `public/`** để Vercel CDN phục vụ giao diện HTML/CSS/JS/ECharts trực tiếp cực nhanh.
- **Không chứa khóa API bí mật** (`.env` đã nằm trong `.gitignore`).

## Cách 1: Đẩy qua GitHub → Vercel (Khuyên dùng, 3 phút)
1. Tạo 1 repository mới trên GitHub và đẩy toàn bộ nội dung bên trong thư mục **`TGDD_VERCEL_DEPLOY`** lên nhánh `main` (lưu ý: `vercel.json`, `api/`, `backend/`, `public/`, `data_bundle/` nằm ngay ở thư mục gốc của repo).
2. Vào https://vercel.com/new → chọn **Import** repository vừa tạo (giữ nguyên Framework Preset: *Other*, Root Directory: `./`).
3. Mở mục **Environment Variables**, thêm biến:
   - Key: `GEMINI_API_KEY`
   - Value: *(dán Gemini API Key của bạn vào đây)*
4. Nhấn **Deploy** và chờ ~1–2 phút để nhận link web `https://<ten-du-an>.vercel.app`.

## Cách 2: Đẩy trực tiếp bằng Vercel CLI
```bash
cd "E:\DA301 CM\TGDD_VERCEL_DEPLOY"
npx vercel login
npx vercel env add GEMINI_API_KEY production
npx vercel --prod
```

## Chạy kiểm thử cục bộ ngay trong thư mục này (nếu muốn)
```bash
uvicorn api.index:app --host 127.0.0.1 --port 8001
```
