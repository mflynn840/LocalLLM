"""Shared, provenance-first game asset catalog backed by SQLite and Qdrant."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sqlite3
import threading
import time
import zipfile
from contextlib import contextmanager
from datetime import datetime, timezone
from functools import wraps
from pathlib import Path, PurePosixPath
from typing import Literal
from urllib.parse import unquote, urljoin, urlparse
from uuid import UUID

import httpx
from mcp.server.fastmcp import FastMCP


VAULT = Path(os.environ.get("GAME_ASSET_VAULT", "/vault")).resolve()
AGENT_VAULT = os.environ.get("GAME_ASSET_AGENT_PATH", "/game-assets").rstrip("/")
DB_PATH = VAULT / "catalog.sqlite3"
QDRANT = os.environ.get("QDRANT_URL", "http://qdrant:6333").rstrip("/")
COLLECTION = os.environ.get("QDRANT_COLLECTION", "game_assets")
EMBEDDING_URL = os.environ.get("EMBEDDING_URL", "http://embedding-server:8081/v1/embeddings")
EMBEDDING_MODEL = os.environ.get("EMBEDDING_MODEL", "bge-small-en-v1.5")
EMBEDDING_SIZE = int(os.environ.get("EMBEDDING_SIZE", "384"))
VLM_URL = os.environ.get("ASSET_VLM_URL", "").rstrip("/")
VLM_KEY = os.environ.get("ASSET_VLM_API_KEY", "")
VLM_MODEL = os.environ.get("ASSET_VLM_MODEL", "local-model")
MAX_DOWNLOAD_BYTES = int(os.environ.get("GAME_ASSET_MAX_DOWNLOAD_BYTES", str(768 * 1024 * 1024)))
VAULT_MAX_BYTES = int(os.environ.get("GAME_ASSET_VAULT_MAX_BYTES", "1500000000000"))
MAX_ARCHIVE_EXTRACT_BYTES = int(os.environ.get("GAME_ASSET_MAX_EXTRACT_BYTES", str(2 * 1024 * 1024 * 1024)))
PROJECT_ROOTS = tuple(Path(p).resolve() for p in os.environ.get("GAME_ASSET_PROJECT_ROOTS", "/projects").split(os.pathsep) if p.strip())
DOWNLOAD_LOCK = threading.RLock()
IMPORT_LOCK = threading.Lock()
IMPORTABLE_EXTENSIONS = {
    ".fbx", ".obj", ".mtl", ".glb", ".gltf", ".bin", ".usd", ".usdz", ".abc", ".blend",
    ".png", ".jpg", ".jpeg", ".webp", ".tga", ".tif", ".tiff", ".exr", ".hdr",
    ".wav", ".mp3", ".ogg", ".flac", ".aiff", ".json", ".txt", ".md", ".zip",
}
POLYHAVEN_CACHE_SECONDS = 3600
POLYHAVEN_CACHE: tuple[float, dict] | None = None

SOURCES = [
    {"name": "Poly Haven", "url": "https://polyhaven.com/", "asset_types": ["models", "HDRIs", "textures"], "license_note": "Assets CC0; preserve source and API attribution in project credits."},
    {"name": "ambientCG", "url": "https://ambientcg.com/", "asset_types": ["materials", "textures", "models"], "license_note": "Assets are CC0 1.0 Universal; keep the item source page for provenance."},
    {"name": "Kenney", "url": "https://kenney.nl/assets", "asset_types": ["UI", "2D", "3D", "audio"], "license_note": "Check the individual pack license and keep its credit/readme."},
    {"name": "OpenGameArt", "url": "https://opengameart.org/", "asset_types": ["2D", "3D", "audio"], "license_note": "Mixed licenses; verify the exact asset and attribution requirements."},
    {"name": "Sketchfab", "url": "https://sketchfab.com/", "asset_types": ["3D models"], "license_note": "Mixed licenses; only download assets whose page permits the intended use."},
    {"name": "Quaternius", "url": "https://quaternius.com/", "asset_types": ["characters", "vehicles", "buildings"], "license_note": "Verify the license for the specific pack."},
    {"name": "Poly Pizza", "url": "https://poly.pizza/", "asset_types": ["low-poly models"], "license_note": "License varies by asset; check its source page."},
    {"name": "Freesound", "url": "https://freesound.org/", "asset_types": ["sound effects"], "license_note": "Mixed licenses; check commercial use and attribution per sound."},
    {"name": "Mixamo", "url": "https://www.mixamo.com/", "asset_types": ["character animations"], "license_note": "Follow Adobe's current Mixamo terms; do not redistribute source packs."},
    {"name": "OpenStreetMap", "url": "https://www.openstreetmap.org/", "asset_types": ["geographic data"], "license_note": "ODbL attribution and share-alike obligations apply to qualifying databases."},
    {"name": "NASA 3D Resources", "url": "https://nasa3d.arc.nasa.gov/", "asset_types": ["spacecraft", "scientific models"], "license_note": "Check item-specific terms, trademarks, and third-party credits."},
]

# Redirects are revalidated at every hop. This is intentionally a narrow list;
# it prevents the MCP's download capability from becoming a general URL fetcher.
ALLOWED_HOSTS = {
    "polyhaven.com", "api.polyhaven.com", "dl.polyhaven.org", "cdn.polyhaven.com",
    "ambientcg.com", "ambientcg.net", "acg-media.struffelproductions.com",
    "acg-download.struffelproductions.com", "kenney.nl", "opengameart.org",
    "sketchfab.com", "media.sketchfab.com", "quaternius.com", "poly.pizza",
    "freesound.org", "cdn.freesound.org", "mixamo.com", "adobe.com",
    "openstreetmap.org", "nasa.gov", "arc.nasa.gov", "nasa3d.arc.nasa.gov",
}

server = FastMCP("Shared game asset library", host="0.0.0.0", port=8000)


def serialize_asset_ingest(function):
    """Keep vault budget checks and manifest updates atomic across one import."""
    @wraps(function)
    def wrapper(*args, **kwargs):
        with DOWNLOAD_LOCK:
            return function(*args, **kwargs)
    return wrapper


@contextmanager
def _db():
    VAULT.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH, timeout=30)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("""CREATE TABLE IF NOT EXISTS assets (
      id TEXT PRIMARY KEY, title TEXT NOT NULL, provider TEXT NOT NULL,
      category TEXT NOT NULL, license_name TEXT NOT NULL, license_url TEXT NOT NULL,
      attribution TEXT NOT NULL, source_url TEXT NOT NULL, local_path TEXT NOT NULL,
      sha256 TEXT NOT NULL, file_bytes INTEGER NOT NULL, preview_path TEXT NOT NULL DEFAULT '',
      preview_bytes INTEGER NOT NULL DEFAULT 0,
      engine_compat TEXT NOT NULL,
      description TEXT NOT NULL, caption TEXT NOT NULL, created_at TEXT NOT NULL,
      metadata_json TEXT NOT NULL
    )""")
    connection.execute("CREATE INDEX IF NOT EXISTS assets_provider_idx ON assets(provider)")
    connection.execute("CREATE INDEX IF NOT EXISTS assets_sha_idx ON assets(sha256)")
    connection.execute("""CREATE TABLE IF NOT EXISTS asset_imports (
      id INTEGER PRIMARY KEY AUTOINCREMENT, asset_id TEXT NOT NULL, engine TEXT NOT NULL,
      project_root TEXT NOT NULL, target_paths TEXT NOT NULL, imported_at TEXT NOT NULL,
      FOREIGN KEY(asset_id) REFERENCES assets(id)
    )""")
    columns = {row[1] for row in connection.execute("PRAGMA table_info(assets)")}
    if "preview_path" not in columns:
        connection.execute("ALTER TABLE assets ADD COLUMN preview_path TEXT NOT NULL DEFAULT ''")
    if "preview_bytes" not in columns:
        connection.execute("ALTER TABLE assets ADD COLUMN preview_bytes INTEGER NOT NULL DEFAULT 0")
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def _validate_download_url(url: str) -> str:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower().rstrip(".")
    if parsed.scheme != "https" or not host or not any(host == item or host.endswith("." + item) for item in ALLOWED_HOSTS):
        raise ValueError("Asset download URL must use HTTPS on an approved asset-source or delivery host.")
    if parsed.username or parsed.password:
        raise ValueError("Credentials embedded in asset URLs are not accepted.")
    return url


def _registered_vault_bytes() -> int:
    if not DB_PATH.is_file():
        return 0
    try:
        with _db() as db:
            row = db.execute("SELECT COALESCE(SUM(file_bytes + preview_bytes),0) FROM assets").fetchone()
        return int(row[0])
    except sqlite3.Error as exc:
        raise ValueError("The asset manifest is unreadable; refusing downloads until it is repaired.") from exc


def _validate_license(license_name: str, license_url: str) -> None:
    normalized = license_name.strip().lower()
    if not license_name.strip() or normalized in {"unknown", "mixed", "review required"}:
        raise ValueError("Record the exact asset license before downloading; unknown or mixed site-wide licenses are not enough.")
    if not license_url.strip():
        raise ValueError("A license URL for the exact asset or its license terms is required.")


def _download(url: str, target: Path, *, max_bytes: int | None = None) -> tuple[str, int]:
    current = _validate_download_url(url)
    download_limit = min(MAX_DOWNLOAD_BYTES, max_bytes) if max_bytes is not None else MAX_DOWNLOAD_BYTES
    client = httpx.Client(timeout=httpx.Timeout(45, connect=10), follow_redirects=False,
                          headers={"User-Agent": "LocalGameAssetVault/1.0 (asset provenance catalog)"})
    try:
        with DOWNLOAD_LOCK:
            registered_bytes = _registered_vault_bytes()
            for _ in range(6):
                with client.stream("GET", current) as response:
                    if response.status_code in {301, 302, 303, 307, 308}:
                        location = response.headers.get("location")
                        if not location:
                            raise ValueError("Asset source returned a redirect without a Location header.")
                        current = _validate_download_url(urljoin(current, location))
                        continue
                    response.raise_for_status()
                    declared = int(response.headers.get("content-length", "0") or "0")
                    if declared > download_limit:
                        raise ValueError(f"Asset exceeds the configured {download_limit}-byte download limit.")
                    if registered_bytes + declared > VAULT_MAX_BYTES:
                        raise ValueError(f"This download would exceed the configured {VAULT_MAX_BYTES}-byte shared-vault budget.")
                    digest = hashlib.sha256()
                    size = 0
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with target.open("wb") as stream:
                        for chunk in response.iter_bytes(1024 * 1024):
                            size += len(chunk)
                            if size > download_limit:
                                raise ValueError(f"Asset exceeds the configured {download_limit}-byte download limit.")
                            if registered_bytes + size > VAULT_MAX_BYTES:
                                raise ValueError(f"This download would exceed the configured {VAULT_MAX_BYTES}-byte shared-vault budget.")
                            digest.update(chunk)
                            stream.write(chunk)
                    if size == 0:
                        target.unlink(missing_ok=True)
                        raise ValueError("Asset source returned an empty file.")
                    return digest.hexdigest(), size
            raise ValueError("Asset source exceeded the redirect limit.")
    except Exception:
        target.unlink(missing_ok=True)
        raise
    finally:
        client.close()


def _caption_image(image_path: Path, fallback: str) -> str:
    if not VLM_URL or not VLM_KEY or not image_path.is_file():
        return fallback
    try:
        from PIL import Image
        import base64
        import io

        image = Image.open(image_path)
        if image.width * image.height > 40_000_000:
            return fallback
        image = image.convert("RGB")
        image.thumbnail((768, 768))
        output = io.BytesIO()
        image.save(output, format="JPEG", quality=82)
        data = base64.b64encode(output.getvalue()).decode("ascii")
        response = httpx.post(
            f"{VLM_URL}/chat/completions",
            headers={"Authorization": f"Bearer {VLM_KEY}"}, timeout=120,
            json={"model": VLM_MODEL, "temperature": 0, "max_tokens": 180,
                  "messages": [{"role": "user", "content": [
                      {"type": "text", "text": "Describe this game development asset image for semantic search. State visible object/material/style and useful game use. Do not infer licensing."},
                      {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{data}"}},
                  ]}]},
        )
        response.raise_for_status()
        caption = response.json()["choices"][0]["message"]["content"]
        if isinstance(caption, str) and caption.strip():
            return caption.strip()[:1200]
    except Exception:
        pass
    return fallback


def _embed(text: str) -> list[float] | None:
    try:
        response = httpx.post(EMBEDDING_URL,
                              json={"model": EMBEDDING_MODEL, "input": text[:6000]}, timeout=45)
        response.raise_for_status()
        vector = response.json()["data"][0]["embedding"]
        return vector if len(vector) == EMBEDDING_SIZE else None
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError):
        return None


def _ensure_qdrant_collection() -> bool:
    try:
        collection_response = httpx.get(f"{QDRANT}/collections/{COLLECTION}", timeout=5)
        if collection_response.status_code == 404:
            created = httpx.put(f"{QDRANT}/collections/{COLLECTION}", timeout=10,
                                json={"vectors": {"size": EMBEDDING_SIZE, "distance": "Cosine"}})
            if created.status_code == 409:
                return True
            created.raise_for_status()
        else:
            collection_response.raise_for_status()
        return True
    except httpx.HTTPError:
        return False


def _qdrant_upsert(asset_id: str, vector: list[float], payload: dict) -> bool:
    try:
        if not _ensure_qdrant_collection():
            return False
        qdrant_id = str(UUID(hex=asset_id))
        response = httpx.put(f"{QDRANT}/collections/{COLLECTION}/points?wait=true", timeout=30,
                             json={"points": [{"id": qdrant_id, "vector": vector, "payload": payload}]})
        response.raise_for_status()
        return True
    except httpx.HTTPError:
        return False


def _register(*, asset_id: str, title: str, provider: str, category: str,
              license_name: str, license_url: str, attribution: str, source_url: str,
              path: Path, description: str, engine_compat: str, metadata: dict,
              preview_path: Path | None = None) -> dict:
    _validate_license(license_name, license_url)
    hasher = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(chunk)
    digest = hasher.hexdigest()
    byte_count = path.stat().st_size
    caption = _caption_image(preview_path, description) if preview_path else description
    relative = path.relative_to(VAULT).as_posix()
    preview_relative = (preview_path.relative_to(VAULT).as_posix()
                        if preview_path and preview_path.is_file() else "")
    payload = {"id": asset_id, "title": title[:300], "provider": provider[:120],
               "category": category[:120], "license_name": license_name[:120],
               "license_url": license_url[:1000], "attribution": attribution[:500],
               "source_url": source_url[:2000], "sha256": digest,
               "engine_compat": engine_compat[:120], "description": description[:2000],
               "caption": caption[:1200], "local_path": f"{AGENT_VAULT}/{relative}",
               "preview_path": f"{AGENT_VAULT}/{preview_relative}" if preview_relative else ""}
    searchable = " ".join((payload["title"], payload["provider"], payload["category"],
                           payload["description"], payload["caption"], payload["engine_compat"]))
    vector = _embed(searchable)
    preview_bytes = (preview_path.stat().st_size if preview_path and preview_path.is_file()
                     and preview_path != path else 0)
    with DOWNLOAD_LOCK:
        with _db() as db:
            previous = db.execute("SELECT local_path,file_bytes,preview_bytes FROM assets WHERE id=?", (asset_id,)).fetchone()
            used = int(db.execute("SELECT COALESCE(SUM(file_bytes + preview_bytes),0) FROM assets").fetchone()[0])
            prior_bytes = (int(previous["file_bytes"]) + int(previous["preview_bytes"])) if previous else 0
            if used - prior_bytes + byte_count + preview_bytes > VAULT_MAX_BYTES:
                if not previous:
                    path.unlink(missing_ok=True)
                    if preview_path and preview_path != path:
                        preview_path.unlink(missing_ok=True)
                raise ValueError(f"This asset would exceed the configured {VAULT_MAX_BYTES}-byte shared-vault budget.")
            db.execute("""INSERT OR REPLACE INTO assets
              (id,title,provider,category,license_name,license_url,attribution,source_url,
               local_path,sha256,file_bytes,preview_path,preview_bytes,engine_compat,description,caption,created_at,metadata_json)
              VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
              (asset_id, payload["title"], payload["provider"], payload["category"],
               payload["license_name"], payload["license_url"], payload["attribution"],
               payload["source_url"], relative, digest, byte_count, preview_relative, preview_bytes,
               payload["engine_compat"],
               payload["description"], caption, datetime.now(timezone.utc).isoformat(),
               json.dumps(metadata, ensure_ascii=False)))
    vector_indexed = _qdrant_upsert(asset_id, vector, payload) if vector else False
    return {**payload, "local_path": f"{AGENT_VAULT}/{relative}", "file_bytes": byte_count,
            "preview_bytes": (preview_path.stat().st_size if preview_path and preview_path.is_file()
                              and preview_path != path else 0),
            "vector_indexed": vector_indexed, "visual_captioned": caption != description}


