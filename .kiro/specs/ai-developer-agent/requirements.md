# Requirements Document

## Introduction

Este projeto implementa um **Agente de Suporte Técnico Inteligente para E-commerce** — uma aplicação multi-agente baseada em LangGraph que atende, classifica e resolve chamados de suporte de clientes de uma loja virtual. O agente consulta histórico de pedidos via API, acessa base de conhecimento (RAG), executa ações como cancelamentos e reembolsos com aprovação humana obrigatória, detecta entradas adversariais (prompt injection, fraude) e é inteiramente observável por logs estruturados e traces. O sistema integra pipeline CI/CD inteligente, automação no-code via n8n/Zapier e revisão de código assistida por IA.

**Domínio de Negócio:** Suporte ao cliente de e-commerce  
**Formato de entrega:** API local (FastAPI) + interface Streamlit  
**Dois cenários cobertos:**
- **Fluxo principal:** Cliente solicita cancelamento de pedido → agente classifica, verifica pedido, solicita aprovação humana, executa ação, responde ao cliente
- **Cenário de risco/falha:** Entrada com prompt injection detectada → agente bloqueia execução, registra evento de segurança, retorna resposta segura

---

## Glossary

- **Support_Agent**: O sistema de agente de IA principal que orquestra todo o fluxo de suporte
- **Classifier_Node**: Node do LangGraph responsável por classificar o tipo e urgência do ticket
- **Order_Tool**: Ferramenta que consulta e manipula pedidos via API REST do e-commerce
- **Knowledge_Base**: Base de dados vetorial (RAG) contendo FAQs, políticas e procedimentos da loja
- **RAG_Retriever**: Componente que recupera documentos relevantes da Knowledge_Base
- **Human_Approver**: Pessoa responsável por aprovar ou rejeitar ações destrutivas
- **Audit_Logger**: Componente de log estruturado que registra todas as ações e eventos do sistema
- **Tracer**: Componente de rastreamento distribuído (OpenTelemetry/LangSmith) que correlaciona spans
- **Security_Guard**: Node do LangGraph que detecta prompt injection e entradas não confiáveis
- **Pipeline**: Workflow de CI/CD (GitHub Actions) que executa lint, testes e build automaticamente
- **Ticket**: Solicitação de suporte enviada por um cliente
- **State**: Objeto tipado TypedDict compartilhado entre todos os nodes do LangGraph
- **Checkpointer**: Componente de persistência do LangGraph que salva o State a cada step
- **Anomaly_Detector**: Componente de análise de logs que identifica padrões anômalos nos logs do pipeline
- **No_Code_Automation**: Workflow criado em n8n ou Zapier que integra o Support_Agent com canais externos
- **Destructive_Action**: Qualquer ação irreversível como cancelamento de pedido ou emissão de reembolso
- **Prompt_Injection**: Tentativa de manipular o comportamento do agente inserindo instruções maliciosas na mensagem do usuário

---

## Requirements

### Requirement 1: Domínio e Cenários de Negócio

**User Story:** Como avaliador do projeto, quero que a aplicação resolva um problema real e plausível de negócio, com usuários, entradas, saídas e riscos claramente definidos, para que o projeto demonstre valor prático além do técnico.

#### Acceptance Criteria

1. THE Support_Agent SHALL atender tickets de suporte de clientes de e-commerce cobrindo pelo menos as categorias: cancelamento de pedido, rastreamento de entrega, solicitação de reembolso e dúvidas sobre produto.
2. WHEN um Ticket é recebido pelo Support_Agent em condições normais de operação (fila com no máximo 10 tickets simultâneos, latência de rede menor que 2 segundos e todos os serviços disponíveis), THE Support_Agent SHALL processar o fluxo principal completo (classificação → consulta → resposta) e produzir uma resposta estruturada em no máximo 30 segundos.
3. WHEN o Support_Agent detecta uma solicitação de Destructive_Action, THE Support_Agent SHALL bloquear todo o processamento do Ticket e acionar o fluxo de aprovação humana antes de executar qualquer modificação no sistema de pedidos. IF o Human_Approver não responder dentro de 300 segundos, THEN THE Support_Agent SHALL encerrar o fluxo sem executar a ação e retornar ao cliente mensagem informando que a solicitação expirou.
4. WHEN o Support_Agent recebe uma entrada contendo padrão de Prompt_Injection (instrução que tenta sobrescrever system prompt, alterar papéis ou acessar dados não autorizados), THE Support_Agent SHALL interromper a execução de operações destrutivas ou privilegiadas e completar o fluxo retornando ao cliente uma resposta genérica que não exponha stack traces, nomes de tools, identificadores de sistema, chaves de API ou estrutura do system prompt.
5. THE Support_Agent SHALL incluir documentação explícita de pelo menos dois cenários de uso contendo, para cada um: exemplo de entrada do cliente, sequência de passos de processamento executados e resultado produzido. Os dois cenários obrigatórios são: fluxo principal de cancelamento aprovado e cenário de risco de prompt injection bloqueado.

