"""AI ① — which material is in the photo? (plastic / metal / cardboard / glass / other)

MobileNetV2 (frozen, ONNX) turns the photo into 1280 numbers; a small trained head (scripts/train_material.py)
gives a probability per material. Runs on CPU in ~30-60 ms. If the model files are missing, it returns None
and the app keeps working (the rules + photo hash still run).
"""
import json
import threading
from pathlib import Path

import numpy as np
from PIL import Image

ML = Path(__file__).resolve().parent.parent / "ml"
_lock = threading.Lock()
_sess = None
_head = None
MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)
LABELS = {"plastic": "Plastique", "metal": "Canettes / métal", "cardboard": "Carton / papier", "glass": "Verre",
          "other": "Mouch recyclable / ma famma chay"}


def _session():
    global _sess
    if _sess is None:
        with _lock:
            if _sess is None:
                import onnxruntime as ort
                _sess = ort.InferenceSession(str(ML / "mobilenetv2_features.onnx"), providers=["CPUExecutionProvider"])
    return _sess


def _prep(img: Image.Image) -> np.ndarray:
    img = img.convert("RGB")
    w, h = img.size
    s = 256 / min(w, h)
    img = img.resize((max(224, round(w * s)), max(224, round(h * s))), Image.BILINEAR)
    w, h = img.size
    left, top = (w - 224) // 2, (h - 224) // 2
    a = np.asarray(img.crop((left, top, left + 224, top + 224)), dtype=np.float32) / 255.0
    return ((a - MEAN) / STD).transpose(2, 0, 1)


def embed_batch(imgs: list[Image.Image]) -> np.ndarray:
    x = np.stack([_prep(i) for i in imgs]).astype(np.float32)
    return _session().run(None, {"input": x})[0].reshape(len(imgs), -1)


def available() -> bool:
    return (ML / "mobilenetv2_features.onnx").exists() and (ML / "material_head.json").exists()


def predict(img: Image.Image) -> dict | None:
    """{"code": "metal", "conf": 0.91, "probs": {...}} or None if the model is not installed."""
    global _head
    if not available():
        return None
    try:
        if _head is None:
            h = json.loads((ML / "material_head.json").read_text())
            _head = {k: np.array(v, dtype=np.float32) if k != "classes" else v for k, v in h.items()}
        f = (embed_batch([img])[0] - _head["mu"]) / _head["sd"]
        z = _head["coef"] @ f + _head["intercept"]
        p = np.exp(z - z.max())
        p /= p.sum()
        i = int(p.argmax())
        return {"code": _head["classes"][i], "conf": round(float(p[i]), 3),
                "probs": {c: round(float(v), 3) for c, v in zip(_head["classes"], p)}}
    except Exception:  # never break a sale because of the AI
        return None


def metrics() -> dict | None:
    f = ML / "material_metrics.json"
    return json.loads(f.read_text()) if f.exists() else None