def _poly_assets() -> dict:
    global POLYHAVEN_CACHE
    now = time.monotonic()
    if POLYHAVEN_CACHE and now - POLYHAVEN_CACHE[0] < POLYHAVEN_CACHE_SECONDS:
        return POLYHAVEN_CACHE[1]
    response = httpx.get("https://api.polyhaven.com/assets", timeout=60,
                         headers={"User-Agent": "LocalGameAssetVault/1.0"})
    response.raise_for_status()
    assets = response.json()
    if not isinstance(assets, dict):
        raise ValueError("Poly Haven API returned an unexpected asset catalog.")
    POLYHAVEN_CACHE = (now, assets)
    return assets


def _ambient_asset(asset_id: str) -> dict:
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,120}", asset_id):
        raise ValueError("Invalid ambientCG asset ID.")
    response = httpx.get(
        "https://ambientcg.com/api/v3/assets",
        params={"id": asset_id, "limit": 1,
                "include": "downloads,thumbnails,shortDescription,longDescription,tags,url,title,type"},
        timeout=45,
        headers={"User-Agent": "LocalGameAssetVault/1.0 (asset catalog)"},
    )
    response.raise_for_status()
    assets = response.json().get("assets", [])
    if not assets:
        raise ValueError("ambientCG asset ID was not found in the public catalog.")
    return assets[0]


