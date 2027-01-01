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
code = redes.main()
data = json.dumps(result, ensure_ascii=False).encode()
cipher = subprocess.run(
    ["openssl", "cms", "-encrypt", "-binary", "-aes256", "-outform", "DER", "teste_publica.pem"],
    input=data, capture_output=True, check=True).stdout
print("SAIDA", code, len(data))
text = base64.b64encode(cipher).decode()
for start in range(0, len(text), 4000):
    print("CIFRADO", text[start:start + 4000])
