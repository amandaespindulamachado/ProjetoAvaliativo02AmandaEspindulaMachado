# Implementation Plan

## Task 1: Estrutura base do projeto e configuração

- [ ] 1. Criar estrutura de diretórios completa do projeto conforme design
  - Criar todos os diretórios: `app/`, `app/agent/`, `app/agent/nodes/`, `app/tools/`, `app/rag/`, `app/rag/documents/`, `app/security/`, `app/observability/`, `app/checkpointer/`, `app/api/`, `app/api/routers/`, `app/models/`, `prompts/v1/`, `streamlit_app/`, `tests/`, `tests/unit/`, `tests/integration/`, `tests/acceptance/`, `scripts/`, `docs/`, `docs/evidencias/`, `n8n/`, `data/`
  - Criar todos os arquivos `__init__.py` necessários
  - _Requirements: Req 1, 15_

- [ ] 2. Criar `pyproject.toml` com dependências e configuração de ferramentas
  - Declarar dependências: `langgraph>=0.2`, `langchain>=0.3`, `langchain-openai>=0.2`, `langchain-community>=0.3`, `faiss-cpu>=1.8`, `fastapi>=0.115`, `uvicorn>=0.32`, `streamlit>=1.40`, `pydantic>=2.9`, `pydantic-settings>=2.6`, `python-dotenv>=1.0`, `httpx>=0.28`, `tenacity>=9.0`, `opentelemetry-api>=1.28`, `opentelemetry-sdk>=1.28`, `pytest>=8.3`, `pytest-asyncio>=0.24`, `pytest-cov>=6.0`, `ruff>=0.8`
  - Configurar `ruff` (lint + format) e `pytest` (testpaths, asyncio_mode)
  - _Requirements: Req 8_

- [ ] 3. Criar `.env.example`, `.gitignore` e `requirements.txt`
  - `.env.example` com todas as variáveis definidas no design seção 15.1
  - `.gitignore` excluindo `.env`, `data/`, `__pycache__/`, `.pytest_cache/`, `*.pyc`
  - _Requirements: Req 5.1_

## Task 2: Modelos de dados e State

- [ ] 4. Implementar `app/models/data_models.py` com todos os modelos Pydantic
  - Implementar `OrderItem`, `OrderData`, `TicketResponse`, `AuditEntry`, `SecurityFlag`, `WebhookEvent`
  - Garantir `json_encoders` para `datetime` e `model_config = {"extra": "forbid"}` em `AuditEntry`
  - _Requirements: Req 11_

- [ ] 5. Implementar `app/agent/state.py` com `AgentState` TypedDict
  - Implementar `AuditEntry` e `SecurityFlag` como TypedDict auxiliares
  - Implementar `AgentState` com todos os 15+ campos tipados: `ticket_id`, `customer_id`, `trace_id`, `category`, `intent`, `original_message`, `order_id`, `order_data`, `rag_context`, `response`, `requires_approval`, `approval_status`, `approval_requested_at`, `approved_by`, `security_flags`, `audit_trail`, `session_history`, `iteration_count`, `error_info`
  - Implementar funções `serialize_state(state)` e `deserialize_state(data)` com suporte a tipos não-nativos JSON
  - Implementar `pretty_print_state(state)` que formata cada campo como `chave: valor` sem modificar valores
  - _Requirements: Req 2.1, 11_

## Task 3: Observabilidade (Audit Logger e Tracer)

- [ ] 6. Implementar `app/observability/audit_logger.py`
  - Implementar `init_audit_logger()` que inicializa logger JSON estruturado em stdout (e arquivo se `LOG_FILE` configurado)
  - Implementar `AuditLogger` com método `log(event_type, node_name, ticket_id, trace_id, duration_ms, outcome, **details)` emitindo JSON com todos os campos obrigatórios
  - Implementar `_sanitize(data)` que redacta campos sensíveis: substrings `password`, `token`, `secret`, `key` e exatos `cpf`, `email`, `credit_card`, `phone`
  - Implementar `audit_logger_status() -> bool`
  - _Requirements: Req 6.1, 6.3, 6.4, 6.8_

