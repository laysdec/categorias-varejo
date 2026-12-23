"""Configurações do app Categorias (varejo).

Edite aqui as regras que mudam pouco: categorias fora do app e tipos de venda considerados.
Equipes, e-mails de administradora e senhas ficam nos Secrets do Streamlit.
"""

# Equipes (supervisores) do varejo e o nome curto de cada uma, na ordem de exibição.
# Ficam nos Secrets do Streamlit (seção [equipes]), e não no código, porque o repositório é público.
#   [equipes]
#   "NOME COMPLETO DA EQUIPE 1" = "Nome curto"
def _secrets(chave, padrao):
    try:
        import streamlit as st
        v = st.secrets.get(chave)
        return v if v is not None else padrao
    except Exception:
        return padrao


EQUIPE_CURTA = {str(k).strip().upper(): str(v) for k, v in dict(_secrets("equipes", {})).items()}
EQUIPES = list(EQUIPE_CURTA)
# Nomes curtos sem repetir, na ordem dos Secrets. Uma equipe antiga pode apontar para o nome curto de outra
# (ex.: a equipe de um supervisor que saiu passa para outro): as vendas dela somam na equipe de destino.
EQUIPES_CURTAS = list(dict.fromkeys(EQUIPE_CURTA.values()))

# Categorias que ficam fora do app.
CATEGORIAS_FORA = {"HERBAL ESSENCES", "AUSSIE", "PHEBO"}

# Tipos de venda que entram no cálculo (venda líquida = VENDA + DEVOLUCAO, que já vem negativa).
# Ficam de fora: VENDAS, TRANSFERENCIA, BONIFICACAO, CANCELADA.
TIPOS_VENDA = {"VENDA", "DEVOLUCAO"}

# Tipo de venda que nunca entra, nem nas redes que contam tudo.
TIPOS_NUNCA = {"VENDAS"}

# Vendedores que não entram em nenhuma análise. Ficam nos Secrets (nomes não vão para o código):
#   vendedores_fora = ["NOME COMPLETO DO VENDEDOR"]
VENDEDORES_FORA = {str(x).strip().upper() for x in _secrets("vendedores_fora", [])}

# Redes do master data (coluna REDE) que contam toda a venda, de qualquer equipe e qualquer tipo, menos VENDAS.
REDES_TUDO = {"APOIO", "SUPER NOSSO"}

# Equipe (nome curto) que recebe a venda dessas redes. Fica nos Secrets: equipe_apoio_sn = "Nome curto"
EQUIPE_REDES_TUDO = str(_secrets("equipe_apoio_sn", "") or "")

# E-mails que entram direto como administradora (quando o app usa login do Streamlit), nos Secrets:
#   admins = ["email@empresa.com.br"]
# A entrada normal é pela senha: senha_acesso (quem só vê) e admin_senha (administradora).
ADMINS = {str(e).strip().lower() for e in _secrets("admins", [])}

# Cores do app.
AZUL = "#000080"
BEGE = "#F4F0E6"
CREME = "#FFFCF5"
VERDE = "#1E7B34"
LARANJA = "#E08A2C"
VERMELHO = "#C0392B"

# Meses usados na média de comparação (os N meses logo antes do período escolhido).
MESES_MEDIA = 3

# Metas: desligadas por enquanto (o painel compara com a média de participação). True volta a aba de metas.
USAR_METAS = False

# Atingimento a partir do qual a barra fica verde.
ATING_VERDE = 0.85

# Colunas obrigatórias de cada planilha.
# ANO e MES podem faltar quando vier a DATAVENDA (ex.: arquivo diário do mês em andamento).
COLS_VENDAS = [
    "CODPESSOACLIENTE", "NOMECOMPLETOCLIENTE", "CIDADE",
    "NOMECOMPLETOEQUIPE", "SEQPRODUTO", "DESCCOMPLETA", "NOMECOMPLETOREPRES",
    "TIPOVENDA", "VALOR",
]
# Opcionais: DATAVENDA (dia da venda, para comparar o mês em andamento até o mesmo dia) e
# CATEGORIA ou MARCA. Sem categoria, o app acha pelo código do produto (SEQPRODUTO) nos meses já guardados.

# E-mail de meio de mês para os supervisores.
ALERTA_DIA = 16          # a partir deste dia do mês (data de hoje), a primeira base enviada dispara o e-mail
ALERTA_QUEDA = 0.15      # categoria entra no alerta com venda 15% ou mais abaixo da média
ALERTA_PERDA_MIN = 5000  # e com perda de pelo menos R$ 5 mil contra a média (equipes avaliadas por venda)
FECHAMENTO_DESDE = 202612  # e-mail de fechamento: a partir do fechamento deste mês
ALERTA_CLI_MIN = 5       # nas equipes avaliadas por positivação: pelo menos 5 clientes a menos que a média
# Equipes cujo e-mail compara venda em R$ (nome curto). As outras comparam positivação (clientes distintos).
def _achar(chave):
    """Procura a chave solta nos Secrets e, se ela foi colada sem querer embaixo de uma seção, dentro das seções."""
    v = _secrets(chave, None)
    if v is not None:
        return v
    try:
        import streamlit as st
        for sec in st.secrets.values():
            if hasattr(sec, "get") and sec.get(chave) is not None:
                return sec.get(chave)
    except Exception:
        pass
    return None


_pv = _achar("alerta_por_valor") or []
ALERTA_POR_VALOR = {str(x).strip() for x in ([_pv] if isinstance(_pv, str) else _pv)}

COLS_MASTER = ["COD DEC", "REDE"]
