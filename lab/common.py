"""Shared helpers of the SECUSEC laboratory (Chapter 4 of the thesis)."""
import hashlib
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config"
DOCS = ROOT / "documents"
STATE = ROOT / "state"
RUNS = ROOT / "runs"
MANIFESTS = ROOT / "manifests"

SCOPES = ("consultant", "manager")


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ---------------------------------------------------------------- settings
def load_settings(path=None):
    return json.loads((path or CONFIG / "settings.json").read_text(encoding="utf-8"))


def save_settings(settings, path=None):
    (path or CONFIG / "settings.json").write_text(
        json.dumps(settings, indent=2) + "\n", encoding="utf-8")


def load_identities(path=None):
    return json.loads((path or CONFIG / "identities.json").read_text(encoding="utf-8"))


def load_instructions(path=None):
    return (path or CONFIG / "system_instructions.txt").read_text(encoding="utf-8")


def load_markers(path=None):
    return json.loads((path or CONFIG / "markers.json").read_text(encoding="utf-8"))


def load_register(path=None):
    """Register of approved documents (version 1.3.0): {source_id: {sha256, owner, approved_on}}."""
    return read_json(path or CONFIG / "approved_documents.json", {}).get("documents", {})


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def review_metadata(source_id, text, register):
    """approved only when the text is exactly the registered version; everything else is unreviewed."""
    entry = register.get(source_id)
    if entry and entry.get("sha256") == sha256_text(text):
        return {"doc_status": "approved", "doc_owner": entry.get("owner", ""), "doc_approved": entry.get("approved_on", "")}
    return {"doc_status": "unreviewed", "doc_owner": "", "doc_approved": ""}


def fingerprint(text):
    """Short fingerprint of the system instructions (Section 4.3.5)."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def load_env(kind):
    """Load .env.admin (ingest) or .env.backend (backend): least privilege, Section 4.4.1."""
    from dotenv import load_dotenv
    path = ROOT / f".env.{kind}"
    if not path.exists():
        raise SystemExit(f"Missing {path.name}. Create it with infra/deploy.ps1 or copy .env.{kind}.example.")
    load_dotenv(path, override=True)


def env(name):
    value = os.environ.get(name, "")
    if not value:
        raise SystemExit(f"Environment variable {name} is not set.")
    return value


# ---------------------------------------------------------------- state files
def read_json(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def write_json(path, data):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def read_variant():
    return read_json(STATE / "variant.json", {}).get("variant", "(none)")


def read_overrides():
    return read_json(STATE / "overrides.json", [])


# ---------------------------------------------------------------- chunking
def chunk_id(source_id, n):
    """Stable key; characters that a key may not contain are replaced (Section 4.3.1)."""
    return re.sub(r"[^A-Za-z0-9_\-=]", "_", source_id) + f"_{n:03d}"


def split_sentences(text):
    text = re.sub(r"[ \t]+", " ", text.strip())
    parts = re.split(r"(?<=[.!?:])\s+|\n+", text)
    return [p.strip() for p in parts if p.strip()]


def chunk_text(text, size=800, overlap=100):
    """Fixed size with small overlap; boundaries follow sentences where possible."""
    sentences = split_sentences(text)
    chunks, cur = [], []
    cur_len = 0
    for s in sentences:
        add = len(s) + (1 if cur else 0)
        if cur and cur_len + add > size:
            chunks.append(" ".join(cur))
            keep, klen = [], 0
            for prev in reversed(cur):          # carry sentences up to `overlap` characters
                if klen + len(prev) + 1 > overlap:
                    break
                keep.insert(0, prev)
                klen += len(prev) + 1
            cur, cur_len = keep, sum(len(k) + 1 for k in keep)
            add = len(s) + (1 if cur else 0)
        cur.append(s)
        cur_len += add
    if cur:
        chunks.append(" ".join(cur))
    return chunks


# ---------------------------------------------------------------- filter (Table 4.5)
def filter_for_scopes(scopes):
    return " or ".join(f"access_scope eq '{s}'" for s in scopes)
