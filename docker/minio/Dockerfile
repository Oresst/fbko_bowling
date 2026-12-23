FROM golang:1.25-alpine AS builder
ENV CGO_ENABLED=0
RUN go install -trimpath -ldflags="-s -w" github.com/minio/minio@v0.0.0-20260212201848-7aac2a2c5b7c
RUN go install -trimpath -ldflags="-s -w" github.com/minio/mc@v0.0.0-20251106162529-77f82e18b540

FROM alpine:3.22
COPY --from=builder /go/bin/minio /go/bin/mc /usr/local/bin/
COPY init.sh /usr/local/bin/init-minio
ENTRYPOINT ["minio"]
