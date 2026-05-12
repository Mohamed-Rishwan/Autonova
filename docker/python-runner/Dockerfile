FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    && rm -rf /var/lib/apt/lists/*

# Install common Python test/coverage tools + pipreqs for dependency scanning
RUN pip install --no-cache-dir pytest pytest-cov coverage pipreqs

WORKDIR /project

# Entry: override at runtime with docker run --rm -v <src>:/project python-runner <cmd>
CMD ["pytest", "--tb=short", "--cov=.", "--cov-report=term-missing"]
