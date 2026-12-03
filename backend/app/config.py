"""Load environment settings and validate security-sensitive deployment configuration."""
from urllib.parse import urlsplit

from dotenv import load_dotenv

load_dotenv()


def resolve_cors_origins(environment: str, configured: str | None) -> list[str]:
    """Require explicit HTTPS origins in production; keep local defaults for development."""
    origins = [item.strip().rstrip("/") for item in (configured or "").split(",") if item.strip()]
    if environment.strip().lower() == "production":
        if not origins or "*" in origins:
            raise RuntimeError("CORS_ORIGINS must list explicit HTTPS frontend origins in production")
        for origin in origins:
            parsed = urlsplit(origin)
            if (
                parsed.scheme != "https"
                or not parsed.netloc
                or parsed.path not in ("", "/")
                or parsed.query
                or parsed.fragment
                or parsed.username
                or parsed.password
            ):
                raise RuntimeError("Every production CORS_ORIGINS entry must be an HTTPS origin without a path")
        return origins
    return origins or ["http://localhost:5173", "http://127.0.0.1:5173"]


def resolve_allowed_hosts(environment: str, configured: str | None) -> list[str]:
    """Require an explicit host allowlist in production instead of accepting any Host header."""
    hosts = [item.strip().lower() for item in (configured or "").split(",") if item.strip()]
    if environment.strip().lower() == "production":
        if not hosts or "*" in hosts:
            raise RuntimeError("ALLOWED_HOSTS must list explicit API hostnames in production")
        for host in hosts:
            if "://" in host or "/" in host or "@" in host or " " in host:
                raise RuntimeError("ALLOWED_HOSTS entries must be hostnames without schemes or paths")
        return hosts
    return hosts or ["*"]


def resolve_access_token_minutes(configured: str | None) -> int:
    """Keep bearer access tokens short-lived and reject unsafe deployment values."""
    raw_value = (configured or "30").strip()
    try:
        minutes = int(raw_value)
    except (TypeError, ValueError) as exc:
        raise RuntimeError("ACCESS_TOKEN_MINUTES must be an integer between 5 and 120") from exc
    if not 5 <= minutes <= 120:
        raise RuntimeError("ACCESS_TOKEN_MINUTES must be between 5 and 120")
    return minutes
