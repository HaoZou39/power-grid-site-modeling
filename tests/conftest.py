from __future__ import annotations

import codecs
import locale

import pytest
import torch

from config.project_config import validate_cuda_device


def pytest_configure(config):
    # 仓库按默认编码读写 UTF-8 文本；中文 Windows 默认 GBK，会在各处测试里报解码错误。
    # 这时终端也未必能显示中文，所以提示用英文。
    if codecs.lookup(locale.getpreferredencoding(False)).name != "utf-8":
        raise pytest.UsageError("Python's default text encoding is not UTF-8. Set PYTHONUTF8=1 and reactivate the environment; see markdown/LOCAL_RUN_GUIDE.md.")


@pytest.fixture(autouse=True)
def isolated_scene_root(tmp_path, monkeypatch):
    """Keep unit/API state separate from a running application and its worker lock."""
    monkeypatch.setenv("SCENE_ROOT", str(tmp_path / "scenes"))
    monkeypatch.setenv("EXPERIMENT_OUTPUT_ROOT", str(tmp_path / "outputs"))
    monkeypatch.setenv("FAVORITES_DB_PATH", str(tmp_path / "favorites.sqlite3"))


@pytest.fixture(scope="session")
def cuda_device() -> torch.device:
    return validate_cuda_device("cuda")



@pytest.fixture(params=["cpu", "cuda"])
def model_device(request) -> torch.device:
    if request.param == "cpu":
        return torch.device("cpu")
    request.getfixturevalue("cuda_device")
    return torch.device("cuda", torch.cuda.current_device())
