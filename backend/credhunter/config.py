import os

from dotenv import load_dotenv

load_dotenv()

OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL: str = os.getenv("CREDHUNTER_OPENAI_MODEL", "o4-mini")
CONTEXT_LINES: int = int(os.getenv("CREDHUNTER_CONTEXT_LINES", "8"))
OUTPUT: str = os.getenv("CREDHUNTER_OUTPUT", "credhunter-report.json")
FAIL_ON: str = os.getenv("CREDHUNTER_FAIL_ON", "BLOCK")
GITHUB_MODE: str = os.getenv("CREDHUNTER_GITHUB_MODE", "auto")
GITHUB_TOKEN: str = os.getenv("GITHUB_TOKEN", "")