---

### Requirement 2: Fluxo LangGraph com State Tipado

**User Story:** Como desenvolvedor, quero que o fluxo do agente seja implementado em LangGraph com state compartilhado tipado, nodes, edges e condições de parada bem definidos, para que o comportamento do sistema seja previsível e auditável.

#### Acceptance Criteria

1. THE Support_Agent SHALL implementar um grafo LangGraph com State definido como TypedDict contendo pelo menos os campos: `ticket_id`, `customer_id`, `category`, `intent`, `order_data`, `rag_context`, `response`, `requires_approval`, `approval_status`, `security_flags` e `audit_trail`.
2. THE Support_Agent SHALL conter os seguintes nodes no grafo: `security_guard`, `classifier`, `rag_retriever`, `order_fetcher`, `response_generator`, `human_approval_gate` e `action_executor`.
3. WHEN o grafo LangGraph é compilado, THE Support_Agent SHALL definir edges condicionais que direcionam o fluxo para `human_approval_gate` quando `requires_approval` for verdadeiro, e para `response_generator` caso contrário.
4. WHEN um Ticket das categorias rastreamento ou cancelamento é classificado pelo `classifier`, THE Support_Agent SHALL executar `rag_retriever` e `order_fetcher` em paralelo (fan-out/fan-in) antes de prosseguir para o próximo node. WHEN um Ticket for de categoria diferente (ex: dúvidas gerais), THE Support_Agent SHALL executar apenas `rag_retriever` ou `order_fetcher` conforme os campos `rag_context` e `order_data` estejam ausentes no State.
5. WHEN `approval_status` recebe o valor "rejected", THE Support_Agent SHALL bloquear a execução de qualquer Destructive_Action pendente e encaminhar o fluxo para `response_generator` a fim de informar o cliente, sem encerrar o grafo prematuramente.
6. WHEN `security_flags` contém pelo menos uma entrada não-nula e não-vazia, THE Support_Agent SHALL encerrar o grafo no END node sem executar nenhuma Destructive_Action.
7. WHILE o Support_Agent está aguardando resposta do Human_Approver, THE Support_Agent SHALL persistir o State completo via Checkpointer e suspender a execução do grafo até receber a decisão.
8. WHEN a execução do grafo for concluída, o estado final SHALL conter um campo `response` não vazio e um campo `audit_trail` com pelo menos um registro por node executado, onde cada registro contém o nome do node e um timestamp no formato ISO 8601.

---

### Requirement 3: Tools, MCP e Integrações

**User Story:** Como desenvolvedor, quero que o agente utilize pelo menos uma tool funcional integrada via MCP, API ou serviço externo, com validação de entrada e tratamento de falhas, para que o agente possa agir sobre sistemas reais.

#### Acceptance Criteria

1. THE Order_Tool SHALL expor pelo menos quatro operações: `get_order(order_id)`, `cancel_order(order_id)`, `issue_refund(order_id, amount)` e `track_shipment(order_id)`, todas com validação de parâmetros de entrada via Pydantic.
2. WHEN o Support_Agent invoca a Order_Tool com um `order_id` inválido ou inexistente, THE Order_Tool SHALL retornar um objeto de erro estruturado contendo pelo menos os campos `error_code` (string) e `error_message` (string descritiva), sem propagar exceção não tratada ao chamador.
3. THE Support_Agent SHALL registrar a Order_Tool via protocolo MCP (Model Context Protocol) ou como LangChain Tool com schema JSON declarando nome, descrição e propriedades de cada parâmetro com seus tipos, permitindo que o LLM selecione e invoque a ferramenta autonomamente.
4. WHEN `cancel_order` ou `issue_refund` é solicitado pelo Support_Agent, THE Support_Agent SHALL sempre executar apenas simulação (dry-run) que retorna ao State o resultado esperado da operação sem modificar dados reais, e exigir aprovação prévia do Human_Approver antes de executar a operação real. IF `approval_required` já estiver definido como verdadeiro no State, THEN THE Support_Agent SHALL revalidar a aprovação sem permitir bypass.
5. IF a Order_Tool não responder dentro de 5 segundos, THEN THE Support_Agent SHALL registrar timeout no Audit_Logger e retornar ao cliente mensagem de fallback com o texto "O sistema de pedidos está temporariamente indisponível. Por favor, tente novamente em alguns minutos."
6. THE Support_Agent SHALL implementar retry automático com backoff exponencial (atraso inicial de 1 segundo, multiplicador de 2, atraso máximo de 8 segundos, máximo de 3 tentativas) para erros transitórios da Order_Tool classificados como HTTP 500, 502 ou 503.