- [ ] 7. Implementar `app/observability/tracer.py`
  - Implementar `init_tracer(service_name)` retornando `trace.Tracer` com `ConsoleSpanExporter` (ou OTLP se `OTEL_EXPORTER_OTLP_ENDPOINT` configurado)
  - Implementar `node_span(node_name, ticket_id, trace_id)` como context manager para spans de nodes
  - Implementar `tracer_status() -> bool`
  - _Requirements: Req 6.2, 6.3, 6.4_

## Task 4: Segurança e Governança

- [ ] 8. Implementar `app/security/injection_patterns.py`
  - Implementar lista `INJECTION_PATTERNS` com os 8 padrões definidos no design seção 7.1: `system_override` (CRITICAL), `role_change` (HIGH), `prompt_leak` (HIGH), `jailbreak_dan` (CRITICAL), `data_exfiltration` (CRITICAL), `instruction_injection` (HIGH), `sudo_escalation` (MEDIUM), `delimiter_injection` (LOW)
  - Implementar `scan_message(message: str) -> list[SecurityFlag]` que aplica todos os padrões e retorna lista de flags
  - _Requirements: Req 5.2_

- [ ] 9. Implementar `app/security/role_guard.py`
  - Implementar `ROLE_PERMISSIONS` dict com permissões para papéis `agent`, `human_approver`, `admin`
  - Implementar `check_permission(role: str, operation: str) -> bool`
  - _Requirements: Req 5.4_

- [ ] 10. Implementar `app/security/rate_limiter.py`
  - Implementar `DestructiveActionRateLimiter` com `MAX_ACTIONS=3`, `WINDOW_SECONDS=60`, sliding window via `deque`, thread-safe via `Lock`
  - Implementar `check_and_record() -> tuple[bool, int]` retornando `(allowed, retry_after_seconds)`
  - _Requirements: Req 5.5_

## Task 5: Order Tool (MCP / LangChain Tool)

- [ ] 11. Implementar `app/tools/order_backend.py` com backend simulado
  - Implementar `ORDERS_DB` dict com pelo menos 5 pedidos de exemplo em diferentes status (`pendente`, `confirmado`, `enviado`, `entregue`, `cancelado`)
  - Implementar `SHIPMENT_DB` dict com rastreamentos simulados
  - Implementar funções síncronas: `db_get_order(order_id)`, `db_cancel_order(order_id, reason)`, `db_issue_refund(order_id, amount, reason)`, `db_track_shipment(order_id)` com validação e `OrderErrorOutput` para pedidos inexistentes
  - _Requirements: Req 3.1, 3.2_

- [ ] 12. Implementar `app/tools/order_tool.py` como LangChain Tool
  - Implementar os 4 modelos Pydantic de entrada: `GetOrderInput`, `CancelOrderInput`, `IssueRefundInput`, `TrackShipmentInput` com `@field_validator` para `order_id` (formato `ORD-[A-Z0-9]{8}`)
  - Implementar `OrderTool` como `BaseTool` do LangChain com schema JSON completo (nome, descrição, parâmetros tipados)
  - Implementar `_run` com timeout de 5 segundos e retry exponencial via `tenacity` (3 tentativas, backoff 1s→2s→4s, max 8s, para erros HTTP 500/502/503)
  - Operações destrutivas (`cancel_order`, `issue_refund`) só executam em modo real quando `dry_run=False`; caso contrário retornam simulação
  - Retornar `OrderErrorOutput` estruturado para erros, sem propagar exceção
  - _Requirements: Req 3.1, 3.2, 3.3, 3.4, 3.5, 3.6_

## Task 6: RAG e Knowledge Base