def _poly_matches(query: str, type_filter: str, limit: int) -> list[dict]:
    terms = {token for token in re.findall(r"[a-z0-9]+", query.lower()) if len(token) > 1}
    aliases = {"models": "model", "textures": "texture", "hdris": "hdri", "materials": "texture"}
    allowed_types = {aliases.get(x.strip().lower(), x.strip().lower())
                     for x in type_filter.split(",") if x.strip()}
    rows = []
    for asset_id, item in _poly_assets().items():
        kind = {0: "hdri", 1: "texture", 2: "model"}.get(item.get("type"), "other")
        if allowed_types and kind not in allowed_types and not any(kind.startswith(x) for x in allowed_types):
            continue
        blob = " ".join((asset_id, str(item.get("name", "")), str(item.get("description", "")),
                         str(item.get("category", "")), " ".join(item.get("tags", [])))).lower()
        score = sum(1 for term in terms if term in blob)
        if not terms or score:
            rows.append((score, asset_id, item, kind))
    rows.sort(key=lambda row: (-row[0], row[1]))
    return [{"id": asset_id, "title": item.get("name", asset_id), "type": kind,
             "category": item.get("category", ""), "description": item.get("description", ""),
             "tags": item.get("tags", []), "authors": item.get("authors", {}),
             "thumbnail_url": item.get("thumbnail_url", ""),
             "source_url": f"https://polyhaven.com/a/{asset_id}", "license": "CC0"}
            for _, asset_id, item, kind in rows[:max(1, min(limit, 50))]]


