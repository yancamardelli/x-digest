"""Só na branch de teste: coleta e LLM reais, sem SMTP. O resultado vai cifrado para o log público."""
import base64, json, subprocess, sys, tempfile, time
from pathlib import Path
import redes

part = sys.argv[1]
result = {"emails": {}, "postagens": [], "repeticoes": [], "amplo": []}
redes.SEEN_FILE = Path(tempfile.mkdtemp()) / "vistos.json"
redes.x.send_email = lambda subject, body: result["emails"].update({subject: body})
get, edit = redes.get, redes.edit


def logged_get(name, *args):
    response = get(name, *args)
    if name.startswith("@"):
        print("SAIDA", time.strftime("%H:%M:%S"), name, getattr(response, "status_code", None),
              "atualizado", response.headers.get("last-modified") if response is not None else None, flush=True)
    return response


def logged_edit(posts):
    edition = edit(posts)
    result["postagens"].append(posts)
    result["repeticoes"].append(edition)
    return edition


def again(posts):
    """Troca o prompt global a cada chamada, por isso as repetições são em série."""
    try:
        return edit(posts)
    except Exception as error:
        return type(error).__name__


redes.get, redes.edit = logged_get, logged_edit
# Uma leitura só: os feeds foram lidos há pouco e a segunda leitura já foi validada.
redes.collect_instagram = lambda names, token, now: (
    {f"@{n}": p for n in names if time.sleep(3) is None
     and (p := redes.read_profile(n, token, now - redes.INSTAGRAM_HOURS * 3600)) is not None}, [])
ask = redes.ask


def logged_ask(prompt, posts):
    reply = ask(prompt, posts)
    if prompt is redes.SCREEN:
        result.setdefault("votos", []).append({i["id"]: i["categoria"] for i in reply["postagens"]})
    return reply


redes.ask = logged_ask
code = redes.main()
for posts in result["postagens"]:  # as duas redes, mais três vezes
    result["repeticoes"] += [again(posts) for _ in range(3)]
print("SAIDA", code, [[len(x) for x in r] if not isinstance(r, str) else r for r in result["repeticoes"]])
cipher = subprocess.run(
    ["openssl", "cms", "-encrypt", "-binary", "-aes256", "-outform", "DER", "teste_publica.pem"],
    input=json.dumps(result, ensure_ascii=False).encode(), capture_output=True, check=True).stdout
text = base64.b64encode(cipher).decode()
for start in range(0, len(text), 4000):
    print("CIFRADO", text[start:start + 4000])