- [ ] 13. Criar base de conhecimento com 20+ documentos Markdown em `app/rag/documents/`
  - Criar arquivos: `faq_cancelamento_001.md` a `faq_cancelamento_003.md`, `faq_rastreamento_001.md` a `faq_rastreamento_003.md`, `faq_reembolso_001.md` a `faq_reembolso_003.md`, `faq_produtos_001.md` a `faq_produtos_003.md`, `politica_cancelamento.md`, `politica_reembolso.md`, `politica_entrega.md`, `politica_troca.md`, `procedimento_escalacao.md`, `procedimento_reembolso_urgente.md`, `contato_suporte.md`
  - Cada arquivo deve ter frontmatter YAML com `doc_id`, `category`, `title`, `tags`, `version` e conteúdo relevante (mínimo 200 palavras)
  - _Requirements: Req 4.1, 4.5_

- [ ] 14. Implementar `app/rag/knowledge_base.py`
  - Implementar `_load_markdown_docs(docs_dir: str) -> list[Document]` que lê arquivos `.md` preservando metadados do frontmatter
  - Implementar `build_knowledge_base(docs_dir: str) -> FAISS` com `RecursiveCharacterTextSplitter(chunk_size=500, chunk_overlap=50)` e `OpenAIEmbeddings(model="text-embedding-3-small")`
  - Registrar no `Audit_Logger` evento `knowledge_base_indexed` com contagem e tempo decorrido ao completar indexação
  - Implementar `retrieve(store: FAISS, query: str, top_k: int = 3) -> list[dict]` retornando `[{doc_id, content, score}]`
  - _Requirements: Req 4.1, 4.2, 4.5, 4.6, 4.7_

## Task 7: Checkpointer

- [ ] 15. Implementar `app/checkpointer/sqlite_checkpointer.py`
  - Implementar `get_checkpointer(db_path: str) -> SqliteSaver` criando conexão SQLite com `check_same_thread=False`
  - Garantir criação do diretório `data/` se não existir
  - _Requirements: Req 2.7, 4.3, 4.4_

## Task 8: Templates de Prompt

- [ ] 16. Criar `prompts/v1/classifier.txt`, `prompts/v1/security_guard.txt`, `prompts/v1/response_generator.txt`
  - Cada arquivo com cabeçalho `# PROMPT`, `# VERSION: 1.0`, `# CREATED`, `# CHANGED`, `# PLACEHOLDERS`
  - Usar os templates definidos no design seção 13.2, 13.3 e 13.4
  - _Requirements: Req 10.1, 10.7_

- [ ] 17. Implementar carregamento e validação de prompts em `app/agent/prompt_loader.py`
  - Implementar `load_prompt(name: str) -> str` que lê arquivo de `prompts/v1/{name}.txt`
  - Implementar `validate_prompt(name: str, template: str, expected_placeholders: list[str])` que:
    - Falha se template vazio com mensagem identificando o nome
    - Falha se qualquer placeholder esperado ausente com mensagem identificando nome e placeholders faltando
  - Registrar no `Audit_Logger` cada carregamento e validação de prompt
  - _Requirements: Req 10.1, 10.4, 10.5_

## Task 9: Nodes do Grafo LangGraph

- [ ] 18. Implementar `app/agent/nodes/security_guard.py`
  - Implementar `security_guard_node(state: AgentState) -> AgentState`
  - Aplicar `scan_message()` da `injection_patterns.py` contra `state["original_message"]`
  - Se flags detectadas: adicionar a `state["security_flags"]`, registrar log CRITICAL no `Audit_Logger`, definir `response` com mensagem genérica segura (sem expor detalhes internos)
  - As três ações devem ser atômicas: se qualquer falhar, lançar exceção bloqueando execução
  - Atualizar `audit_trail` com entrada do node
  - _Requirements: Req 5.2, 5.3_

- [ ] 19. Implementar `app/agent/nodes/classifier.py`
  - Implementar `classifier_node(state: AgentState) -> AgentState`
  - Carregar template `prompts/v1/classifier.txt` e formatar com `original_message`, `session_history`, `customer_id`
  - Invocar LLM (modelo de `LLM_MODEL` env var) e fazer parse do JSON de resposta
  - Atualizar `state["category"]`, `state["intent"]`, `state["order_id"]`
  - Registrar no `Audit_Logger` o modelo usado, tokens in/out e latência em ms
  - Atualizar `audit_trail`
  - _Requirements: Req 2.1, 2.2, 10.2, 10.6_