def _flatten_file_entries(node, path=()):
    if isinstance(node, dict):
        url = node.get("url")
        if isinstance(url, str):
            yield (path, node)
        else:
            for key, value in node.items():
                yield from _flatten_file_entries(value, (*path, str(key)))


@server.tool()
def list_game_asset_sources() -> list[dict]:
    """List asset sources and the license checks required before reuse."""
    return SOURCES


@server.tool()
def search_polyhaven_assets(query: str, asset_types: str = "model,texture,hdri", limit: int = 12) -> list[dict]:
    """Search the public Poly Haven catalog and return CC0 assets with provenance and previews."""
    return _poly_matches(query, asset_types, limit)


@server.tool()
def search_ambientcg_assets(query: str, asset_types: str = "material,3d-model,hdri", limit: int = 12) -> list[dict]:
    """Search ambientCG's current public catalog and return CC0 assets with download choices."""
    allowed_types = {value.strip().lower() for value in asset_types.split(",") if value.strip()}
    response = httpx.get(
        "https://ambientcg.com/api/v3/assets",
        params={"q": query, "type": ",".join(sorted(allowed_types)),
                "limit": min(max(limit, 1), 50),
                "include": "downloads,thumbnails,shortDescription,tags,url,title,type"},
        timeout=45,
        headers={"User-Agent": "LocalGameAssetVault/1.0 (asset catalog)"},
    )
    response.raise_for_status()
    results = []
    for item in response.json().get("assets", []):
        downloads = item.get("downloads", [])
        results.append({"id": item.get("id", ""), "title": item.get("title", item.get("id", "")),
                        "type": item.get("type", ""), "description": item.get("shortDescription", ""),
                        "tags": item.get("tags", []), "source_url": item.get("url", ""),
                        "license": "CC0 1.0 Universal",
                        "download_options": [{"attributes": download.get("attributes"),
                                              "extension": download.get("extension"),
                                              "size_bytes": download.get("size")}
                                             for download in downloads[:30]],
                        "thumbnail_url": (item.get("thumbnails") or {}).get("256-PNG", "")})
    return results


