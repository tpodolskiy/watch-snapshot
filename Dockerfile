FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp
WORKDIR /app
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY watchsnapshot/ watchsnapshot/
COPY web/index.html web/app.js web/snapshot.js web/styles.css web/mark.svg web/
USER 65532:65532
ENTRYPOINT ["python", "-m", "watchsnapshot"]
