FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 DAWAI_DB=/data/dawai.sqlite3
WORKDIR /app
RUN groupadd --system dawai && useradd --system --gid dawai dawai \
    && mkdir /data && chown dawai:dawai /data
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY main.py .
COPY dawai/ dawai/
COPY web/companion/ web/companion/
USER dawai
VOLUME ["/data"]
EXPOSE 8000
CMD ["uvicorn", "dawai.server:app", "--host", "0.0.0.0", "--port", "8000"]
