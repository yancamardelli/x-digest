"""Só na branch de teste: UM pedido a UM feed. Mostra estado e cabeçalhos, nunca o texto nem o token."""
import os, re, feedparser, requests, redes
token = os.environ["OPENRSS_TOKEN"]
print("SONDA token:", len(token), "caracteres; espaços nas pontas:", token != token.strip())
r = requests.get("https://openrss.org/feed/www.instagram.com/openai", params={"token": token}, timeout=60,
                 headers={"User-Agent": redes.AGENT, "Accept": "application/rss+xml, application/xml"}, allow_redirects=False)
print("SONDA estado:", r.status_code, r.headers.get("content-type"))
for k in ("retry-after", "cache-control", "age", "last-modified", "server", "cf-ray", "cf-mitigated", "cf-cache-status", "ratelimit-remaining", "x-ratelimit-remaining"):
    print("SONDA", k, "=", r.headers.get(k))
if r.status_code == 200:
    f = feedparser.parse(r.content); print("SONDA itens:", len(f.entries), [e.get("published") for e in f.entries[:3]])
else:
    t = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", r.text); t = " ".join(redes.x.plain_text(t).split()).replace(token, "***")
    print("SONDA texto:", t[:450])
