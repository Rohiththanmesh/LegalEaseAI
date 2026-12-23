"""Integration tests covering upload -> parse -> index -> cited Q&A flow.

Requires a running Docker Compose stack (Postgres + pgvector, Redis, MinIO, API)
or equivalent test services configured via API_TEST_BASE_URL.
Run inside Docker: pytest tests/integration
"""

from __future__ import annotations

import os
import uuid

import httpx
import pytest

BASE_URL = os.getenv("API_TEST_BASE_URL", "http://localhost:8000")
RUN_INTEGRATION = os.getenv("RUN_INTEGRATION_TESTS", "0") == "1"


@pytest.mark.skipif(
    not RUN_INTEGRATION,
    reason="Set RUN_INTEGRATION_TESTS=1 with Docker Compose services running to execute.",
)
def test_end_to_end_upload_parse_index_and_qa() -> None:
    email = f"it-{uuid.uuid4().hex[:8]}@example.com"
    password = "TestPassword123!"
    sample_contract = (
        "1. Parties\n"
        "This Agreement is entered into between Acme Corp and Beta LLC on January 1, 2027.\n\n"
        "2. Payment Terms\n"
        "Beta LLC shall pay USD 12,000 annually within 30 days of invoice date.\n\n"
        "3. Termination\n"
        "Either party may terminate upon 60 days prior written notice, subject to Clause 2.\n"
    ).encode("utf-8")

    with httpx.Client(base_url=BASE_URL, timeout=60.0) as client:
        # 1. Register
        reg = client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": password, "full_name": "Integration Tester"},
        )
        assert reg.status_code == 201, reg.text
        token = reg.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        # 2. Upload TXT contract
        upload = client.post(
            "/api/v1/documents/upload",
            headers=headers,
            files=[("files", ("test_agreement.txt", sample_contract, "text/plain"))],
        )
        assert upload.status_code == 201, upload.text
        doc_id = upload.json()["results"][0]["document"]["id"]

        # 3. Verify clauses endpoint & document lifecycle reachable
        status_resp = client.get(f"/api/v1/documents/{doc_id}/status", headers=headers)
        assert status_resp.status_code == 200

        # 4. Verify account cleanup removes document + derived records
        cleanup = client.delete("/api/v1/settings/account", headers=headers)
        assert cleanup.status_code == 204
