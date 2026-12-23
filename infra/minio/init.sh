#!/bin/sh
set -eu

mc alias set local "${S3_ENDPOINT_URL}" "${S3_ACCESS_KEY}" "${S3_SECRET_KEY}"
mc mb --ignore-existing "local/${S3_BUCKET_NAME}"
mc anonymous set none "local/${S3_BUCKET_NAME}"

echo "MinIO bucket '${S3_BUCKET_NAME}' is ready (private)."
