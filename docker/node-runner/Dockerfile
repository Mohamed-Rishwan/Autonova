FROM node:20-alpine

RUN apk add --no-cache git

WORKDIR /project

# Install deps then run tests; override CMD at runtime as needed
CMD ["sh", "-c", "npm install && npm test"]