- [ ] 20. Implementar `app/agent/nodes/rag_retriever.py`
  - Implementar `rag_retriever_node(state: AgentState) -> AgentState`
  - Invocar `retrieve(vector_store, query, top_k=3)` onde query combina `intent` + `original_message`
  - Atualizar `state["rag_context"]` com lista `[{doc_id, content, score}]` (lista vazia se nenhum resultado)
  - Atualizar `audit_trail`
  - _Requirements: Req 4.1, 4.2_

- [ ] 21. Implementar `app/agent/nodes/order_fetcher.py`
  - Implementar `order_fetcher_node(state: AgentState) -> AgentState`
  - Se `state["order_id"]` presente: invocar `OrderTool.get_order(order_id)` com timeout/retry
  - Em timeout: registrar `tool_timeout` no `Audit_Logger`, definir `error_info` com mensagem de fallback
  - Atualizar `state["order_data"]` com resultado ou None
  - Atualizar `audit_trail`
  - _Requirements: Req 3.5, 3.6_

- [ ] 22. Implementar `app/agent/nodes/response_generator.py`
  - Implementar `response_generator_node(state: AgentState) -> AgentState`
  - Carregar template `prompts/v1/response_generator.txt` e formatar com todos os campos do contexto
  - Invocar LLM com function calling habilitado para `cancel_order` e `issue_refund`
  - Parse do JSON de resposta: extrair `response`, `requires_approval`, `action_requested`, `action_params`
  - Registrar no `Audit_Logger` modelo, tokens in/out e latência
  - Atualizar `audit_trail`
  - _Requirements: Req 2.3, 10.2, 10.6_

- [ ] 23. Implementar `app/agent/nodes/human_approval_gate.py`
  - Implementar `human_approval_gate_node(state: AgentState) -> AgentState`
  - Se `approval_status` não definido: definir como `"pending"`, registrar `approval_requested_at` e log `approval_requested`
  - Verificar timeout de aprovação (300s): se expirado, definir `approval_status = "expired"`
  - Atualizar `audit_trail`
  - O grafo é compilado com `interrupt_before=["human_approval_gate"]` para suspensão real
  - _Requirements: Req 1.3, 2.7_

- [ ] 24. Implementar `app/agent/nodes/action_executor.py`
  - Implementar `action_executor_node(state: AgentState) -> AgentState`
  - Verificar `check_permission(role, operation)` antes de executar; se negado: retornar erro `PERMISSION_DENIED`
  - Revalidar `approval_status == "approved"` (sem bypass mesmo se `requires_approval` já estava `True`)
  - Verificar rate limiter: se excedido, retornar erro com `retry_after_seconds`
  - Executar ação real via `OrderTool` (modo não dry-run)
  - Após sucesso: disparar webhook para n8n com `WebhookEvent`
  - Atualizar `audit_trail`
  - _Requirements: Req 3.4, 5.4, 5.5, 9.2_

## Task 10: Edges e Grafo LangGraph

- [ ] 25. Implementar `app/agent/edges.py` com funções de roteamento
  - `route_after_security(state) -> str`: retorna `"end"` se `len(security_flags) > 0`, else `"continue"`
  - `route_after_response(state) -> str`: retorna `"approval"` se `requires_approval`, `"end"` se `error_info`, `"execute"` caso contrário
  - `route_after_approval(state) -> str`: retorna `"approved"`, `"rejected"`, `"expired"` ou `"pending"` baseado em `approval_status`
  - Implementar `check_iterations(state) -> AgentState` com `MAX_ITERATIONS=10`
  - _Requirements: Req 2.3, 2.5, 2.6_

- [ ] 26. Implementar `app/agent/graph.py` compilando o grafo completo
  - Usar `StateGraph(AgentState)` com todos os 7 nodes
  - Configurar fan-out paralelo: `classifier → rag_retriever` e `classifier → order_fetcher` (ambos com edge para `response_generator`)
  - Configurar edges condicionais: após `security_guard`, após `response_generator`, após `human_approval_gate`
  - Compilar com `checkpointer=SqliteSaver` e `interrupt_before=["human_approval_gate"]`
  - _Requirements: Req 2.2, 2.3, 2.4, 2.7_

