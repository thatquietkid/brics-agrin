"""Day 7 insurance: every var declared in .env.example must reach the api
container via docker-compose.yml passthrough.

This is the third-recurrence guard for the config-drift bug class that caused
the Day 5 Groq key/model incident and the Day 6 F1 finding
(MAX_UPLOAD_SIZE_MB / CONFIDENCE_FLOOR / CORS_ORIGINS were set in .env but
never passed into the container; things worked only because config.py defaults
happened to match).

Deliberately dependency-free (text parsing, no PyYAML) so it runs anywhere.
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

# Vars consumed by compose itself (interpolation/ports) or constructed into a
# different name inside the container, rather than passed through verbatim.
COMPOSE_INTERNAL_VARS = {
    "DATABASE_URL",       # constructed from POSTGRES_* inside the container URL
    "QDRANT_URL",         # rewritten to http://qdrant:6333 for the service network
    "POSTGRES_USER",
    "POSTGRES_PASSWORD",
    "POSTGRES_DB",
    "POSTGRES_PORT",      # host port mapping only
    "API_PORT",           # host port mapping only
}


def _declared_env_example_vars() -> list[str]:
    text = (REPO_ROOT / ".env.example").read_text(encoding="utf-8")
    return re.findall(r"^([A-Z][A-Z0-9_]+)=", text, flags=re.MULTILINE)


def _compose_api_environment_keys() -> set[str]:
    """Extract the KEYs from the `api` service's `environment:` block.

    Compose nests it as: `services:` (0) -> `api:` (2) -> `environment:` (4)
    -> `KEY: value` entries (6). Indentation-aware, no YAML dependency.
    """
    lines = (REPO_ROOT / "docker-compose.yml").read_text(encoding="utf-8").splitlines()
    service_re = re.compile(r"^( {2})([\w-]+):\s*$")       # 2-space service keys
    section_re = re.compile(r"^( {4})environment:\s*$")     # 4-space section keys
    other_section_re = re.compile(r"^ {4}[\w-]+:\s*$")
    entry_re = re.compile(r"^ {6,}[A-Z][A-Z0-9_]+\s*:")

    in_api = False
    in_environment = False
    keys: set[str] = set()
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        service_match = service_re.match(line)
        if service_match:
            in_api = service_match.group(2) == "api"
            in_environment = False
            continue
        if not in_api:
            continue
        if section_re.match(line):
            in_environment = True
            continue
        if other_section_re.match(line):
            in_environment = False
            continue
        if in_environment and entry_re.match(line):
            match = re.match(r"([A-Z][A-Z0-9_]+)\s*:", stripped)
            if match:
                keys.add(match.group(1))
    return keys


def test_every_env_example_var_reaches_the_api_container():
    declared = _declared_env_example_vars()
    assert declared, ".env.example parsing found no variables - regex broke?"

    passthrough = _compose_api_environment_keys()

    missing = [
        var
        for var in declared
        if var not in COMPOSE_INTERNAL_VARS and var not in passthrough
    ]
    assert not missing, (
        f"docker-compose.yml api.environment is missing vars declared in "
        f".env.example: {missing}. The app will silently fall back to config.py "
        f"defaults instead of your .env values."
    )


def test_allowlist_stays_minimal():
    """Guard against the allowlist swallowing real drift: every allowlisted var
    must still be genuinely used by compose somewhere (interpolation)."""
    compose = (REPO_ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    unused = [var for var in COMPOSE_INTERNAL_VARS if f"{var}" not in compose]
    assert not unused, f"Allowlisted vars no longer referenced by compose: {unused}"


def test_cors_origins_compose_default_is_valid_json_list():
    """The CORS_ORIGINS compose fallback must be valid JSON - an empty-string
    default would crash pydantic-settings list parsing at boot."""
    import json

    compose = (REPO_ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    match = re.search(r'CORS_ORIGINS:\s*\$\{CORS_ORIGINS:-(.+?)\}', compose)
    assert match, "CORS_ORIGINS passthrough missing from docker-compose.yml"
    fallback = match.group(1)
    parsed = json.loads(fallback)
    assert isinstance(parsed, list) and all(isinstance(o, str) for o in parsed)
