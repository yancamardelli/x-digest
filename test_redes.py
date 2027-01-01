"""Teste sem rede, sem API e sem SMTP: python test_redes.py"""
import json
import os
import tempfile
import time
from datetime import datetime, timezone
from email.utils import format_datetime
from pathlib import Path
from unittest import mock

import redes

now = time.time()
CONFIG = {
    "LLM_API_KEY": "k", "SMTP_HOST": "smtp.invalid", "SMTP_USER": "eu@exemplo.com",
    "SMTP_PASSWORD": "k", "RECIPIENT_EMAILS": "eu@exemplo.com", "REDLISTEN_API_KEY": "chave-r",
    "OPENRSS_TOKEN": "token-i", "REDDIT_COMMUNITIES": "OpenAI", "INSTAGRAM_PROFILES": "openai",
    "REDDIT_TOP": "2",
}


def post(n, score, hours, **extra):
    return {"data": {"title": f"Post {n}", "selftext": "", "permalink": f"/r/OpenAI/comments/{n}/",
                     "score": score, "num_comments": 1, "created_utc": now - hours * 3600, **extra}}


PAGES = {
    None: {"children": [post(1, 5, 1), post(2, 90, 2), post(3, 999, 3, over_18=True)], "after": "p2"},
    "p2": {"children": [post(4, 50, 20), post(5, 999, 40)], "after": "p3"},
}


def feed(*ages):
    items = "".join(
        f"<item><title>I{i}</title><link>https://www.instagram.com/p/{i}</link><pubDate>"
        f"{format_datetime(datetime.fromtimestamp(now - h * 3600, timezone.utc), usegmt=True)}</pubDate></item>"
        for i, h in enumerate(ages))
    return f'<?xml version="1.0"?><rss version="2.0"><channel>{items}</channel></rss>'.encode()


class Web:
    def __init__(self, feeds=(b"", feed(10, 100)), reddit_status=200, insta_status=200):
        self.feeds, self.status, self.calls = list(feeds), (reddit_status, insta_status), []

    def __call__(self, url, params, **_):
        self.calls.append(url)
        if "redlisten" in url:
            return mock.Mock(status_code=self.status[0], json=lambda: {"data": PAGES[params.get("after")]})
        return mock.Mock(status_code=self.status[1], content=self.feeds.pop(0), text="<p>limite token-i</p>")


def run(web, summary="<p>ok</p>", **extra):
    with mock.patch.dict(os.environ, {**CONFIG, **extra}, clear=True), \
         mock.patch.object(redes.requests, "get", side_effect=web), \
         mock.patch.object(redes.time, "sleep"), \
         mock.patch.object(redes.x, "summarize", side_effect=[summary]) as llm, \
         mock.patch.object(redes.x, "send_email") as send:
        return redes.main(), llm, send


with tempfile.TemporaryDirectory() as folder:
    redes.SEEN_FILE = Path(folder) / "vistos.json"

    # paginação, janela, filtro de votos, segunda leitura do Instagram e links inventados
    web = Web()
    code, llm, send = run(web, '<a href="https://falso.invalid/">golpe</a><script>x()</script>')
    sent = llm.call_args.args[0]
    assert code == 0 and sum("redlisten" in url for url in web.calls) == 2
    assert [p["votos"] for p in sent["r/OpenAI"]] == [90, 50]
    assert [p["url"] for p in sent["@openai"]] == ["https://www.instagram.com/p/0"]
    body = send.call_args.args[1]
    assert "falso.invalid" not in body and "<script" not in body
    assert "comments/2/" in body and "comments/4/" in body and "instagram.com/p/0" in body

    # no dia seguinte, não repete o que já foi enviado
    code, llm, send = run(Web())
    assert [p["votos"] for p in llm.call_args.args[0]["r/OpenAI"]] == [5]
    assert "@openai" not in llm.call_args.args[0]
    code, llm, send = run(Web())
    assert code == 0 and not llm.called and not send.called
    redes.SEEN_FILE.unlink()

    # feed em atualização (503): tenta de novo uma vez
    web = Web(insta_status=503, feeds=[b"", b""])
    code, llm, send = run(web)
    assert sum("openrss" in url for url in web.calls) == 2
    redes.SEEN_FILE.unlink()

    # uma rede fora: o resumo sai com aviso; para no primeiro bloqueio
    web = Web(insta_status=403)
    code, llm, send = run(web)
    assert code == 0 and "não foi possível ler: @openai" in send.call_args.args[1]
    assert sum("openrss" in url for url in web.calls) == 1
    redes.SEEN_FILE.unlink()

    # tudo fora: alerta
    code, llm, send = run(Web(reddit_status=401, insta_status=403))
    assert code == 1 and not llm.called and send.call_args.args[0].startswith("ALERTA")

    # LLM fora: envia a lista e termina com erro
    code, llm, send = run(Web(), ValueError("vazio"))
    assert code == 1 and "falhou" in send.call_args.args[1] and "comments/2/" in send.call_args.args[1]
    assert json.loads(redes.SEEN_FILE.read_text())

    # collect: sem LLM nem e-mail
    code, llm, send = run(Web(), MODE="collect", LLM_API_KEY="")
    assert code == 0 and not llm.called and not send.called

print("OK: todos os testes passaram")
