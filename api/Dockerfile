FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /srv
COPY api/ api/
RUN pip install -e "api[postgres,hansen]"
COPY workers/ workers/
COPY console/standalone console/standalone
COPY field-app field-app
COPY intake intake
COPY ui ui
COPY demo demo
WORKDIR /srv/api
ENV PYTHONPATH=/srv/api:/srv
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
