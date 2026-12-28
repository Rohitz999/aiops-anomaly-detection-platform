FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY features.py train_model.py detect.py ./

EXPOSE 9101

# Train on first start if no model exists, then run the detector
CMD ["sh", "-c", "python train_model.py && uvicorn detect:app --host 0.0.0.0 --port 9101"]
