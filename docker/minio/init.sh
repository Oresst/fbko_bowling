#!/bin/sh
set -eu

mc alias set local http://minio:9000 "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD" >/dev/null
for bucket in document photos covers; do
    mc mb --ignore-existing "local/$bucket"
    cat > /tmp/read-object.json <<POLICY
{
    "Version": "2012-10-17",
    "Statement": [{
        "Effect": "Allow",
        "Principal": {"AWS": ["*"]},
        "Action": ["s3:GetObject"],
        "Resource": ["arn:aws:s3:::$bucket/*"]
    }]
}
POLICY
    mc anonymous set-json /tmp/read-object.json "local/$bucket"
done

cat > /tmp/django.json <<'POLICY'
{
    "Version": "2012-10-17",
    "Statement": [{
        "Effect": "Allow",
        "Action": ["s3:GetObject", "s3:PutObject", "s3:DeleteObject", "s3:AbortMultipartUpload", "s3:ListMultipartUploadParts"],
        "Resource": ["arn:aws:s3:::document/*", "arn:aws:s3:::photos/*", "arn:aws:s3:::covers/*"]
    }]
}
POLICY
mc admin policy create local fbko-files /tmp/django.json
mc admin user add local "$MINIO_ACCESS_KEY" "$MINIO_SECRET_KEY" >/dev/null
mc admin policy attach local fbko-files --user "$MINIO_ACCESS_KEY"