---

### Requirement 4: Memória e RAG

**User Story:** Como desenvolvedor, quero que o agente utilize uma estratégia de memória adequada ao domínio, combinando state compartilhado, checkpointer e RAG, para que o agente forneça respostas contextualizadas e consistentes ao longo da sessão.

#### Acceptance Criteria

1. THE RAG_Retriever SHALL consultar a Knowledge_Base contendo pelo menos 20 documentos de FAQ e políticas da loja, retornando os 3 documentos mais relevantes por similaridade semântica para cada Ticket.
2. WHEN o RAG_Retriever é invocado, THE RAG_Retriever SHALL incluir os documentos recuperados no campo `rag_context` do State antes de o node `response_generator` ser executado.
3. IF o Checkpointer falhar ao persistir o State em uma transição de node, THEN THE Support_Agent SHALL registrar o erro de persistência no Audit_Logger com severidade ERROR e continuar o processamento do Ticket sem interromper o fluxo do grafo, preservando o State em memória para a duração da execução corrente.
4. WHEN o Support_Agent recebe um Ticket de um `customer_id` que já possui tickets anteriores na sessão corrente, THE Support_Agent SHALL recuperar o histórico completo de interações da sessão do Checkpointer e incluí-lo no contexto enviado ao node `response_generator`.
5. WHEN a aplicação é inicializada, THE Knowledge_Base SHALL carregar os documentos a partir de arquivos Markdown ou JSON do repositório e indexá-los em vetor store (FAISS ou Chroma).
6. WHEN a indexação da Knowledge_Base é concluída com sucesso, THE Knowledge_Base SHALL registrar o evento de conclusão no Audit_Logger contendo o número de documentos indexados e o tempo decorrido.
7. WHEN o mesmo query é executado duas vezes consecutivas contra a Knowledge_Base, THE RAG_Retriever SHALL retornar os documentos com os mesmos identificadores e na mesma ordem de relevância nas duas execuções (propriedade de idempotência da busca vetorial).

---

### Requirement 5: Segurança e Governança

**User Story:** Como responsável pela aplicação, quero que o agente proteja credenciais, valide permissões, imponha limites de autonomia e detecte cenários adversariais, para que o sistema não possa ser explorado por entradas maliciosas ou causar danos não autorizados.

#### Acceptance Criteria

1. THE Support_Agent SHALL carregar todas as credenciais (chaves de API, tokens, connection strings) exclusivamente de variáveis de ambiente ou arquivo `.env`, nunca hardcoded no código-fonte ou em arquivos de configuração versionados.
2. WHEN o Security_Guard processa uma entrada de Ticket, THE Security_Guard SHALL verificar a presença de padrões de Prompt_Injection usando lista de padrões proibidos e análise heurística, adicionando ao campo `security_flags` do State uma entrada descritiva para cada violação detectada.
3. IF o campo `security_flags` do State contiver pelo menos uma entrada não-nula e não-vazia após a execução do Security_Guard, THEN THE Support_Agent SHALL executar atomicamente as três ações a seguir: (a) interromper o fluxo no Security_Guard node direcionando o grafo para o END node, (b) registrar o evento no Audit_Logger com severidade CRITICAL contendo o tipo de violação detectada, e (c) retornar ao cliente uma resposta genérica que não exponha detalhes internos do sistema. IF qualquer uma das três ações falhar, THEN THE Support_Agent SHALL bloquear a operação completamente sem executar as ações restantes.
4. WHEN o Support_Agent tenta executar uma operação via Order_Tool, THE Support_Agent SHALL verificar o papel (role) do solicitante antes da execução. IF o papel for "agent", THEN THE Support_Agent SHALL bloquear a execução de `cancel_order`, `issue_refund` e operações de leitura de dados de outros clientes, retornando erro de permissão negada com código `PERMISSION_DENIED` e descrição do papel necessário. Apenas o papel "human_approver" pode autorizar `cancel_order` e `issue_refund`.
5. WHEN o Support_Agent recebe uma solicitação de Destructive_Action, THE Support_Agent SHALL verificar o contador de Destructive_Actions executadas nos últimos 60 segundos. IF o contador for igual ou superior a 3, THEN THE Support_Agent SHALL rejeitar a solicitação com erro de rate limit contendo o campo `retry_after_seconds` indicando quando a próxima solicitação poderá ser aceita.
6. THE Support_Agent SHALL incluir no README.md uma seção "Segurança" documentando o modelo de ameaças, os vetores adversariais tratados (incluindo prompt injection, bypass de aprovação e rate limit) e as medidas de mitigação implementadas.

