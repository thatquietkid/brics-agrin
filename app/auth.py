import secrets

from fastapi import HTTPException, Security, status
from fastapi.security import APIKeyHeader

from app import ratelimit
from app.config import settings

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def parse_public_api_keys(raw: str) -> dict[str, str]:
    credentials: dict[str, str] = {}
    for entry in raw.split(","):
        if ":" not in entry:
            continue
        label, _, secret = entry.partition(":")
        label = label.strip()
        secret = secret.strip()
        if not label or not secret:
            continue
        credentials.setdefault(secret, label)
    return credentials


def require_public_access(x_api_key: str | None = Security(api_key_header)) -> str:
    if not x_api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"error": "api_key_required"},
            headers={"WWW-Authenticate": "ApiKey"},
        )

    provisioned = parse_public_api_keys(settings.public_api_keys)
    matched_label = None
    for secret, label in provisioned.items():
        if secrets.compare_digest(secret, x_api_key):
            matched_label = label
            break

    if matched_label is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"error": "api_key_invalid"},
        )

    limiter = ratelimit.get_rate_limiter()
    key_hash = ratelimit.rate_limit_key(x_api_key)
    if not limiter.allow(key_hash):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={"error": "rate_limit_exceeded"},
            headers={"Retry-After": str(limiter.retry_after(key_hash))},
        )
    return matched_label
