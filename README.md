# Lab 01 — Esteira Observável em Docker (Aulas 01 a 03)

Neste laboratório você vai subir uma stack completa de observabilidade usando **apenas Docker**, sem instalar Python, bibliotecas ou bancos de dados na sua máquina.

O objetivo é enxergar na prática como os conceitos das **Aulas 01, 02 e 03** se conectam ponta a ponta:
- **Aula 01:** 3 pilares, correlação por `trace_id`, baixa cardinalidade em métricas e invariante de segurança (`100%` de cobertura de *gate* em produção).
- **Aula 02:** **OpenTelemetry (OTel)** SDK com `shutdown()` em container efêmero e **OTel Collector** aplicando `memory_limiter`, `attributes/scrub` (`delete` em segredos e `hash` em e-mail para **LGPD**) e `batch`.
- **Aula 03:** **Prometheus** raspando o endpoint `:8889` (*pull*), tipos de métrica (`Counter`, `Gauge`, `Histogram`), consultas **PromQL**, painel **Grafana** com **Exemplars** e alertas de operação e compliance.

---

## Pré-requisito único

- **Docker** com **Docker Compose** (`docker compose version`).

---

## Passo 1 — Subir a infraestrutura de observabilidade

Abra o terminal nesta pasta (`lab_01_esteira_observavel/`) e execute:

```bash
docker compose up -d
```

Verifique se os serviços estão de pé:
- **Grafana:** `http://localhost:3000` (login automático habilitado)
- **Prometheus:** `http://localhost:9090`
- **Métricas expostas pelo OTel Collector:** `http://localhost:8889/metrics`

---

## Passo 2 — Executar a esteira efêmera (`pipeline-sim`)

O serviço `pipeline-sim` simula um runner de **CI/CD** descartável que abre os spans `pipeline.run` → `sast-scan` → `sca-scan` → `deploy-prod`, registra métricas, chama `shutdown()` e encerra o container.

1. **Rode 2 execuções normais (`ok`):**
   ```bash
   docker compose run --rm pipeline-sim
   docker compose run --rm pipeline-sim
   ```
   *(Anote o `trace_id` impresso no terminal.)*

2. **Simule uma falha no gate SCA (`fail`):**
   ```bash
   docker compose run --rm -e SIMULATE=fail pipeline-sim
   ```

3. **Simule um deploy em produção pulando os gates (`bypass`):**
   ```bash
   docker compose run --rm -e SIMULATE=bypass pipeline-sim
   ```

---

## Passo 3 — Validar OpenTelemetry e Sanitização (Aula 02)

1. Acesse o Grafana em `http://localhost:3000`.
2. No menu lateral, clique em **Explore** e selecione a fonte **Tempo**.
3. Para encontrar a execução com falha:
   - Na aba **TraceQL**, digite `{ status = error }` e clique em **Run query** (ou cole o `trace_id` impresso no terminal), **ou**
   - Na aba **Search**, selecione `Service Name: ci-pipeline`, clique em **Run query** e abra o trace com status `error`.
4. Confira:
   - A árvore completa pai-filho (`pipeline.run` → `sast-scan` → `sca-scan` com status `ERROR` e evento `gate.failed`).
   - Nos atributos do span raiz (`pipeline.run`):
     - `ci.token` **não existe** (foi removido pelo `action: delete` no `otel-collector` — compare com a linha `root_span.set_attribute("ci.token", ...)` em `pipeline_sim/simulate_pipeline.py`).
     - `user.email` aparece como um **código embaralhado** (pseudonimizado pelo `action: hash`).

---

## Passo 4 — Validar Prometheus, PromQL, Exemplars e Alertas (Aulas 01 e 03)

1. Abra `http://localhost:8889/metrics` no navegador ou consulte no **Prometheus** (`http://localhost:9090`, na tela inicial **Query** — alterne entre as abas **Table** para valor atual nos últimos 5 min e **Graph** para histórico no tempo):
   - `pipeline_runs_total`
   - `sum(pipeline_runs_total{status="failed"}) / sum(pipeline_runs_total)`
   - `histogram_quantile(0.95, sum(rate(pipeline_duration_seconds_bucket[5m])) by (le))`
   - `sum(gate_findings) by (gate, severity)`
2. No **Prometheus**, acesse **Alerts** no menu superior *(observação: a interface web do Prometheus é somente leitura; regras são definidas no arquivo `config/alert.rules.yaml`)* e observe:
   - `AltaTaxaDeFalhaPipeline` (alerta operacional com `for: 1m`).
   - `DeploySemCoberturaDeGate` em estado **Firing** imediato (`for: 0m`) após a execução `bypass` — detectando violação de compliance em produção.
3. No **Grafana**, abra **Dashboards → Saude da Esteira (Lab 01)** (confira no canto superior direito se a janela está em `Last 15 minutes` ou amplie se o teste começou há mais tempo):
   - No gráfico **Duracao da Esteira p95 (com Exemplars)**, passe o mouse sobre os marcadores em estrela/diamante e clique no botão **`Query with Tempo`** dentro do card para abrir o trace correspondente.

---

## Passo 5 — Encerrar e limpar os containers

```bash
docker compose down -v
```
