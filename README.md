# x-digest

Todos os dias: lê o RSS do Nitter, resume as últimas 24 h com um LLM gratuito e envia por e-mail.

```
x-digest/
├── .github/workflows/daily_x_digest.yml
├── main.py
├── test_main.py
├── .gitignore
├── requirements.txt
└── README.md
```

## 1. Publicar no GitHub
O repositório pode ser público: chaves e e-mails ficam só nos Secrets, e o log não mostra endereços.

## 2. Secrets
**Settings → Secrets and variables → Actions → New repository secret**

| Secret | Exemplo |
|---|---|
| `LLM_API_KEY` | chave gratuita de [build.nvidia.com](https://build.nvidia.com/nvidia/nemotron-3-ultra-550b-a55b) |
| `SMTP_HOST` | `smtp.gmail.com` |
| `SMTP_PORT` | `587` (STARTTLS) ou `465` (SSL) |
| `SMTP_USER` | o seu e-mail ou o login SMTP do provedor |
| `SMTP_PASSWORD` | Senha de App ou chave SMTP |
| `X_RECIPIENT_EMAILS` | opcional: `a@dominio.com, b@dominio.com`; sem ele, o resumo vai para `SMTP_USER` |
| `X_ACCOUNTS` | `huggingface,satyanadella,karpathy,BillGates` |
| `SMTP_FROM` | opcional; necessário se o login não for o remetente (Brevo, Resend) |

- **Gmail:** ative a verificação em duas etapas e crie uma Senha de App.
- **Resend:** `SMTP_HOST=smtp.resend.com`, `SMTP_USER=resend`, `SMTP_FROM` num domínio verificado.
- **Brevo:** `SMTP_HOST=smtp-relay.brevo.com`, com o login e a chave SMTP do painel.

### Mudar contas ou destinatários
Edite o Secret `X_ACCOUNTS` ou `X_RECIPIENT_EMAILS` (ícone de lápis) e salve. O GitHub não mostra
o valor antigo: cole a lista completa.

### Opcionais (aba **Variables**)
| Variable | Padrão |
|---|---|
| `NITTER_INSTANCES` | `nitter.netbub.com,xcopy.uk` (a primeira é a principal) |
| `FEED_BATCH_SIZE` | `1` (um feed por conta); `0` junta todas num só feed |
| `LLM_MODEL` | `nvidia/nemotron-3.5-super-vl-120b-a12b` |
| `LLM_BASE_URL` | `https://integrate.api.nvidia.com/v1` (qualquer API compatível com a da OpenAI) |

## 3. Primeiro teste
No campo `mode` do **Run workflow**:

1. `collect`: lê o Nitter a partir do GitHub. Não precisa de Secrets.
2. `email`: envia um e-mail de teste. Precisa só dos Secrets de SMTP.
3. `full`: o resumo completo, como abaixo.
1. Aba **Actions** → **Resumo diário do X** → **Run workflow**.
2. Em `lookback_hours`, coloque `168` para garantir que haja postagens.
3. Abra a execução e veja o log do passo `python main.py`. Confira também o spam.

## Comportamentos a conhecer
- O [cron-job.org](https://console.cron-job.org) dispara o resumo do X às 05:00 e o do Reddit e
  Instagram às 05:30 (Salvador), porque o agendamento do GitHub atrasava cerca de 8 horas.
  Cada tarefa faz `POST https://api.github.com/repos/yancamardelli/x-digest/actions/workflows/ARQUIVO.yml/dispatches`
  com o corpo `{"ref":"main"}` e um token do GitHub restrito a este repositório (só Actions: write).
  Quando o token vencer, gere outro e troque-o nas duas tarefas.
- A janela do X começa no último resumo diário que deu certo, para não deixar lacunas.
- Retweets usam a data da postagem original: retweet de algo com mais de 24 h não entra.
- Cada feed traz uma quantidade limitada de itens; uma conta muito ativa pode ter postagens cortadas.
- Instâncias públicas podem bloquear os servidores do GitHub. O script não tenta contornar
  verificações antibot; segue com a reserva e faz uma única nova tentativa cerca de uma hora depois.
- Se a principal não responder, o e-mail avisa que podem faltar postagens.
- Todas as instâncias são lidas e as postagens são juntadas sem repetição. Uma instância pode
  responder com um feed desatualizado: o log mostra a postagem mais recente de cada uma.
- Sem postagens novas, não há e-mail.
- Se o LLM falhar, o e-mail segue só com a lista de postagens e a execução fica vermelha.
- A API gratuita da NVIDIA é de teste: os termos dela excluem uso em produção.

## Resumo do Reddit e do Instagram
`redes.py` envia um e-mail diário para cada rede, separados do resumo do X, só para o dono do repositório.

- **Secrets:** `REDLISTEN_API_KEY` ([Redlisten](https://app.redlisten.com/?signup=1)) e `OPENRSS_TOKEN`
  ([Open RSS](https://openrss.org/feed/token)). O destino é `SMTP_USER`; para mudar, crie `SOCIAL_RECIPIENT_EMAIL`.
- **Variables opcionais:** `REDDIT_COMMUNITIES`, `INSTAGRAM_PROFILES` (listas separadas por vírgula) e
  `REDDIT_TOP` (postagens por comunidade, padrão `5`).
- Os termos do Open RSS permitem só uso pessoal: não envie este resumo a outras pessoas.
- As duas fontes não são oficiais e podem parar. Quem falhar aparece no fim do e-mail.
- As regras editoriais ficam no `PROMPT` de `redes.py`; o código escreve a cobertura e os links.
- `vistos.json` fica no cache do Actions e evita repetir postagens já enviadas.