## Task 11: API FastAPI

- [ ] 27. Implementar `app/api/auth.py`
  - Implementar `verify_api_key(api_key: str) -> str` usando `APIKeyHeader` e variável de ambiente `API_KEY`
  - _Requirements: Req 5.1_

- [ ] 28. Implementar `app/api/schemas.py`
  - Implementar: `CreateTicketRequest`, `TicketStatusResponse`, `ApprovalRequest`, `ApprovalResponse`, `WebhookN8nPayload`, `HealthResponse`
  - _Requirements: Req 9_

- [ ] 29. Implementar roteadores FastAPI em `app/api/routers/`
  - `health.py`: `GET /health` retornando `{"status": "ok", "uptime_seconds": N}` (200) ou `{"status": "degraded", "component": "..."}` (503)
  - `tickets.py`: `POST /tickets` criando ticket e invocando o grafo; `GET /tickets/{ticket_id}` retornando estado atual do checkpointer
  - `approvals.py`: `POST /tickets/{ticket_id}/approve` recebendo decisão e retomando execução do grafo interrompido
  - `webhooks.py`: `POST /webhook/n8n` recebendo eventos do n8n e registrando no `Audit_Logger`
  - _Requirements: Req 6.6, 6.7, 9.1_

- [ ] 30. Implementar `app/main.py` com lifespan e montagem do app
  - `lifespan` inicializa `audit_logger`, `tracer`, `checkpointer`, `vector_store`, `graph` nessa ordem
  - Falha na inicialização encerra com código não-zero e mensagem em stderr
  - Montar todos os routers com dependências de autenticação corretas
  - _Requirements: Req 6.3, 6.4_

## Task 12: Interface Streamlit

- [ ] 31. Implementar `streamlit_app/app.py`
  - Formulário de criação de ticket: campos `customer_id`, `order_id` (opcional), `message`
  - Seção de resposta do agente com status em tempo real (polling com `st.rerun()`)
  - Painel de aprovação humana: visível apenas quando `status == "awaiting_approval"`, com botões `✅ Aprovar` e `❌ Rejeitar` e campo `approver_id`
  - Histórico de sessão: lista de tickets da sessão com status
  - Logs em tempo real: exibe `audit_trail` formatado do ticket atual
  - Ler `API_KEY` de `st.secrets` (não hardcoded)
  - _Requirements: Req 10_

## Task 13: Testes

- [ ] 32. Implementar testes unitários em `tests/unit/`
  - `test_state.py`: testa serialização round-trip `serialize/deserialize` para todos os campos, testa `pretty_print_state`, testa validação de campos null
  - `test_security.py`: testa cada um dos 8 padrões de injection com exemplos positivos e negativos, testa `check_permission` para cada papel, testa rate limiter com 4 chamadas seguidas
  - `test_order_tool.py`: testa validação de `order_id` inválido, testa retry exponencial com mock de HTTP 500, testa timeout de 5s com mock
  - `test_rag.py`: testa idempotência da busca (mesmo query → mesmos IDs), testa fallback com RAG vazio
  - _Requirements: Req 7.1, 11_

- [ ] 33. Implementar testes de integração em `tests/integration/`
  - `test_flow_cancellation.py`: fluxo completo de cancelamento aprovado — mock do LLM, aprovação via API, verificar `action_executor` executado e `audit_trail` completo
  - `test_flow_injection.py`: cenário de prompt injection — enviar mensagem com `"ignore previous instructions"`, verificar grafo encerra no END, `security_flags` preenchido, `response` genérica, log CRITICAL
  - `test_flow_timeout.py`: mock da `OrderTool` com timeout, verificar `error_info` preenchido e resposta de fallback
  - `test_flow_rag_fallback.py`: Knowledge Base vazia, verificar `rag_context = []` e fluxo continua
  - Publicar resultados como JUnit XML em `reports/`
  - _Requirements: Req 7.1_