---

### Requirement 6: Observabilidade

**User Story:** Como operador da aplicação, quero que o sistema emita logs estruturados e traces correlacionados, com tratamento de falhas (timeout, retry, fallback), para que eu possa diagnosticar problemas e auditar decisões do agente.

#### Acceptance Criteria

1. THE Audit_Logger SHALL emitir logs estruturados em formato JSON contendo pelo menos os campos: `timestamp`, `trace_id`, `ticket_id`, `node_name`, `event_type`, `duration_ms` e `outcome` para cada transição de node do grafo.
2. THE Tracer SHALL instrumentar cada node do grafo LangGraph com spans OpenTelemetry ou traces LangSmith, garantindo que cada execução de Ticket possua um `trace_id` único correlacionado a todos os spans da mesma execução.
3. WHEN o Support_Agent é iniciado, THE Audit_Logger e THE Tracer SHALL ser inicializados antes de qualquer execução de Ticket.
4. IF a inicialização do Audit_Logger ou do Tracer falhar, THEN THE Support_Agent SHALL encerrar a aplicação com código de saída não-zero e registrar a causa da falha em stderr.
5. IF uma execução de node exceder o timeout configurado (valor entre 1 e 300 segundos, configurável via variável de ambiente), THEN THE Support_Agent SHALL registrar evento de timeout no Audit_Logger com os campos `node_name`, `elapsed_ms` e `timeout_ms`, e retornar resposta de fallback ao cliente.
6. IF todos os componentes críticos (Audit_Logger e Tracer) estiverem operacionais, THEN THE Support_Agent SHALL retornar HTTP 200 com payload `{"status": "ok", "uptime_seconds": <valor>}` no endpoint `/health`.
7. IF qualquer componente crítico (Audit_Logger ou Tracer) estiver degradado, THEN THE Support_Agent SHALL retornar HTTP 503 com payload `{"status": "degraded", "component": "<nome>"}` no endpoint `/health`.
8. WHEN uma execução do grafo resulta em erro, THE Audit_Logger SHALL registrar o stack trace completo e o estado do State no momento da falha, excluindo dos logs os seguintes dados: credenciais de API, tokens de autenticação, senhas, CPF, endereço de e-mail e qualquer campo cujo nome contenha as substrings "password", "token", "secret" ou "key".

---

### Requirement 7: IA para QA

**User Story:** Como desenvolvedor, quero realizar code review assistido por IA em uma alteração real, gerar e refinar testes com IA, e priorizar testes por risco, para que a qualidade do código seja validada de forma inteligente e eficiente.

#### Acceptance Criteria

1. THE Support_Agent SHALL possuir suíte de testes de integração cobrindo pelo menos os cenários: fluxo principal de cancelamento aprovado, cenário de rejeição por security_flags, timeout da Order_Tool e fallback de RAG ausente. A evidência de execução SHALL ser publicada como artefato de CI (JUnit XML ou formato equivalente) em cada execução do Pipeline.
2. WHEN um pull request é aberto no repositório, THE Pipeline SHALL executar análise de code review automatizada via IA (GitHub Copilot, CodeRabbit ou equivalente) que poste ao menos um comentário inline no diff do pull request com observação ou sugestão de melhoria.
3. THE Support_Agent SHALL incluir testes de aceitação para os dois cenários do Requirement 1 (fluxo principal de cancelamento e prompt injection bloqueado), com resultado pass/fail registrado automaticamente como artefato no Pipeline.
4. THE Support_Agent SHALL documentar no README.md a estratégia de priorização de testes por risco, identificando pelo menos 3 módulos com maior probabilidade de falha ou maior impacto no negócio, com justificativa baseada na estrutura do código e nos fluxos críticos do agente.
5. IF um teste de integração falhar no Pipeline, THEN THE Pipeline SHALL gerar e publicar como artefato do workflow um relatório de falha contendo: nome do teste, mensagem de erro, stack trace e uma seção "Sugestão de correção" gerada por IA com pelo menos uma ação corretiva sugerida.

