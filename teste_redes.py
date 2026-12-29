"""Teste de coleta: Reddit (Redlisten) e Instagram (Open RSS). Não envia e-mail.

O log do Actions é público: mostra só quantidades e datas, nunca a chave nem os textos.
"""
import os
import re
import sys
import time
from datetime import datetime, timezone

import feedparser
import requests

SUBREDDITS = ["OpenAI", "artificial", "singularity", "LocalLLaMA", "MachineLearning"]
INSTAGRAM = ["openai", "claudeai", "nvidia", "rowancheung", "mreflow", "harpercarrollai"]
AGENT = "personal-feed-test/1.0"


def report(name, dates):
    if not dates:
        print(f"FALHOU {name}: nenhuma postagem com data")
        return False
    ages = [(time.time() - d) / 3600 for d in dates]
    counts = ", ".join(f"{h} h: {sum(a <= h for a in ages)}" for h in (24, 72, 168))
    newest = datetime.fromtimestamp(max(dates), timezone.utc)
    print(f"OK {name}: {len(dates)} itens; mais recente {newest:%d/%m %H:%M} UTC; {counts}")
    return True


def visible_text(page):
    page = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", page)
    return " ".join(re.sub(r"(?s)<[^>]+>", " ", page).split())


def get(name, url, headers, params=None):
    """Devolve a resposta, ou None depois de registrar a falha (sem URL nem cabeçalhos)."""
    try:
        response = requests.get(url, headers={"User-Agent": AGENT, **headers},
                                params=params, timeout=60)
    except requests.RequestException as error:
        print(f"FALHOU {name}: {type(error).__name__}")
        return None
    if response.status_code != 200:
        retry = response.headers.get("Retry-After", "-")
        print(f"FALHOU {name}: HTTP {response.status_code} (Retry-After: {retry})")
        if name.startswith("@"):
            text = visible_text(response.text).replace(os.getenv("OPENRSS_TOKEN") or "\0", "***")
            print("  ", text[:600])
    return response


def reddit():
    key = (os.getenv("REDLISTEN_API_KEY") or "").strip()
    if not key:
        print("Falta o Secret REDLISTEN_API_KEY.")
        return False
    results = []
    for sub in SUBREDDITS:
        name = f"r/{sub}"
        response = get(name, f"https://api.redlisten.com/r/{sub}/new.json?limit=50",
                       {"Authorization": f"Bearer {key}"})
        ok = False
        if response is not None and response.status_code == 200:
            try:
                children = response.json()["data"]["children"]
                ok = report(name, [c["data"]["created_utc"] for c in children])
            except (ValueError, KeyError, TypeError) as error:
                print(f"FALHOU {name}: formato inesperado ({type(error).__name__})")
        results.append(ok)
        if response is not None and response.status_code in (401, 403, 429):
            break
        time.sleep(3)
    return len(results) == len(SUBREDDITS) and all(results)


def instagram():
    token = (os.getenv("OPENRSS_TOKEN") or "").strip()
    if not token:
        print("Falta o Secret OPENRSS_TOKEN.")
        return False
    results = []
    for user in INSTAGRAM:
        name = f"@{user}"
        response = get(name, f"https://openrss.org/feed/www.instagram.com/{user}",
                       {"Accept": "application/rss+xml, application/xml"}, {"token": token})
        ok = False
        if response is not None and response.status_code == 200:
            entries = feedparser.parse(response.content).entries
            if not entries:
                kind = response.headers.get("Content-Type")
                text = visible_text(response.text).replace(token, "***")
                print(f"   {name}: {kind}, {len(response.content)} bytes: {text[:300]}")
            dates = [datetime(*e.published_parsed[:6], tzinfo=timezone.utc).timestamp()
                     for e in entries if e.get("published_parsed")]
            ok = report(name, dates)
        results.append(ok)
        if response is not None and response.status_code in (403, 429, 503):
            break  # limite, bloqueio ou serviço fora: não insistir nas outras contas
        time.sleep(5)
    return len(results) == len(INSTAGRAM) and all(results)


if __name__ == "__main__":
    sys.exit(0 if {"reddit": reddit, "instagram": instagram}[sys.argv[1]]() else 1)
