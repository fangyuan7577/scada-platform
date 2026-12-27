"""打包与工程化静态校验测试（v0.1.16）：Dockerfile / requirements / 脚本。

不依赖本机 Docker：以静态断言校验关键指令与文件完整性；若检测到 docker 可用则不改行为。
"""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def _read(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8")


def test_dockerfile_exists_and_instructions():
    df = _read("Dockerfile")
    assert re.search(r"^FROM\s+python:3\.12-slim", df, re.M)
    assert "COPY requirements.txt" in df
    assert re.search(r"^RUN\s+pip install", df, re.M)
    assert re.search(r"^EXPOSE\s+8501", df, re.M)
    assert re.search(r"^CMD\s*\[", df, re.M)
    assert "streamlit" in df and "app.py" in df


def test_dockerignore_entries():
    di = _read(".dockerignore")
    for token in (".venv", "__pycache__", "reports"):
        assert token in di


def test_requirements_locked_versions():
    req = _read("requirements.txt")
    lines = [ln.strip() for ln in req.splitlines() if ln.strip() and not ln.startswith("#")]
    assert len(lines) >= 5
    # 关键依赖应锁定到 == 版本
    for pkg in ("pandas", "numpy", "scipy", "scikit-learn", "streamlit"):
        assert any(ln.lower().startswith(pkg) and "==" in ln for ln in lines), f"{pkg} 未锁版本"


def test_scripts_exist_and_nonempty():
    for name in ("setup.bat", "run_app.bat", "py.bat"):
        p = ROOT / "scripts" / name
        assert p.exists() and p.stat().st_size > 0
        # .bat 内容应为纯 ASCII（AGENTS.md 约束）
        text = p.read_bytes()
        assert text.decode("ascii", errors="strict") is not None


def test_setup_bat_has_python_version_check():
    text = _read("scripts/setup.bat")
    # 应包含 Python 版本相关检查或提示；锁定的 numpy/scipy/sklearn 要求 >=3.12
    assert "python" in text.lower()
    assert "3.12" in text
    assert "3.11" not in text


def test_entry_app_exists():
    assert (ROOT / "app.py").exists()
    assert (ROOT / "src" / "__init__.py").exists()


@pytest.mark.skipif(shutil.which("docker") is None, reason="本机无 docker，跳过实际构建")
def test_docker_build_optional():
    """若本机有 docker 才真的构建（CI/本地可选）。"""
    r = subprocess.run(["docker", "build", "-t", "scada-platform:test", "."],
                       cwd=str(ROOT), capture_output=True, text=True, timeout=900)
    assert r.returncode == 0, r.stderr[-500:]