@server.tool()
def inspect_ambientcg_asset(asset_id: str) -> dict:
    """Inspect one ambientCG asset and its exact downloadable variants before selection."""
    item = _ambient_asset(asset_id)
    return {"id": item.get("id", asset_id), "title": item.get("title", asset_id),
            "type": item.get("type", ""), "description": item.get("longDescription", item.get("shortDescription", "")),
            "tags": item.get("tags", []), "source_url": item.get("url", f"https://ambientcg.com/a/{asset_id}"),
            "license": "CC0 1.0 Universal", "license_url": "https://docs.ambientcg.com/license/",
            "downloads": [{"attributes": download.get("attributes"), "extension": download.get("extension"),
                           "url": download.get("url"), "size_bytes": download.get("size")}
                          for download in item.get("downloads", [])[:80]],
            "thumbnails": item.get("thumbnails", {})}


@server.tool()
@serialize_asset_ingest
def download_ambientcg_asset(asset_id: str, attributes: str, max_bytes: int = 250000000) -> dict:
    """Download one selected ambientCG variant, caption its preview, and index CC0 provenance."""
    if max_bytes <= 0:
        raise ValueError("max_bytes must be positive.")
    item = _ambient_asset(asset_id)
    download = next((row for row in item.get("downloads", [])
                     if row.get("attributes", "").casefold() == attributes.casefold()), None)
    if not download:
        raise ValueError("attributes must exactly match one option returned by inspect_ambientcg_asset.")
    if int(download.get("size") or 0) > min(max_bytes, MAX_DOWNLOAD_BYTES):
        raise ValueError("Selected asset variant exceeds the requested or configured download ceiling.")
    asset_key = hashlib.sha256(f"ambientcg:{asset_id}:{attributes}".encode()).hexdigest()[:32]
    suffix = Path(urlparse(download["url"]).path).suffix or ".zip"
    target = VAULT / "assets" / "ambientcg" / asset_key / f"source{suffix}"
    if not target.exists():
        _download(download["url"], target, max_bytes=max_bytes)
    thumbnails = item.get("thumbnails") or {}
    thumb = thumbnails.get("256-PNG") or thumbnails.get("256-JPG-FFFFFF")
    preview = VAULT / "previews" / f"{asset_key}.png"
    preview_path = None
    if thumb:
        try:
            if not preview.exists():
                _download(thumb, preview)
            preview_path = preview
        except (httpx.HTTPError, ValueError):
            preview_path = None
    return _register(asset_id=asset_key, title=item.get("title", asset_id), provider="ambientCG",
                     category=item.get("type", "asset"), license_name="CC0 1.0 Universal",
                     license_url="https://docs.ambientcg.com/license/", attribution="ambientCG (credit appreciated)",
                     source_url=item.get("url", f"https://ambientcg.com/a/{asset_id}"), path=target,
                     description=item.get("longDescription", item.get("shortDescription", "")),
                     engine_compat="Unity; Unreal; source asset",
                     metadata={"ambientcg_id": asset_id, "download_attributes": attributes,
                               "tags": item.get("tags", []), "thumbnail_url": thumb or ""},
                     preview_path=preview_path)


@server.tool()
def inspect_polyhaven_asset(asset_id: str) -> dict:
    """Inspect available Poly Haven files before downloading; downloads are never bulk-triggered."""
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,120}", asset_id):
        raise ValueError("Invalid Poly Haven asset ID.")
    metadata = _poly_assets().get(asset_id)
    if not metadata:
        raise ValueError("Poly Haven asset ID was not found in the public catalog.")
    response = httpx.get(f"https://api.polyhaven.com/files/{asset_id}", timeout=30,
                         headers={"User-Agent": "LocalGameAssetVault/1.0"})
    response.raise_for_status()
    candidates = []
    for key_path, entry in _flatten_file_entries(response.json()):
        url = entry["url"]
        candidates.append({"path": "/".join(key_path), "url": url,
                           "size_bytes": entry.get("size"), "format": Path(urlparse(url).path).suffix.lstrip("."),
                           "md5": entry.get("md5")})
    return {"id": asset_id, "title": metadata.get("name", asset_id), "type": metadata.get("type"),
            "description": metadata.get("description", ""), "category": metadata.get("category", ""),
            "authors": metadata.get("authors", {}), "source_url": f"https://polyhaven.com/a/{asset_id}",
            "license": "CC0", "files": candidates[:150]}


