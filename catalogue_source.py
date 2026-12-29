"""Local configuration for optional external catalogues."""
import os
from urllib.parse import urlsplit
from app_dir import BASE_DIR

def catalogue_base_url():
    value = os.getenv("DOFMULTI_CATALOG_BASE_URL", "").strip()
    local = BASE_DIR / "catalogue_base_url.local.txt"
    if not value and local.is_file():
        value = local.read_text(encoding="utf-8-sig").strip()
    parsed = urlsplit(value)
    if parsed.scheme != "https" or not parsed.netloc or parsed.username or parsed.password:
        return "https://catalog.example.invalid"
    return value.rstrip("/")

def catalogue_url(path):
    return catalogue_base_url() + "/" + path.lstrip("/")
