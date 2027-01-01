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
        self.page = "<p>limite token-i</p>"
        self.waits = []

    def __call__(self, url, params, **_):
        self.calls.append(url)
        if "redlisten" in url:
            return mock.Mock(status_code=self.status[0], json=lambda: {"data": PAGES[params.get("after")]})
        return mock.Mock(status_code=self.status[1], content=self.feeds.pop(0), text=self.page)


def answer(subjects, highlights=()):
    return json.dumps({"assuntos": subjects, "destaques": list(highlights)})


def vote(**categories):
    return json.dumps({"postagens": [{"id": i, "categoria": c} for i, c in categories.items()]}) + "}"


def subject(name, posts, **extra):
    return {"id": name, "tema": "IA", "titulo": f"Título {name}", "resumo": "Resumo.", "tipo": "alegacao",
            "fonte": "Fulano", "ressalva": "sem prova", "postagens": posts, **extra}


REDDIT = answer([subject("a1", ["p1"])], [{"assunto": "a1", "por_que": "Útil."}])
INSTA = answer([subject("b1", ["p1"])])


def run(web, *summaries, votes=(), forgotten="{}", **extra):
    """Devolve (código, chamadas ao LLM, {assunto do e-mail sem a data: corpo})."""
    votes, edits, sent = list(votes), list(summaries or [REDDIT, INSTA]), []

    def summarize(payload):
        if redes.x.SYSTEM_PROMPT is redes.SCREEN:
            return votes.pop(0) if votes else vote(p1="informacao")
        if forgotten and [p["id"] for p in payload["postagens"]] == ["p2"]:
            return forgotten  # segundo pedido, só com o que faltou
        sent.append(payload["postagens"])
        reply = edits.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    with mock.patch.dict(os.environ, {**CONFIG, **extra}, clear=True), \
         mock.patch.object(redes.requests, "get", side_effect=web), \
         mock.patch.object(redes.time, "sleep", side_effect=web.waits.append), \
         mock.patch.object(redes.x, "summarize", side_effect=summarize), \
         mock.patch.object(redes.x, "send_email") as send:
        code = redes.main()
    mails = {call.args[0].rsplit(" - ", 1)[0]: call.args[1] for call in send.call_args_list}
    assert len(mails) == send.call_count
    return code, sent, mails


R, I = "Resumo Diário do Reddit", "Resumo Diário do Instagram"

