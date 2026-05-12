FROM eclipse-temurin:21-jdk

RUN apt-get update && apt-get install -y --no-install-recommends \
    maven \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /project

# Default: run Maven tests. Override as needed.
CMD ["mvn", "test"]
