"""工程化门禁测试（v0.1.26）：Dockerfile 不再静默吞错、CI 工作流、Python 版本一致、编码检查脚本。

不依赖本机 Docker / 网络：以静态解析 + 本地子进程验证门禁本身有效。
"""
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


# ----------------------------------------------------------------------
# 1) Dockerfile：不允许 || true 之类吞掉失败
# ----------------------------------------------------------------------
def test_dockerfile_has_no_silent_failure_swallow():
    df = _read("Dockerfile")
    assert "|| true" not in df
    assert "|| exit 0" not in df
    assert "|| :" not in df


def test_dockerfile_synth_step_is_fatal_on_failure():
    df = _read("Dockerfile")
    m = re.search(r"^RUN\s+python\s+-m\s+src\.synth_data\s*$", df, re.M)
    assert m, "Dockerfile 应有 RUN python -m src.synth_data（无 || true）步骤"


def test_dockerfile_python_matches_locked_dependency_floor():
    """镜像的 Python 小版本必须满足 requirements.txt 锁定包声明的 Requires-Python 下限。"""
    from importlib import metadata

    df = _read("Dockerfile")
    m = re.search(r"^FROM\s+python:(\d+)\.(\d+)-slim", df, re.M)
    assert m
    image = (int(m.group(1)), int(m.group(2)))

    req = [ln.strip() for ln in _read("requirements.txt").splitlines()
           if ln.strip() and not ln.strip().startswith("#")]
    checked = 0
    for line in req:
        name = re.split(r"[=<>!~\[]", line, maxsplit=1)[0].strip()
        try:
            spec = metadata.metadata(name).get("Requires-Python", "")
        except metadata.PackageNotFoundError:
            continue
        if not spec:
            continue
        for floor in re.findall(r">=\s*(\d+)\.(\d+)", spec):
            need = (int(floor[0]), int(floor[1]))
            assert image >= need, f"{name} 要求 Python>={need}，Dockerfile 却是 {image}"
            checked += 1
    assert checked >= 3, "至少应核到 numpy/scipy/scikit-learn 三个下限"


def test_setup_bat_python_floor_matches_dockerfile():
    bat = _read("scripts/setup.bat")
    assert "3.12" in bat and "3.11" not in bat
    assert "3.12" in _read("Dockerfile")


# ----------------------------------------------------------------------
# 2) CI workflow 结构（本地只做静态校验，实际运行看 GitHub Actions）
# ----------------------------------------------------------------------
@pytest.fixture(scope="module")
def ci():
    return yaml.safe_load(_read(".github/workflows/ci.yml"))


def test_ci_workflow_exists_and_parses(ci):
    assert isinstance(ci, dict)
    assert "jobs" in ci and ci["jobs"]


def test_ci_triggers_on_push_and_pr(ci):
    # PyYAML 会把裸 on 解析成 True；两种都兼容
    triggers = ci.get("on", ci.get(True, {}))
    assert "push" in triggers and "pull_request" in triggers


def test_ci_installs_locked_requirements_and_python312(ci):
    steps = ci["jobs"]["test"]["steps"]
    blob = "\n".join(str(s) for s in steps)
    assert "requirements.txt" in blob
    with_py = next((s.get("with", {}) for s in steps if "with" in s
                    and "python-version" in s.get("with", {})), None)
    assert with_py is not None, "CI 缺少 setup-python 的 python-version 设置"
    assert str(with_py["python-version"]) == "3.12"


def test_ci_runs_compile_encoding_and_tests(ci):
    steps = ci["jobs"]["test"]["steps"]
    runs = [s.get("run", "") for s in steps]
    joined = "\n".join(runs)
    assert "compileall" in joined
    assert "check_encoding.py" in joined
    assert "pytest" in joined


def test_ci_does_not_swallow_failures(ci):
    steps = ci["jobs"]["test"]["steps"]
    assert all("continue-on-error" not in s for s in steps)
    runs = "\n".join(s.get("run", "") for s in steps)
    assert "|| true" not in runs


# ----------------------------------------------------------------------
# 3) 编码检查脚本
# ----------------------------------------------------------------------
def test_encoding_script_passes_on_repo():
    r = subprocess.run([sys.executable, "scripts/check_encoding.py"], cwd=str(ROOT),
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "[encoding] OK" in r.stdout


def test_encoding_script_detects_replacement_char(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "app.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "src" / "bad.py").write_text("x = '\ufffd'\n", encoding="utf-8")
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "check_encoding.py"), str(tmp_path)],
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 1
    assert "U+FFFD" in r.stdout
    assert "bad.py" in r.stdout


def test_encoding_script_detects_private_use_char(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "bad.py").write_text("x = '\ue123'\n", encoding="utf-8")
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "check_encoding.py"), str(tmp_path)],
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 1
    assert "private-use" in r.stdout


def test_requirements_all_pinned():
    req = [ln.strip() for ln in _read("requirements.txt").splitlines()
           if ln.strip() and not ln.strip().startswith("#")]
    assert req and all("==" in ln for ln in req)