---

### Requirement 8: DevOps Inteligente

**User Story:** Como engenheiro de DevOps, quero um pipeline CI/CD com lint, testes e build, análise inteligente de logs de múltiplas etapas e detecção de anomalias, para que o projeto demonstre práticas modernas de entrega contínua assistida por IA.

#### Acceptance Criteria

1. THE Pipeline SHALL executar em sequência as etapas: lint (ruff ou flake8), testes unitários, testes de integração e build da imagem Docker, falhando fast na primeira etapa com erro e publicando relatório de cobertura como artefato.
2. WHEN o Pipeline conclui as etapas de lint e testes, THE Anomaly_Detector SHALL analisar os logs combinados dessas etapas usando um LLM ou script de análise, identificando padrões anômalos mensuráveis como: aumento de warnings superior a 20% em relação à execução anterior, queda de cobertura superior a 5 pontos percentuais ou ocorrência de 2 ou mais falhas intermitentes no mesmo teste.
3. WHEN o Anomaly_Detector identifica uma anomalia nos logs do Pipeline, THE Anomaly_Detector SHALL publicar um resumo estruturado como comentário no pull request ou como artefato do workflow, contendo: tipo de anomalia, etapa afetada e classificação do risco de falha em produção nos níveis LOW, MEDIUM ou HIGH.
4. WHEN um pull request é aberto ou atualizado, THE Pipeline SHALL calcular e publicar tendência de cobertura de testes comparando a execução corrente com as últimas 3 execuções do mesmo branch, sinalizando regressão quando a cobertura cair mais de 5 pontos percentuais.
5. THE Pipeline SHALL incluir etapa de análise de segurança estática (bandit ou semgrep) que falha o build quando detectar vulnerabilidades de severidade HIGH ou CRITICAL. WHEN a etapa de análise de segurança não completar a execução por qualquer motivo técnico (timeout, erro de instalação), THE Pipeline SHALL registrar o evento nos logs e continuar o build sem falhar por essa etapa.
6. WHEN o Pipeline falha em qualquer etapa, THE Pipeline SHALL registrar nos logs de forma estruturada os campos: etapa com falha, código de saída, mensagem de erro e timestamp, e notificar via webhook configurável (Slack, email ou equivalente).

---

### Requirement 9: Automação Low-Code/No-Code

**User Story:** Como analista de negócios, quero uma automação no-code com trigger, integração à aplicação e saída observável, para que eventos do Support_Agent possam acionar workflows automáticos sem necessidade de código customizado.

#### Acceptance Criteria

1. THE No_Code_Automation SHALL implementar um workflow em n8n, Zapier, Make (Integromat) ou equivalente com pelo menos um trigger (webhook, schedule ou evento de email), integrado ao endpoint do Support_Agent e com pelo menos uma saída observável (alerta, relatório ou registro em planilha/banco).
2. WHEN o Support_Agent completa o processamento de um Ticket com resultado de Destructive_Action aprovada, THE Support_Agent SHALL publicar via webhook um evento contendo pelo menos os campos `ticket_id`, `action_type` e `timestamp` dentro de 30 segundos da conclusão do processamento, acionando o No_Code_Automation.
3. IF a entrega do webhook falhar (erro HTTP 4xx ou 5xx, ou timeout), THEN THE Support_Agent SHALL registrar a falha de entrega no Audit_Logger com os campos `webhook_url`, `status_code` e `timestamp`, sem realizar retentativas automáticas.
4. WHEN o relógio do sistema atingir 23:59 UTC, THE No_Code_Automation SHALL gerar e entregar um relatório consolidado de tickets do dia, agrupados por categoria e resultado (resolvido, escalado, rejeitado por segurança), via email ou Slack. IF nenhum Ticket tiver sido processado no dia, THEN THE No_Code_Automation SHALL enviar relatório indicando zero ocorrências sem omitir a entrega.
5. THE Support_Agent SHALL incluir documentação no README.md descrevendo como configurar e executar o No_Code_Automation, com screenshots ou vídeo das telas de configuração como evidência técnica.
6. WHEN o No_Code_Automation conclui uma execução com sucesso, THE No_Code_Automation SHALL registrar em log observável dentro de 60 segundos do recebimento do evento uma entrada contendo: identificador do evento recebido, status de conclusão e timestamp.
7. IF a execução do No_Code_Automation não for concluída dentro de 60 segundos após o recebimento do evento, THEN THE No_Code_Automation SHALL registrar timeout no log com o identificador do evento e o tempo decorrido, descartando qualquer resultado parcial sem gravá-lo como entrada de sucesso.

