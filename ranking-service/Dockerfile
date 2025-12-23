FROM python:3.9-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y libpq-dev gcc && rm -rf /var/lib/apt/lists/*

# Copy requirements from the service directory
COPY ranking-service/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy service code
COPY ranking-service/ .

# Copy proto files
COPY proto/ ./proto/

# Generate gRPC code
RUN python -m grpc_tools.protoc -I./proto --python_out=. --grpc_python_out=. proto/ranking.proto

CMD ["python", "server.py"]
