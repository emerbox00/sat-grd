FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd -m terrascope && mkdir -p /data/storage && chown -R terrascope /app /data
USER terrascope
EXPOSE 8000
CMD ["sh", "./entrypoint.sh"]