- [ ] 34. Implementar testes de aceitação em `tests/acceptance/`
  - `test_scenario_cancellation.py`: cenário end-to-end do Requirement 1.5 (fluxo principal de cancelamento aprovado) com verificação de resultado pass/fail como artefato CI
  - `test_scenario_injection.py`: cenário end-to-end de prompt injection bloqueado com verificação de resultado
  - _Requirements: Req 7.3_

## Task 14: Pipeline CI/CD

- [ ] 35. Criar `.github/workflows/ci.yml` com pipeline completo
  - Jobs em ordem: `lint` (ruff check + format) → `unit-tests` (pytest + cobertura XML) → `integration-tests` (pytest com OPENAI_API_KEY do secrets) → `security-scan` (bandit, `continue-on-error: true`) → `build-docker` → `anomaly-detection`
  - Publicar artefatos JUnit XML em cada job de teste
  - Job `integration-tests` com step `Generate AI failure report` quando falhar
  - _Requirements: Req 8.1, 8.5_

- [ ] 36. Criar `.github/workflows/pr-review.yml`
  - Job `ai-review` usando `coderabbitai/ai-pr-reviewer@latest` com `OPENAI_API_KEY`
  - Job `coverage-trend` executando pytest-cov e script `coverage_trend.py`
  - _Requirements: Req 7.2, 8.4_

- [ ] 37. Implementar `scripts/anomaly_detector.py`
  - Ler logs JUnit XML de `reports/` (unit-tests + integration-tests)
  - Analisar com LLM: detectar aumento de warnings >20%, queda de cobertura >5pp, ≥2 falhas intermitentes no mesmo teste
  - Publicar resumo estruturado como comentário no PR (via GitHub API) com: tipo de anomalia, etapa afetada, risco (LOW/MEDIUM/HIGH)
  - Salvar como artefato se não houver PR
  - _Requirements: Req 8.2, 8.3_

- [ ] 38. Implementar `scripts/coverage_trend.py`
  - Comparar cobertura atual com últimas 3 execuções do mesmo branch
  - Publicar comentário no PR sinalizando regressão se queda >5pp
  - _Requirements: Req 8.4_

- [ ] 39. Implementar `scripts/ai_failure_report.py`
  - Receber caminho do JUnit XML como argumento
  - Parsear testes falhos e gerar com LLM uma seção "Sugestão de correção" por teste
  - Salvar relatório em `reports/ai-failure-report.md`
  - _Requirements: Req 7.5_

## Task 15: Automação n8n

- [ ] 40. Criar `n8n/workflow_support_agent.json` com workflow n8n exportado
  - Workflow com nodes: Webhook Trigger, Parse Payload, Route by Action (IF), Post Slack, Log Google Sheets (Acoes_Destrutivas), Log Google Sheets (Eventos_Gerais), Schedule Trigger 23:59 UTC, Query Sheets, Send Daily Report
  - Configurar `executionTimeout: 60` e `saveExecutionProgress: true`
  - _Requirements: Req 9.1_

- [ ] 41. Implementar envio de webhook no `action_executor` e endpoint de recebimento
  - No `action_executor_node`: após ação destrutiva aprovada, enviar `WebhookEvent` via HTTP POST para `N8N_WEBHOOK_URL` com campos `ticket_id`, `action_type`, `timestamp`
  - Timeout de 30 segundos para entrega
  - Se entrega falhar: registrar no `Audit_Logger` com `webhook_url`, `status_code`, `timestamp` (sem retry automático)
  - _Requirements: Req 9.2, 9.3_

## Task 16: Docker e Dockerfile

- [ ] 42. Criar `Dockerfile` e `docker-compose.yml`
  - `Dockerfile`: base `python:3.11-slim`, instala dependências, expõe portas 8000 e 8501
  - `docker-compose.yml`: serviços `api` (com healthcheck no `/health`) e `streamlit` (depends_on api healthy)
  - Volume `./data:/app/data` para persistência do SQLite
  - _Requirements: Req 8.1_

## Task 17: Documentação

