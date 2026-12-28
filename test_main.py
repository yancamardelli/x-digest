"""Teste sem rede, sem API e sem SMTP: python test_main.py"""
import os
from email.utils import format_datetime
from datetime import datetime, timedelta, timezone
from unittest import mock

import requests

import main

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
    "ANTHROPIC_API_KEY": "teste", "SMTP_HOST": "smtp.invalid", "SMTP_USER": "eu@exemplo.com",
    "SMTP_PASSWORD": "teste", "RECIPIENT_EMAILS": " a@exemplo.com , b@exemplo.com,",
    "X_ACCOUNTS": "huggingface", "NITTER_INSTANCES": "caida.invalid,nitter.netbub.com",
}


def response(content):
    return mock.Mock(content=content, raise_for_status=lambda: None)


def run(get, summary="<h2>Destaques</h2><script>x()</script>", **extra):
    with mock.patch.dict(os.environ, {**CONFIG, **extra}, clear=True), \
         mock.patch.object(main.requests, "get", side_effect=get), \
         mock.patch.object(main, "summarize", return_value=summary) as claude, \
         mock.patch.object(main.smtplib, "SMTP") as smtp:
        smtp.return_value.__enter__.return_value.send_message.return_value = {}
        code = main.main()
    server = smtp.return_value.__enter__.return_value
    return code, claude, server.send_message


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
         mock.patch.object(main, "summarize", return_value="<p>ok</p><script>x()</script>") as claude:
        assert main.main() == 0
    sent = s.return_value.__enter__.return_value.send_message
    message = sent.call_args.args[0]
    body = message.get_payload()[0].get_payload(decode=True).decode()
    assert sent.call_args.kwargs["to_addrs"] == ["a@exemplo.com", "b@exemplo.com"]
    assert message["Subject"].startswith("Resumo Diário do X - ")
    assert "https://x.com/huggingface/status/1" in body
    assert "https://x.com/outra/status/2" in body
    assert "status/3" not in body and "<script" not in body and "nitter" not in body
    assert list(claude.call_args.args[0]) == ["huggingface"]

# sem postagens na janela: não chama o Claude nem envia e-mail
code, claude, send = run(fallback, LOOKBACK_HOURS="1")
assert code == 0 and not claude.called and not send.called

# todas as instâncias falham: envia alerta
code, claude, send = run(down)
assert code == 1 and not claude.called
assert send.call_args.args[0]["Subject"].startswith("ALERTA")

# modo collect: sem segredos, sem Claude, sem e-mail
code, claude, send = run(fallback, MODE="collect", ANTHROPIC_API_KEY="", SMTP_PASSWORD="")
assert code == 0 and not claude.called and not send.called

# modo email: envia sem ler feeds nem chamar o Claude
code, claude, send = run(down, MODE="email", ANTHROPIC_API_KEY="")
assert code == 0 and not claude.called
assert send.call_args.args[0]["Subject"].startswith("Teste")

print("OK: todos os testes passaram")
