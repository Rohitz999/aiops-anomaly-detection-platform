import logging
import os
import threading
import time

import httpx
import joblib
import numpy as np
from fastapi import FastAPI
from prometheus_client import Gauge, generate_latest, CONTENT_TYPE_LATEST
from starlette.responses import Response

from features import current_features

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
log = logging.getLogger("detect")

MODEL_PATH = "/app/model.joblib"
INTERVAL_S = int(os.getenv("DETECT_INTERVAL_S", "60"))

anomaly_score = Gauge("aiops_anomaly_score", "Isolation Forest anomaly score (-1..1, lower = more anomalous)")
anomaly_flag = Gauge("aiops_anomaly_flag", "1 if current point is anomalous, else 0")
anomaly_cpu = Gauge("aiops_anomaly_cpu", "CPU value used for the score")
anomaly_mem = Gauge("aiops_anomaly_mem", "Memory value used for the score")
anomaly_disk = Gauge("aiops_anomaly_disk", "Disk value used for the score")

app = FastAPI(title="AIOps ML Detector", version="0.1.0")

_model = None
_model_lock = threading.Lock()


def _load_model():
    global _model
    with _model_lock:
        if _model is None and os.path.exists(MODEL_PATH):
            _model = joblib.load(MODEL_PATH)
            log.info("loaded model from %s", MODEL_PATH)
    return _model


def _loop():
    with httpx.Client() as client:
        while True:
            try:
                model = _load_model()
                if model is None:
                    log.warning("model not trained yet; sleeping")
                    time.sleep(INTERVAL_S)
                    continue

                feats = current_features(client).reshape(1, -1)
                raw = float(model.decision_function(feats)[0])
                pred = int(model.predict(feats)[0])  # 1 = normal, -1 = anomaly

                anomaly_score.set(raw)
                anomaly_flag.set(1.0 if pred == -1 else 0.0)
                anomaly_cpu.set(float(feats[0][0]))
                anomaly_mem.set(float(feats[0][1]))
                anomaly_disk.set(float(feats[0][2]))

                log.info(
                    "score=%.4f pred=%s cpu=%.1f mem=%.1f disk=%.1f",
                    raw, "ANOMALY" if pred == -1 else "normal",
                    feats[0][0], feats[0][1], feats[0][2],
                )
            except Exception as e:
                log.error("detect loop error: %s", e)
            time.sleep(INTERVAL_S)


@app.on_event("startup")
def _start():
    _load_model()
    t = threading.Thread(target=_loop, daemon=True)
    t.start()


@app.get("/health")
def health():
    return {"status": "ok", "model_loaded": _model is not None}


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
