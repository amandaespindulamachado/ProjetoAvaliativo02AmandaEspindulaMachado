Amanda Espindula Machado

Este é o Agente de Suporte Técnico: classifica tickets, recupera contexto e pode executar ações com aprovação humana.

Link Github: https://github.com/amandaespindulamachado/ProjetoAvaliativo02AmandaEspindulaMachado

Link vídeo : https://drive.google.com/file/d/1q2FWo7i5oDEwjOPnjNa9t444j8FTzvw3/view?usp=sharing

Abra a UI do Swagger:
URL: http://localhost:8000/docs
Testar health (GET)
Clique em GET /health
Clique em Try it out → Execute
Veja a resposta em Response body (JSON {"status":"ok", ...})
Criar ticket de demo (POST)
Clique em POST /tickets/mock
Clique em Try it out
No campo Request body cole:
{
"customer_id": "CUST-123",
"message": "Quero cancelar meu pedido ORD-ABCD1234",
"order_id": "ORD-ABCD1234"
}
Em Headers (ou na seção X-API-Key se aparecer) adicione X-API-Key = test-key
Clique em Execute → veja Response body com ticket_id e status
Consultar ticket (GET)
Copie o ticket_id retornado
Clique em GET /tickets/{ticket_id}
Clique em Try it out, preencha ticket_id e adicione o header X-API-Key: test-key
Execute → veja o estado atual do ticket
Aprovação (se quiser demonstrar)
Clique em POST /tickets/{ticket_id}/approve
Try it out → preencha ticket_id
Body:
{
"decision": "approved",
"approver_id": "HUMAN-1",
"notes": "Testando"
}
Header: X-API-Key: test-key
Execute → veja resultado
Notas rápidas:

Se não aparecer campo para X-API-Key no Swagger, procure a seção “Parameters” dentro do endpoint (há um campo para o header).
Alternativa: use o botão “Authorize” se disponível, ou use curl/Postman para enviar o header X-API-Key: test-key.
Endpoint útil para docs alternativa: http://localhost:8000/redoc

**************************************
Testes — garantem estabilidade do sistema. No terminal, rode:
python -m pytest -q
(aguarde a saída mostrando 104 passed).

Agora verifico se a API está saudável:
Invoke-RestMethod -Uri http://localhost:8000/health | ConvertTo-Json -Depth 5
(espere o JSON com "status":"ok").
Abra a UI do Swagger:
URL: http://localhost:8000/docs
Testar health (GET)
Clique em GET /health
Clique em Try it out → Execute
Veja a resposta em Response body (JSON {"status":"ok", ...})
Criar ticket de demo (POST)
Clique em POST /tickets/mock
Clique em Try it out
No campo Request body cole:
{
"customer_id": "CUST-123",
"message": "Quero cancelar meu pedido ORD-ABCD1234",
"order_id": "ORD-ABCD1234"
}
Em Headers (ou na seção X-API-Key se aparecer) adicione X-API-Key = test-key
Clique em Execute → veja Response body com ticket_id e status
Consultar ticket (GET)
Copie o ticket_id retornado
Clique em GET /tickets/{ticket_id}
Clique em Try it out, preencha ticket_id e adicione o header X-API-Key: test-key
Execute → veja o estado atual do ticket
Aprovação (se quiser demonstrar)
Clique em POST /tickets/{ticket_id}/approve
Try it out → preencha ticket_id
Body:
{
"decision": "approved",
"approver_id": "HUMAN-1",
"notes": "Testando"
}
Header: X-API-Key: test-key
Execute → veja resultado
Notas rápidas:

Se não aparecer campo para X-API-Key no Swagger, procure a seção “Parameters” dentro do endpoint (há um campo para o header).
Alternativa: use o botão “Authorize” se disponível, ou use curl/Postman para enviar o header X-API-Key: test-key.
Endpoint útil para docs alternativa: http://localhost:8000/redoc
Em seguida crio um ticket de demonstração (endereço de demo):
POST http://localhost:8000/tickets/mock
Com body JSON:
{"customer_id":"CUST-123","message":"Quero cancelar meu pedido ORD-ABCD1234","order_id":"ORD-ABCD1234"}
(veja a resposta com ticket_id e status).

Mostro rapidamente o status do ticket:
GET http://localhost:8000/tickets/<ticket_id>
(esta chamada retorna o estado atual e o audit trail).

Resumo das mudanças que implementei: corrigi import/escopo para testes, adicionei shims de compatibilidade, melhorei a detecção de injeção e adicionei um endpoint de demo para apresentações.

O código está no branch main do repositório. Obrigado — se quiser, executo um POST real pelo pipeline agora.
