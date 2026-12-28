import logging
import sys

import httpx
import joblib
from sklearn.ensemble import IsolationForest

from features import baseline_matrix

logging.basicConfig(level="INFO", format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("train")


def main() -> int:
    with httpx.Client() as client:
        try:
            X = baseline_matrix(client, minutes=30)
        except Exception as e:
            log.error("failed to build baseline: %s", e)
            return 1

    log.info("baseline shape=%s", X.shape)
    model = IsolationForest(
        n_estimators=200,
        contamination=0.01,
        random_state=42,
    )
    model.fit(X)
    joblib.dump(model, "/app/model.joblib")
    log.info("model saved to /app/model.joblib")
    return 0


if __name__ == "__main__":
    sys.exit(main())
