"""
connectEngine/version.py — Centralna definicja wersji aplikacji i repozytorium GitHub.
"""

APP_NAME = "MaroFFB Studio"
APP_ID = "io.github.alicyapathl.MaroFFB"
APP_VERSION = "3.0.0"
GITHUB_OWNER = "AlicjaPathl"
GITHUB_REPO = "MaroFfb"
GITHUB_URL = f"https://github.com/{GITHUB_OWNER}/{GITHUB_REPO}"
GITHUB_API_LATEST = f"https://api.github.com/repos/{GITHUB_OWNER}/{GITHUB_REPO}/releases/latest"


def get_version_string() -> str:
    return f"{APP_NAME} v{APP_VERSION}"
