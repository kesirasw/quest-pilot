import asyncio
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from copilot_runtime import patrol_client


def test_missing_token(monkeypatch):
    monkeypatch.delenv("QP_COPILOT_AUTH",raising=False)
    monkeypatch.delenv("QP_COPILOT_TOKEN_FILE",raising=False)
    monkeypatch.delenv("QP_COPILOT_TOKEN", raising=False)

    async def check():
        with pytest.raises(RuntimeError, match="QP_COPILOT_TOKEN"):
            async with patrol_client():
                pytest.fail("Unexpected client startup")

    asyncio.run(check())


def test_isolated_client(monkeypatch):
    monkeypatch.delenv("QP_COPILOT_AUTH",raising=False)
    monkeypatch.delenv("QP_COPILOT_TOKEN_FILE",raising=False)
    sdk = pytest.importorskip("copilot")
    monkeypatch.setenv("QP_COPILOT_TOKEN", "test-only")
    factory = MagicMock()
    monkeypatch.setattr(sdk, "CopilotClient", factory)

    async def check():
        async with patrol_client():
            options = factory.call_args.kwargs
            assert options["mode"] == "empty"
            assert options["github"] == {"token": "test-only"}
            storage = Path(options["runtime"].base_directory)
            assert storage.is_dir()
        assert not storage.exists()

    asyncio.run(check())
