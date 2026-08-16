#!/usr/bin/env python3
"""
HTTP API server for the email validation agent.

Designed to be called from n8n's HTTP Request node (or Code node).

Endpoints
---------
GET  /verify?email=foo@bar.com   -> validate one address
POST /verify-batch               -> JSON body {"emails": ["a@b.com", ...]}
GET  /health                     -> {"status": "ok"}

Run:
    uvicorn server:app --host 0.0.0.0 --port 8999
"""

import logging
import os
import secrets
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, Field

from validator.core import EmailValidator

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("validator-api")

# Optional shared secret for Bearer auth (n8n -> this API)
API_TOKEN = os.environ.get("VALIDATOR_API_TOKEN", "")


class BatchRequest(BaseModel):
    emails: list[str] = Field(min_length=1, max_length=5000)


@asynccontextmanager
async def lifespan(app: FastAPI):
    global validator
    validator = EmailValidator(
        sender_domain=os.environ.get("VALIDATOR_SENDER_DOMAIN", ""),
        delay=float(os.environ.get("VALIDATOR_DELAY", "1.0")),
        timeout=int(os.environ.get("VALIDATOR_TIMEOUT", "15")),
        catch_all_check=os.environ.get("VALIDATOR_CATCH_ALL", "true").lower() != "false",
        reputation_check=os.environ.get("VALIDATOR_REPUTATION", "true").lower() != "false",
        dns_only=os.environ.get("VALIDATOR_MODE", "full").lower() == "dns",
    )
    mode_label = "DNS-only (no SMTP probe)" if validator.dns_only else "full (SMTP probe enabled)"
    log.info("Email validation API ready (sender_domain=%r, mode=%s)", validator.sender_domain, mode_label)
    yield

app = FastAPI(title="Email Validation Agent", lifespan=lifespan)
validator: Optional[EmailValidator] = None


def _check_auth(request: Request) -> None:
    if not API_TOKEN:
        return
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer ") or not secrets.compare_digest(
        auth[7:].strip(), API_TOKEN
    ):
        raise HTTPException(status_code=401, detail="Unauthorized")


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "protected": bool(API_TOKEN)}


@app.get("/verify")
def verify_one(email: str, request: Request) -> dict:
    _check_auth(request)
    if not email or "@" not in email:
        raise HTTPException(status_code=400, detail="'email' query param required")
    return validator.validate(email)


@app.post("/verify-batch")
def verify_batch(body: BatchRequest, request: Request) -> dict:
    _check_auth(request)
    results = [validator.validate(e) for e in body.emails if e.strip()]
    return {
        "results": results,
        "total": len(results),
        "valid": sum(1 for r in results if r["verdict"] == "valid"),
    }
