FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml README.md ./
COPY ritimrota ./ritimrota
RUN pip install --no-cache-dir . && useradd --create-home app && mkdir /data && chown app /data
USER app
ENV HOST=0.0.0.0 PORT=8000 RITIMROTA_DB=/data/ritimrota.db
VOLUME /data
EXPOSE 8000
CMD ["python", "-m", "ritimrota"]
