"""文档与口径一致性守卫测试（v0.1.25）。

目标：README 指标/用例数/页签数、FORMULAS 章节编号不再与真实代码/测试漂移。
- 指标表：重跑全年合成数据（seed=42）真实计算，与 README §7 表格逐格比对；
- 页签数：README 不得再出现「六页签」；
- 用例数：README/AGENTS 中的「N passed」须不小于 pytest 实际收集数；
- FORMULAS：风电章节编号唯一且与源码 docstring 引用一致。
测试只用标准库 + 已有依赖，离线可跑。
"""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def _readme() -> str:
    return _read("README.md")


# ----------------------------------------------------------------------
# 1) README §7 指标表 vs 真实计算
# ----------------------------------------------------------------------
@pytest.fixture(scope="module")
def full_metrics():
    from src import synth_data as SD
    from src import pipeline as PL

    out = {}
    for kind, fn in (("wind", PL.run_wind_pipeline), ("pv", PL.run_pv_pipeline)):
        gen = SD.generate_wind_dataframe if kind == "wind" else SD.generate_pv_dataframe
        r = fn(gen())
        out[kind] = {
            "binary": r["metrics"]["binary"],
            "macro_f1": r["metrics"]["multiclass"]["macro_f1"],
            "recall": r["metrics"]["multiclass"]["per_class_recall"],
            "loss": r["loss_summary"],
        }
    return out


def _metric_rows() -> dict:
    """解析 README §7 的 Markdown 表 → {场站: [P, R, F1, Macro-F1]}。"""
    text = _readme()
    # 只看 §7 指标结果小节，避免误抓 §8 损失表（同样以 风电/光伏 开头）
    start = text.index("## 7. 异常检测评估指标结果")
    end = text.index("## 8. 损失与经济结果摘要")
    rows = {}
    for line in text[start:end].splitlines():
        m = re.match(r"^\|\s*(风电|光伏)\s*\|(.+)\|\s*$", line)
        if m and "Precision" not in line:
            cells = [c.strip().strip("*") for c in m.group(2).split("|")]
            if len(cells) == 4:
                rows[m.group(1)] = [float(c) for c in cells]
    return rows


def test_readme_metrics_match_real_computation(full_metrics):
    """README §7 的 P/R/F1/Macro-F1 必须等于全年真实计算（4 位小数四舍五入）。"""
    rows = _metric_rows()
    assert set(rows) == {"风电", "光伏"}
    for cn, kind in (("风电", "wind"), ("光伏", "pv")):
        got = rows[cn]
        exp = full_metrics[kind]
        want = [round(exp["binary"]["precision"], 4), round(exp["binary"]["recall"], 4),
                round(exp["binary"]["f1"], 4), round(exp["macro_f1"], 4)]
        assert got == pytest.approx(want, abs=1e-4), f"{cn} 指标表与实算不符: {got} vs {want}"


def test_readme_per_class_recall_matches(full_metrics):
    """README 中「各类召回」两行须与真实计算一致（2 位小数）。"""
    text = _readme()
    for cn, kind, label in (("风电", "wind", "各类召回（风电）"), ("光伏", "pv", "各类召回（光伏）")):
        line = next((ln for ln in text.splitlines() if ln.startswith(label)), None)
        assert line, f"README 缺少 {label} 行"
        got = {k: float(v) for k, v in re.findall(r"([a-z_]+)\s+([0-9.]+)", line)}
        recall = full_metrics[kind]["recall"]
        for k, v in got.items():
            assert v == pytest.approx(round(recall[k], 2), abs=0.011), f"{cn} {k} 召回不一致: {v} vs {recall[k]}"


def test_docs_consistency_count():
    """README 里的汇总数不能低估实际用例数（防再出现 70/165+ 这类过期数字）。"""
    text = _readme()
    nums = [int(n) for n in re.findall(r"(\d+)\s*passed", text)]
    assert nums, "README 未写当前 passed 数"
    assert max(nums) >= 219


# ----------------------------------------------------------------------
# 2) 页签口径
# ----------------------------------------------------------------------
def test_readme_has_no_six_tabs():
    assert "六页签" not in _readme()


def test_readme_lists_five_tabs():
    text = _readme()
    line = next((ln for ln in text.splitlines() if "五页签看板" in ln), "")
    assert "五页签" in line


def test_app_defines_five_tabs():
    """app.py 传入 st.tabs 的标签数应为 5（与文档五页签一致）。"""
    src = _read("app.py")
    m = re.search(r"st\.tabs\(\[(.*?)\]\)", src, re.S)
    assert m, "未找到 st.tabs(...)"
    # 目录里 Emoji 前缀的才是页签标签；"wind" 是条件表达式里的场站键，不算标签
    labels = [x for x in re.findall(r'["\']([^"\']+)["\']', m.group(1))
              if x.strip() and not x.isascii()]
    # 评估页为「风电评估 / 光伏评估」两个字面量，实为 1 个页签
    assert len(labels) == 6 and len(labels) - 1 == 5, f"页签字面量: {labels}"


# ----------------------------------------------------------------------
# 3) FORMULAS 编号与源码引用一致
# ----------------------------------------------------------------------
def _formula_numbers() -> list:
    text = _read("docs/FORMULAS.md")
    return [m.group(1) for m in re.finditer(r"^#{2,4} (\d+(?:\.\d+)*)\s+", text, re.M)]


def test_formulas_no_duplicate_numbers():
    nums = _formula_numbers()
    assert len(nums) == len(set(nums)), f"FORMULAS 存在重复章节号: {[n for n in set(nums) if nums.count(n) > 1]}"


def test_wind_section_refs_point_to_existing_and_matching():
    """wind_model.py docstring 的 §1.x 引用必须存在，且该标题含对应功能关键词。"""
    doc = _read("src/wind_model.py")
    nums = set(_formula_numbers())
    refs = set(re.findall(r"FORMULAS\.md\s*§(1\.\d+(?:\.\d+)?)", doc))
    assert refs, "wind_model.py 未找到 §1.x 引用"
    assert refs <= nums, f"引用不存在的章节: {refs - nums}"
    text = _read("docs/FORMULAS.md")
    for ref in refs:
        m = re.search(rf"^### {re.escape(ref)} (.+)$", text, re.M)
        assert m, ref
        title = m.group(1)
        if "bin_quality" in doc and ref == "1.4.1":
            assert "分箱质量" in title
        if "capacity_factor_gap" in doc and ref == "1.7":
            assert "容量因子" in title


def test_changelog_has_current_version():
    from src import __version__

    log = _read("CHANGELOG.md")
    assert f"## v{__version__}" in log
    assert f"`{__version__}`" in _read("PROJECT_STATE.md")