with tempfile.TemporaryDirectory() as folder:
    redes.SEEN_FILE = Path(folder) / "vistos.json"

    # um e-mail por rede; paginação, janela, filtro de votos e segunda leitura do Instagram
    web = Web()
    code, sent, mails = run(web, "```json\n" + answer(
        [subject("a1", ["p1", "p99"], resumo="<script>x()</script>"), subject("a2", ["p1"])],
        [{"assunto": "a1", "por_que": "Útil."}, {"assunto": "a1", "por_que": "De novo."}, {"assunto": "a9"}],
    ) + "}\n```", INSTA)
    assert code == 0 and sum("redlisten" in url for url in web.calls) == 2
    assert [[(p["id"], p["conta"], p.get("votos")) for p in posts] for posts in sent] == [
        [("p1", "r/OpenAI", 90), ("p2", "r/OpenAI", 50)], [("p1", "@openai", None)]]
    assert list(mails) == [R, I]
    body = mails[R]
    assert "<script" not in body and "Título a2" not in body and "De novo" not in body
    # a ressalva aparece igual no destaque e no corpo; a postagem esquecida vai para o fim
    assert body.count("Fonte: Fulano. Ressalva: sem prova.") == body.count("Alegação: Título a1") == 2
    assert "2 postagens analisadas: 1 resumidas em 1 assunto(s), 0 fora por relevância e 1 sem" in body
    assert "Outras postagens" in body and "todas as 1 fontes responderam" in body
    assert "Outras redes: não consultadas" in body and "Fontes sem leitura" not in body
    assert "comments/2/" in body and "comments/4/" in body and "instagram.com" not in body
    assert "instagram.com/p/0" in mails[I] and "reddit.com" not in mails[I]

    # no dia seguinte, não repete o que já foi enviado; rede sem novidades não gera e-mail
    code, sent, mails = run(Web(), answer([subject("a1", ["p1"])]))
    assert [(p["conta"], p["votos"]) for p in sent[0]] == [("r/OpenAI", 5)]
    assert code == 0 and list(mails) == [R]
    code, sent, mails = run(Web())
    assert code == 0 and not sent and not mails
    redes.SEEN_FILE.unlink()

    # recusa temporária (503): três leituras no máximo, com a pausa pedida pelo Open RSS
    web = Web(insta_status=503, feeds=[b"", b"", b""])
    with mock.patch.object(redes, "FEED_WAIT", 961):
        run(web)
    assert sum("openrss" in url for url in web.calls) == 3 and web.waits.count(961) == 2
    redes.SEEN_FILE.unlink()

    # recusa da rede inteira (503 com "verified feed reader"): não insiste, e o dia seguinte recupera tudo
    web = Web(insta_status=503, feeds=[b""])
    web.page = "<p>logging in or using a verified feed reader can fix it</p>"
    code, sent, mails = run(web, REDDIT)
    assert code == 1 and sum("openrss" in url for url in web.calls) == 1
    assert "últimas 72 h" in mails["ALERTA: Instagram indisponível"]
    code, sent, mails = run(Web(feeds=[feed(30)] * 2), answer([subject("a1", ["p1"])]), INSTA)
    assert "instagram.com/p/0" in mails[I]
    redes.SEEN_FILE.unlink()

    # a terceira leitura é só para quem falhou nas duas primeiras
    web = Web(feeds=[feed(10), b"", feed(10), b"", feed(10)])
    code, sent, mails = run(web, INSTAGRAM_PROFILES="openai,nvidia")
    assert [url.rsplit("/", 1)[1] for url in web.calls if "openrss" in url] == ["openai", "nvidia"] * 2 + ["nvidia"]
    assert "todas as 2 fontes responderam" in mails[I]
    redes.SEEN_FILE.unlink()

    # um perfil falha e outro responde: leitura parcial, nunca "sem novidades"
    code, sent, mails = run(Web(feeds=[b"", b"", feed(10), b"", b""]), INSTAGRAM_PROFILES="openai,nvidia")
    body = mails[I]
    assert code == 0 and "leitura parcial, 1 de 2 fontes responderam" in body and "sem novidades" not in body
    assert "Fontes sem leitura</h2><p>@nvidia." in body
    redes.SEEN_FILE.unlink()

    # uma rede inteira fora: alerta só dela; a outra sai normalmente; para no primeiro bloqueio
    web = Web(insta_status=403)
    code, sent, mails = run(web)
    assert code == 1 and list(mails) == [R, "ALERTA: Instagram indisponível"]
    assert sum("openrss" in url for url in web.calls) == 1
    redes.SEEN_FILE.unlink()

    # tudo fora: um alerta por rede, sem LLM
    code, sent, mails = run(Web(reddit_status=401, insta_status=403))
    assert code == 1 and not sent and all(name.startswith("ALERTA") for name in mails) and len(mails) == 2

    # LLM falha numa rede: envia a lista, termina com erro e não atrapalha a outra
    code, sent, mails = run(Web(), "sem json", ValueError("vazio"), INSTA)
    assert code == 1 and "falhou" in mails[R] and "comments/2/" in mails[R]
    assert "falhou" not in mails[I] and "Título b1" in mails[I]
    assert len(json.loads(redes.SEEN_FILE.read_text())) == 3
    redes.SEEN_FILE.unlink()

    # resposta inválida: tenta mais uma vez; 2 de 3 votos descartam e a postagem não vai à edição
    off, keep = vote(p1="informacao", p2="meme", p9="meme"), vote(p1="desabafo", p2="informacao")
    code, sent, mails = run(Web(), '{"assuntos": [1]}', REDDIT, INSTA, votes=[off, keep, off])
    assert code == 0 and [[p["id"] for p in posts] for posts in sent] == [["p1"], ["p1"], ["p1"]]
    assert "comments/4/" not in mails[R] and "1 fora por relevância" in mails[R]
    redes.SEEN_FILE.unlink()

    # um só voto, motivo desconhecido ou triagem inválida não descartam nada
    code, sent, mails = run(Web(), votes=[off, "sem json", vote(p2="pouco relevante")])
    assert code == 0 and "comments/4/" in mails[R] and "0 fora por relevância" in mails[R]
    redes.SEEN_FILE.unlink()

    # postagem esquecida na edição: um novo pedido só com ela; não fica no fim do e-mail
    code, sent, mails = run(Web(), forgotten=answer([subject("a1", ["p2"], titulo="Recuperada")]))
    assert code == 0 and "Recuperada" in mails[R] and "Outras postagens" not in mails[R]
    assert "2 resumidas em 2 assunto(s), 0 fora por relevância e 0 sem" in mails[R]
    redes.SEEN_FILE.unlink()

    # tudo descartado: o e-mail diz isso, sem pedir a edição
    gone = vote(p1="meme", p2="meme")
    code, sent, mails = run(Web(), INSTA, votes=[gone] * 3)
    assert code == 0 and len(sent) == 1 and "Nenhuma postagem dentro dos temas" in mails[R]
    redes.SEEN_FILE.unlink()

    # "anúncio" em comunidade vira alegação com ressalva
    code, sent, mails = run(Web(), answer([subject("a1", ["p1"], tipo="anuncio", ressalva="")]), INSTA)
    assert "Fonte: Fulano. Ressalva: sem confirmação independente." in mails[R] and "Alegação: Título a1" in mails[R]

    # collect: sem LLM nem e-mail
    code, sent, mails = run(Web(), MODE="collect", LLM_API_KEY="")
    assert code == 0 and not sent and not mails

assert redes.category("Saudação") == "saudacao" and redes.category("relato pessoal") in redes.OFF_TOPIC

shared = [{"url": "https://i/1", "conta": "@a"}, {"url": "https://i/1", "conta": "@b"}]
assert redes.links(shared) == '<a href="https://i/1">@a e @b</a>'

print("OK: todos os testes passaram")
