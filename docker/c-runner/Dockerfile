FROM gcc:latest

RUN apt-get update && apt-get install -y --no-install-recommends \
    make \
    cmake \
    lcov \
    valgrind \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /project

# Default: run make. Override at runtime with the correct build command.
CMD ["make"]
