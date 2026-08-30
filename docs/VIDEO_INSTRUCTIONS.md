Instruções para testar a aplicação e gravar um vídeo

Pré-requisitos
- Python 3.10+ (recomendado 3.14 usado no dev)
- Git instalado
- (Opcional) Node/Streamlit se for usar a UI streamlit

1) Criar e ativar venv

Windows (PowerShell):
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

2) Rodar testes (rápido):

```powershell
python -m pytest -q
```

3) Rodar testes com cobertura (para incluir no vídeo):

```powershell
python -m pytest --cov=app --cov-report=term-missing -q
```

4) Executar a API (FastAPI + Uvicorn)

```powershell
# porta padrão 8000
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Depois de subir, endpoints úteis:
- Health: `GET http://localhost:8000/health/ready`
- Tickets API: rotas em `http://localhost:8000/tickets` (ver `app/api/routers/tickets.py`)

5) UI Streamlit (opcional)

```powershell
streamlit run streamlit_app/app.py
```

6) Dados e variáveis de ambiente
- O app usa `python-dotenv`. Crie um arquivo `.env` no root com chaves necessárias, por exemplo:

```
LLM_MODEL=gpt-4o-mini
DOCS_DIR=app/rag/documents
SQLITE_DB_PATH=data/checkpoints.db
```

7) Fazer o vídeo
- Abra terminal, ative venv e execute os comandos `pytest` e `uvicorn` em sequência.
- Mostre a execução dos testes, em seguida a inicialização do servidor e um `curl http://localhost:8000/health/ready`.

8) Commit/push automatizado
- Existe um script PowerShell para criar 10 commits locais e tentar empurrar para o remote:

```powershell
scripts\make_10_commits.ps1 -remoteUrl "https://github.com/amandaespindulamachado/ProjetoAvaliativo02AmandaEspindulaMachado.git"
```

Observações
- O push pode falhar se você não tiver credenciais configuradas no ambiente; se isso ocorrer, execute o script localmente e autentique o Git (SSH ou token). "}