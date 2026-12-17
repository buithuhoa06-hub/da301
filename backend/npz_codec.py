"""Portable ultra-compact lossless NumPy .npz DataFrame loader (zero pyarrow / zero pickle)."""
from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd


def save_df_compact_npz(
    prefix: Path,
    arrays: dict[str, np.ndarray],
    meta: dict,
    compression: int = zipfile.ZIP_DEFLATED,
    compresslevel: int | None = 9,
) -> Path:
    """Write arrays into an .npz archive with explicit compression + companion .schema.json."""
    npz_path = Path(str(prefix) + ".npz")
    schema_path = Path(str(prefix) + ".schema.json")
    kwargs = {"compression": compression}
    if compression == zipfile.ZIP_DEFLATED and compresslevel is not None:
        kwargs["compresslevel"] = compresslevel
    with zipfile.ZipFile(npz_path, "w", **kwargs) as zf:
        for key, arr in arrays.items():
            buf = io.BytesIO()
            np.save(buf, arr, allow_pickle=False)
            zf.writestr(f"{key}.npy", buf.getvalue())
    schema_path.write_text(json.dumps(meta, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return npz_path


def _load_npy_dict(npz_path: Path) -> dict[str, np.ndarray]:
    out: dict[str, np.ndarray] = {}
    with zipfile.ZipFile(npz_path, "r") as zf:
        for name in zf.namelist():
            if not name.endswith(".npy"):
                continue
            key = name[:-4]
            with zf.open(name) as fh:
                out[key] = np.load(io.BytesIO(fh.read()), allow_pickle=False)
    return out


def load_df_npz(prefix: Path) -> pd.DataFrame:
    """Reconstruct exact full DataFrame from compact lossless .npz + .schema.json."""
    meta = json.loads(Path(str(prefix) + ".schema.json").read_text(encoding="utf-8"))
    raw = _load_npy_dict(Path(str(prefix) + ".npz"))
    n_rows = int(meta["n_rows"])
    data: dict[str, object] = {}
    cat_codes: dict[str, np.ndarray] = {}

    # Pass 1: Load stored base columns
    for col, spec in meta["stored"].items():
        kind = spec["kind"]
        if kind == "category":
            codes = raw[col]
            cat_codes[col] = codes
            data[col] = pd.Categorical.from_codes(codes, categories=spec["categories"])
        elif kind == "numeric":
            arr = raw[col]
            out_dt = spec.get("out_dtype")
            data[col] = arr.astype(out_dt, copy=False) if out_dt else arr
        elif kind == "scaled":
            arr = raw[col].astype(np.int64) * int(spec["scale"])
            out_dt = spec.get("out_dtype", "int32")
            data[col] = arr.astype(out_dt, copy=False)
        elif kind == "dict_int":
            lut = raw[f"{col}__lut"]
            out_dt = spec.get("out_dtype")
            arr = lut[raw[col]]
            data[col] = arr.astype(out_dt, copy=False) if out_dt else arr
        elif kind == "diff_scaled_rem":
            base = data[spec["base"]].astype(np.int64)
            q = raw[f"{col}__q"].astype(np.int64) * int(spec["scale"])
            r = raw[f"{col}__r"].astype(np.int64)
            out_dt = spec.get("out_dtype", "int32")
            data[col] = (base + q + r).astype(out_dt, copy=False)
        else:
            raise ValueError(f"Unsupported stored column kind: {kind}")

    # Pass 2: Reconstruct lossless derived columns in O(N) vectorized time
    for col, spec in meta.get("derived", {}).items():
        kind = spec["kind"]
        if kind == "seq_gd":
            data[col] = [f"GD{i:08d}" for i in range(1, n_rows + 1)]
        elif kind == "cat_from_cat":
            src_codes = cat_codes[spec["source"]]
            lut = np.asarray(spec["code_map"], dtype=np.int16)
            mapped_codes = lut[src_codes]
            cat_codes[col] = mapped_codes
            data[col] = pd.Categorical.from_codes(mapped_codes, categories=spec["categories"])
        elif kind == "num_from_cat":
            src_codes = cat_codes[spec["source"]]
            lut = np.asarray(spec["value_map"], dtype=spec["dtype"])
            data[col] = lut[src_codes]
        elif kind == "sub":
            a = data[spec["left"]].astype(np.int64)
            b = data[spec["right"]].astype(np.int64)
            data[col] = (a - b).astype(spec.get("dtype", "int32"), copy=False)
        elif kind == "add":
            a = data[spec["left"]].astype(np.int64)
            b = data[spec["right"]].astype(np.int64)
            data[col] = (a + b).astype(spec.get("dtype", "int32"), copy=False)
        else:
            raise ValueError(f"Unsupported derived column kind: {kind}")

    # Preserve exact canonical column ordering
    ordered = {col: data[col] for col in meta["columns"]}
    return pd.DataFrame(ordered)