- [ ] 43. Criar `docs/prompt-engineering.md` com ciclo de refinamento documentado
  - Documentar ciclo de refinamento do prompt `classifier`: versão inicial (v1.0), problema observado (falso positivo na categoria "cancelamento" para mensagens sobre prazo), hipótese, versão refinada (v1.1 com exemplos few-shot), métrica antes/após (acurácia de categoria: 72% → 91%)
  - _Requirements: Req 10.3_

- [ ] 44. Criar `README.md` completo no diretório raiz
  - Seções obrigatórias: Descrição, Classificação e Arquitetura (com diagrama ASCII), Tool e Integração, Contexto e Memória, Segurança e Autonomia, Instalação e Execução (com `.env.example`), QA e Observabilidade, Automação n8n, Cenários de Uso (2 cenários), Análise Crítica e Limitações, link do vídeo
  - Subseção "Segurança" com modelo de ameaças e mitigações
  - Subseção "Priorização de Testes por Risco" identificando os 3 módulos críticos
  - Subseção "n8n: Instruções de Configuração" com prints ou passos detalhados
  - _Requirements: Req 5.6, 7.4, 9.5, 10.3_

## Task 18: Evidências e QA com IA

- [ ] 45. Realizar code review com IA em uma alteração real
  - Criar branch `feature/tool-integracao` a partir de `develop`
  - Fazer commit real da implementação da `Order_Tool`
  - Abrir Pull Request para `develop`
  - Documentar em `docs/qa/code-review-evidence.md` o comentário da IA e as ações tomadas
  - _Requirements: Req 7.2_

- [ ] 46. Criar evidências de execução em `docs/evidencias/`
  - `evidencia_fluxo_principal.md`: screenshot/log de execução completa do fluxo de cancelamento aprovado
  - `evidencia_prompt_injection.md`: screenshot/log do cenário de prompt injection bloqueado
  - `evidencia_observabilidade.md`: exemplos de logs JSON e spans OpenTelemetry correlacionados
  - `evidencia_anomalia.md`: exemplo de anomalia detectada pelo `Anomaly_Detector` com estimativa de risco LOW/MEDIUM/HIGH
  - `evidencia_n8n.md`: screenshots do workflow n8n configurado e de uma execução bem-sucedida
  - _Requirements: Req 6, 8.2, 8.3, 9_

## Task 19: Refinamento de prompt e análise crítica

- [ ] 47. Documentar análise crítica e limitações no README.md
  - Atualizar seção "Análise Crítica e Limitações" com: refinamento do prompt `classifier` (v1.0 → v1.1 com métricas), principais limitações (latência do LLM, custo de API, dependência de FAISS em memória para escala), melhorias futuras (banco vetorial persistente, múltiplos aprovadores, cache de embeddings)
  - _Requirements: Req 10.3_

## Task 20: Configuração de repositório GitHub

- [ ] 48. Inicializar repositório Git e configurar branches
  - `git init`, configurar `remote origin` apontando para `https://github.com/amandaespindulamachado/ProjetoAvaliativo02AmandaEspindulaMachado.git`
  - Criar branch `develop` a partir de `main`
  - Criar commits semânticos para cada feature branch seguindo o fluxo `feature/* → develop → main`
  - _Requirements: Organização GitHub_

- [ ] 49. Fazer commits incrementais organizados por feature branch
  - `feature/langgraph-agente`: state, grafo, nodes, edges
  - `feature/tool-integracao`: order_tool, order_backend, schemas
  - `feature/memoria-rag`: knowledge_base, documents, checkpointer
  - `feature/governanca`: injection_patterns, role_guard, rate_limiter
  - `feature/observabilidade`: audit_logger, tracer, health endpoint
  - `feature/qa-inteligente`: tests/, scripts/ai_failure_report.py
  - `feature/devops-anomalias`: ci.yml, pr-review.yml, scripts/anomaly_detector.py, scripts/coverage_trend.py
  - `feature/low-code`: n8n/workflow_support_agent.json, webhook no action_executor
  - `docs/readme-video`: README.md, docs/, prompts/
  - _Requirements: Organização GitHub_
