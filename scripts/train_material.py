"""Train the Raskl material classifier (AI ①): photo -> plastic / metal / cardboard / glass / other.

Transfer learning, no GPU needed:
  1. MobileNetV2 pretrained on ImageNet (ONNX Model Zoo) is used frozen, as a feature extractor (1280 numbers per photo).
  2. A small classifier (multinomial logistic regression, scikit-learn) learns our classes on top of those features.

Data: TrashNet (Gary Thung & Mindy Yang, Stanford 2016, ~2 500 photos) in data/downloads/trashnet/<class>/
      + optional own photos in data/photos/<plastic|metal|cardboard|glass|other>/ (they get extra weight).

Run:  .venv/Scripts/python.exe -m scripts.train_material
Out:  app/ml/mobilenetv2_features.onnx, app/ml/material_head.json, app/ml/material_metrics.json
"""
import json
import time
from pathlib import Path

import numpy as np
import onnx
from PIL import Image, ImageOps
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix
from sklearn.model_selection import train_test_split

ROOT = Path(__file__).resolve().parent.parent
SRC_MODEL = ROOT / "data" / "downloads" / "mobilenetv2.onnx"
FEAT_MODEL = ROOT / "app" / "ml" / "mobilenetv2_features.onnx"
HEAD = ROOT / "app" / "ml" / "material_head.json"
METRICS = ROOT / "app" / "ml" / "material_metrics.json"
# TrashNet folder -> Raskl material code
MAP = {"plastic": "plastic", "metal": "metal", "cardboard": "cardboard", "paper": "cardboard", "glass": "glass",
       "trash": "other"}
CLASSES = ["plastic", "metal", "cardboard", "glass", "other"]


def export_feature_model() -> None:
    """Expose the flattened 1280-d layer (input of the last Gemm) as the model output."""
    m = onnx.load(SRC_MODEL)
    gemm = [n for n in m.graph.node if n.op_type == "Gemm"][-1]
    feat = gemm.input[0]
    m.graph.node.remove(gemm)
    del m.graph.output[:]
    m.graph.output.append(onnx.helper.make_tensor_value_info(feat, onnx.TensorProto.FLOAT, ["batch_size", 1280]))
    onnx.checker.check_model(m)
    onnx.save(m, FEAT_MODEL)


def main() -> None:
    from app.services.material_ai import embed_batch  # same preprocessing as in production
    if not FEAT_MODEL.exists():
        export_feature_model()
    paths, labels, weights = [], [], []
    for folder, code in MAP.items():
        for p in sorted((ROOT / "data" / "downloads" / "trashnet" / folder).glob("*.jpg")):
            paths.append(p), labels.append(code), weights.append(1.0)
    own = ROOT / "data" / "photos"
    for code in CLASSES:
        for p in sorted((own / code).glob("*")) if (own / code).exists() else []:
            if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"):
                paths.append(p), labels.append(code), weights.append(3.0)  # local photos count more
    print(f"{len(paths)} photos")
    t = time.time()
    feats, flips = [], []
    for i in range(0, len(paths), 32):
        imgs = [ImageOps.exif_transpose(Image.open(p)).convert("RGB") for p in paths[i:i + 32]]
        feats.append(embed_batch(imgs))
        flips.append(embed_batch([ImageOps.mirror(im) for im in imgs]))  # augmentation
        print(f"  {min(i + 32, len(paths))}/{len(paths)}", end="\r")
    X, Xf = np.vstack(feats), np.vstack(flips)
    print(f"\nfeatures in {time.time() - t:.0f}s")
    y, w = np.array(labels), np.array(weights)
    idx = np.arange(len(y))
    tr, te = train_test_split(idx, test_size=0.2, stratify=y, random_state=42)
    Xtr, ytr, wtr = np.vstack([X[tr], Xf[tr]]), np.concatenate([y[tr], y[tr]]), np.concatenate([w[tr], w[tr]])
    mu, sd = Xtr.mean(0), Xtr.std(0) + 1e-6
    clf = LogisticRegression(C=0.5, max_iter=3000, class_weight="balanced")
    clf.fit((Xtr - mu) / sd, ytr, sample_weight=wtr)
    pred = clf.predict((X[te] - mu) / sd)
    acc = accuracy_score(y[te], pred)
    print(f"test accuracy {acc:.3f}")
    print(classification_report(y[te], pred, digits=3))
    HEAD.write_text(json.dumps({"classes": clf.classes_.tolist(), "coef": clf.coef_.round(6).tolist(),
                                "intercept": clf.intercept_.round(6).tolist(), "mu": mu.round(6).tolist(),
                                "sd": sd.round(6).tolist()}))
    rep = classification_report(y[te], pred, output_dict=True)
    METRICS.write_text(json.dumps({
        "accuracy": round(acc, 4), "n_train": int(len(tr)), "n_test": int(len(te)),
        "classes": clf.classes_.tolist(),
        "per_class": {c: {k: round(rep[c][k], 3) for k in ("precision", "recall", "f1-score", "support")}
                      for c in clf.classes_},
        "confusion": confusion_matrix(y[te], pred, labels=clf.classes_).tolist(),
        "dataset": "TrashNet (Thung & Yang, 2016) + own photos", "backbone": "MobileNetV2 (ImageNet, ONNX, frozen)",
        "trained_at": time.strftime("%Y-%m-%d %H:%M")}, indent=1))
    print("saved", HEAD.name, METRICS.name)


if __name__ == "__main__":
    main()
