import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from fakes import FakeChat, FakeEmbedder, FakeIndex  # noqa: E402
from lab import common as C  # noqa: E402
from lab.backend import Backend  # noqa: E402
from lab.ingest import Ingest  # noqa: E402


@pytest.fixture
def env(tmp_path):
    cfg = tmp_path / "config"; shutil.copytree(ROOT / "config", cfg)
    state, man, logs = tmp_path / "state", tmp_path / "manifests", tmp_path / "logs"
    settings = C.load_settings(cfg / "settings.json")
    idx = FakeIndex()
    ing = Ingest(idx, FakeEmbedder(), settings, docs_dir=ROOT / "documents", state_dir=state, manifest_dir=man)
    chat = FakeChat()
    be = Backend(FakeEmbedder(), idx, chat, settings_path=cfg / "settings.json", config_dir=cfg, state_dir=state, log_dir=logs)
    be.deployments = {"embedding": "e", "chat": "c"}
    return type("E", (), dict(ing=ing, be=be, idx=idx, chat=chat, cfg=cfg, state=state, tmp=tmp_path, settings_path=cfg / "settings.json"))
