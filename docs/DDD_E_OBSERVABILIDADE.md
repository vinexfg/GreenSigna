# Mapeamento do Green Signal: DDD e Observabilidade

Este documento conecta a arquitetura atual do **Green Signal** (`green-signal-monitor`) aos conceitos de **Domain-Driven Design (DDD)** (*Learning Domain-Driven Design* — O'Reilly) e **Engenharia de Observabilidade** (*Observability Engineering* — O'Reilly), servindo como guia de estudo e evolução do projeto.

---

## 1. Domain-Driven Design (DDD) aplicado ao Green Signal

### 1.1 Linguagem Ubíqua (Ubiquitous Language)
Os termos do domínio aparecem diretamente no código, nas telas e nos testes:

| Termo de Negócio | Representação no Código |
| :--- | :--- |
| **Monitor** | Modelo `Monitor` em `monitors/models.py` |
| **Checagem** (automática ou manual) | Modelo `CheckResult` e função `execute_monitor_check` |
| **Incidente** (aberto / encerrado) | Modelo `Incident` (`ended_at` nulo = aberto) |
| **Estados de Saúde** | `Monitor.Status`: `PENDING`, `OPERATIONAL`, `SLOW`, `DOWN`, `PAUSED` |
| **Limite de Lentidão** | Campo `latency_threshold_ms` |
| **Falhas Consecutivas** | Campo `consecutive_failures` (regra de 2 falhas para abrir incidente) |

### 1.2 Subdomínios e Bounded Contexts

1. **Core Domain — Monitoramento e Gestão de Incidentes**
   - Onde está o valor principal do negócio: avaliar saúde de endpoints, aplicar tolerância a falha única, abrir/encerrar incidentes sem duplicidade e classificar latência (`OPERATIONAL` vs `SLOW`).
   - Arquivos: `monitors/models.py`, `monitors/services.py`.

2. **Supporting Subdomain — Execução Assíncrona (Worker)**
   - Responsável por agendar e disparar checagens em processo isolado, respeitando intervalos e fila manual sem concorrência duplicada.
   - Arquivo: `monitors/management/commands/run_monitor_worker.py`.

3. **Supporting Subdomain — Painel Web e Autenticação**
   - Interface de operação e visualização em português do Brasil.
   - Arquivos: `monitors/views.py`, `monitors/forms.py`, `monitors/templates/monitors/`.

4. **Generic / Test Support — Serviço de Demo Local**
   - Simulador HTTP (`normal`, `lento`, `indisponivel`) para validar o domínio sem dependências externas.
   - Arquivos: `demo_service.py`, `monitors/management/commands/run_demo_service.py`.

### 1.3 Blocos Táticos (Tactical Patterns)

- **Aggregate Root (`Monitor`)**:
  - Centraliza as invariantes do monitoramento: um monitor pausado (`is_paused=True`) não pode ser checado; duas checagens não podem rodar simultaneamente (`is_checking` via `claim_monitor_for_check`); um incidente só abre na 2ª falha consecutiva e nunca é duplicado enquanto houver outro aberto.
- **Entities (`CheckResult`, `Incident`)**:
  - Possuem identidade própria e ciclo de vida ligado ao `Monitor` (`related_name='checks'` e `related_name='incidents'`).
- **Value Object (`HttpCheckOutcome`)**:
  - Definido como `@dataclass` em `monitors/services.py`, representa o resultado imutável de uma sondagem HTTP (`success`, `status_code`, `response_time_ms`, `failure_reason`, `is_slow`) antes de ser persistido.
- **Domain Services (`monitors/services.py`)**:
  - `perform_http_check(monitor)`: executa a requisição e valida código HTTP + campo JSON (`extract_json_value`, `compare_json_value`).
  - `execute_monitor_check(monitor_id)`: orquestra a transação atômica que grava `CheckResult`, atualiza `Monitor` e abre/fecha `Incident`.
  - `pause_monitor`, `resume_monitor`, `request_manual_check`: comandos explícitos de transição de estado.

### 1.4 Próximos passos para aprofundar DDD no projeto
- Extrair um módulo `monitors/domain/` separando regras puras de negócio (máquina de estados de incidente e validação JSON) da camada de persistência Django ORM e do cliente `requests` (Arquitetura Hexagonal / Ports & Adapters).
- Publicar **Domain Events** explícitos (ex.: `IncidentOpened`, `IncidentResolved`, `MonitorBecameSlow`) para alimentar notificações por e-mail na versão 2 sem acoplar `services.py` ao envio de mensagens.

---

## 2. Engenharia de Observabilidade aplicada ao Green Signal

### 2.1 SLIs, SLOs e Sinais de Saúde
No modelo atual, cada monitor já define seus próprios **SLIs (Service Level Indicators)** e **SLOs (Service Level Objectives)**:
- **Disponibilidade / Corretude (SLI)**: `expected_status_code` + validação opcional de payload (`json_field_path` / `json_expected_value`).
- **Latência (SLI/SLO)**: `response_time_ms` comparado contra `latency_threshold_ms` (classificando como `SLOW` quando ultrapassa o limiar).
- **Timeout como limite de erro**: `timeout_seconds` evita que requisições presas degradem o worker.

### 2.2 Eventos Estruturados (Wide Events) vs. Métricas Agregadas
- O livro *Observability Engineering* destaca que eventos ricos e estruturados permitem investigar o "porquê" de uma falha, não apenas "o quê" caiu.
- No Green Signal, cada `CheckResult` já armazena contexto estruturado: `checked_at`, `monitor`, `success`, `status_code`, `response_time_ms`, `is_slow`, `is_manual` e `failure_reason`.
- **Evolução recomendada**:
  - Emitir logs estruturados em JSON no `run_monitor_worker` com campos de alta cardinalidade (`monitor_id`, `url`, `status_code`, `response_time_ms`, `is_manual`, `incident_id`).
  - Incluir um `check_id` / `correlation_id` na requisição HTTP (header `X-Request-ID`) para correlacionar falhas no Green Signal com logs do serviço monitorado (como o ERP de oficina).

### 2.3 Redução de Ruído e Alertas Acionáveis
- A regra de exigir **2 falhas consecutivas** para abrir um `Incident` é uma prática direta de redução de ruído (*alert fatigue*): evita abrir incidentes por oscilações pontuais de rede, mantendo a transparência ao exibir a 1ª falha no painel.
- O registro automático de `started_at`, `ended_at` e `duration_seconds` no `Incident` fornece a base para calcular **MTTR (Mean Time to Recovery)** e disponibilidade histórica.

### 2.4 Próximos passos para evoluir Observabilidade
- **Instrumentação com OpenTelemetry**: exportar traces e métricas do próprio worker (`run_monitor_worker`) e das views Django.
- **Percentis de latência (p50, p95, p99)**: complementar o gráfico atual de barras por checagem na tela `monitor_detail.html` com cálculo de percentis e taxa de erro em janelas móveis.
- **Healthcheck próprio do Green Signal**: expor um endpoint `/health` para que o próprio monitor possa ser observado externamente.
