import os

import pytest


def test_default_config_values():
    os.environ.pop("CREDHUNTER_OPENAI_MODEL", None)
    os.environ.pop("CREDHUNTER_CONTEXT_LINES", None)
    os.environ.pop("CREDHUNTER_FAIL_ON", None)

    import importlib
    import credhunter.config as cfg
    importlib.reload(cfg)

    assert cfg.OPENAI_MODEL == "o4-mini"
    assert cfg.CONTEXT_LINES == 8
    assert cfg.FAIL_ON == "BLOCK"


def test_config_reads_env_vars():
    os.environ["CREDHUNTER_OPENAI_MODEL"] = "gpt-4o"
    os.environ["CREDHUNTER_CONTEXT_LINES"] = "5"
    os.environ["CREDHUNTER_FAIL_ON"] = "WARN"

    import importlib
    import credhunter.config as cfg
    importlib.reload(cfg)

    assert cfg.OPENAI_MODEL == "gpt-4o"
    assert cfg.CONTEXT_LINES == 5
    assert cfg.FAIL_ON == "WARN"

    os.environ.pop("CREDHUNTER_OPENAI_MODEL")
    os.environ.pop("CREDHUNTER_CONTEXT_LINES")
    os.environ.pop("CREDHUNTER_FAIL_ON")
