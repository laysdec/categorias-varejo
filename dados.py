"""Leitura, gravação e cálculos do app Categorias.

Os arquivos ficam na pasta data/ do servidor do app (não vão para o GitHub):
  data/vendas.parquet   base de vendas já limpa
  data/master.parquet   clientes das redes de Top Contas (master data)
  data/metas.parquet    metas por mês, equipe e categoria
"""
from __future__ import annotations

import io
import re
from pathlib import Path

import pandas as pd

import config as C

PASTA = Path(__file__).parent / "data"
ARQ_VENDAS = PASTA / "vendas.parquet"
ARQ_MASTER = PASTA / "master.parquet"
ARQ_METAS = PASTA / "metas.parquet"

MESES_PT = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]
MESES_NOME = {
    "JANEIRO": 1, "FEVEREIRO": 2, "MARCO": 3, "MARÇO": 3, "ABRIL": 4, "MAIO": 5, "JUNHO": 6,
    "JULHO": 7, "AGOSTO": 8, "SETEMBRO": 9, "OUTUBRO": 10, "NOVEMBRO": 11, "DEZEMBRO": 12,
}


# --------------------------------------------------------------------------- períodos
def rotulo(periodo: int) -> str:
    """202611 -> 'Nov/26'."""
    return f"{MESES_PT[periodo % 100 - 1]}/{str(periodo // 100)[2:]}"


