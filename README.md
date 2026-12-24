# Green Signal (`green-signal-monitor`)

Monitor de disponibilidade e latência de sites e APIs desenvolvido com **Python**, **Django**, **SQLite** e **templates do Django**, com painel responsivo em português do Brasil protegido por login.

## Recursos do MVP

- **Cadastro de monitores**: nome, URL, intervalo de checagem, tempo limite (timeout), código HTTP esperado, limite de lentidão (ms) e validação opcional de campo JSON (ex.: `status = ok`).
- **Ações rápidas**: pausar, retomar, verificar agora (enfileirado para o worker), editar e excluir.
- **Worker em processo separado**: comando `run_monitor_worker` que executa checagens automáticas e manuais com trava atômica no banco para evitar execuções simultâneas do mesmo monitor.
- **Status e incidentes**: estados *Aguardando primeira checagem*, *Operacional*, *Lento*, *Indisponível* e *Pausado*. Na 1ª falha, o resultado aparece no painel; na 2ª falha consecutiva, um único incidente é aberto; na primeira resposta válida, o incidente é encerrado com duração registrada (marcando *Lento* se ultrapassar o limite de latência).
- **Dashboard e histórico**: visão geral com KPIs, incidentes abertos, tela de detalhes com gráfico de latência em SVG, histórico de checagens e histórico de incidentes.
- **Demo local sem dependências externas**: serviço HTTP local com modos `normal`, `lento` e `indisponivel` (HTTP 503).
- **Avisos de incidente**: quando um monitor cai e quando volta, o Green Signal envia aviso por e-mail e/ou Telegram, se um canal estiver configurado.
- **Filtros do painel**: busca de monitor por nome ou URL, gráfico do detalhe por período (1 hora, 24 horas ou 7 dias) e botão **Baixar CSV** com o histórico de checagens.

---

## Instalação (Windows PowerShell)

```powershell
cd D:\green-signal-monitor

# Criar ambiente virtual (caso ainda não exista)
py -m venv .venv

# Instalar dependências
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# Aplicar migrações
.\.venv\Scripts\python.exe manage.py migrate

# Criar usuário para login no painel
.\.venv\Scripts\python.exe manage.py createsuperuser
```

---

## Atalho para ligar tudo (Windows)

Clique duas vezes em **`apresentar.bat`**. Ele abre três janelas (painel, worker e API de demo) e o navegador em <http://127.0.0.1:8000/entrar/>. Feche as três janelas para encerrar.

---

## Executando o projeto (3 terminais no PowerShell)

### Terminal 1 — Servidor Web (Painel)

```powershell
cd D:\green-signal-monitor
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

Acesse: **http://127.0.0.1:8000/**

### Terminal 2 — Worker de Checagens (processo separado)

```powershell
cd D:\green-signal-monitor
.\.venv\Scripts\python.exe manage.py run_monitor_worker
```

### Terminal 3 — Serviço de Demo Local (opcional para portfólio)

1. Cadastre o monitor de demonstração (apenas na primeira vez):

```powershell
cd D:\green-signal-monitor
.\.venv\Scripts\python.exe manage.py seed_demo
```

2. Inicie o serviço local de teste:

```powershell
cd D:\green-signal-monitor
.\.venv\Scripts\python.exe manage.py run_demo_service --port 8001
```

3. Controle o modo do serviço de demo abrindo **http://127.0.0.1:8001/control** no navegador (ou via PowerShell):

```powershell
# Normal (HTTP 200)
Invoke-RestMethod "http://127.0.0.1:8001/set-mode?mode=normal"

# Lento (~1200ms)
Invoke-RestMethod "http://127.0.0.1:8001/set-mode?mode=lento"

# Indisponível (HTTP 503)
Invoke-RestMethod "http://127.0.0.1:8001/set-mode?mode=indisponivel"
```

### Sequência sugerida para demonstração

1. Deixe o serviço demo em `normal` → o painel mostra **Operacional**.
2. Alterne para `indisponivel` → na 1ª falha o erro já aparece no painel; na 2ª falha o status muda para **Indisponível** e **1 incidente** é aberto.
3. Alterne para `lento` → na próxima checagem o incidente é encerrado com duração registrada e o status fica **Lento**.
4. Alterne para `normal` → o status volta para **Operacional**.

### Monitorando seu ERP de oficina

Com o servidor do seu ERP rodando localmente, clique em **+ Cadastrar Monitor** no painel e informe a URL local do ERP (ex.: `http://127.0.0.1:3000/health` ou a porta configurada no seu ERP).

