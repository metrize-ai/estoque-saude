# Estoque Saúde — Sincronização Automática

Sincroniza respostas do Google Forms com a planilha de estoque.
Roda automaticamente via GitHub Actions a cada 6 horas, sem depender de nenhuma máquina local.

## Fluxo

```
Funcionário preenche o Forms (via QR code)
        ↓
Google Sheets recebe a resposta
        ↓
GitHub Actions executa o script (0h, 6h, 12h, 18h UTC)
        ↓
Estoque Atual é atualizado + Status calculado automaticamente
```

## Estrutura do repositório

```
estoque-saude/
├── sync_estoque.py              # Script principal
├── requirements.txt             # Dependências Python
├── .github/
│   └── workflows/
│       └── sync.yml             # Agendamento automático
└── README.md
```

## Configuração (fazer uma vez só)

### 1. Criar Service Account no Google Cloud

1. Acesse https://console.cloud.google.com
2. Crie um projeto (ou use um existente)
3. Ative as APIs:
   - Google Sheets API
   - Google Drive API
4. Vá em **IAM e administrador → Contas de serviço**
5. Clique em **Criar conta de serviço**
   - Nome: `estoque-saude-bot`
   - Papel: nenhum necessário nesta etapa
6. Após criar, clique na conta → **Chaves → Adicionar chave → JSON**
7. Salve o arquivo `.json` gerado (guarde com segurança)

### 2. Compartilhar a planilha com a Service Account

1. Abra o arquivo `.json` baixado
2. Copie o valor do campo `"client_email"` (algo como `estoque-saude-bot@projeto.iam.gserviceaccount.com`)
3. Abra a planilha no Google Sheets
4. Clique em **Compartilhar** e adicione esse e-mail com permissão de **Editor**

### 3. Adicionar Secrets no GitHub

No repositório GitHub: **Settings → Secrets and variables → Actions → New repository secret**

| Secret | Valor |
|--------|-------|
| `GOOGLE_CREDENTIALS` | Todo o conteúdo do arquivo `.json` da service account (copie e cole) |
| `SPREADSHEET_ID` | ID da planilha (parte da URL entre `/d/` e `/edit`) |

**Exemplo de SPREADSHEET_ID:**
```
URL: https://docs.google.com/spreadsheets/d/1JT1FLgQV-Ii-NPMZWz22Rq6qIW1uKQIRbyZu0plhucc/edit
ID:  1JT1FLgQV-Ii-NPMZWz22Rq6qIW1uKQIRbyZu0plhucc
```

### 4. Fazer push do repositório

```bash
git init
git add .
git commit -m "feat: sincronização automática estoque saúde"
git branch -M main
git remote add origin https://github.com/SEU_USUARIO/estoque-saude.git
git push -u origin main
```

O GitHub Actions vai rodar automaticamente conforme o agendamento.
Para testar manualmente: **Actions → Sync Estoque Saúde → Run workflow**

## Lógica de Status

| Status | Condição |
|--------|----------|
| 🟢 OK | Saldo ≥ Estoque Mínimo × 1.2 |
| 🟡 Atenção | Saldo entre Mínimo e Mínimo × 1.2 |
| 🟠 Crítico | Saldo abaixo do Estoque Mínimo |
| 🔴 Sem estoque | Saldo = 0 |

## Coluna "Processado" nas Respostas

O script adiciona **"OK"** na coluna G de cada resposta já processada.
Isso garante que a mesma saída nunca seja descontada duas vezes, mesmo que o script rode várias vezes.
