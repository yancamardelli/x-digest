"""Só na branch de teste: um pedido por feed, alternando sem token e com token. Nunca mostra texto nem token."""
import os, re, time, requests, redes
token = os.environ["OPENRSS_TOKEN"].strip()
for n, (name, use) in enumerate([("openai", False), ("claudeai", True), ("nvidia", False), ("chatgpt", True)]):
    if n:
        time.sleep(10)
    r = requests.get(f"https://openrss.org/feed/www.instagram.com/{name}", params={"token": token} if use else None, timeout=60,
                     headers={"User-Agent": redes.AGENT, "Accept": "application/rss+xml, application/xml"}, allow_redirects=False)
    t = " ".join(redes.x.plain_text(re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", r.text)).split()).replace(token, "***")
    print("SONDA", name, "com token" if use else "sem token", r.status_code, "| atualizado", r.headers.get("last-modified"),
          "| retry-after", r.headers.get("retry-after"), "| cache", r.headers.get("cache-control"), "|", t[100:300] if r.status_code != 200 else "feed ok")
