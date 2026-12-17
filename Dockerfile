FROM python:3.12-slim
WORKDIR /app
COPY app.py seed.py schema.sql ./
EXPOSE 8010
CMD ["python3", "app.py"]
