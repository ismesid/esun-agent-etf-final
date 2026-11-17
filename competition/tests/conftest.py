"""測試期間擋掉真實的 Claude Code CLI 呼叫 (不連網、不花訂閱額度)。要測 CLI 的測試自己 monkeypatch claude_cli._spawn。
不在這裡改 sys.path: pytest 以實體路徑載入 conftest, 會讓 src 從 junction 外被匯入 (daily.py 找不到 ../audit_*);
fixture 執行時各測試檔已把自己的 RV 放進 sys.path, 這裡只做延遲匯入。"""
import pytest


@pytest.fixture(autouse=True)
def _no_real_claude_cli(monkeypatch):
    from src.live import claude_cli as CLI
    def refuse(*a, **k):
        raise AssertionError("測試不得呼叫真實的 claude CLI; 請 monkeypatch claude_cli._spawn")
    monkeypatch.setattr(CLI, "_spawn", refuse)