@server.tool()
@serialize_asset_ingest
def download_polyhaven_asset(asset_id: str, file_path: str, max_bytes: int = 250000000) -> dict:
    """Download one inspected Poly Haven file into the shared vault, recording CC0 provenance."""
    inspection = inspect_polyhaven_asset(asset_id)
    candidate = next((row for row in inspection["files"] if row["path"] == file_path), None)
    if not candidate:
        raise ValueError("file_path must exactly match a path returned by inspect_polyhaven_asset.")
    if max_bytes <= 0:
        raise ValueError("max_bytes must be positive.")
    if int(candidate.get("size_bytes") or 0) > min(max_bytes, MAX_DOWNLOAD_BYTES):
        raise ValueError("Selected file exceeds the requested or configured download ceiling.")
    parsed = urlparse(candidate["url"])
    suffix = Path(unquote(parsed.path)).suffix[:16] or ".bin"
    asset_id_hash = hashlib.sha256(f"polyhaven:{asset_id}:{file_path}".encode()).hexdigest()[:32]
    target = VAULT / "assets" / "polyhaven" / asset_id_hash / f"source{suffix}"
    if target.exists():
        size = target.stat().st_size
        hasher = hashlib.sha256()
        with target.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                hasher.update(chunk)
        digest = hasher.hexdigest()
    else:
        digest, size = _download(candidate["url"], target, max_bytes=max_bytes)
    preview_path = None
    thumb = next((row.get("thumbnail_url") for row in _poly_matches(asset_id, "model,texture,hdri", 50)
                  if row["id"] == asset_id), None)
    if thumb:
        preview = VAULT / "previews" / f"{asset_id_hash}.webp"
        try:
            if not preview.exists():
                _download(thumb, preview)
            preview_path = preview
        except (httpx.HTTPError, ValueError):
            preview_path = None
    return _register(asset_id=asset_id_hash, title=inspection["title"], provider="Poly Haven",
                     category=str(inspection.get("type", "asset")), license_name="CC0 1.0 Universal",
                     license_url="https://polyhaven.com/license", attribution="Poly Haven",
                     source_url=inspection["source_url"], path=target,
                     description=inspection.get("description", ""), engine_compat="Unity; Unreal; source asset",
                     metadata={"polyhaven_id": asset_id, "file_path": file_path,
                               "authors": inspection.get("authors", {}), "api_credit": "Powered by Poly Haven"},
                     preview_path=preview_path)


@server.tool()
@serialize_asset_ingest
def import_asset_from_url(url: str, title: str, provider: str, category: str,
                          license_name: str, license_url: str, attribution: str,
                          description: str = "", engine_compat: str = "Unity; Unreal; source asset",
                          filename: str = "asset.bin") -> dict:
    """Fetch one public asset file from an approved source and store its exact license provenance."""
    _validate_download_url(url)
    if not all(x.strip() for x in (title, provider, category, license_name, license_url)):
        raise ValueError("title, provider, category, exact license name, and license URL are required.")
    _validate_license(license_name, license_url)
    filename = Path(filename).name
    if filename in {"", ".", ".."} or len(filename) > 180:
        raise ValueError("filename must be a simple basename no longer than 180 characters.")
    source_key = hashlib.sha256(f"{provider.lower()}:{url}".encode()).hexdigest()[:32]
    target = VAULT / "assets" / re.sub(r"[^a-z0-9_-]+", "-", provider.lower())[:48] / source_key / filename
    if not target.exists():
        _download(url, target)
    preview_path = target if target.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"} else None
    return _register(asset_id=source_key, title=title, provider=provider, category=category,
                     license_name=license_name, license_url=license_url, attribution=attribution,
                     source_url=url, path=target, description=description,
                     engine_compat=engine_compat,
                     metadata={"filename": filename, "ingest_method": "approved_direct_url"},
                     preview_path=preview_path)


@server.tool()
@serialize_asset_ingest
def import_local_asset(path: str, title: str, category: str,
                       license_name: str, license_url: str, attribution: str,
                       description: str = "", provider: str = "Local project",
                       engine_compat: str = "Unity; Unreal; source asset") -> dict:
    """Copy one asset from a mounted project into the shared vault and index its exact provenance."""
    _validate_license(license_name, license_url)
    source = Path(path).resolve(strict=True)
    if not any(source.is_relative_to(root) for root in PROJECT_ROOTS):
        raise ValueError("Local asset path is outside the mounted workspace and Unity project roots.")
    if not source.is_file() or source.stat().st_size > MAX_DOWNLOAD_BYTES:
        raise ValueError("Local asset must be a regular file within the configured per-asset size limit.")
    if source.suffix.lower() not in IMPORTABLE_EXTENSIONS:
        raise ValueError(f"Local asset type {source.suffix or '(none)'} is not on the asset import allowlist.")
    hasher = hashlib.sha256()
    with source.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(chunk)
    source_digest = hasher.hexdigest()
    asset_key = hashlib.sha256(
        f"{source_digest}:{license_name.strip()}:{license_url.strip()}".encode()
    ).hexdigest()[:32]
    target = VAULT / "assets" / "local" / asset_key / f"source{source.suffix[:16]}"
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    preview_path = target if target.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"} else None
    return _register(asset_id=asset_key, title=title, provider=provider, category=category,
                     license_name=license_name, license_url=license_url, attribution=attribution,
                     source_url=source.as_uri(), path=target, description=description,
                     engine_compat=engine_compat,
                     metadata={"original_path": str(source), "ingest_method": "mounted_project_copy"},
                     preview_path=preview_path)