Para cadastrar os monitores da demonstração do ecossistema, rode `python manage.py seed_ecosystem`. **BackupRestoreChecker** acompanha a disponibilidade do serviço. **Última restauração do Checker** acompanha o resultado da verificação mais recente.

---

## Avisos de incidente (opcional)

As checagens funcionam sem nenhum aviso configurado. Para receber aviso quando um monitor cai e quando volta:

1. Copie `.env.example` para `.env` na raiz do projeto.
2. Preencha um dos canais:
   - **E-mail**: `ALERT_EMAIL_TO` e os dados de SMTP (`DJANGO_EMAIL_HOST`, `DJANGO_EMAIL_PORT`, `DJANGO_EMAIL_HOST_USER`, `DJANGO_EMAIL_HOST_PASSWORD`). Sem `DJANGO_EMAIL_HOST`, o e-mail só aparece no terminal.
   - **Telegram**: `TELEGRAM_BOT_TOKEN` (crie o bot no `@BotFather`) e `TELEGRAM_CHAT_ID`.
3. Reinicie o servidor e o worker.

A tela **Configurações** mostra qual canal está configurado. Um canal com erro não impede o outro, e a checagem do monitor nunca falha por causa do aviso.

Para conferir o envio, rode:

```powershell
.\.venv\Scripts\python.exe manage.py avisos_teste
```

O comando mostra o servidor usado e envia uma mensagem de teste. Sem `DJANGO_EMAIL_HOST` configurado, a mensagem só aparece no terminal.

**Exemplo com Resend** (serviço de e-mail, plano gratuito):

1. Crie a conta em <https://resend.com> e gere uma chave em **API Keys**.
2. Coloque no `.env`:

```
DJANGO_EMAIL_HOST=smtp.resend.com
DJANGO_EMAIL_PORT=587
DJANGO_EMAIL_HOST_USER=resend
DJANGO_EMAIL_HOST_PASSWORD=re_sua_chave
DJANGO_DEFAULT_FROM_EMAIL=Green Signal <onboarding@resend.dev>
ALERT_EMAIL_TO=o e-mail da sua conta Resend
```

3. Rode `manage.py avisos_teste`.

Com domínio próprio, troque `onboarding@resend.dev` pelo endereço do seu domínio verificado e envie para qualquer pessoa. Sem domínio verificado, o Resend só entrega no e-mail dono da conta.

---

## Configuração por variáveis de ambiente

O projeto lê o arquivo `.env` da raiz (veja `.env.example`). As variáveis principais:

| Variável | Para que serve |
| --- | --- |
| `DJANGO_DEBUG` | `1` no seu computador, `0` em produção |
| `DJANGO_SECRET_KEY` | Chave do Django. Obrigatória quando `DJANGO_DEBUG=0` |
| `DJANGO_ALLOWED_HOSTS` | Domínios aceitos, separados por vírgula |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | Endereço completo do site em HTTPS |
| `DJANGO_SECURE_SSL_REDIRECT` e `DJANGO_SECURE_COOKIES` | Ligue só quando o site estiver em HTTPS |
| `DJANGO_DB_PATH` | Caminho do banco. Vazio usa `db.sqlite3` |
| `ALERT_EMAIL_TO`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | Canais de aviso |

---

## Publicar em produção

```bash
# 1. Configuração
#    No painel do servidor defina DJANGO_DEBUG=0, DJANGO_SECRET_KEY e
#    DJANGO_ALLOWED_HOSTS. O arquivo .env também serve.

# 2. Dependências e banco
pip install -r requirements.txt
python manage.py migrate

# 3. Arquivos estáticos (CSS e JS)
python manage.py collectstatic --noinput

# 4. Servidor web
python manage.py createsuperuser   # ou use o usuário já criado
gunicorn config.wsgi:application --bind 0.0.0.0:8000

# 5. Worker de checagens (outro processo)
python manage.py run_monitor_worker
```

Fora do `DEBUG`, os arquivos estáticos são servidos pelo **Whitenoise**, então não precisa de nginx só para o CSS.

---

## Testes automatizados

```powershell
cd D:\green-signal-monitor
.\.venv\Scripts\python.exe manage.py test
```

Os testes cobrem as checagens HTTP, o ciclo de incidentes, as ações do painel (pausar, retomar, verificar, excluir), a busca, o período do gráfico, o CSV e o envio de avisos.
