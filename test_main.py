"""Teste sem rede, sem API e sem SMTP: python test_main.py"""
import os
from email.utils import format_datetime
from datetime import datetime, timedelta, timezone
from unittest import mock

import requests

import main

main.time.sleep = lambda _: None

now = datetime.now(timezone.utc)


def item(title, author, status, hours_ago):
    date = format_datetime(now - timedelta(hours=hours_ago), usegmt=True)
    return (
        f"<item><title>{title}</title><dc:creator>@{author}</dc:creator>"
        f"<description><![CDATA[<p>{title}</p>]]></description><pubDate>{date}</pubDate>"
        f"<link>https://nitter.netbub.com/{author}/status/{status}#m</link></item>"
    )


RSS = (
    '<?xml version="1.0"?><rss xmlns:dc="http://purl.org/dc/elements/1.1/" version="2.0"><channel>'
    + item("Novo modelo", "huggingface", 1, 2)
    + item("RT by @huggingface: Curso novo", "outra", 2, 3)
    + item("Antigo", "huggingface", 3, 30)
    + "</channel></rss>"
).encode()

CONFIG = {
    "LLM_API_KEY": "teste", "SMTP_HOST": "smtp.invalid", "SMTP_USER": "eu@exemplo.com",
    "SMTP_PASSWORD": "teste", "RECIPIENT_EMAILS": " a@exemplo.com , b@exemplo.com,",
    "X_ACCOUNTS": "huggingface", "NITTER_INSTANCES": "caida.invalid,nitter.netbub.com",
}


def response(content):
    return mock.Mock(content=content, raise_for_status=lambda: None)


def run(get, summary="<h2>Destaques</h2><script>x()</script>", **extra):
    with mock.patch.dict(os.environ, {**CONFIG, **extra}, clear=True), \
         mock.patch.object(main.requests, "get", side_effect=get), \
         mock.patch.object(main, "summarize", return_value=summary) as llm, \
         mock.patch.object(main.smtplib, "SMTP") as smtp:
        smtp.return_value.__enter__.return_value.send_message.return_value = {}
        code = main.main()
    server = smtp.return_value.__enter__.return_value
    return code, llm, server.send_message


def fallback(url, **_):
    if "caida" in url:
        raise requests.Timeout("timeout")
    return response(RSS)


def down(url, **_):
    return response(b"<html>Just a moment...</html>")


with mock.patch("smtplib.SMTP") as s:
    s.return_value.__enter__.return_value.send_message.return_value = {}
    with mock.patch.dict(os.environ, CONFIG, clear=True), \
         mock.patch.object(main.requests, "get", side_effect=fallback), \
         mock.patch.object(main, "summarize", return_value="<p>ok</p><script>x()</script>") as llm:
        assert main.main() == 0
    sent = s.return_value.__enter__.return_value.send_message
    message = sent.call_args.args[0]
    body = message.get_payload()[0].get_payload(decode=True).decode()
    assert sent.call_args.kwargs["to_addrs"] == ["a@exemplo.com", "b@exemplo.com"]
    assert message["Subject"].startswith("Resumo Diário do X - ")
    assert "https://x.com/huggingface/status/1" in body
    assert "https://x.com/outra/status/2" in body
    assert "status/3" not in body and "<script" not in body and "nitter" not in body
    assert list(llm.call_args.args[0]) == ["huggingface"]

# sem postagens na janela: não chama o LLM nem envia e-mail
code, llm, send = run(lambda url, **_: response(RSS), LOOKBACK_HOURS="1")
assert code == 0 and not llm.called and not send.called

# junta as instâncias: cada uma traz uma postagem que a outra omitiu, sem repetir a comum
def partial(url, **_):
    extra = item("Só na A", "huggingface", 10, 4) if "a.invalid" in url else item("Só na B", "HuggingFace", 11, 5)
    common = item("Comum", "huggingface" if "a.invalid" in url else "HuggingFace", 12, 1)
    return response(('<rss version="2.0" xmlns:dc="http://purl.org/dc/elements/1.1/"><channel>'
                     + extra + common + "</channel></rss>").encode())


code, llm, send = run(partial, NITTER_INSTANCES="a.invalid,b.invalid")
found = [p["url"].split("/")[-1] for posts in llm.call_args.args[0].values() for p in posts]
assert code == 0 and sorted(found) == ["10", "11", "12"]
assert len(llm.call_args.args[0]) == 1

# bloqueio passageiro: a segunda tentativa na mesma instância funciona
calls = []


def flaky(url, **_):
    calls.append(url)
    if len(calls) == 1:
        raise requests.HTTPError("403")
    return response(RSS)


code, llm, send = run(flaky, NITTER_INSTANCES="nitter.netbub.com")
assert code == 0 and llm.called and len(calls) == 2

# principal bloqueada e reserva sem nada novo: avisa em vez de parecer um dia sem postagens
code, llm, send = run(fallback, LOOKBACK_HOURS="1")
assert code == 1 and not llm.called
assert "incompleta" in send.call_args.args[0]["Subject"]

# principal bloqueada, mas a reserva trouxe postagens: envia com aviso
code, llm, send = run(fallback)
body = send.call_args.args[0].get_payload()[0].get_payload(decode=True).decode()
assert code == 0 and "Podem faltar postagens de: @huggingface" in body

# primeira tentativa do dia com problema: sem e-mail, termina com erro para haver a segunda
code, llm, send = run(fallback, FINAL_ATTEMPT="0")
assert code == 1 and not llm.called and not send.called

# todas as instâncias falham: envia alerta
code, llm, send = run(down)
assert code == 1 and not llm.called
assert send.call_args.args[0]["Subject"].startswith("ALERTA")

# modo collect: sem segredos, sem LLM, sem e-mail
code, llm, send = run(lambda url, **_: response(RSS), MODE="collect", LLM_API_KEY="", SMTP_PASSWORD="")
assert code == 0 and not llm.called and not send.called

# modo email: envia sem ler feeds nem chamar o LLM
code, llm, send = run(down, MODE="email", LLM_API_KEY="")
assert code == 0 and not llm.called
assert send.call_args.args[0]["Subject"].startswith("Teste")

# chamada ao LLM: URL, modelo e remoção do <think>
reply = mock.Mock(raise_for_status=lambda: None)
reply.json.return_value = {"choices": [{"message": {"content": "<think>x</think><p>ok</p>"}, "finish_reason": "stop"}]}
with mock.patch.dict(os.environ, CONFIG, clear=True), \
     mock.patch.object(main.requests, "post", return_value=reply) as post:
    assert main.summarize({"a": []}) == "<p>ok</p>"
assert post.call_args.args[0] == "https://integrate.api.nvidia.com/v1/chat/completions"
assert post.call_args.kwargs["json"]["model"] == "nvidia/nemotron-3.5-super-vl-120b-a12b"

# LLM fora do ar: envia a lista sem resumo e termina com erro
with mock.patch.dict(os.environ, CONFIG, clear=True), \
     mock.patch.object(main.requests, "get", side_effect=fallback), \
     mock.patch.object(main, "summarize", side_effect=requests.Timeout("timeout")), \
     mock.patch.object(main.smtplib, "SMTP") as smtp:
    server = smtp.return_value.__enter__.return_value
    server.send_message.return_value = {}
    assert main.main() == 1
body = server.send_message.call_args.args[0].get_payload()[0].get_payload(decode=True).decode()
assert "status/1" in body and "falhou" in body

print("OK: todos os testes passaram")
