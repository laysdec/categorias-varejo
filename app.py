"""Categorias — acompanhamento das categorias do varejo DecMinas.

Painel: filtros (meses, equipe, canal, clientes), cartões, insights do mês e tabela por categoria.
Administração (só a administradora): atualizar base de vendas, master data e metas.
"""
from __future__ import annotations

import base64
import html
import io
import os
from pathlib import Path

import pandas as pd
import streamlit as st

import importlib
import sys
import hashlib


def _recarregar_modulos() -> None:
    """Quando o código é atualizado no GitHub, o Streamlit Cloud roda o app.py novo mas mantém na memória os
    módulos antigos (config, dados, alerta, persist), e a mistura quebra até um Reboot. Aqui eles são
    recarregados sempre que o arquivo muda."""
    pasta = Path(__file__).parent
    marcas = sys.modules.setdefault("_categorias_versoes", type(sys)("_categorias_versoes")).__dict__
    for nome in ["config", "persist", "dados", "alerta"]:
        arq = pasta / f"{nome}.py"
        try:
            marca = hashlib.md5(arq.read_bytes()).hexdigest()
        except OSError:
            continue
        if nome in sys.modules and marcas.get(nome) not in (None, marca):
            # muda um, recarrega os que dependem dele também
            for dep in ["config", "persist", "dados", "alerta"][["config", "persist", "dados", "alerta"].index(nome):]:
                if dep in sys.modules:
                    importlib.reload(sys.modules[dep])
                    marcas[dep] = hashlib.md5((pasta / f"{dep}.py").read_bytes()).hexdigest()
            break
        marcas[nome] = marca


_recarregar_modulos()

import alerta as A  # noqa: E402
import config as C  # noqa: E402
import dados as D  # noqa: E402
import persist  # noqa: E402
from dados import moeda, pct, rotulo  # noqa: E402


def n(x) -> str:
    """1234567 -> 1.234.567"""
    return f"{int(x):,}".replace(",", ".")

st.set_page_config(page_title="Categorias", page_icon="📊", layout="wide")

