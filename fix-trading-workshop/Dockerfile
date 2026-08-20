# Optional: run the shared EXCHANGE (acceptor) in a container.
# The interactive client is meant to run natively on each participant's laptop
# (it needs a real terminal), so this image only serves the exchange.
FROM python:3.10-slim

# quickfix may build from source on slim images -> needs a C++ toolchain.
RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 9000
# Run from /app so quickfix resolves config/ and exchange/spec/ paths correctly.
CMD ["python", "-m", "exchange.main"]
