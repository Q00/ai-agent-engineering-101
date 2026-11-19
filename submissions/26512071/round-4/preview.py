"""Local UI test double using the unchanged official MiniApp server.
No market/model/wallet/registration. Chat responses explicitly identify the stub.
"""
from pathlib import Path
import sys
import threading
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parents[2] / 'scripts' / 'round4'))
import miniapp
import agent_kit

class PreviewMind:
    def __init__(self):
        self.app_tools = {}

    def deliver(self, event):
        event.answer = {'reply': '로컬 미리보기 응답입니다. 시장·모델은 연결하지 않았으며 실제 거래는 실행하지 않습니다.', 'state': 'completed'}
        event.done.set()
        return event

def build_app():
    return miniapp.app(ROOT, PreviewMind(), SimpleNamespace(tools={}), agent_kit.Event,
                       name='fair-furniture · 로컬 미리보기')

if __name__ == '__main__':
    import uvicorn
    print('LOCAL PREVIEW ONLY: official MiniApp + stub mind; no LLM, market, wallet or trades.', flush=True)
    uvicorn.run(build_app(), host='127.0.0.1', port=18840, log_level='warning')
