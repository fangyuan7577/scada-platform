## 改动说明
<!-- 这个 PR 做了什么，为什么 -->

## 关联 Issue
<!-- 如 Fixes #123 -->

## 改动类型
- [ ] 新功能 feat
- [ ] 缺陷修复 fix
- [ ] 文档 docs
- [ ] 测试 test
- [ ] 其他

## 自查清单
- [ ] 本地 `.venv\Scripts\python.exe -m pytest -q` 全绿
- [ ] 若改指标/口径/文档数字，已跑 `tests/test_docs_consistency.py`
- [ ] 已跑 `.venv\Scripts\python.exe scripts\check_encoding.py`（UTF-8 无乱码）
- [ ] 若改公式/常数，已同步 `docs/FORMULAS.md` 与对应测试
- [ ] 合成数据仍可复现（固定随机种子）
