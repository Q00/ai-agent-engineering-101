"""Make comparisons explicit about the heuristics in market_board_feed."""
from release import A, source, install, change

PIN = "ef13d1b8d950ccee"


def deploy(apply=False):
    page = A / "market-board/index.html"
    html = source(page, PIN)
    html = change(html, "※ 지갑 현금은", "※ 재고는 정가의 60%, 추정 이익은 수수료 차감 후 매출의 10%로 계산합니다. "
                  "우리 매장의 원가를 반영한 24시간 손익은 매장 현황에서 확인하세요. 지갑 현금은")
    install(page, html, PIN, apply=apply)