# --------------------------------------------------------------------------- visual
# Versão creme com efeito de vidro (aprovada em dez/2026): fundo creme com luzes suaves, painéis translúcidos,
# azul-marinho nos destaques, rótulos em fonte mono.
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&family=JetBrains+Mono:wght@500;600&display=swap');
html, body, .stApp, [data-testid="stAppViewContainer"] { font-family: Inter, "Segoe UI", Arial, sans-serif; }
.stApp { background:
  radial-gradient(650px 480px at 10% 15%, rgba(255,214,170,.75), rgba(0,0,0,0) 70%),
  radial-gradient(760px 560px at 92% 8%, rgba(150,160,240,.55), rgba(0,0,0,0) 70%),
  radial-gradient(900px 650px at 55% 105%, rgba(120,170,255,.35), rgba(0,0,0,0) 70%),
  linear-gradient(160deg, #F7F1E6 0%, #EFE6D6 60%, #E9E1D3 100%) fixed; }
/* painel principal como vidro fosco */
.block-container { max-width: 1320px; margin-top: 1.2rem; margin-bottom: 1.2rem; padding: 1.4rem 2.2rem 2rem !important;
  border-radius: 28px; background: rgba(255,253,248,.42); border: 1px solid rgba(255,255,255,.85);
  backdrop-filter: blur(22px); -webkit-backdrop-filter: blur(22px);
  box-shadow: 0 30px 70px rgba(60,50,30,.12), inset 0 1px 0 rgba(255,255,255,.9); }
[data-testid="stSidebar"] { background: rgba(255,253,248,.45) !important; border-right: 1px solid rgba(255,255,255,.7) !important;
  backdrop-filter: blur(18px); -webkit-backdrop-filter: blur(18px); }
header[data-testid="stHeader"] { background: transparent; }
.num, .k .v, .big, td { font-variant-numeric: tabular-nums; }
.mono { font: 600 11px "JetBrains Mono", Consolas, monospace; letter-spacing: .16em; color: #6B6F8F; text-transform: uppercase; }
.g { color: #1E7B3C; } .r { color: #C0392B; } .mut { color: #8A8EA8; }
/* topo */
.hero { position: relative; margin: 0 0 8px 0; }
.hero svg { display: block; width: 100%; height: 170px; }
.hero .ml { font: 10px "JetBrains Mono", Consolas, monospace; fill: #9A9EB8; text-anchor: middle; }
.hero .linha { stroke-dasharray: 3000; stroke-dashoffset: 3000; animation: desenha 2.2s ease-out forwards; }
.hero .area, .hero .ponto { opacity: 0; animation: aparece .8s ease-out 1.6s forwards; }
@keyframes desenha { to { stroke-dashoffset: 0; } }
@keyframes aparece { to { opacity: 1; } }
.big { font-size: 54px; font-weight: 300; letter-spacing: -.02em; color: #12123A; margin: 4px 0 10px; line-height: 1.1; }
.big b { font-weight: 700; background: linear-gradient(90deg, #000080, #3C46C8); -webkit-background-clip: text; color: transparent; }
.chip { display: inline-block; border-radius: 6px; padding: 4px 10px; font-size: 13px; margin-right: 14px; }
.chip.g { background: rgba(30,123,60,.12); color: #1E7B3C; } .chip.r { background: #FBE4E1; color: #C0392B; }
.hsub { color: #5B5F7A; font-size: 14px; }
.titulo { font-size: 30px; font-weight: 700; color: #12123A; margin: 4px 0 2px; }
/* filtros */
[data-testid="stWidgetLabel"] p { font: 600 10.5px "JetBrains Mono", Consolas, monospace !important; letter-spacing: .12em;
  text-transform: uppercase; color: #6B6F8F !important; }
[data-baseweb="select"] > div { background: rgba(255,255,255,.55) !important; border: 1px solid rgba(255,255,255,.9) !important;
  border-radius: 20px !important; backdrop-filter: blur(10px); }
[data-baseweb="tag"] { background: #000080 !important; border-radius: 14px !important; }
/* cartões */
.kpis { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin: 6px 0 22px; }
.k { border: 1px solid rgba(255,255,255,.9); border-radius: 14px; padding: 16px 18px; background: rgba(255,255,255,.55);
  backdrop-filter: blur(16px); -webkit-backdrop-filter: blur(16px); box-shadow: 0 8px 24px rgba(60,50,30,.06); }
.k.hi { background: linear-gradient(160deg, rgba(0,0,128,.92), rgba(40,50,190,.85)); border-color: rgba(0,0,128,.6); }
.k.hi .mono, .k.hi .s { color: #C9CCF0; } .k.hi .v { color: #fff; } .k.hi .g { color: #8CF0B8; } .k.hi .r { color: #FFB3AD; }
.k .v { font-size: 28px; font-weight: 650; margin: 8px 0 4px; color: #12123A; }
.k .s { font-size: 12.5px; color: #6B6F8F; }
.sec { margin: 8px 0 10px; }
.insg { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-bottom: 22px; }
.ins { border: 1px solid rgba(255,255,255,.9); border-radius: 14px; padding: 14px 16px; background: rgba(255,255,255,.55);
  backdrop-filter: blur(16px); -webkit-backdrop-filter: blur(16px); box-shadow: 0 8px 24px rgba(60,50,30,.06); }
.ins .lab { font: 600 10.5px "JetBrains Mono", Consolas, monospace; letter-spacing: .14em; }
.ins .cat { font-size: 16px; font-weight: 650; margin: 6px 0 2px; color: #12123A; }
.ins .iv { font-size: 20px; font-weight: 650; color: #12123A; } .ins .iv span { font-size: 13px; margin-left: 4px; }
.ins .it { font-size: 12px; color: #2B2F55; margin-top: 8px; font-weight: 600; }
.ins .ix { font-size: 12px; color: #6B6F8F; margin-top: 2px; line-height: 1.35; }
/* tabela */
.tbl { border: 1px solid rgba(255,255,255,.9); border-radius: 14px; overflow: hidden; background: rgba(255,255,255,.55);
  backdrop-filter: blur(16px); -webkit-backdrop-filter: blur(16px); box-shadow: 0 8px 24px rgba(60,50,30,.06); margin-bottom: 14px; }
.tbl table { width: 100%; border-collapse: collapse; }
.tbl th { font: 600 10.5px "JetBrains Mono", Consolas, monospace; letter-spacing: .12em; color: #7A7E98; text-align: left;
  padding: 12px 18px; border-bottom: 1px solid rgba(0,0,0,.06); background: transparent; }
.tbl th.grp2 { color: #000080; text-align: center; border-bottom: 2px solid #000080; padding-bottom: 6px; }
.tbl td { padding: 11px 18px; border-bottom: 1px solid rgba(0,0,0,.05); font-size: 14px; color: #1A1C2E; }
.tbl tr:last-child td { border-bottom: none; }
.tbl .n { text-align: right; }
div[data-testid="stExpander"] { background: rgba(255,255,255,.55); border-radius: 12px; border: 1px solid rgba(255,255,255,.9);
  backdrop-filter: blur(16px); -webkit-backdrop-filter: blur(16px); }
.card { border: 1px solid rgba(255,255,255,.9); border-radius: 14px; padding: 16px 18px; background: rgba(255,255,255,.55); }
</style>
""", unsafe_allow_html=True)


def faixa(titulo: str, sub: str) -> None:
    """Título de página no estilo creme: rótulo mono pequeno e título grande."""
    st.markdown(f'<div class="mono">{sub}</div><div class="titulo">{titulo}</div>', unsafe_allow_html=True)


# --------------------------------------------------------------------------- acesso
def email_logado() -> str | None:
    try:
        e = st.user.get("email") if hasattr(st, "user") else None
        return str(e).lower() if e else None
    except Exception:
        return None


def eh_admin() -> bool:
    if st.session_state.get("admin"):
        return True
    e = email_logado()
    if e and e in {x.lower() for x in C.ADMINS}:
        st.session_state["admin"] = True
        return True
    return False


# --------------------------------------------------------------------------- dados
def _mtime(p) -> float:
    return p.stat().st_mtime if p.exists() else 0.0


@st.cache_resource(show_spinner=False, max_entries=1)
def carregar_tudo(m1: float, m2: float, m3: float, versao: str):
    """Os parâmetros só servem para refazer a leitura quando um arquivo ou a regra (versao) muda.

    cache_resource devolve a mesma tabela a cada clique (cache_data copiaria as 800 mil linhas toda vez).
    Ninguém altera a tabela depois de carregada: os filtros sempre criam uma nova."""
    vendas = D.carregar(D.ARQ_VENDAS)
    master = D.carregar(D.ARQ_MASTER)
    metas = D.carregar(D.ARQ_METAS)
    if vendas is not None:
        vendas = D.marcar_top(vendas, master)
    return vendas, master, metas


@st.cache_resource(show_spinner="Trazendo a base guardada…")
def restaurar_guardados() -> list[str]:
    """Quando o app liga de novo, traz do repositório privado de dados os arquivos que sumiram do disco."""
    faltando = [p.name for p in (D.ARQ_VENDAS, D.ARQ_MASTER, D.ARQ_METAS, A.ARQ_ENVIOS) if not p.exists()]
    if not faltando or not persist.ativo():
        return []
    try:
        return persist.restaurar(D.PASTA, faltando)
    except Exception:
        return []


def guardar(caminho) -> None:
    """Depois de salvar no disco, guarda uma cópia no repositório privado de dados."""
    if not persist.ativo():
        st.warning("Cópia não guardada: faltam GITHUB_TOKEN e GITHUB_REPO_DADOS nos Secrets. "
                   "Se o app dormir ou reiniciar, será preciso enviar este arquivo de novo.")
        return
    try:
        with st.spinner("Guardando uma cópia no GitHub…"):
            persist.salvar([caminho], mensagem=f"Atualiza {caminho.name}")
        st.caption("Cópia guardada no GitHub. Se o app dormir ou reiniciar, ele volta com estes dados.")
    except Exception as e:
        st.warning(f"Arquivo salvo no app, mas a cópia no GitHub falhou: {e}")


def _chave_dados() -> tuple:
    return (_mtime(D.ARQ_VENDAS), _mtime(D.ARQ_MASTER), _mtime(D.ARQ_METAS), _versao_regras())


def dados_atuais():
    restaurar_guardados()
    return carregar_tudo(*_chave_dados())


def _filtrar(equipe: str, canal: str, escopo: str):
    vendas = dados_atuais()[0]
    df = vendas if equipe == "Todas as equipes" else vendas[vendas["EQUIPE"] == equipe]
    if canal != "Todos os canais" and "CANAL" in df.columns:
        df = df[df["CANAL"] == canal]
    if escopo == "Só varejo":
        df = df[~df["TOP"]]
    elif escopo == "Só redes Top Contas":
        df = df[df["TOP"]]
    return vendas, df


@st.cache_data(show_spinner=False, max_entries=300)
def calculos(chave: tuple, meses: tuple, equipe: str, canal: str, escopo: str) -> dict | None:
    """Tudo o que o painel calcula para um filtro. Guardado por filtro: voltar a um filtro já visto é imediato.
    chave muda quando a base ou as regras mudam."""
    vendas, df = _filtrar(equipe, canal, escopo)
    if df.empty:
        return None
    meses = list(meses)
    serie = df.groupby("PERIODO")["VALOR"].sum().sort_index()
    andamento = D.mes_em_andamento(vendas)
    ate_dia = None
    if andamento and meses == [andamento[0]]:
        df, cortou = D.ate_o_dia(df, *andamento)
        if cortou:
            ate_dia = andamento[1]
    vp, ref, ant_vp = D.venda_positivacao(df, meses)
    return {
        "serie": serie, "andamento": andamento, "ate_dia": ate_dia,
        "k": D.kpis(df, meses, None), "vp": vp, "ref": ref,
        "media_mensal": float(df[df["PERIODO"].isin(ref)]["VALOR"].sum()) / len(ref) if ref else 0,
        "ins": D.insights(df, meses[-1]),
    }


@st.cache_data(show_spinner=False, max_entries=300)
def detalhe(chave: tuple, meses: tuple, equipe: str, canal: str, escopo: str, cat: str, ate_dia) -> dict:
    vendas, df = _filtrar(equipe, canal, escopo)
    if ate_dia:
        df, _ = D.ate_o_dia(df, int(max(meses)), ate_dia)
    return D.detalhe_categoria(df, list(meses), cat)


def _versao_regras() -> str:
    """Muda sempre que dados.py ou config.py mudam, para o app não usar a base processada com regras antigas."""
    import hashlib
    h = hashlib.md5()
    for arq in ("dados.py", "config.py"):
        try:
            h.update((Path(__file__).parent / arq).read_bytes())
        except Exception:
            pass
    try:
        h.update(repr(sorted(C.EQUIPE_CURTA.items())).encode())
        h.update(repr(sorted(C.VENDEDORES_FORA)).encode() + str(C.EQUIPE_REDES_TUDO).encode())
    except Exception:
        pass
    return h.hexdigest()


# --------------------------------------------------------------------------- painel
ESCOPOS = ["Todos os clientes", "Só varejo", "Só redes Top Contas"]


def pill_var(v, casas=0):
    if v is None or pd.isna(v):
        return ""
    return f'<span class="{"g" if v >= 0 else "r"}">{pct(v, sinal=True, casas=casas)}</span>'


def dif_txt(v):
    """Diferença em R$ com cor; 'igual' se quase não mudou."""
    if v is None or pd.isna(v):
        return '<span class="mut">—</span>'
    if abs(v) < 500:
        return '<span class="mut">igual</span>'
    return f'<span class="{"g" if v > 0 else "r"}">{moeda(v, sinal=True)}</span>'


def var_txt(v):
    """Variação com cor: verde se subiu, vermelho se caiu, 'igual' se quase não mudou."""
    if v is None or pd.isna(v):
        return '<span class="mut">—</span>'
    if abs(v) < 0.005:
        return '<span class="mut">igual</span>'
    return f'<span class="{"g" if v > 0 else "r"}">{pct(v, sinal=True)}</span>'


def grafico_topo(serie: pd.Series, meses: list[int]) -> str:
    """Linha da venda de cada mês (desenha ao abrir a página e fica parada). serie: venda por mês."""
    if len(serie) < 2:
        return ""
    W, H, TOPO, BASE = 1200, 170, 18, 140
    mn, mx = float(serie.min()), float(serie.max())
    alt = (mx - mn) or 1.0
    pts = [(i * W / (len(serie) - 1), BASE - (float(v) - mn) / alt * (BASE - TOPO)) for i, v in enumerate(serie)]
    d = f"M{pts[0][0]:.0f},{pts[0][1]:.0f}"
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        cx = (x0 + x1) / 2
        d += f" C{cx:.0f},{y0:.0f} {cx:.0f},{y1:.0f} {x1:.0f},{y1:.0f}"
    rot = "".join(f'<text x="{min(max(x, 12), W - 12):.0f}" y="{H - 6}" class="ml">{rotulo(p)[:3].lower()}</text>'
                  for (x, _), p in zip(pts, serie.index))
    marcas = "".join(f'<circle class="ponto" cx="{x:.0f}" cy="{y:.0f}" r="5" fill="#000080"/>'
                     f'<circle class="ponto" cx="{x:.0f}" cy="{y:.0f}" r="12" fill="#3C46C8" opacity=".15"/>'
                     for (x, y), p in zip(pts, serie.index) if p in meses)
    return (f'<svg viewBox="-10 0 {W + 20} {H}" preserveAspectRatio="none">'
            '<defs><linearGradient id="lg" x1="0" x2="1"><stop offset="0" stop-color="#000080" stop-opacity=".25"/>'
            '<stop offset="1" stop-color="#3C46C8" stop-opacity=".9"/></linearGradient>'
            '<linearGradient id="ar" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#000080" stop-opacity=".10"/>'
            '<stop offset="1" stop-color="#000080" stop-opacity="0"/></linearGradient></defs>'
            f'<path class="area" d="{d} L{W},{BASE + 6} L0,{BASE + 6} Z" fill="url(#ar)"/>'
            f'<path class="linha" d="{d}" fill="none" stroke="url(#lg)" stroke-width="2.5"/>{marcas}{rot}</svg>')


def painel():
    with st.spinner("Carregando a base…"):
        vendas, master, metas = dados_atuais()
    if vendas is None or vendas.empty:
        faixa("Categorias", "Análise de Categorias P&G")
        st.info("Ainda não há base de vendas no app. A administradora precisa enviar a base em **Administração**.")
        return

    topo = st.container()  # o topo depende dos filtros, mas aparece acima deles

    periodos = sorted(vendas["PERIODO"].unique().tolist())
    f1, f2, f3, f4 = st.columns([2.6, 1.3, 1.6, 1.5])
    meses = f1.multiselect("Meses", periodos, default=[periodos[-1]], format_func=rotulo,
                           help="Escolha um ou mais meses para ver o acumulado.")
    equipes = [e for e in C.EQUIPES_CURTAS if e in set(vendas["EQUIPE"].astype(str))]
    equipe = f2.selectbox("Equipe", ["Todas as equipes"] + equipes)
    tem_canal = "CANAL" in vendas.columns
    canal = f3.selectbox("Canal", ["Todos os canais"] + (D.CANAIS if tem_canal else []),
                         help="Farma inclui Farma, Farma Rede e as demais associações. Atacado, CK, C&C e o resto "
                              "entram em Outros.")
    escopo = f4.selectbox("Clientes", ESCOPOS, help="Só varejo tira os clientes das redes de Top Contas (master data).")

    if not tem_canal:
        st.caption("Para filtrar por canal, envie a base de vendas de novo em Administração.")
    if not meses:
        with topo:
            faixa("Categorias", "Análise de Categorias P&G")
        st.warning("Escolha pelo menos um mês.")
        return
    meses = sorted(meses)

    calc = calculos(_chave_dados(), tuple(meses), equipe, canal, escopo)
    if calc is None:
        with topo:
            faixa("Categorias", "Análise de Categorias P&G")
        st.info("Não há vendas para esse filtro. Uma equipe que só vende para redes de Top Contas, por exemplo, "
                "não aparece em Só varejo.")
        return
    andamento, ate_dia = calc["andamento"], calc["ate_dia"]
    k, vp, ref = calc["k"], calc["vp"], calc["ref"]
    if ref:
        txt_ref = rotulo(ref[0]) if len(ref) == 1 else f"{rotulo(ref[0])} a {rotulo(ref[-1])}"
        curto_ref = (rotulo(ref[0])[:3].lower() if len(ref) == 1
                     else f"{rotulo(ref[0])[:3].lower()} a {rotulo(ref[-1])[:3].lower()}")
    else:
        txt_ref = curto_ref = ""
    sem_ref = f"A base começa em {rotulo(periodos[0])}: não há meses antes de {rotulo(meses[0])} para comparar."
    nome_per = rotulo(meses[0]) if len(meses) == 1 else f"{rotulo(meses[0])} a {rotulo(meses[-1])}"
    media_mensal = calc["media_mensal"]
    por_mes = k["vendido"] / len(meses)
    var_media = por_mes / media_mensal - 1 if media_mensal else None
    ins = calc["ins"]

    # ----- topo: gráfico da venda de cada mês, número grande e destaque
    filtro_txt = " · ".join(x for x in [
        "TODAS AS EQUIPES" if equipe == "Todas as equipes" else f"EQUIPE {equipe}",
        "" if canal == "Todos os canais" else canal, "" if escopo == "Todos os clientes" else escopo] if x)
    with topo:
        destaque = ""
        vs = vp["venda_mes/venda_media"].dropna()
        if len(vs):
            cat_up, cat_dn = vs.idxmax(), vs.idxmin()
            if var_media is not None and var_media < 0 and vs[cat_dn] < 0:
                destaque = (f'<span class="chip r">▼ {html.escape(str(cat_dn).title())} puxou a queda: '
                            f'{pct(vs[cat_dn], sinal=True)} contra a média</span>')
            elif vs[cat_up] > 0:
                destaque = (f'<span class="chip g">▲ {html.escape(str(cat_up).title())} puxou a alta: '
                            f'{pct(vs[cat_up], sinal=True)} contra a média</span>')
        frase = ""
        if var_media is not None:
            frase = f' · <b>{pct(var_media, sinal=True)} {"sobre a" if var_media >= 0 else "abaixo da"} média</b>'
        st.markdown(
            f'<div class="hero">{grafico_topo(calc["serie"], meses)}'
            f'<div class="mono">Categorias · {nome_per} · {filtro_txt}</div>'
            f'<div class="big">{moeda(k["vendido"])}{frase}</div>'
            f'{destaque}<span class="hsub">{(("Média de " + curto_ref + " até o dia " + str(ate_dia) if ate_dia else "Média mensal de " + curto_ref) + ": " + moeda(media_mensal)) if ref else sem_ref} · '
            f'base até {rotulo(periodos[-1])}</span></div>', unsafe_allow_html=True)

    # ----- cartões
    if k["dif_ant"] is not None:
        ant = k["meses_ant"]
        nome_ant = rotulo(ant[0]) if len(ant) == 1 else f"{rotulo(ant[0])} a {rotulo(ant[-1])}"
        c2 = (f'<div class="k"><div class="mono">Vs. {nome_ant}</div><div class="v">{moeda(k["dif_ant"], sinal=True)}'
              f'</div><div class="s">{pill_var(k["var_ant"])} · {nome_ant} vendeu {moeda(k["vend_ant"])}</div></div>')
    else:
        c2 = '<div class="k"><div class="mono">Vs. período anterior</div><div class="v">—</div>' \
             '<div class="s">A base não tem o período anterior.</div></div>'
    sub1 = (f'{pill_var(var_media)} {"sobre a" if (var_media or 0) >= 0 else "abaixo da"} média de {curto_ref}'
            if var_media is not None else "")
    if len(meses) > 1:
        sub1 = f"{moeda(por_mes)} por mês" + (" · " + sub1 if sub1 else "")
    abaixo = int((vp["venda_mes/venda_media"] < -0.005).sum())
    ativos = f"{pct(k['compraram'] / k['na_base'])} dos {n(k['na_base'])} ativos em {k['base_meses']} meses" \
        if k["na_base"] else ""
    so_valor = equipe in C.ALERTA_POR_VALOR  # equipe que trabalha volume: a análise toda é em R$
    if so_valor:
        dif_cat = (vp["venda_mes"] - vp["venda_media"]) if ref else pd.Series(dtype=float)
        if len(dif_cat) and dif_cat.min() < 0:
            pior = dif_cat.idxmin()
            card3 = (f'<div class="k"><div class="mono">Maior queda em R$</div><div class="v" style="color:#B42318">'
                     f'{moeda(dif_cat[pior], sinal=True)}</div><div class="s">{html.escape(str(pior).title())} '
                     f'{pill_var(vp.loc[pior, "venda_mes/venda_media"])} contra a média{" por mês" if len(meses) > 1 else ""}'
                     f'</div></div>')
        else:
            card3 = ('<div class="k"><div class="mono">Maior queda em R$</div><div class="v">—</div>'
                     '<div class="s">Nenhuma categoria abaixo da média.</div></div>')
    else:
        card3 = (f'<div class="k"><div class="mono">Clientes que compraram</div><div class="v">{n(k["compraram"])}</div>'
                 f'<div class="s">{ativos}</div></div>')
    card4 = (f'<div class="v" style="color:{"#C26A14" if abaixo else "#1E7B3C"}">{abaixo} de {len(vp)}</div>'
             f'<div class="s">em venda (R$) contra {curto_ref}</div>') if ref else \
        '<div class="v">—</div><div class="s">Sem meses anteriores para comparar.</div>'
    st.markdown(
        f'<div class="kpis">'
        f'<div class="k hi"><div class="mono">Vendido em {nome_per}</div><div class="v">{moeda(k["vendido"])}</div>'
        f'<div class="s">{sub1}</div></div>{c2}'
        f'{card3}'
        f'<div class="k"><div class="mono">Categorias abaixo da média</div>{card4}</div></div>',
        unsafe_allow_html=True)

    # ----- insights
    ult = meses[-1]
    st.markdown(f'<div class="mono sec">Insights · {rotulo(ult)[:3]} vs {rotulo(D.soma_meses(ult, -1))[:3]}</div>',
                unsafe_allow_html=True)
    if not ins:
        st.caption("Não há o mês anterior na base para comparar.")
    else:
        blocos = ""
        for i in ins:
            up = i["dir"] == "up"
            t = i["texto"]
            blocos += (f'<div class="ins"><div class="lab {"g" if up else "r"}">{"▲ CRESCEU" if up else "▼ CAIU"}</div>'
                       f'<div class="cat">{html.escape(str(i["categoria"]).title())}</div>'
                       f'<div class="iv">{moeda(i["dif"], sinal=True)} {pill_var(i["var"])}</div>'
                       f'<div class="it">{html.escape(t["item"].title())}</div>'
                       f'<div class="ix">{html.escape(t["frase"])}'
                       + (f' {html.escape(t["clientes"])}' if t["clientes"] and not so_valor else "") + '</div></div>')
        st.markdown(f'<div class="insg">{blocos}</div>', unsafe_allow_html=True)

    # ----- tabela: venda (R$) e positivação contra a média dos meses anteriores
    pm = " por mês" if len(meses) > 1 else ""
    st.markdown(f'<div class="mono sec">Por categoria · {nome_per}{pm}'
                + (f' contra a média de {txt_ref}' if ref else '') + '</div>', unsafe_allow_html=True)
    if not ref:
        st.caption(sem_ref + " Escolha meses a partir de " + rotulo(D.soma_meses(periodos[0], 1)) + " para ver a média.")
    if ate_dia:
        st.caption(f"{rotulo(meses[0])} ainda está em andamento, com vendas até o dia {ate_dia}. Por isso a média, "
                   f"o mês anterior e os insights usam só do dia 1 ao dia {ate_dia} de cada mês.")
    col_per = rotulo(meses[0])[:3] if len(meses) == 1 else "Por mês"
    if so_valor:
        total_mes = float(vp["venda_mes"].sum()) or 1.0
        linhas = "".join(
            f'<tr><td><b>{html.escape(str(cat).title())}</b></td>'
            f'<td class="n">{moeda(r["venda_mes"])}</td><td class="n mut">{moeda(r["venda_media"]) if ref else "—"}</td>'
            f'<td class="n">{dif_txt(r["venda_mes"] - r["venda_media"]) if ref else "—"}</td>'
            f'<td class="n">{var_txt(r["venda_mes/venda_media"])}</td>'
            f'<td class="n mut">{pct(r["venda_mes"] / total_mes)}</td></tr>' for cat, r in vp.iterrows())
        st.markdown(
            '<div class="tbl"><table><tr><th></th><th class="grp2" colspan="5">Venda (R$)</th></tr>'
            f'<tr><th>Categoria</th><th class="n">{col_per}</th><th class="n">Média</th><th class="n">Diferença</th>'
            f'<th class="n">Variação</th><th class="n">% da venda</th></tr>{linhas}</table></div>',
            unsafe_allow_html=True)
    else:
        linhas = "".join(
            f'<tr><td><b>{html.escape(str(cat).title())}</b></td>'
            f'<td class="n">{moeda(r["venda_mes"])}</td><td class="n mut">{moeda(r["venda_media"])}</td>'
            f'<td class="n">{var_txt(r["venda_mes/venda_media"])}</td>'
            f'<td class="n">{n(round(r["cli_mes"]))}</td><td class="n mut">{n(round(r["cli_media"]))}</td>'
            f'<td class="n">{var_txt(r["cli_mes/cli_media"])}</td></tr>' for cat, r in vp.iterrows())
        st.markdown(
            '<div class="tbl"><table><tr><th></th><th class="grp2" colspan="3">Venda (R$)</th>'
            '<th class="grp2" colspan="3">Positivação (clientes)</th></tr>'
            f'<tr><th>Categoria</th><th class="n">{col_per}</th><th class="n">Média</th><th class="n">Variação</th>'
            f'<th class="n">{col_per}</th><th class="n">Média</th><th class="n">Variação</th></tr>{linhas}</table></div>',
            unsafe_allow_html=True)

    # ----- detalhes de uma categoria
    with st.expander("Ver detalhes de uma categoria"):
        cat = st.selectbox("Categoria", list(vp.index), format_func=lambda c: str(c).title())
        det = detalhe(_chave_dados(), tuple(meses), equipe, canal, escopo, str(cat), ate_dia)
        antes = [D.soma_meses(meses[0], -i) for i in range(det["janela"], 0, -1)]
        nome_antes = f"{rotulo(antes[0])} a {rotulo(antes[-1])}"
        nome_cat = html.escape(str(cat).title())
        em_per = f"em {nome_per}" if len(meses) == 1 else f"de {nome_per}"
        e1, e2 = st.columns(2)
        with e1:
            st.markdown('<div class="mono">Itens que mais venderam</div>', unsafe_allow_html=True)
            for nome, v in det["top"]:
                st.markdown(f"{html.escape(nome.title())} — **{moeda(v)}**")
        with e2:
            st.markdown('<div class="mono">Atenção</div>', unsafe_allow_html=True)
            por_valor = so_valor
            if por_valor:
                queda = det["itens_queda"]
                if queda:
                    st.markdown(f"Itens que mais caíram {em_per} contra a média de {nome_antes}"
                                + (" (por mês)" if len(meses) > 1 else "") + ":")
                    lista = "".join(f"<li>{html.escape(i.title())} — <b>{moeda(d, sinal=True)}</b> "
                                    f"({moeda(v)} contra {moeda(m)})</li>" for i, v, m, d in queda)
                    st.markdown(f'<ul style="margin:-6px 0 8px 0;font-size:.85rem;color:#555">{lista}</ul>',
                                unsafe_allow_html=True)
                else:
                    st.markdown(f"Nenhum item de {nome_cat} caiu contra a média de {nome_antes}.")
            else:
                st.markdown(f"**{n(det['sem_compra'])}** clientes que compraram {nome_cat} de {nome_antes} "
                            f"não compraram {em_per}")
            parados = det["parados_valor"] if por_valor else [(p, None) for p in det["lista_parados"]]
            if not parados:
                st.markdown(f"Nenhum item de {nome_cat} que vendia de {nome_antes} parou de vender {em_per}")
            else:
                st.markdown(f"**{len(parados)}** {'item que vendia' if len(parados) == 1 else 'itens que vendiam'} "
                            f"de {nome_antes} {'parou' if len(parados) == 1 else 'pararam'} de vender {em_per}"
                            + (f", somando **{moeda(sum(v for _, v in parados))} por mês**:" if por_valor else ":"))
                lista = "".join(f"<li>{html.escape(p.title())}" + (f" — {moeda(v)}/mês" if v is not None else "")
                                + "</li>" for p, v in parados[:8])
                if len(parados) > 8:
                    lista += f"<li>e mais {len(parados) - 8}</li>"
                st.markdown(f'<ul style="margin:-6px 0 8px 0;font-size:.85rem;color:#555">{lista}</ul>',
                            unsafe_allow_html=True)
            if por_valor:
                antes_txt = (f" (de {nome_antes}: {pct(det['part_antes'])})" if det["part_antes"] is not None else "")
                st.markdown(f"{nome_cat} foi **{pct(det['part'])}** da venda da equipe {em_per}{antes_txt}")
            else:
                st.markdown(f"Positivação {em_per}: **{pct(det['positivacao'])}** dos clientes que compraram "
                            f"alguma coisa também compraram {nome_cat}")

    fim_base = rotulo(periodos[-1]) + (f" (até o dia {andamento[1]})" if andamento else "")
    st.caption(f"Base com vendas de {rotulo(periodos[0])} a {fim_base}.")


# --------------------------------------------------------------------------- administração
def admin():
    faixa("Administração", "Atualizar a base de vendas e o master data. Só a administradora vê esta área.")
    vendas, master, metas = dados_atuais()
    if C.USAR_METAS:
        t1, t2, t4, t3 = st.tabs(["Base de vendas", "Master data", "E-mail do meio do mês", "Metas"])
    else:
        t1, t2, t4 = st.tabs(["Base de vendas", "Master data", "E-mail do meio do mês"])
        t3 = None

    with t1:
        if vendas is not None:
            ps = sorted(vendas["PERIODO"].unique())
            st.markdown(f"Base atual: **{n(len(vendas))} linhas**, de **{rotulo(ps[0])}** a **{rotulo(ps[-1])}**, "
                        f"total **{moeda(vendas['VALOR'].sum())}**.")
        else:
            st.markdown("Ainda não há base de vendas.")
        st.markdown('<div class="mono sec">1 · Meses fechados (integração)</div>', unsafe_allow_html=True)
        st.caption("A planilha da integração (SQL_INTEGRAÇÃO), quando o mês fecha. Os meses que vierem no arquivo "
                   "substituem os mesmos meses da base; os outros continuam. Ex.: em janeiro, o arquivo com dezembro.")
        arq = st.file_uploader("Base da integração", type=["xlsx", "xls", "csv"], key="up_vendas")
        if arq is not None and st.button("Atualizar meses fechados", type="primary"):
            processar_upload(arq, diario=False)

        st.markdown('<div class="mono sec">2 · Mês em andamento (diário)</div>', unsafe_allow_html=True)
        st.caption("O arquivo de todo dia, só com as vendas do mês atual até a data. Ele troca o mês em andamento "
                   "inteiro pela versão nova; os meses fechados não mudam. Precisa da data da venda (DATAVENDA). "
                   "Quando o mês fechar, ele é substituído pelo arquivo da integração.")
        arq_d = st.file_uploader("Vendas do mês em andamento", type=["xlsx", "xls", "csv"], key="up_diario")
        if arq_d is not None and st.button("Atualizar mês em andamento", type="primary"):
            processar_upload(arq_d, diario=True)

    with t2:
        if master is not None:
            st.markdown(f"Master data atual: **{len(master)} clientes** de **{master['REDE'].nunique()} redes**.")
            with st.expander("Ver redes"):
                st.dataframe(master.groupby("REDE").size().rename("Clientes").sort_values(ascending=False),
                             use_container_width=True)
        else:
            st.markdown("Ainda não há master data: todos os clientes contam como varejo.")
        st.caption("O master data diz quais clientes são das redes de Top Contas (coluna COD DEC). "
                   "A planilha nova substitui a anterior.")
        arq = st.file_uploader("Master data", type=["xlsx", "xls", "csv"], key="up_master")
        if arq is not None and st.button("Atualizar master data", type="primary"):
            try:
                md = D.ler_master(arq, arq.name)
                D.salvar(md, D.ARQ_MASTER)
                carregar_tudo.clear()
                guardar(D.ARQ_MASTER)
                st.success(f"Master data atualizado: {len(md)} clientes de {md['REDE'].nunique()} redes.")
            except Exception as e:
                st.error(f"Não consegui ler o master data: {e}")

    with t4:
        aba_email(vendas)

    if t3 is not None:
        with t3:
            aba_metas(vendas, metas)


def processar_upload(arq, diario: bool) -> None:
    """Lê a planilha, troca os meses dela na base guardada, guarda cópia e dispara os e-mails do mês."""
    try:
        with st.spinner("Lendo a planilha…" + ("" if diario else " a base grande leva cerca de 1 minuto.")):
            nova, res = D.ler_vendas(arq, arq.name)
            meses_arq = res["meses"]
            if diario:
                if not res["tem_data"]:
                    st.error("O arquivo diário precisa da coluna DATAVENDA. Nada foi alterado.")
                    return
                if len(meses_arq) != 1:
                    st.error("O arquivo diário deve ter só o mês em andamento, mas veio com "
                             + ", ".join(rotulo(m) for m in meses_arq) + ". Nada foi alterado. "
                             "Para meses fechados, use o envio 1 (integração).")
                    return
                guardada = D.carregar(D.ARQ_VENDAS)
                if guardada is not None and len(guardada) and meses_arq[0] < int(guardada["PERIODO"].max()):
                    st.error(f"O arquivo é de {rotulo(meses_arq[0])}, mais antigo que o último mês da base "
                             f"({rotulo(int(guardada['PERIODO'].max()))}). Nada foi alterado. "
                             "Para trocar um mês fechado, use o envio 1 (integração).")
                    return
            df, info = D.juntar_vendas(D.carregar(D.ARQ_VENDAS), nova)
            D.salvar(df, D.ARQ_VENDAS)
        carregar_tudo.clear()
        guardar(D.ARQ_VENDAS)
        novos = info["meses_novos"]
        if diario:
            ate = nova["DATA"].max()
            st.success(f"Mês em andamento atualizado: {rotulo(novos[0])} até {ate:%d/%m}, com "
                       f"{n(info['linhas_usadas'])} linhas, total {moeda(info['total_novos'])}.")
        else:
            st.success(f"Base atualizada: {rotulo(novos[0])}" + (f" a {rotulo(novos[-1])}" if len(novos) > 1 else "")
                       + f" com {n(info['linhas_usadas'])} linhas, total {moeda(info['total_novos'])}. "
                       f"A base agora vai de {rotulo(info['meses'][0])} a {rotulo(info['meses'][-1])}.")
        fora = ", ".join(f"{k}: {n(v)}" for k, v in res["fora_tipo"].items())
        st.caption(f"Linhas lidas: {n(res['linhas_lidas'])}. Fora por tipo de venda: {fora or 'nenhuma'}. "
                   f"Fora por categoria: {n(info['fora_categoria'])}. Fora por equipe: {n(res['fora_equipe'])}. "
                   + ("Com a data da venda." if res["tem_data"] else "Sem a data da venda (DATAVENDA)."))
        if info["sem_categoria_itens"]:
            st.warning(f"Itens sem categoria ({moeda(info['sem_categoria_valor'])}), que ficam como "
                       f"SEM CATEGORIA: " + "; ".join(info["sem_categoria_itens"][:8])
                       + ". Inclua a coluna de categoria ou marca para eles entrarem na categoria certa.")
        vendas_novas, _, _ = dados_atuais()
        envio_automatico(vendas_novas)
    except Exception as e:
        st.error(f"Não consegui ler a base: {e}")


def envio_automatico(vendas) -> None:
    """Depois de atualizar a base: a primeira base do mês manda o fechamento do mês anterior, e do dia 16 em
    diante a primeira base manda o e-mail do meio do mês. Cada um sai uma vez por mês."""
    if vendas is None:
        return
    pedidos = []
    fech = A.situacao_fechamento(vendas)
    if fech.get("automatico"):
        pedidos.append(("fechamento", fech["periodo"], fech["dia"], True))
    sit = A.situacao(vendas)
    if sit.get("automatico"):
        pedidos.append(("meio do mês", sit["periodo"], sit["dia"], False))
    if not pedidos:
        return
    ok, motivo = A.pronto()
    if not ok:
        st.warning(f"O e-mail aos supervisores não saiu: {motivo}")
        return
    for nome, periodo, dia, fechamento in pedidos:
        with st.spinner(f"Mandando o e-mail de {nome} para os supervisores…"):
            feitos, erros = A.enviar_todos(vendas, periodo, dia, fechamento)
        if feitos:
            guardar(A.registrar_envio(periodo, dia, feitos, fechamento))
            st.success(f"E-mail de {nome} de {rotulo(periodo)} enviado para: {', '.join(feitos)}.")
        for e in erros:
            st.error(f"E-mail não enviado: {e}")


def aba_email(vendas) -> None:
    st.caption(f"Dois e-mails por mês para cada supervisor, só com a equipe dele: o fechamento do mês anterior, na "
               f"primeira base enviada no mês, e o do meio do mês, na primeira base enviada a partir do dia "
               f"{C.ALERTA_DIA}. Entram as categorias com positivação (clientes distintos) "
               f"{pct(C.ALERTA_QUEDA)} ou mais abaixo da média e pelo menos {C.ALERTA_CLI_MIN} clientes a menos. "
               + (f"Para {', '.join(sorted(C.ALERTA_POR_VALOR))}, conta a venda em R$: {pct(C.ALERTA_QUEDA)} ou mais "
                  f"abaixo e perda de pelo menos {moeda(C.ALERTA_PERDA_MIN)}." if C.ALERTA_POR_VALOR else ""))
    if vendas is None:
        st.info("Ainda não há base de vendas.")
        return
    ok, motivo = A.pronto()
    if not ok:
        st.warning(motivo)
    sit = A.situacao(vendas)
    teste = not sit["pode"]
    if teste:
        # Sem mês em andamento com data: a prévia e o teste usam o último mês fechado contra os 3 anteriores.
        periodo = int(vendas["PERIODO"].max())
        dia = pd.Period(f"{periodo // 100}-{periodo % 100:02d}").days_in_month
        st.info(sit["motivo"] + f" Abaixo, a prévia usa o último mês fechado ({rotulo(periodo)}) contra a média dos "
                "3 meses anteriores, só para teste.")
    else:
        periodo, dia = sit["periodo"], sit["dia"]
    if sit.get("ja"):
        j = sit["ja"]
        st.markdown(f"E-mail de {rotulo(periodo)} **já enviado** em {j['em']} (vendas até o dia {j['dia']}) "
                    f"para: {', '.join(j['equipes'])}.")
    elif not teste and (periodo != A.mes_atual() or A.dia_de_hoje() < C.ALERTA_DIA):
        st.markdown(f"A base vai até **{dia:02d}/{periodo % 100:02d}**. O e-mail sai sozinho na primeira base que você "
                    f"enviar a partir do dia {C.ALERTA_DIA}. Abaixo está a prévia de hoje.")
    st.caption("Equipes acompanhadas por venda em R$ (e-mail e detalhe da categoria): "
               + (", ".join(sorted(C.ALERTA_POR_VALOR)) if C.ALERTA_POR_VALOR else
                  "nenhuma. Coloque alerta_por_valor = [\"Nome\"] nos Secrets, acima de qualquer [seção]."))
    fech = A.situacao_fechamento(vendas)
    if fech["ja"]:
        st.markdown(f"Fechamento de {rotulo(fech['periodo'])} **já enviado** em {fech['ja']['em']}.")
    elif fech["periodo"] >= C.FECHAMENTO_DESDE:
        st.markdown(f"Fechamento de {rotulo(fech['periodo'])}: sai na próxima base que você enviar"
                    + ("." if fech["tem"] else f", se ela tiver {rotulo(fech['periodo'])}."))
    emails = A.supervisores()
    calc = A.calcular(vendas, periodo, dia)
    sem = [e for e in calc if e not in emails]
    if sem:
        st.caption("Sem e-mail nos Secrets (não recebem): " + ", ".join(sem) + ".")
    if not calc:
        return
    eq = st.selectbox("Prévia do e-mail de", list(calc))
    st.markdown(f"**Assunto:** {html.escape(A.assunto(eq, calc[eq], periodo, dia, teste))}")
    import streamlit.components.v1 as components
    components.html(A.corpo_html(eq, calc[eq], periodo, dia), height=900, scrolling=True)
    if ok:
        remetente = A.config_email()["remetente"]
        if st.button(f"Enviar um teste de {eq} só para mim ({remetente})"):
            try:
                with st.spinner("Enviando o teste…"):
                    A.enviar(remetente, "[TESTE] " + A.assunto(eq, calc[eq], periodo, dia, teste),
                             A.corpo_html(eq, calc[eq], periodo, dia), copia=False)
                st.success(f"Teste enviado para {remetente}. Ninguém mais recebeu.")
            except Exception as e:
                st.error(f"O teste não foi enviado: {e}")
    if ok and not teste:
        confirmar = st.checkbox(f"Quero mandar agora o e-mail de {rotulo(periodo)} (até o dia {dia}) para todos os "
                                "supervisores com e-mail")
        if st.button("Enviar agora", disabled=not confirmar):
            with st.spinner("Enviando…"):
                feitos, erros = A.enviar_todos(vendas, periodo, dia)
            if feitos:
                guardar(A.registrar_envio(periodo, dia, feitos))
                st.success(f"Enviado para: {', '.join(feitos)}.")
            for e in erros:
                st.error(f"E-mail não enviado: {e}")


def aba_metas(vendas, metas):
    if vendas is None:
        st.info("Envie a base de vendas antes de lançar metas.")
        return
    periodos = sorted(vendas["PERIODO"].unique().tolist())
    opcoes = sorted(set(periodos) | {D.soma_meses(periodos[-1], i) for i in range(1, 4)}
                    | (set(metas["PERIODO"].unique()) if metas is not None else set()))
    padrao = opcoes.index(D.soma_meses(periodos[-1], 1))
    periodo = st.selectbox("Mês da meta", opcoes, index=padrao, format_func=rotulo)

    equipes = C.EQUIPES_CURTAS
    cats = [c for c in vendas.groupby("CATEGORIA", observed=True)["VALOR"].sum().sort_values(ascending=False).index
            if c not in C.CATEGORIAS_FORA]

    chave = f"grade_{periodo}"
    if chave not in st.session_state:
        g = pd.DataFrame(0.0, index=cats, columns=equipes)
        if metas is not None:
            m = metas[metas["PERIODO"] == periodo]
            for _, r in m.iterrows():
                if r["CATEGORIA"] in g.index and r["EQUIPE"] in g.columns:
                    g.loc[r["CATEGORIA"], r["EQUIPE"]] = float(r["META"])
        st.session_state[chave] = g
        st.session_state[chave + "_v"] = 0

    st.markdown("**1. (Opcional) Distribuir a meta total da equipe pela participação média de cada categoria**")
    n_meses = st.slider("Meses usados na participação média", 1, len(periodos), min(len(periodos), 11))
    base_part = vendas[vendas["PERIODO"].isin(periodos[-n_meses:])]
    part = D.participacao_media(base_part).reindex(index=cats, columns=equipes).fillna(0)
    with st.expander("Ver participação média (%)"):
        st.dataframe(part.style.format("{:.1%}"), use_container_width=True)
    tot = st.columns(len(equipes))
    totais = {}
    atuais = st.session_state[chave].sum()
    for col, eq in zip(tot, equipes):
        totais[eq] = col.number_input(eq, min_value=0.0, value=float(atuais[eq]), step=10000.0, format="%.0f",
                                      key=f"tot_{periodo}_{eq}")
    if st.button("Distribuir pela participação"):
        g = part.mul(pd.Series(totais), axis=1).round(0)
        st.session_state[chave] = g
        st.session_state[chave + "_v"] += 1
        st.rerun()

    st.markdown("**2. Conferir ou digitar a meta de cada categoria (R$)**")
    editada = st.data_editor(
        st.session_state[chave], key=f"ed_{periodo}_{st.session_state[chave + '_v']}", use_container_width=True,
        column_config={eq: st.column_config.NumberColumn(eq, format="%.0f", min_value=0) for eq in equipes},
    )
    soma = editada.sum()
    st.caption("Total por equipe: " + " · ".join(f"{eq} {moeda(soma[eq])}" for eq in equipes)
               + f" · **Total {moeda(soma.sum())}**")
    if st.button(f"Salvar metas de {rotulo(periodo)}", type="primary"):
        longo = editada.reset_index(names="CATEGORIA").melt(id_vars="CATEGORIA", var_name="EQUIPE", value_name="META")
        novas = D.gravar_metas_mes(metas, periodo, longo)
        D.salvar(novas, D.ARQ_METAS)
        st.session_state[chave] = editada
        carregar_tudo.clear()
        guardar(D.ARQ_METAS)
        st.success(f"Metas de {rotulo(periodo)} salvas: {moeda(soma.sum())}.")

    st.divider()
    st.markdown("**Ou enviar uma planilha de metas** (colunas MES, EQUIPE, CATEGORIA, META). "
                "Os meses que vierem na planilha substituem as metas desses meses.")
    modelo = pd.DataFrame([(rotulo(periodo), eq, cat, 0) for eq in equipes for cat in cats],
                          columns=["MES", "EQUIPE", "CATEGORIA", "META"])
    buf = io.BytesIO()
    modelo.to_excel(buf, index=False)
    st.download_button("Baixar modelo", buf.getvalue(), file_name=f"modelo_metas_{periodo}.xlsx")
    arq = st.file_uploader("Planilha de metas", type=["xlsx", "xls", "csv"], key="up_metas")
    if arq is not None and st.button("Enviar metas"):
        try:
            novas = D.ler_metas_planilha(arq, arq.name)
            D.salvar(D.juntar_metas(metas, novas), D.ARQ_METAS)
            guardar(D.ARQ_METAS)
            for p in novas["PERIODO"].unique():
                st.session_state.pop(f"grade_{p}", None)
            carregar_tudo.clear()
            st.success(f"Metas enviadas: {', '.join(rotulo(p) for p in sorted(novas['PERIODO'].unique()))}.")
        except Exception as e:
            st.error(f"Não consegui ler as metas: {e}")

    if metas is not None and len(metas):
        with st.expander("Metas já lançadas"):
            resumo = metas.pivot_table(index="PERIODO", columns="EQUIPE", values="META", aggfunc="sum", fill_value=0)
            resumo.index = [rotulo(p) for p in resumo.index]
            st.dataframe(resumo.style.format("{:,.0f}"), use_container_width=True)


# --------------------------------------------------------------------------- entrada
def _segredo(chave: str) -> str | None:
    try:
        v = st.secrets.get(chave)
    except Exception:
        v = None
    return str(v) if v else os.environ.get(chave.upper())


def tela_senha() -> None:
    faixa("Categorias", "Análise de Categorias P&G")
    _, meio, _ = st.columns([1, 1.2, 1])
    with meio:
        with st.form("entrar"):
            st.markdown("**Entrar**")
            s = st.text_input("Senha", type="password")
            if st.form_submit_button("Entrar", type="primary", use_container_width=True):
                if _segredo("admin_senha") and s == _segredo("admin_senha"):
                    st.session_state.update(liberado=True, admin=True)
                    st.rerun()
                elif _segredo("senha_acesso") and s == _segredo("senha_acesso"):
                    st.session_state.update(liberado=True, admin=False)
                    st.rerun()
                else:
                    st.error("Senha incorreta.")


if not C.EQUIPES:
    faixa("Categorias", "Configuração pendente.")
    st.error("Faltam as equipes nos Secrets do app (seção [equipes]). Veja o README.")
    st.stop()

if eh_admin():
    st.session_state["liberado"] = True

def aquecer() -> None:
    """Enquanto a pessoa digita a senha, o app já carrega a base e calcula o painel do filtro inicial.
    O resultado fica guardado para todos: quem entra depois (e a visita automática que mantém o app acordado)
    já encontra tudo pronto."""
    try:
        vendas = dados_atuais()[0]
        if vendas is not None and len(vendas):
            calculos(_chave_dados(), (int(vendas["PERIODO"].max()),), "Todas as equipes", "Todos os canais",
                     ESCOPOS[0])
    except Exception:
        pass


if not st.session_state.get("liberado"):
    tela_senha()
    aquecer()
    st.stop()

# --------------------------------------------------------------------------- navegação
# Menu lateral igual ao do Mix Mínimo: cartão azul com as logos Dec | P&G e grupos em azul-marinho.
try:
    _LOGO = base64.b64encode((Path(__file__).parent / "assets" / "logo_dec_pg.png").read_bytes()).decode()
except Exception:
    _LOGO = ""
st.markdown("""
<style>
[data-testid="stSidebarNav"]::before {content:""; display:block; height:64px; margin:0 .5rem 1rem;
  border-radius:14px; background:#000080 url("data:image/png;base64,__LOGO__") center / auto 38px no-repeat;}
[data-testid="stNavSectionHeader"], [data-testid="stNavSectionHeader"] * {text-transform:uppercase;
  font-size:.82rem !important; font-weight:800 !important; letter-spacing:.08em; color:#000080 !important;}
[data-testid="stNavSectionHeader"] {border-left:4px solid #000080; padding-left:.55rem !important;
  margin:1.1rem .5rem .35rem !important; line-height:1.1;}
[data-testid="stSidebarNavLink"] {border-radius:10px; padding:.55rem .9rem !important; margin:2px .25rem;
  min-height:2.6rem;}
[data-testid="stSidebarNavLink"] span {color:#2B2F55; font-size:1.02rem !important;}
[data-testid="stSidebarNavLink"]:hover {background:#E3E6FA !important;}
[data-testid="stSidebarNavLink"][aria-current="page"], [data-testid="stSidebarNavLink"].active,
[data-testid="stSidebarNavLink"][aria-current="page"]:hover {background:#000080 !important;
  box-shadow:0 3px 8px rgba(0,0,128,.25);}
[data-testid="stSidebarNavLink"][aria-current="page"] span, [data-testid="stSidebarNavLink"].active span
  {color:#FFFFFF !important; font-weight:700;}
</style>
""".replace("__LOGO__", _LOGO), unsafe_allow_html=True)

paginas = {"Categorias": [st.Page(painel, title="Painel", url_path="painel", default=True)]}
if eh_admin():
    paginas["Administração"] = [st.Page(admin, title="Atualizar dados", url_path="atualizar-dados")]
navegacao = st.navigation(paginas)

with st.sidebar:
    st.write("")
    if st.button("Sair"):
        st.session_state.update(liberado=False, admin=False)
        st.rerun()

navegacao.run()
