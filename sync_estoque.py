import gspread
from google.oauth2.service_account import Credentials
from datetime import datetime
import os
import json

# ── Autenticação via Service Account ──────────────────────────────────────────
SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive.readonly",
]

def get_client():
    """Autentica usando a variável de ambiente GOOGLE_CREDENTIALS (JSON string)."""
    creds_json = os.environ["GOOGLE_CREDENTIALS"]
    creds_dict = json.loads(creds_json)
    creds = Credentials.from_service_account_info(creds_dict, scopes=SCOPES)
    return gspread.authorize(creds)

# ── Configurações ──────────────────────────────────────────────────────────────
SPREADSHEET_ID = os.environ["SPREADSHEET_ID"]

ABA_RESPOSTAS  = "Respostas ao formulário 1"
ABA_ESTOQUE    = "Estoque Atual"
ABA_LOG        = "Log de Sincronização"

# Colunas da aba Respostas (índice 0)
COL_TIMESTAMP  = 0
COL_MATERIAL   = 1
COL_QUANTIDADE = 2
COL_RESPONSAVEL= 3
COL_DATA       = 4
COL_SETOR      = 5
COL_PROCESSADO = 6  # coluna G — adicionada pelo script para marcar linhas já processadas

# Colunas da aba Estoque Atual (índice 0)
EST_MATERIAL   = 0
EST_MINIMO     = 1
EST_ATUAL      = 2
EST_A_CHEGAR   = 3
EST_SALDO      = 4
EST_STATUS     = 5

# ── Status ─────────────────────────────────────────────────────────────────────
def calcular_status(saldo, minimo):
    try:
        saldo  = float(saldo)
        minimo = float(minimo)
    except (ValueError, TypeError):
        return "⚠️ Erro"
    if saldo <= 0:
        return "🔴 Sem estoque"
    elif saldo < minimo:
        return "🟠 Crítico"
    elif saldo < minimo * 1.2:
        return "🟡 Atenção"
    else:
        return "🟢 OK"

# ── Normalização de nomes (lida com QR code ou texto livre) ───────────────────
def normalizar(texto):
    """Remove espaços extras e converte para minúsculas para comparação."""
    return str(texto).strip().lower()

def encontrar_linha_estoque(registros, nome_material):
    """
    Busca o material no estoque.
    Aceita texto exato ou código QR (ex: 'SER10' para 'Seringa 10ml').
    Retorna (índice_linha, linha) ou (None, None).
    """
    alvo = normalizar(nome_material)
    for i, row in enumerate(registros):
        if not row:
            continue
        nome_planilha = normalizar(row[EST_MATERIAL])
        # Correspondência exata ou QR code contido no nome
        if alvo == nome_planilha or alvo in nome_planilha or nome_planilha in alvo:
            return i, row
    return None, None

# ── Garante que a aba de Log existe ───────────────────────────────────────────
def garantir_aba_log(planilha):
    nomes = [ws.title for ws in planilha.worksheets()]
    if ABA_LOG not in nomes:
        ws = planilha.add_worksheet(title=ABA_LOG, rows=1000, cols=6)
        ws.append_row(["Timestamp", "Material", "Quantidade", "Responsável", "Setor", "Observação"])
    return planilha.worksheet(ABA_LOG)

# ── Sincronização principal ───────────────────────────────────────────────────
def sincronizar():
    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Iniciando sincronização...")

    client     = get_client()
    planilha   = client.open_by_key(SPREADSHEET_ID)
    ws_resp    = planilha.worksheet(ABA_RESPOSTAS)
    ws_estoque = planilha.worksheet(ABA_ESTOQUE)
    ws_log     = garantir_aba_log(planilha)

    respostas  = ws_resp.get_all_values()
    estoque    = ws_estoque.get_all_values()

    if len(respostas) <= 1:
        print("Nenhuma resposta nova encontrada.")
        return

    cabecalho_resp = respostas[0]
    linhas_resp    = respostas[1:]  # pula cabeçalho

    cabecalho_est  = estoque[0]
    linhas_est     = estoque[1:]   # pula cabeçalho

    processadas = 0
    erros       = 0

    for i, linha in enumerate(linhas_resp):
        # Pula linhas já processadas (coluna G marcada)
        processado = linha[COL_PROCESSADO].strip() if len(linha) > COL_PROCESSADO else ""
        if processado == "OK":
            continue

        # Dados da resposta
        timestamp   = linha[COL_TIMESTAMP]   if len(linha) > COL_TIMESTAMP   else ""
        material    = linha[COL_MATERIAL]    if len(linha) > COL_MATERIAL    else ""
        quantidade  = linha[COL_QUANTIDADE]  if len(linha) > COL_QUANTIDADE  else ""
        responsavel = linha[COL_RESPONSAVEL] if len(linha) > COL_RESPONSAVEL else ""
        setor       = linha[COL_SETOR]       if len(linha) > COL_SETOR       else ""

        if not material or not quantidade:
            continue

        try:
            qtd = float(str(quantidade).replace(",", "."))
        except ValueError:
            print(f"  ⚠️  Quantidade inválida na linha {i+2}: '{quantidade}'")
            erros += 1
            continue

        # Localiza o material no estoque
        idx_est, linha_est = encontrar_linha_estoque(linhas_est, material)
        if idx_est is None:
            obs = f"Material '{material}' não encontrado no estoque"
            print(f"  ⚠️  {obs}")
            ws_log.append_row([datetime.now().isoformat(), material, qtd, responsavel, setor, obs])
            erros += 1
            continue

        # Atualiza estoque
        try:
            atual    = float(str(linhas_est[idx_est][EST_ATUAL]).replace(",", "."))
            a_chegar = float(str(linhas_est[idx_est][EST_A_CHEGAR]).replace(",", ".") or "0")
            minimo   = float(str(linhas_est[idx_est][EST_MINIMO]).replace(",", "."))
        except (ValueError, IndexError):
            print(f"  ⚠️  Erro ao ler dados do estoque para '{material}'")
            erros += 1
            continue

        novo_atual = max(0, atual - qtd)
        novo_saldo = novo_atual + a_chegar
        status     = calcular_status(novo_saldo, minimo)

        # Linha na planilha (+ 2 porque: 1 do cabeçalho + índice base 1)
        linha_sheet_est = idx_est + 2

        ws_estoque.update(
            f"C{linha_sheet_est}:F{linha_sheet_est}",
            [[novo_atual, a_chegar, novo_saldo, status]]
        )

        # Atualiza cache local para próximas iterações da mesma execução
        linhas_est[idx_est][EST_ATUAL]  = novo_atual
        linhas_est[idx_est][EST_SALDO]  = novo_saldo
        linhas_est[idx_est][EST_STATUS] = status

        # Marca resposta como processada (coluna G)
        linha_sheet_resp = i + 2
        ws_resp.update_cell(linha_sheet_resp, COL_PROCESSADO + 1, "OK")

        # Registra no log
        ws_log.append_row([
            datetime.now().isoformat(),
            material, qtd, responsavel, setor,
            f"✅ Saída registrada. Novo estoque: {novo_atual} | Saldo: {novo_saldo} | {status}"
        ])

        print(f"  ✅ {material}: -{qtd} → estoque={novo_atual}, saldo={novo_saldo} {status}")
        processadas += 1

    print(f"\nConcluído: {processadas} saída(s) processada(s), {erros} erro(s).")

# ── Entry point ───────────────────────────────────────────────────────────────
if __name__ == "__main__":
    sincronizar()
