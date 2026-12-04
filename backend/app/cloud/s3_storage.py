"""Private, content-addressed report archive. Uses the AWS SDK credential chain."""
import hashlib
import json
import os
from uuid import UUID


class ArchiveDisabled(Exception):
    pass


class S3Archive:
    def __init__(self, bucket: str, *, client=None):
        if not bucket or not bucket.strip():
            raise ValueError("Archive bucket required")
        self.bucket = bucket
        if client is None:
            import boto3
            from botocore.config import Config
            client = boto3.client("s3", region_name=os.getenv("AWS_REGION") or None,
                                  config=Config(connect_timeout=3, read_timeout=10,
                                                retries={"total_max_attempts": 2, "mode": "standard"}))
        self.client = client

    @classmethod
    def from_env(cls):
        if os.getenv("ARTIFACT_STORAGE", "local").strip().lower() != "s3":
            raise ArchiveDisabled()
        return cls(os.getenv("S3_ARTIFACT_BUCKET", ""))

    def archive(self, execution_id: str, review_version: int, pdf: bytes, evidence: dict) -> dict:
        run_id = str(UUID(execution_id))
        if review_version < 0:
            raise ValueError("Invalid review version")
        if not pdf.startswith(b"%PDF-") or len(pdf) > 10_000_000:
            raise ValueError("Invalid report artifact")
        evidence_bytes = json.dumps(evidence, sort_keys=True, ensure_ascii=True, allow_nan=False).encode("utf-8")
        if len(evidence_bytes) > 5_000_000:
            raise ValueError("Evidence artifact too large")
        prefix = f"alderpeak/reports/{run_id}/review-{review_version}"
        result = {}
        for label, body, ext, mime in (("pdf", pdf, "pdf", "application/pdf"),
                                          ("evidence", evidence_bytes, "json", "application/json")):
            digest = hashlib.sha256(body).hexdigest()
            key = f"{prefix}/{label}-{digest}.{ext}"
            # No public ACL; encryption at rest; caller uses scoped IAM. Retries use same content digest.
            self.client.put_object(Bucket=self.bucket, Key=key, Body=body,
                                   ContentType=mime, ServerSideEncryption="AES256",
                                   Metadata={"sha256": digest})
            result[label + "_key"] = key
        return result

    def download(self, key: str) -> bytes:
        """Operator-only retrieval; verify content address and cap memory use."""
        import re
        match = re.fullmatch(r"alderpeak/reports/[0-9a-f-]{36}/review-[0-9]+/(pdf|evidence)-([0-9a-f]{64})\.(pdf|json)", key)
        if not match or (match[1], match[3]) not in {("pdf", "pdf"), ("evidence", "json")}:
            raise ValueError("Invalid archive key")
        limit = 10_000_000 if match[1] == "pdf" else 5_000_000
        response = self.client.get_object(Bucket=self.bucket, Key=key)
        stream = response["Body"]
        try:
            if response.get("ContentLength", 0) > limit:
                raise ValueError("Archive exceeds retrieval limit")
            data = stream.read(limit + 1)
        finally:
            stream.close()
        if len(data) > limit or hashlib.sha256(data).hexdigest() != match[2]:
            raise ValueError("Archive failed integrity check")
        return data