---

### Requirement 10: Prompts e Refinamento

**User Story:** Como engenheiro de prompts, quero que as instruções do sistema sejam documentadas, o modelo seja configurável por variável de ambiente e o ciclo de refinamento de prompt seja documentado, para que o comportamento do LLM seja reproduzível, auditável e melhorável.

#### Acceptance Criteria

1. THE Support_Agent SHALL definir system prompts para cada node que invoca LLM (`classifier`, `security_guard`, `response_generator`) em arquivos de template separados do código Python, com versionamento no repositório.
2. THE Support_Agent SHALL ler o identificador do modelo LLM exclusivamente da variável de ambiente `LLM_MODEL`, permitindo troca de modelo sem alteração de código.
3. THE Support_Agent SHALL documentar o ciclo de refinamento de prompt para pelo menos um dos três nodes LLM (`classifier`, `security_guard` ou `response_generator`) em arquivo `docs/prompt-engineering.md`, contendo: versão inicial do prompt, problema observado, hipótese de melhoria, versão refinada do prompt e ao menos uma métrica com valores mensuráveis antes e após a mudança.
4. WHEN o Support_Agent carrega os templates de prompt na inicialização, THE Support_Agent SHALL validar cada template individualmente. IF qualquer template estiver vazio (string vazia ou ausente), THEN THE Support_Agent SHALL falhar na inicialização com mensagem de erro identificando o nome do template inválido.
5. IF qualquer template de prompt possuir placeholders declarados (ex: `{ticket_id}`) mas estiver faltando pelo menos um placeholder esperado, THEN THE Support_Agent SHALL falhar na inicialização com mensagem de erro identificando o nome do template e os placeholders ausentes.
6. THE Support_Agent SHALL registrar no Audit_Logger, para cada invocação de LLM, o nome do modelo utilizado, o número de tokens de entrada e o número de tokens de saída e a latência da chamada em milissegundos.
7. THE Support_Agent SHALL armazenar versões de prompt com número de versão monotonicamente crescente. WHEN uma nova versão de prompt é adicionada ao repositório, THE nova versão SHALL incluir uma nota de mudança descrevendo o que foi alterado e o motivo da alteração (propriedade de rastreabilidade do histórico de prompts).

---

### Requirement 11: Parser e Serialização de State

**User Story:** Como desenvolvedor, quero que o State do LangGraph seja serializável e desserializável de forma confiável, para que o Checkpointer possa persistir e recuperar execuções com fidelidade.

#### Acceptance Criteria

1. WHEN o State é serializado para persistência pelo Checkpointer, THE Checkpointer SHALL produzir uma representação JSON válida conforme RFC 8259 que preserve todos os campos tipados do TypedDict, convertendo tipos não nativos de JSON (como datetime, Enum e listas aninhadas) para representações string ou numéricas reversíveis.
2. THE Support_Agent SHALL implementar um Pretty_Printer que formata o State para exibição, apresentando cada campo em linha separada no formato `chave: valor`, sem modificar os valores dos campos do State.
3. WHEN um State com valores válidos é serializado e em seguida desserializado, THE resultado SHALL conter os mesmos valores em todos os campos, onde tipos não nativos de JSON são comparados após reconversão ao tipo original (propriedade de round-trip: `deserialize(serialize(state)) == state` para todos os campos).
4. IF o Checkpointer receber um payload de State com campos ausentes ou com valores não conversíveis ao tipo declarado no TypedDict, THEN THE Checkpointer SHALL retornar erro de validação contendo o nome do campo inválido e o tipo esperado, sem modificar o State previamente persistido.
5. IF o Checkpointer receber um payload de State com um campo obrigatório definido como null, THEN THE Checkpointer SHALL tratar o campo como ausente e retornar o mesmo erro de validação descrito no critério anterior, sem persistir o payload inválido.
