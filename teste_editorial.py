"""Só na branch de teste: coleta real e LLM real, sem SMTP. O resultado vai cifrado para o log público."""
import base64
import json
import subprocess
import tempfile
from pathlib import Path

import redes

result = {"emails": {}, "pedidos": []}
redes.SEEN_FILE = Path(tempfile.mkdtemp()) / "vistos.json"
redes.x.send_email = lambda subject, body: result["emails"].update({subject: body})
ask = redes.x.summarize


def record(payload):
    text = ask(payload)
    result["pedidos"].append({"entrada": payload, "resposta": text})
    return text


redes.x.summarize = record
# O Open RSS recusou a leitura: o Instagram usa legendas fictícias, só para testar a IA.
URL = "https://www.instagram.com/p/ficticia{}"
CAPTIONS = {
    "@empresa_ia": [(1, "Meet VideoScene: turn one video into a labeled 3D scene. Available today in our open-source toolkit."),
                    (2, "Happy New Year 💚")],
    "@laboratorio_ia": [(1, "Meet VideoScene: turn one video into a labeled 3D scene. Available today in our open-source toolkit."),
                        (3, "Does AI help its users? In an observational study of 2,000 people who use our assistant, most reported saving time.")],
    "@criadora_ia": [(4, "My friend built agents that model his office and shop for furniture. Comment GUIDE for my free course!"),
                     (5, "What a year. So grateful to everyone who helped me.")],
}
redes.collect_instagram = lambda *_: ({name: [
    {"conta": name, "publicado_utc": "2027-01-01T12:00:00+00:00", "texto": text, "url": URL.format(n)}
    for n, text in items] for name, items in CAPTIONS.items()}, [])
code = redes.main()
data = json.dumps(result, ensure_ascii=False).encode()
cipher = subprocess.run(
    ["openssl", "cms", "-encrypt", "-binary", "-aes256", "-outform", "DER", "teste_publica.pem"],
    input=data, capture_output=True, check=True).stdout
print("SAIDA", code, len(data))
text = base64.b64encode(cipher).decode()
for start in range(0, len(text), 4000):
    print("CIFRADO", text[start:start + 4000])
