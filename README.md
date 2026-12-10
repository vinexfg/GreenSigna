# Green Signal (`green-signal-monitor`)

Monitor de disponibilidade e latência de sites e APIs desenvolvido com **Python**, **Django**, **SQLite** e **templates do Django**, com painel responsivo em português do Brasil protegido por login.

## Recursos do MVP

- **Cadastro de monitores**: nome, URL, intervalo de checagem, tempo limite (timeout), código HTTP esperado, limite de lentidão (ms) e validação opcional de campo JSON (ex.: `status = ok`).
- **Ações rápidas**: pausar, retomar, verificar agora (enfileirado para o worker), editar e excluir.
- **Worker em processo separado**: comando `run_monitor_worker` que executa checagens automáticas e manuais com trava atômica no banco para evitar execuções simultâneas do mesmo monitor.
- **Status e incidentes**: estados *Aguardando primeira checagem*, *Operacional*, *Lento*, *Indisponível* e *Pausado*. Na 1ª falha, o resultado aparece no painel; na 2ª falha consecutiva, um único incidente é aberto; na primeira resposta válida, o incidente é encerrado com duração registrada (marcando *Lento* se ultrapassar o limite de latência).
- **Dashboard e histórico**: visão geral com KPIs, incidentes abertos, tela de detalhes com gráfico de latência em SVG, histórico de checagens e histórico de incidentes.
- **Demo local sem dependências externas**: serviço HTTP local com modos `normal`, `lento` e `indisponivel` (HTTP 503).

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

---

## Testes automatizados

```powershell
cd D:\green-signal-monitor
.\.venv\Scripts\python.exe manage.py test
```