@server.tool()
def search_game_assets(query: str, engine: str = "any", category: str = "", limit: int = 12) -> dict:
    """Search the maintained local asset catalog using Qdrant vectors with SQLite fallback."""
    vector = _embed(query)
    candidates = []
    vector_search = False
    if vector:
        try:
            response = httpx.post(f"{QDRANT}/collections/{COLLECTION}/points/query", timeout=20,
                                  json={"query": vector, "limit": min(max(limit * 3, 1), 60),
                                        "with_payload": True})
            if response.status_code == 200:
                result = response.json().get("result", {})
                points = result.get("points", []) if isinstance(result, dict) else []
                candidates = [row.get("payload", {}) for row in points]
                vector_search = bool(candidates)
        except httpx.HTTPError:
            pass
    if not candidates:
        vector_search = False
        with _db() as db:
            rows = [dict(row) for row in db.execute("SELECT * FROM assets").fetchall()]
        terms = {x for x in re.findall(r"[a-z0-9]+", query.lower()) if len(x) > 1}
        scored = []
        for row in rows:
            searchable = " ".join(str(row.get(k, "")) for k in ("title", "provider", "category", "description", "caption", "engine_compat")).lower()
            score = sum(1 for term in terms if term in searchable)
            if score or not terms:
                scored.append((score, row))
        scored.sort(key=lambda pair: (-pair[0], pair[1]["title"].lower()))
        candidates = [{**row,
                       "local_path": f"{AGENT_VAULT}/{row['local_path']}",
                       "preview_path": f"{AGENT_VAULT}/{row['preview_path']}" if row.get("preview_path") else ""}
                      for _, row in scored]
    normalized_engine = engine.lower().strip()
    output = []
    for row in candidates:
        compatible = str(row.get("engine_compat", "")).lower()
        if normalized_engine in {"unity", "unreal"} and normalized_engine not in compatible and "any" not in compatible:
            continue
        if category and category.lower() not in str(row.get("category", "")).lower():
            continue
        output.append({k: row.get(k) for k in ("id", "title", "provider", "category", "license_name",
                                               "license_url", "attribution", "source_url", "local_path",
                                               "preview_path", "sha256", "file_bytes", "engine_compat", "description", "caption")})
        if len(output) >= min(max(limit, 1), 40):
            break
    return {"results": output, "backend": "qdrant" if vector_search else "sqlite lexical fallback",
            "catalog_count": _count_assets()}


def _count_assets() -> int:
    with _db() as db:
        return int(db.execute("SELECT COUNT(*) FROM assets").fetchone()[0])


def _count_imports() -> int:
    with _db() as db:
        return int(db.execute("SELECT COUNT(*) FROM asset_imports").fetchone()[0])


@server.tool()
def get_game_asset(asset_id: str) -> dict:
    """Get provenance, checksum, license, preview, and local path for one catalog item."""
    with _db() as db:
        row = db.execute("SELECT * FROM assets WHERE id=?", (asset_id,)).fetchone()
    if not row:
        raise ValueError("Asset ID is not in the shared catalog.")
    result = dict(row)
    relative = result.pop("local_path")
    result["local_path"] = f"{AGENT_VAULT}/{relative}"
    preview_relative = result.get("preview_path", "")
    result["preview_path"] = f"{AGENT_VAULT}/{preview_relative}" if preview_relative else ""
    result["metadata"] = json.loads(result.pop("metadata_json"))
    return result