def soma_meses(periodo: int, n: int) -> int:
    """Anda n meses a partir de um período AAAAMM (n pode ser negativo)."""
    ano, mes = divmod(periodo, 100)
    idx = ano * 12 + (mes - 1) + n
    return (idx // 12) * 100 + idx % 12 + 1


def _mes_numero(txt) -> int | None:
    s = str(txt).strip().upper()
    m = re.match(r"^(\d{1,2})", s)
    if m:
        return int(m.group(1))
    for nome, n in MESES_NOME.items():
        if nome in s:
            return n
    return None


# --------------------------------------------------------------------------- leitura
def _ler_planilha(arquivo, nome: str) -> pd.DataFrame:
    """Lê .xlsx/.xls/.csv de um upload do Streamlit ou de um caminho."""
    nome = nome.lower()
    if nome.endswith(".csv"):
        dados = arquivo.read() if hasattr(arquivo, "read") else Path(arquivo).read_bytes()
        texto = dados.decode("utf-8-sig", errors="replace")
        sep = ";" if texto[:2000].count(";") > texto[:2000].count(",") else ","
        return pd.read_csv(io.StringIO(texto), sep=sep, dtype=str)
    try:  # calamine é bem mais rápido e leve para a base grande
        return pd.read_excel(arquivo, engine="calamine")
    except Exception:
        if hasattr(arquivo, "seek"):
            arquivo.seek(0)
        return pd.read_excel(arquivo, engine="openpyxl")


def preparar_vendas(bruto: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Limpa a base de vendas e devolve (base, resumo do que entrou e saiu).

    DATAVENDA, CATEGORIA e MARCA são opcionais. Sem categoria, ela fica vazia aqui e é preenchida em
    juntar_vendas pelo código do produto.
    """
    df = bruto.copy()
    df.columns = [str(c).strip().upper() for c in df.columns]
    faltando = [c for c in C.COLS_VENDAS if c not in df.columns]
    if "DATAVENDA" not in df.columns:
        faltando += [c for c in ("ANO", "MES") if c not in df.columns]
    for c in ("ANO", "MES"):
        if c not in df.columns:
            df[c] = ""
    if faltando:
        raise ValueError("A base de vendas não tem as colunas: " + ", ".join(faltando))

    for col in ["MES", "NOMECOMPLETOEQUIPE", "DESCCOMPLETA", "NOMECOMPLETOREPRES",
                "TIPOVENDA", "NOMECOMPLETOCLIENTE", "CIDADE"]:
        df[col] = df[col].astype(str).str.strip()
    df["TIPOVENDA"] = df["TIPOVENDA"].str.upper()
    col_cat = "CATEGORIA" if "CATEGORIA" in df.columns else ("MARCA" if "MARCA" in df.columns else None)
    if col_cat:
        cat = df[col_cat].astype("string").str.strip().str.upper()
        df["CATEGORIA"] = cat.where(~cat.isin(["", "NAN", "NONE", "<NA>"]))
    else:
        df["CATEGORIA"] = pd.Series(pd.NA, index=df.index, dtype="string")
    # A coluna CATEGORIA manda. A MARCA da SQL só vale para produto que a base ainda não conhece
    # (o nome da marca pode não ser igual ao da categoria usada no app).
    cat_fixa = col_cat == "CATEGORIA"
    df["VALOR"] = pd.to_numeric(df["VALOR"], errors="coerce").fillna(0.0)

    if "DATAVENDA" in df.columns:
        d = df["DATAVENDA"]
        data = d if pd.api.types.is_datetime64_any_dtype(d) else pd.to_datetime(d, errors="coerce", dayfirst=True)
        df["DATA"] = pd.to_datetime(data, errors="coerce").dt.normalize()
    else:
        df["DATA"] = pd.NaT

    mes = df["MES"].map(_mes_numero)
    ano = pd.to_numeric(df["ANO"], errors="coerce")
    df["PERIODO"] = (ano * 100 + mes).astype("Int64")
    pela_data = (df["DATA"].dt.year * 100 + df["DATA"].dt.month).astype("Int64")
    df["PERIODO"] = df["PERIODO"].fillna(pela_data)

    resumo = {"linhas_lidas": len(df), "tem_data": bool(df["DATA"].notna().any()), "tem_categoria": bool(col_cat)}
    # Guarda toda linha que não seja VENDAS. BASE marca a regra geral (8 equipes, VENDA + DEVOLUCAO);
    # as demais linhas só entram depois, para os clientes das redes que contam tudo (Apoio e Super Nosso).
    base = df["TIPOVENDA"].isin(C.TIPOS_VENDA) & df["NOMECOMPLETOEQUIPE"].isin(C.EQUIPES)
    resumo["fora_tipo"] = df.loc[~df["TIPOVENDA"].isin(C.TIPOS_VENDA), "TIPOVENDA"].value_counts().to_dict()
    resumo["fora_equipe"] = int((df["TIPOVENDA"].isin(C.TIPOS_VENDA) & ~df["NOMECOMPLETOEQUIPE"].isin(C.EQUIPES)).sum())
    df = df.assign(BASE=base)
    df = df[~df["TIPOVENDA"].isin(C.TIPOS_NUNCA)]
    resumo["sem_mes"] = int(df["PERIODO"].isna().sum())
    df = df[df["PERIODO"].notna()]

    df = pd.DataFrame({
        "PERIODO": df["PERIODO"].astype("int32"),
        "DATA": df["DATA"].astype("datetime64[ns]"),
        "COD_CLIENTE": pd.to_numeric(df["CODPESSOACLIENTE"], errors="coerce").fillna(0).astype("int64"),
        "CLIENTE": df["NOMECOMPLETOCLIENTE"].astype("category"),
        "CIDADE": df["CIDADE"].astype("category"),
        "EQUIPE": df["NOMECOMPLETOEQUIPE"].map(lambda e: C.EQUIPE_CURTA.get(e, e)).astype("category"),
        "VENDEDOR": df["NOMECOMPLETOREPRES"].astype("category"),
        "SKU": pd.to_numeric(df["SEQPRODUTO"], errors="coerce").fillna(0).astype("int64"),
        "ITEM": df["DESCCOMPLETA"].astype("category"),
        "CATEGORIA": df["CATEGORIA"].astype("string"),
        "TIPOVENDA": df["TIPOVENDA"].astype("category"),
        "CANAL_PG": (df["CANAL PG"].astype(str).str.strip().str.upper() if "CANAL PG" in df.columns
                     else pd.Series("", index=df.index)).astype("category"),
        "VALOR": df["VALOR"].astype("float64"),
        "BASE": df["BASE"].astype(bool),
        "CAT_FIXA": cat_fixa,
    })
    resumo["meses"] = sorted(df["PERIODO"].unique().tolist())
    return df.reset_index(drop=True), resumo


def juntar_vendas(antiga: pd.DataFrame | None, nova: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Os meses que vierem no arquivo novo substituem os mesmos meses da base guardada; os outros ficam.

    Assim a base do ano inteiro e o arquivo pequeno só do mês atual entram pelo mesmo lugar.
    Linhas sem a coluna CATEGORIA recebem a categoria do mesmo produto (SEQPRODUTO) já conhecida na base;
    produto novo fica com a MARCA da SQL, se ela vier, ou como SEM CATEGORIA.
    """
    meses_novos = set(nova["PERIODO"].unique().tolist())
    # Categoria de cada produto já conhecida: base guardada inteira (antes de tirar os meses trocados)
    # mais as linhas novas que vieram com a coluna CATEGORIA.
    fontes = [nova.loc[nova["CAT_FIXA"], ["SKU", "CATEGORIA"]]] if "CAT_FIXA" in nova.columns else []
    if antiga is not None and len(antiga):
        fontes.insert(0, antiga[["SKU", "CATEGORIA"]].astype({"CATEGORIA": "string"}))
    conhecida = (pd.concat(fontes).dropna(subset=["CATEGORIA"])
                 .loc[lambda x: x["CATEGORIA"] != "SEM CATEGORIA"]
                 .drop_duplicates("SKU", keep="last").set_index("SKU")["CATEGORIA"]) if fontes else pd.Series(dtype="string")
    nova = nova.copy()
    if "CAT_FIXA" in nova.columns:
        livre = ~nova["CAT_FIXA"]
        achada = nova.loc[livre, "SKU"].map(conhecida)
        nova.loc[livre, "CATEGORIA"] = achada.fillna(nova.loc[livre, "CATEGORIA"])
        nova = nova.drop(columns="CAT_FIXA")
    partes = [nova]
    mantidos = []
    if antiga is not None and len(antiga):
        resto = antiga[~antiga["PERIODO"].isin(meses_novos)].copy()
        if "DATA" not in resto.columns:
            resto["DATA"] = pd.NaT
        mantidos = sorted(resto["PERIODO"].unique().tolist())
        partes.insert(0, resto)
    cols = list(nova.columns)
    df = pd.concat([p[cols].assign(**{c: p[c].astype(str) for c in
                                      ["CLIENTE", "CIDADE", "EQUIPE", "VENDEDOR", "ITEM", "TIPOVENDA", "CANAL_PG"]},
                                   CATEGORIA=p["CATEGORIA"].astype("string"))
                    for p in partes], ignore_index=True)
    df["DATA"] = pd.to_datetime(df["DATA"], errors="coerce")

    ainda_sem = df["CATEGORIA"].isna() & df["PERIODO"].isin(meses_novos)
    info = {"meses_novos": sorted(meses_novos), "meses_mantidos": mantidos,
            "sem_categoria_itens": sorted(df.loc[ainda_sem, "ITEM"].unique().tolist())[:20],
            "sem_categoria_valor": float(df.loc[ainda_sem & df["BASE"], "VALOR"].sum())}
    df["CATEGORIA"] = df["CATEGORIA"].fillna("SEM CATEGORIA")
    # As categorias fora do app (Herbal, Aussie, Phebo) ficam guardadas para o app lembrar dos produtos delas;
    # saem das análises em marcar_top.
    info["fora_categoria"] = int(df["CATEGORIA"].isin(C.CATEGORIAS_FORA).sum())
    for c in ["CLIENTE", "CIDADE", "EQUIPE", "VENDEDOR", "ITEM", "CATEGORIA", "TIPOVENDA", "CANAL_PG"]:
        df[c] = df[c].astype(str).astype("category")
    df = df.sort_values(["PERIODO"], kind="stable").reset_index(drop=True)
    info["linhas_usadas"] = int(df.loc[df["PERIODO"].isin(meses_novos), "BASE"].sum())
    info["total_novos"] = float(df.loc[df["PERIODO"].isin(meses_novos) & df["BASE"], "VALOR"].sum())
    info["meses"] = sorted(df["PERIODO"].unique().tolist())
    return df, info


def mes_em_andamento(df: pd.DataFrame) -> tuple[int, int] | None:
    """Se o último mês da base ainda não fechou, devolve (mês, último dia com venda). Precisa da DATAVENDA."""
    if df is None or df.empty or "DATA" not in df.columns:
        return None
    ult = int(df["PERIODO"].max())
    datas = df.loc[df["PERIODO"] == ult, "DATA"].dropna()
    if datas.empty:
        return None
    fim = datas.max()
    if fim.day >= fim.days_in_month:
        return None
    return ult, int(fim.day)


def ate_o_dia(df: pd.DataFrame, periodo: int, dia: int) -> tuple[pd.DataFrame, bool]:
    """Para comparar um mês em andamento: nos outros meses, fica só a venda do dia 1 até o mesmo dia.

    Só corta quando os 3 meses de comparação têm a data da venda; senão devolve a base inteira e False.
    """
    if "DATA" not in df.columns:
        return df, False
    data = df["DATA"]
    com_data = set(df.loc[data.notna(), "PERIODO"].unique().tolist())
    refs = [soma_meses(periodo, -i) for i in range(1, C.MESES_MEDIA + 1)]
    if not set(refs) <= com_data:  # sem a data nos 3 meses de comparação, não dá para comparar dia a dia
        return df, False
    cortar = (df["PERIODO"] != periodo) & df["PERIODO"].isin(com_data)
    manter = ~cortar | (data.dt.day <= dia)
    return df[manter], True


def ler_vendas(arquivo, nome: str) -> tuple[pd.DataFrame, dict]:
    return preparar_vendas(_ler_planilha(arquivo, nome))


def ler_master(arquivo, nome: str) -> pd.DataFrame:
    bruto = _ler_planilha(arquivo, nome)
    bruto.columns = [str(c).strip().upper() for c in bruto.columns]
    faltando = [c for c in C.COLS_MASTER if c not in bruto.columns]
    if faltando:
        raise ValueError("O master data não tem as colunas: " + ", ".join(faltando))
    md = pd.DataFrame({
        "COD_CLIENTE": pd.to_numeric(bruto["COD DEC"], errors="coerce"),
        "REDE": bruto["REDE"].astype(str).str.strip(),
    }).dropna(subset=["COD_CLIENTE"])
    md["COD_CLIENTE"] = md["COD_CLIENTE"].astype("int64")
    return md.drop_duplicates("COD_CLIENTE").reset_index(drop=True)


def ler_metas_planilha(arquivo, nome: str) -> pd.DataFrame:
    """Planilha de metas com colunas MES (ex.: 2026-12, 12/2026 ou Dez/26), EQUIPE, CATEGORIA, META."""
    bruto = _ler_planilha(arquivo, nome)
    bruto.columns = [str(c).strip().upper() for c in bruto.columns]
    for col in ["MES", "EQUIPE", "CATEGORIA", "META"]:
        if col not in bruto.columns:
            raise ValueError(f"A planilha de metas precisa da coluna {col}.")
    curta = {v.upper(): v for v in C.EQUIPE_CURTA.values()}
    curta.update({k.upper(): v for k, v in C.EQUIPE_CURTA.items()})
    out = pd.DataFrame({
        "PERIODO": bruto["MES"].map(_periodo_de_texto),
        "EQUIPE": bruto["EQUIPE"].astype(str).str.strip().str.upper().map(curta),
        "CATEGORIA": bruto["CATEGORIA"].astype(str).str.strip().str.upper(),
        "META": pd.to_numeric(bruto["META"], errors="coerce"),
    })
    ruins = out[out[["PERIODO", "EQUIPE", "META"]].isna().any(axis=1)]
    if len(ruins):
        raise ValueError(f"{len(ruins)} linha(s) da planilha de metas com mês, equipe ou meta inválidos "
                         f"(primeira: linha {ruins.index[0] + 2}).")
    out["PERIODO"] = out["PERIODO"].astype("int32")
    return out[~out["CATEGORIA"].isin(C.CATEGORIAS_FORA)]


def _periodo_de_texto(v) -> int | None:
    if isinstance(v, pd.Timestamp) or hasattr(v, "year"):
        return v.year * 100 + v.month
    s = str(v).strip().upper()
    m = re.match(r"^(\d{4})[-/](\d{1,2})", s)
    if m:
        return int(m.group(1)) * 100 + int(m.group(2))
    m = re.match(r"^(\d{1,2})[-/](\d{4})$", s)
    if m:
        return int(m.group(2)) * 100 + int(m.group(1))
    m = re.match(r"^([A-ZÇ]{3})[A-ZÇ]*[-/ ]?(\d{2,4})$", s)
    if m:
        abre = [x.upper() for x in MESES_PT]
        if m.group(1) in abre:
            ano = int(m.group(2))
            ano = ano + 2000 if ano < 100 else ano
            return ano * 100 + abre.index(m.group(1)) + 1
    return None


# --------------------------------------------------------------------------- gravação
def salvar(df: pd.DataFrame, caminho: Path) -> None:
    PASTA.mkdir(parents=True, exist_ok=True)
    tmp = caminho.with_suffix(".tmp")
    df.to_parquet(tmp, index=False)
    tmp.replace(caminho)


def carregar(caminho: Path) -> pd.DataFrame | None:
    if caminho.exists():
        return pd.read_parquet(caminho)
    return None


def metas_vazias() -> pd.DataFrame:
    return pd.DataFrame({"PERIODO": pd.Series(dtype="int32"), "EQUIPE": pd.Series(dtype="object"),
                         "CATEGORIA": pd.Series(dtype="object"), "META": pd.Series(dtype="float64")})


def gravar_metas_mes(metas: pd.DataFrame, periodo: int, novas: pd.DataFrame) -> pd.DataFrame:
    """Troca as metas de um mês pelas novas (formato longo) e devolve a tabela completa."""
    base = metas[metas["PERIODO"] != periodo] if metas is not None else metas_vazias()
    novas = novas.copy()
    novas["PERIODO"] = periodo
    novas = novas[novas["META"].fillna(0) != 0]
    return pd.concat([base, novas[["PERIODO", "EQUIPE", "CATEGORIA", "META"]]], ignore_index=True)


def juntar_metas(metas: pd.DataFrame | None, novas: pd.DataFrame) -> pd.DataFrame:
    """Planilha de metas enviada substitui os meses que ela traz."""
    base = metas if metas is not None else metas_vazias()
    base = base[~base["PERIODO"].isin(novas["PERIODO"].unique())]
    return pd.concat([base, novas], ignore_index=True)


# --------------------------------------------------------------------------- cálculos
def canal(canal_pg: str) -> str:
    """Agrupa o CANAL PG da base: Americanas, Febrafar, Farmarcas, Alimentar, Farma (farma, farma rede e as demais
    associações), Perfumaria ou Outros (atacado, CK, C&C e o resto)."""
    c = str(canal_pg).strip().upper()
    if c.startswith("AMERICANAS"):
        return "Americanas"
    if c.startswith("FEBRAFAR"):
        return "Febrafar"
    if c.startswith("FARMARCAS"):
        return "Farmarcas"
    if c.startswith("ALIMENTAR"):
        return "Alimentar"
    if c.startswith(("FARMA", "ASSOCIACAO", "ASSOCIAÇÃO")):
        return "Farma"
    if c.startswith("PERFUMARIA"):
        return "Perfumaria"
    return "Outros"


CANAIS = ["Alimentar", "Farma", "Americanas", "Febrafar", "Farmarcas", "Perfumaria", "Outros"]


def marcar_top(vendas: pd.DataFrame, master: pd.DataFrame | None) -> pd.DataFrame:
    """Aplica o master data: marca os clientes das redes de Top Contas e trata as redes que contam tudo.

    Apoio e Super Nosso (C.REDES_TUDO) entram com toda a venda, de qualquer equipe e qualquer tipo de venda,
    menos VENDAS. Essa venda fica na equipe definida em C.EQUIPE_REDES_TUDO.
    """
    if "CANAL_PG" in vendas.columns:
        mapa = {c: canal(c) for c in vendas["CANAL_PG"].astype(str).unique()}
        vendas = vendas.assign(CANAL=vendas["CANAL_PG"].astype(str).map(mapa).astype("category"))
    if "DATA" not in vendas.columns:  # base guardada antes da coluna DATAVENDA
        vendas = vendas.assign(DATA=pd.NaT)
    if "CATEGORIA" in vendas.columns:
        vendas = vendas[~vendas["CATEGORIA"].astype(str).isin(C.CATEGORIAS_FORA)]
    if C.VENDEDORES_FORA:
        vendas = vendas[~vendas["VENDEDOR"].astype(str).str.strip().str.upper().isin(C.VENDEDORES_FORA)]
    if "BASE" not in vendas.columns:  # base salva antes desta regra
        vendas = vendas.assign(BASE=True)
    else:
        # Equipes e nomes curtos vêm dos Secrets: aplica de novo ao carregar, para valer sem reenviar a base
        # (ex.: a equipe de um supervisor que saiu passa a somar em outra).
        # mapeia só os nomes distintos (poucas equipes), não as 800 mil linhas uma a uma
        eq = vendas["EQUIPE"].astype("category")
        novos = {c: C.EQUIPE_CURTA.get(str(c).strip().upper(), str(c).strip()) for c in eq.cat.categories}
        vendas = vendas.assign(EQUIPE=eq.map(novos).astype(str).astype("category"))
        if "TIPOVENDA" in vendas.columns:
            vendas = vendas.assign(BASE=vendas["TIPOVENDA"].astype(str).isin(C.TIPOS_VENDA)
                                   & vendas["EQUIPE"].astype(str).isin(set(C.EQUIPE_CURTA.values())))
    if master is None or master.empty:
        return vendas[vendas["BASE"]].assign(TOP=False)
    cods = set(master["COD_CLIENTE"])
    tudo = set(master.loc[master["REDE"].str.upper().isin(C.REDES_TUDO), "COD_CLIENTE"])
    eh_tudo = vendas["COD_CLIENTE"].isin(tudo)
    v = vendas[vendas["BASE"] | eh_tudo].copy()
    eh_tudo = v["COD_CLIENTE"].isin(tudo)
    if C.EQUIPE_REDES_TUDO:
        eq = v["EQUIPE"].astype(str)
        eq[eh_tudo] = C.EQUIPE_REDES_TUDO
        v["EQUIPE"] = eq.astype("category")
    v["TOP"] = v["COD_CLIENTE"].isin(cods)
    equipes = set(C.EQUIPE_CURTA.values())
    return v[v["EQUIPE"].astype(str).isin(equipes)].reset_index(drop=True)


def participacao_media(vendas: pd.DataFrame) -> pd.DataFrame:
    """% de cada categoria na venda da equipe, pela média mensal (linhas: categoria; colunas: equipe)."""
    n = vendas["PERIODO"].nunique() or 1
    p = vendas.pivot_table(index="CATEGORIA", columns="EQUIPE", values="VALOR",
                           aggfunc="sum", fill_value=0, observed=True) / n
    return p.div(p.sum(), axis=1).fillna(0)


def mix_vs_media(df: pd.DataFrame, meses: list[int]) -> tuple[pd.DataFrame, list[int]]:
    """Participação de cada categoria no período contra a média de participação.

    A média usa os meses da base anteriores ao período escolhido (ex.: para dez, jan a nov), somando a venda
    desses meses: categoria ÷ total. Se não houver meses antes, usa a base inteira.
    """
    todos = sorted(df["PERIODO"].unique().tolist())
    # Sem meses antes do período (ex.: jan a nov com a base começando em jan), não há com o que comparar.
    ref = [p for p in todos if p < min(meses)][-C.MESES_MEDIA:]
    atual = _soma(df[df["PERIODO"].isin(meses)], "CATEGORIA")
    media = _soma(df[df["PERIODO"].isin(ref)], "CATEGORIA")
    t = pd.DataFrame({"vendido": atual, "base": media}).fillna(0)
    t = t[~t.index.isin(C.CATEGORIAS_FORA)]
    tot_a, tot_m = t["vendido"].sum(), t["base"].sum()
    t["part"] = t["vendido"] / tot_a if tot_a else float("nan")
    t["media"] = t["base"] / tot_m if tot_m else float("nan")
    t["dif"] = t["part"] - t["media"]
    return t.sort_values("media", ascending=False), ref


def venda_positivacao(df: pd.DataFrame, meses: list[int]) -> tuple[pd.DataFrame, list[int], list[int]]:
    """Por categoria: venda (R$) e positivação (clientes distintos com compra) no período, contra a média mensal
    dos meses anteriores ao período e contra o período anterior de mesmo tamanho.

    Com vários meses, venda e clientes do período são médias por mês, para comparar com a média mensal.
    """
    todos = sorted(df["PERIODO"].unique().tolist())
    # Sem meses antes do período (ex.: jan a nov com a base começando em jan), não há com o que comparar.
    ref = [p for p in todos if p < min(meses)][-C.MESES_MEDIA:]
    ant = periodo_anterior(meses)
    if not set(ant) <= set(todos):
        ant = []
    base = df.assign(CAT=df["CATEGORIA"].astype(str))
    venda_m = base.groupby(["PERIODO", "CAT"])["VALOR"].sum().unstack(fill_value=0)
    por_cli = base.groupby(["PERIODO", "CAT", "COD_CLIENTE"])["VALOR"].sum()
    cli_m = (por_cli > 0).groupby(level=[0, 1]).sum().unstack(fill_value=0)

    def media(tab, periodos):
        if not periodos:
            return pd.Series(dtype="float64")
        return tab.reindex(periodos).fillna(0).mean()

    t = pd.DataFrame({
        "vendido": venda_m.reindex(meses).fillna(0).sum(),
        "venda_mes": media(venda_m, meses), "venda_media": media(venda_m, ref), "venda_ant": media(venda_m, ant),
        "cli_mes": media(cli_m, meses), "cli_media": media(cli_m, ref), "cli_ant": media(cli_m, ant),
    }).fillna(0)
    t = t[~t.index.isin(C.CATEGORIAS_FORA)]
    for a, b in [("venda_mes", "venda_media"), ("venda_mes", "venda_ant"), ("cli_mes", "cli_media"), ("cli_mes", "cli_ant")]:
        t[f"{a}/{b}"] = [(x / y - 1) if y else float("nan") for x, y in zip(t[a], t[b])]
    return t.sort_values("vendido", ascending=False), ref, ant


def periodo_anterior(meses: list[int]) -> list[int]:
    """Mesmo tamanho de período, imediatamente antes (out–dez -> jul–set)."""
    if not meses:
        return []
    ini, fim = min(meses), max(meses)
    span = 0
    p = ini
    while p <= fim:
        span += 1
        p = soma_meses(p, 1)
    return [soma_meses(m, -span) for m in meses]


def _soma(df: pd.DataFrame, col: str) -> pd.Series:
    """Soma de VALOR por coluna, com índice em texto (evita erro ao juntar categorias diferentes)."""
    s = df.groupby(df[col].astype(str))["VALOR"].sum()
    s.index = s.index.astype(str)
    return s


def _var(atual: float, antes: float) -> float | None:
    if antes is None or abs(antes) < 1e-9:
        return None
    return atual / antes - 1


def kpis(df: pd.DataFrame, meses: list[int], metas: pd.DataFrame | None, base_meses: int = 6) -> dict:
    """df já filtrado por equipe/vendedor/escopo de clientes (todos os meses)."""
    atual = df[df["PERIODO"].isin(meses)]
    ant_meses = periodo_anterior(meses)
    ant = df[df["PERIODO"].isin(ant_meses)]
    tem_ant = bool(ant_meses) and set(ant_meses) <= set(df["PERIODO"].unique())

    vendido = float(atual["VALOR"].sum())
    vend_ant = float(ant["VALOR"].sum()) if tem_ant else None
    meta = float(metas["META"].sum()) if metas is not None and len(metas) else None

    por_mes = []
    for m in sorted(meses):
        v = float(atual.loc[atual["PERIODO"] == m, "VALOR"].sum())
        mt = float(metas.loc[metas["PERIODO"] == m, "META"].sum()) if metas is not None and len(metas) else 0
        por_mes.append((m, v / mt if mt else None))

    cli = atual.groupby("COD_CLIENTE", observed=True)["VALOR"].sum()
    compraram = int((cli > 0).sum())
    fim = max(meses) if meses else None
    # Clientes ativos: últimos 6 meses até o fim do período, e no mínimo o período inteiro.
    janela = sorted(set([soma_meses(fim, -i) for i in range(base_meses)] + list(meses))) if fim else []
    base = df[df["PERIODO"].isin(janela)].groupby("COD_CLIENTE", observed=True)["VALOR"].sum()
    na_base = int((base > 0).sum())

    return {
        "vendido": vendido, "meta": meta,
        "ating": vendido / meta if meta else None, "por_mes": por_mes,
        "vend_ant": vend_ant, "dif_ant": (vendido - vend_ant) if vend_ant is not None else None,
        "var_ant": _var(vendido, vend_ant) if vend_ant is not None else None,
        "meses_ant": ant_meses if tem_ant else [],
        "compraram": compraram, "na_base": na_base, "base_meses": len(janela),
    }


def insights(df: pd.DataFrame, mes: int, n: int = 2) -> list[dict]:
    """Categorias que mais cresceram e mais caíram de um mês para o anterior."""
    ant = soma_meses(mes, -1)
    if ant not in set(df["PERIODO"].unique()):
        return []
    a = df[df["PERIODO"] == mes]
    b = df[df["PERIODO"] == ant]
    ca = _soma(a, "CATEGORIA")
    cb = _soma(b, "CATEGORIA")
    comp = pd.DataFrame({"atual": ca, "ant": cb}).fillna(0)
    comp["dif"] = comp["atual"] - comp["ant"]
    comp["var"] = comp.apply(lambda r: _var(r["atual"], r["ant"]), axis=1)

    out = []
    for direcao, linhas in (("up", comp[comp["dif"] > 0].nlargest(n, "dif")),
                            ("down", comp[comp["dif"] < 0].nsmallest(n, "dif"))):
        for cat, r in linhas.iterrows():
            out.append({"categoria": cat, "dir": direcao, "dif": r["dif"], "var": r["var"],
                        "texto": _explicar(a[a["CATEGORIA"].astype(str) == cat], b[b["CATEGORIA"].astype(str) == cat], direcao, r["dif"])})
    return out


def _explicar(a: pd.DataFrame, b: pd.DataFrame, direcao: str, dif_total: float) -> dict:
    """Item que mais puxou a alta ou a queda da categoria, e o que aconteceu com os clientes."""
    ia = _soma(a, "ITEM")
    ib = _soma(b, "ITEM")
    itens = pd.DataFrame({"a": ia, "b": ib}).fillna(0)
    itens["d"] = itens["a"] - itens["b"]
    item = itens["d"].idxmax() if direcao == "up" else itens["d"].idxmin()
    r = itens.loc[item]
    v = _var(r["a"], r["b"])
    peso = r["d"] / dif_total if dif_total else 0
    palavra = "alta" if direcao == "up" else "queda"
    if v is None or v > 2:
        frase = f"Vendeu {moeda(r['d'])} a mais que no mês anterior"
    else:
        frase = f"{'Subiu' if v >= 0 else 'Caiu'} {abs(v):.0%} ({moeda(r['d'], sinal=True)})"
    frase += f", {'toda a ' + palavra if peso >= 0.95 else f'{peso:.0%} da ' + palavra} da categoria."

    cli_a = set(a.loc[a["VALOR"] > 0, "COD_CLIENTE"])
    cli_b = set(b.loc[b["VALOR"] > 0, "COD_CLIENTE"])
    clientes = ""
    if direcao == "down":
        k = len(cli_b - cli_a)
        if k:
            clientes = f"{k:,}".replace(",", ".") + f" cliente{'s' if k > 1 else ''} que compraram no mês anterior não compraram a categoria."
    else:
        k = len(cli_a - cli_b)
        if k:
            clientes = f"{k:,}".replace(",", ".") + f" cliente{'s' if k > 1 else ''} compraram a categoria e não tinham comprado no mês anterior."
    return {"item": str(item), "frase": frase, "clientes": clientes}


def moeda(v: float | None, sinal: bool = False) -> str:
    """R$ 8,62 mi / R$ 418 mil / R$ 950."""
    if v is None or pd.isna(v):
        return "—"
    s = "+" if sinal and v > 0 else ("-" if v < 0 else "")
    a = abs(v)
    if a >= 1e6:
        txt = f"{a / 1e6:,.2f} mi"
    elif a >= 1e3:
        txt = f"{a / 1e3:,.0f} mil"
    else:
        txt = f"{a:,.0f}"
    txt = txt.replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{s}R$ {txt}"


def pct(v: float | None, sinal: bool = False, casas: int = 0) -> str:
    if v is None or pd.isna(v):
        return "—"
    s = "+" if sinal and v > 0 else ""
    return (s + f"{v * 100:.{casas}f}%").replace(".", ",")


def _encurtar(txt: str, n: int = 34) -> str:
    txt = str(txt).strip()
    return txt if len(txt) <= n else txt[: n - 1].rstrip() + "…"


def tabela_categorias(df: pd.DataFrame, meses: list[int], metas: pd.DataFrame | None) -> pd.DataFrame:
    atual = df[df["PERIODO"].isin(meses)]
    ant_meses = periodo_anterior(meses)
    tem_ant = bool(ant_meses) and set(ant_meses) <= set(df["PERIODO"].unique())
    v = _soma(atual, "CATEGORIA").rename("vendido")
    t = v.to_frame()
    if metas is not None and len(metas):
        mm = metas.groupby(metas["CATEGORIA"].astype(str))["META"].sum().rename("meta")
        t = t.join(mm, how="outer")
    else:
        t["meta"] = float("nan")
    if tem_ant:
        va = _soma(df[df["PERIODO"].isin(ant_meses)], "CATEGORIA")
        t = t.join(va.rename("anterior"), how="left")
    else:
        t["anterior"] = float("nan")
    t["vendido"] = t["vendido"].fillna(0)
    t["ating"] = t["vendido"] / t["meta"]
    t["var"] = t["vendido"] / t["anterior"] - 1
    t = t[~t.index.isin(C.CATEGORIAS_FORA)]
    return t.sort_values("vendido", ascending=False)


def _itens_queda(cat: pd.DataFrame, hist: pd.DataFrame, n_meses: int, janela: int, n: int = 5) -> list:
    """Itens que mais caíram em R$ por mês contra a média dos meses anteriores (ainda vendendo ou não)."""
    a = cat.groupby(cat["ITEM"].astype(str))["VALOR"].sum() / max(n_meses, 1)
    b = hist.groupby(hist["ITEM"].astype(str))["VALOR"].sum() / janela
    d = pd.DataFrame({"a": a, "b": b}).fillna(0)
    d["d"] = d["a"] - d["b"]
    d = d[(d["d"] < 0) & (d["a"] > 0)].sort_values("d").head(n)  # os que pararam de vez vão na outra lista
    return [(i, float(r["a"]), float(r["b"]), float(r["d"])) for i, r in d.iterrows()]


def detalhe_categoria(df: pd.DataFrame, meses: list[int], categoria: str, janela: int = 3) -> dict:
    atual = df[df["PERIODO"].isin(meses)]
    cat = atual[atual["CATEGORIA"].astype(str) == categoria]
    top = _soma(cat, "ITEM").sort_values(ascending=False).head(3)

    antes = [soma_meses(min(meses), -i) for i in range(1, janela + 1)]
    hist = df[(df["PERIODO"].isin(antes)) & (df["CATEGORIA"].astype(str) == categoria)]
    cli_hist = set(hist.loc[hist["VALOR"] > 0, "COD_CLIENTE"])
    cli_cat = set(cat.loc[cat["VALOR"] > 0, "COD_CLIENTE"])
    itens_hist = set(hist.loc[hist["VALOR"] > 0, "SKU"])
    itens_cat = set(cat.loc[cat["VALOR"] > 0, "SKU"])
    cli_todos = set(atual.loc[atual["VALOR"] > 0, "COD_CLIENTE"])

    sem = cli_hist - cli_cat
    hist_tot = df[df["PERIODO"].isin(antes)]
    parados_valor = (hist[hist["SKU"].isin(itens_hist - itens_cat)]
                     .groupby(hist["ITEM"].astype(str))["VALOR"].sum().sort_values(ascending=False) / janela)
    return {
        "top": [(str(i), float(v)) for i, v in top.items()],
        "sem_compra": len(sem),
        # Venda em R$ (para as equipes avaliadas por valor)
        "sem_compra_valor": float(hist.loc[hist["COD_CLIENTE"].isin(sem), "VALOR"].sum()) / janela,
        "parados_valor": [(str(i), float(v)) for i, v in parados_valor.items()],
        "itens_queda": _itens_queda(cat, hist, len(meses), janela),
        "part": float(cat["VALOR"].sum()) / float(atual["VALOR"].sum()) if float(atual["VALOR"].sum()) else None,
        "part_antes": (float(hist["VALOR"].sum()) / float(hist_tot["VALOR"].sum())
                       if float(hist_tot["VALOR"].sum()) else None),
        "itens_parados": len(itens_hist - itens_cat),
        "lista_parados": (hist[hist["SKU"].isin(itens_hist - itens_cat)]
                          .groupby(hist["ITEM"].astype(str))["VALOR"].sum().sort_values(ascending=False)
                          .index.tolist()),
        "positivacao": len(cli_cat) / len(cli_todos) if cli_todos else None,
        "janela": janela,
    }
