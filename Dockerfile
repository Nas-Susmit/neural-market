FROM python:3.13-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 TF_NUM_INTRAOP_THREADS=2 TF_NUM_INTEROP_THREADS=2
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
ARG MARKET_DATA_MODE=demo
RUN --mount=type=cache,target=/root/.cache/pip \
    sed -e 's/^xgboost==/xgboost-cpu==/' -e '/^streamlit==/d' -e '/^plotly==/d' requirements.txt > /tmp/api-requirements.txt && \
    if [ "$MARKET_DATA_MODE" != "research" ]; then sed -i '/^tensorflow==/d' /tmp/api-requirements.txt; fi && \
    pip install --timeout 60 --retries 8 -r /tmp/api-requirements.txt
COPY src ./src
COPY forecast_api.py forecast_job.py main.py migrate_ledger.py activate_model.py ./
RUN mkdir -p /app/data /app/models
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "forecast_api:app", "--host", "0.0.0.0", "--port", "8000"]
