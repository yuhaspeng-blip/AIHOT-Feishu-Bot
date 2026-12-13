FROM python:3.13-slim
WORKDIR /opt/morning
COPY scripts/*.py scripts/report.html ./scripts/
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 AIHOT_HOME=/state
USER 1000:1000
ENTRYPOINT ["python", "-B", "-X", "utf8", "scripts/morning.py"]
CMD ["status"]
