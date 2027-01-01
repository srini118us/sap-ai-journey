# For running the server in a container. Tried once, on Linux, with the order files mounted.
# The image holds no order files. Mount the snapshots folder at /service/snapshots.
FROM python:3.11-slim
WORKDIR /service/assets/change-advisor
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app/ app/
USER nobody
EXPOSE 5000
CMD ["python", "app/server.py", "--host", "0.0.0.0"]