@server.tool()
def copy_asset_to_project(asset_id: str, engine: Literal["unity", "unreal"],
                          project_root: str, relative_path: str,
                          extract_zip: bool = False) -> dict:
    """Copy one licensed vault asset into a verified native engine project and record the import."""
    record = get_game_asset(asset_id)
    if engine not in {"unity", "unreal"}:
        raise ValueError("engine must be unity or unreal.")
    root = Path(project_root).resolve(strict=True)
    if not any(root == allowed or root.is_relative_to(allowed) for allowed in PROJECT_ROOTS):
        raise ValueError("Project root is outside the mounted asset-import allowlist.")
    if engine == "unity":
        if not (root / "ProjectSettings").is_dir() or not (root / "Packages/manifest.json").is_file():
            raise ValueError("Unity target must contain ProjectSettings/ and Packages/manifest.json.")
        expected_prefix = ("Assets", "ThirdParty")
    else:
        if not any(root.glob("*.uproject")):
            raise ValueError("Unreal target must contain a native .uproject file.")
        expected_prefix = ("Content", "ThirdParty")

    relative = PurePosixPath(relative_path)
    if "\\" in relative_path or relative.is_absolute() or any(part in {"", ".", ".."} for part in relative.parts):
        raise ValueError("relative_path must be a safe project-relative path without traversal.")
    if tuple(relative.parts[:2]) != expected_prefix:
        raise ValueError(f"Imported content must stay under {'/'.join(expected_prefix)}/.")

    source = (VAULT / record["local_path"].removeprefix(f"{AGENT_VAULT}/")).resolve(strict=True)
    if not source.is_relative_to(VAULT) or not source.is_file():
        raise ValueError("Catalog source path is missing or escaped the shared vault.")
    target = root.joinpath(*relative.parts)
    if not target.resolve(strict=False).is_relative_to(root):
        raise ValueError("Import destination resolves outside the native project.")

    is_zip = source.suffix.lower() == ".zip"
    if is_zip and not extract_zip:
        raise ValueError("The catalog file is a ZIP asset pack. Set extract_zip=true to safely extract supported art/audio files.")
    if not is_zip and source.suffix.lower() not in IMPORTABLE_EXTENSIONS:
        raise ValueError(f"Asset file type {source.suffix or '(none)'} is not on the import allowlist.")

    with IMPORT_LOCK:
        stage = root / f".game-asset-stage-{UUID(asset_id).hex}"
        if stage.exists():
            shutil.rmtree(stage)
        copied_paths = []
        final_paths = []
        notice_dir = root / "ThirdPartyNotices" / "GameAssetVault"
        if not notice_dir.resolve(strict=False).is_relative_to(root):
            raise ValueError("License notice path resolves outside the native project.")
        notice_path = notice_dir / f"{asset_id}.md"
        if notice_path.is_symlink() or notice_path.exists() \
                or not notice_path.resolve(strict=False).is_relative_to(root):
            raise ValueError("The per-asset license notice already exists or resolves outside the native project.")
        notice_created = False
        project_content_created = False
        try:
            stage.mkdir(parents=True)
            if is_zip:
                if target.exists():
                    raise ValueError("Import destination already exists; choose a new project folder.")
                with zipfile.ZipFile(source) as archive:
                    members = [member for member in archive.infolist() if not member.is_dir()]
                    if len(members) > 10000:
                        raise ValueError("Asset ZIP contains too many files to safely import.")
                    unpacked = sum(member.file_size for member in members)
                    if unpacked > MAX_ARCHIVE_EXTRACT_BYTES:
                        raise ValueError("Asset ZIP exceeds the configured safe extraction size.")
                    seen_members = set()
                    extracted_bytes = 0
                    for member in members:
                        if "\\" in member.filename or "\x00" in member.filename:
                            raise ValueError("Asset ZIP contains a cross-platform ambiguous path.")
                        member_path = PurePosixPath(member.filename)
                        mode = (member.external_attr >> 16) & 0xFFFF
                        if member_path.is_absolute() or any(part in {"", ".", ".."} for part in member_path.parts):
                            raise ValueError("Asset ZIP contains a path traversal entry.")
                        if member_path in seen_members:
                            raise ValueError("Asset ZIP contains duplicate file paths.")
                        seen_members.add(member_path)
                        if mode & 0o170000 == 0o120000:
                            raise ValueError("Asset ZIP contains a symbolic link entry.")
                        if (member_path.suffix.lower() not in IMPORTABLE_EXTENSIONS - {".zip"}
                                and member_path.name.upper() not in {"LICENSE", "README", "COPYING"}):
                            raise ValueError(f"Asset ZIP contains unsupported or executable content: {member_path.name}")
                        staged = stage.joinpath(*member_path.parts)
                        staged.parent.mkdir(parents=True, exist_ok=True)
                        with archive.open(member) as input_stream, staged.open("wb") as output_stream:
                            while chunk := input_stream.read(1024 * 1024):
                                extracted_bytes += len(chunk)
                                if extracted_bytes > MAX_ARCHIVE_EXTRACT_BYTES:
                                    raise ValueError("Asset ZIP exceeded the safe extraction size while streaming.")
                                output_stream.write(chunk)
                        copied_paths.append((member_path, staged))
                target.parent.mkdir(parents=True, exist_ok=True)
                os.replace(stage, target)
                project_content_created = True
                final_paths = [target.joinpath(*member_path.parts) for member_path, _ in copied_paths]
            else:
                if target.exists():
                    raise ValueError("Import destination already exists; choose a new filename.")
                shutil.copy2(source, stage / source.name)
                target.parent.mkdir(parents=True, exist_ok=True)
                os.replace(stage / source.name, target)
                project_content_created = True
                final_paths = [target]

            notice_dir.mkdir(parents=True, exist_ok=True)
            api_credit = record.get("metadata", {}).get("api_credit", "")
            notice = (
                f"# {record['title']}\n\n"
                f"- Provider: {record['provider']}\n"
                f"- Source: {record['source_url']}\n"
                f"- License: {record['license_name']} ({record['license_url']})\n"
                f"- Attribution: {record['attribution'] or 'No separate attribution recorded'}\n"
                f"- API credit: {api_credit or 'None recorded'}\n"
                f"- SHA-256 of vault source: `{record['sha256']}`\n"
                f"- Catalog ID: `{asset_id}`\n"
            )
            with notice_path.open("x", encoding="utf-8") as notice_file:
                notice_created = True
                notice_file.write(notice)
            relative_outputs = [path.relative_to(root).as_posix() for path in final_paths]
            with _db() as db:
                db.execute("INSERT INTO asset_imports(asset_id,engine,project_root,target_paths,imported_at) VALUES(?,?,?,?,?)",
                           (asset_id, engine, str(root), json.dumps(relative_outputs), datetime.now(timezone.utc).isoformat()))
            return {"asset_id": asset_id, "engine": engine, "project_root": str(root),
                    "imported_paths": relative_outputs, "license_notice": str(notice_path),
                    "source_license": record["license_name"],
                    "excluded_or_unsupported_files": [],
                    "next_step": "Run the target engine importer and verify scale, materials, collisions, and references."}
        except Exception:
            if project_content_created and is_zip and target.exists() and target.is_dir():
                shutil.rmtree(target, ignore_errors=True)
            elif project_content_created:
                for imported_path in final_paths:
                    imported_path.unlink(missing_ok=True)
            if notice_created:
                notice_path.unlink(missing_ok=True)
            raise
        finally:
            if stage.exists():
                shutil.rmtree(stage, ignore_errors=True)


@server.tool()
def game_asset_library_status() -> dict:
    """Report the shared vault, Qdrant, embedding, and vision-caption service status."""
    with _db():
        pass
    qdrant = "ready" if _ensure_qdrant_collection() else "unavailable"
    return {"vault_path_for_agent": AGENT_VAULT, "catalog_path": f"{AGENT_VAULT}/catalog.sqlite3",
            "asset_count": _count_assets(), "qdrant_collection": COLLECTION, "qdrant_status": qdrant,
            "embedding_model": EMBEDDING_MODEL, "vlm_captioning": "configured" if VLM_URL and VLM_KEY else "not configured",
            "registered_storage_bytes": _registered_vault_bytes(), "recorded_project_imports": _count_imports(),
            "download_limit_bytes": MAX_DOWNLOAD_BYTES,
            "storage_budget_bytes": VAULT_MAX_BYTES, "storage_budget_is_preallocation": False,
            "storage_note": "Persistent shared storage. The budget is a ceiling, not a preallocation; downloads are explicit and not bulk-prefetched."}


if __name__ == "__main__":
    server.run(transport="streamable-http")
