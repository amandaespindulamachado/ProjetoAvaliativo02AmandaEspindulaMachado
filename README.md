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
