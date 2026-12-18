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

import config as C
import dados as D
import persist
from dados import moeda, pct, rotulo


def n(x) -> str:
    """1234567 -> 1.234.567"""
    return f"{int(x):,}".replace(",", ".")

st.set_page_config(page_title="Categorias", page_icon="📊", layout="wide")

# --------------------------------------------------------------------------- visual
st.markdown(f"""
<style>
.stApp {{ background: {C.BEGE}; }}
.block-container {{ padding-top: 1rem; max-width: 1250px; }}
header[data-testid="stHeader"] {{ background: transparent; }}
.faixa {{ background: {C.AZUL}; color: #fff; border-radius: 14px; padding: 22px 28px; margin-bottom: 18px; }}
.faixa h1 {{ color: #fff; font-size: 2rem; margin: 0; padding: 0; }}
.faixa p {{ color: #dfe3ff; margin: 4px 0 0 0; font-size: .95rem; }}
.card {{ background: {C.CREME}; border: 1px solid #e4dccb; border-radius: 12px; padding: 16px 18px; height: 100%;
         min-height: 150px; }}
.card .mixl {{ margin-top: 8px; color: #12123a; font-size: 1.02rem; line-height: 1.3; }}
.card .mixl .sub {{ font-size: .78rem; color: #777; }}
.ins .lbl {{ display: block; font-size: .7rem; font-weight: 700; letter-spacing: .04em; color: #999; text-transform: uppercase; margin-top: 6px; }}
.ins .item {{ display: block; color: #12123a; font-weight: 600; font-size: .82rem; margin: 1px 0 2px 0; }}
.ins .cli {{ margin-top: 6px; }}
.card .rot {{ color: #555; font-size: .85rem; }}
.card .val {{ color: #12123a; font-size: 1.8rem; font-weight: 700; margin: 2px 0; }}
.card .sub {{ color: #777; font-size: .78rem; }}
.pill {{ display: inline-block; border-radius: 10px; padding: 1px 8px; font-size: .75rem; font-weight: 600; margin-left: 6px; }}
.pill.up {{ background: #e3f3e6; color: {C.VERDE}; }}
.pill.down {{ background: #fbe4e1; color: {C.VERMELHO}; }}
.pill.mid {{ background: #fdebd6; color: #a35b10; }}
.pill.info {{ background: #e3e5fb; color: {C.AZUL}; }}
.barra {{ background: #ece6d8; border-radius: 4px; height: 7px; margin-top: 10px; }}
.barra > div {{ height: 7px; border-radius: 4px; }}
.sec {{ color: {C.AZUL}; font-size: 1.25rem; font-weight: 700; margin: 22px 0 8px 0; }}
.ins .tag {{ font-size: .72rem; font-weight: 700; letter-spacing: .04em; color: #666; }}
.ins .cat {{ font-weight: 700; color: #12123a; margin: 2px 0; }}
.ins .val {{ font-size: 1.35rem; }}
.ins .txt {{ color: #666; font-size: .8rem; margin-top: 4px; }}
.lin {{ background: {C.CREME}; border: 1px solid #e4dccb; border-radius: 10px; padding: 10px 16px; display: grid;
       grid-template-columns: 1.8fr 1fr 1.5fr 2.3fr .9fr; align-items: center; gap: 12px; }}
.lin .nome {{ font-weight: 700; color: #12123a; }}
.lin .num {{ color: #333; }}
.cab {{ display: grid; grid-template-columns: 1.8fr 1fr 1.5fr 2.3fr .9fr; gap: 12px; padding: 0 16px 4px 16px;
       color: #777; font-size: .8rem; }}
.lin2 {{ background: {C.CREME}; border: 1px solid #e4dccb; border-radius: 10px; padding: 10px 16px; display: grid;
       grid-template-columns: 1.6fr 1fr 1.1fr .9fr 1fr 1.1fr .9fr; align-items: center; gap: 10px; }}
.lin2 .nome {{ font-weight: 700; color: #12123a; }}
.cab2 {{ display: grid; grid-template-columns: 1.6fr 1fr 1.1fr .9fr 1fr 1.1fr .9fr; gap: 10px; padding: 0 16px 4px 16px;
       color: #777; font-size: .8rem; }}
.sub2 {{ color: #888; font-size: .75rem; }}
.cab3 {{ display: grid; grid-template-columns: 1.6fr 3fr 3fr; gap: 10px; padding: 0 16px 2px 16px; }}
.cab3 .grp {{ color: {C.AZUL}; font-weight: 700; font-size: .8rem; border-bottom: 2px solid {C.AZUL}; padding-bottom: 2px; }}
.mini {{ display: flex; align-items: center; gap: 10px; }}
.mini .barra {{ flex: 1; margin-top: 0; }}
div[data-testid="stExpander"] {{ background: {C.CREME}; border-radius: 10px; margin-top: -6px; }}
.aviso {{ background: #e3e5fb; color: {C.AZUL}; border-radius: 10px; padding: 3px 12px; font-size: .8rem; font-weight: 600;
         display: inline-block; }}
</style>
""", unsafe_allow_html=True)


def faixa(titulo: str, sub: str) -> None:
    st.markdown(f'<div class="faixa"><h1>{titulo}</h1><p>{sub}</p></div>', unsafe_allow_html=True)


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


@st.cache_data(show_spinner="Carregando a base…")
def carregar_tudo(_m1: float, _m2: float, _m3: float):
    vendas = D.carregar(D.ARQ_VENDAS)
    master = D.carregar(D.ARQ_MASTER)
    metas = D.carregar(D.ARQ_METAS)
    if vendas is not None:
        vendas = D.marcar_top(vendas, master)
    return vendas, master, metas


@st.cache_resource(show_spinner="Trazendo a base guardada…")
def restaurar_guardados() -> list[str]:
    """Quando o app liga de novo, traz do repositório privado de dados os arquivos que sumiram do disco."""
    faltando = [p.name for p in (D.ARQ_VENDAS, D.ARQ_MASTER, D.ARQ_METAS) if not p.exists()]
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


def dados_atuais():
    restaurar_guardados()
    return carregar_tudo(_mtime(D.ARQ_VENDAS), _mtime(D.ARQ_MASTER), _mtime(D.ARQ_METAS))


# --------------------------------------------------------------------------- painel
ESCOPOS = ["Todos os clientes", "Só varejo", "Só redes Top Contas"]


def card(rotulo_: str, valor: str, sub: str = "", pill: str = "", barra: float | None = None, cor: str = C.AZUL):
    b = ""
    if barra is not None:
        b = f'<div class="barra"><div style="width:{max(0, min(barra, 1)) * 100:.0f}%;background:{cor}"></div></div>'
    st.markdown(f'<div class="card"><div class="rot">{rotulo_}{pill}</div><div class="val">{valor}</div>'
                f'<div class="sub">{sub}</div>{b}</div>', unsafe_allow_html=True)


def pill_var(v, casas=0):
    if v is None or pd.isna(v):
        return ""
    return f'<span class="pill {"up" if v >= 0 else "down"}">{pct(v, sinal=True, casas=casas)}</span>'


def cor_ating(a):
    return C.VERDE if a is not None and not pd.isna(a) and a >= C.ATING_VERDE else C.LARANJA


def painel():
    vendas, master, metas = dados_atuais()
    if vendas is None or vendas.empty:
        faixa("Categorias", "Análise de Categorias P&G")
        st.info("Ainda não há base de vendas no app. A administradora precisa enviar a base em **Administração**.")
        return

    faixa("Categorias", "Análise de Categorias P&G")

    periodos = sorted(vendas["PERIODO"].unique().tolist())
    f1, f2, f3, f4 = st.columns([2.6, 1.3, 1.6, 1.5])
    meses = f1.multiselect("Meses", periodos, default=[periodos[-1]], format_func=rotulo,
                           help="Escolha um ou mais meses para ver o acumulado.")
    equipes = [e for e in C.EQUIPES_CURTAS if e in set(vendas["EQUIPE"].astype(str))]
    equipe = f2.selectbox("Equipe", ["Todas as equipes"] + equipes)
    base_eq = vendas if equipe == "Todas as equipes" else vendas[vendas["EQUIPE"] == equipe]
    tem_canal = "CANAL" in vendas.columns
    canal = f3.selectbox("Canal", ["Todos os canais"] + (D.CANAIS if tem_canal else []),
                         help="Farma inclui Farma, Associação, Americanas e Farma Rede. O que não for Alimentar, "
                              "Farma ou Perfumaria entra em Outros.")
    escopo = f4.selectbox("Clientes", ESCOPOS, help="Só varejo tira os clientes das redes de Top Contas (master data).")

    if not tem_canal:
        st.caption("Para filtrar por canal, envie a base de vendas de novo em Administração.")
    if not meses:
        st.warning("Escolha pelo menos um mês.")
        return
    meses = sorted(meses)

    df = base_eq
    if canal != "Todos os canais":
        df = df[df["CANAL"] == canal]
    if escopo == "Só varejo":
        df = df[~df["TOP"]]
    elif escopo == "Só redes Top Contas":
        df = df[df["TOP"]]
    if df.empty:
        st.info("Não há vendas para esse filtro. Uma equipe que só vende para redes de Top Contas, por exemplo, "
                "não aparece em Só varejo.")
        return

    txt_per = rotulo(meses[0]) if len(meses) == 1 else f"{len(meses)} meses · {rotulo(meses[0])} a {rotulo(meses[-1])}"
    st.markdown(f'<div style="text-align:right;margin:-6px 0 10px 0"><span class="aviso">'
                f'{"Mês" if len(meses) == 1 else "Acumulado de"} {txt_per}</span></div>', unsafe_allow_html=True)

    k = D.kpis(df, meses, None)
    mix, ref = D.mix_vs_media(df, meses)
    vp, _, ant_vp = D.venda_positivacao(df, meses)
    txt_ref = rotulo(ref[0]) if len(ref) == 1 else f"{rotulo(ref[0])} a {rotulo(ref[-1])}"
    media_mensal = mix["base"].sum() / len(ref) if ref else 0
    abaixo = int((mix["dif"] < 0).sum())

    nome_per = rotulo(meses[0]) if len(meses) == 1 else f"{rotulo(meses[0])} a {rotulo(meses[-1])}"
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        por_mes = k["vendido"] / len(meses)
        var_media = por_mes / media_mensal - 1 if media_mensal else None
        sub = f"Média mensal de {txt_ref}: {moeda(media_mensal)}"
        if var_media is not None:
            sub = (f"{pct(abs(var_media))} {'acima' if var_media >= 0 else 'abaixo'} da média mensal "
                   f"de {txt_ref} ({moeda(media_mensal)})")
            if len(meses) > 1:
                sub = f"Por mês: {moeda(por_mes)}. " + sub
        card(f"Vendido em {nome_per}", moeda(k["vendido"]), sub)
    with c2:
        if k["dif_ant"] is not None:
            ant = k["meses_ant"]
            nome_ant = rotulo(ant[0]) if len(ant) == 1 else f"{rotulo(ant[0])} a {rotulo(ant[-1])}"
            card(f"Vs. {nome_ant}", moeda(k["dif_ant"], sinal=True),
                 f"{pct(k['var_ant'], sinal=True, casas=1)} · {nome_ant} vendeu {moeda(k['vend_ant'])}")
        else:
            card("Vs. período anterior", "—", "A base não tem o período anterior.")
    with c3:
        vs = vp["venda_mes/venda_media"].dropna()

        def linha(cat, cor, seta):
            r = vp.loc[cat]
            return (f'<div class="mixl"><span style="color:{cor}">{seta}</span> <b>{html.escape(str(cat).title())}</b>'
                    f' <span style="color:{cor}">{pct(r["venda_mes/venda_media"], sinal=True)}</span><br>'
                    f'<span class="sub">média {moeda(r["venda_media"])} → {moeda(r["venda_mes"])}'
                    f'{" por mês" if len(meses) > 1 else ""}</span></div>')
        corpo = (linha(vs.idxmax(), C.VERDE, "▲") + linha(vs.idxmin(), C.VERMELHO, "▼")) if len(vs) else ""
        st.markdown(f'<div class="card"><div class="rot">Venda vs média mensal de {txt_ref}</div>{corpo}</div>',
                    unsafe_allow_html=True)
    with c4:
        txt = (f"{pct(k['compraram'] / k['na_base'])} dos {n(k['na_base'])} clientes que compraram nos últimos "
               f"{k['base_meses']} meses") if k["na_base"] else ""
        card("Clientes que compraram", n(k["compraram"]), txt)

    # Insights: último mês escolhido contra o anterior
    ult = meses[-1]
    ins = D.insights(df, ult)
    st.markdown(f'<div class="sec">Insights · {rotulo(ult)[:3].lower()} vs {rotulo(D.soma_meses(ult, -1))[:3].lower()}</div>',
                unsafe_allow_html=True)
    if not ins:
        st.caption("Não há o mês anterior na base para comparar.")
    else:
        cols = st.columns(4)
        for col, i in zip(cols, ins):
            up = i["dir"] == "up"
            seta = f'<span style="color:{C.VERDE if up else C.VERMELHO}">{"▲" if up else "▼"}</span>'
            with col:
                st.markdown(
                    f'<div class="card ins"><div class="tag">{seta} {"CRESCEU" if up else "CAIU"}</div>'
                    f'<div class="cat">{html.escape(str(i["categoria"]).title())}</div>'
                    f'<div class="val"><b>{moeda(i["dif"], sinal=True)}</b>{pill_var(i["var"])}</div>'
                    f'<div class="txt"><span class="lbl">{"Item que mais subiu" if up else "Item que mais caiu"}</span>'
                    f'<span class="item">{html.escape(i["texto"]["item"].title())}</span>'
                    f'{html.escape(i["texto"]["frase"])}</div>'
                    + (f'<div class="txt cli">{html.escape(i["texto"]["clientes"])}</div>' if i["texto"]["clientes"] else "")
                    + '</div>', unsafe_allow_html=True)

    # Tabela por categoria: venda (R$) e positivação (clientes distintos) contra a média dos meses anteriores
    st.markdown('<div class="sec">Por categoria</div>', unsafe_allow_html=True)
    por_mes = " por mês" if len(meses) > 1 else ""
    st.caption(f"Cada categoria em {nome_per}{por_mes}, comparada com a média mensal dos {len(ref)} meses "
               f"anteriores ({txt_ref}). Positivação = clientes diferentes que compraram a categoria.")
    st.markdown(f'<div class="cab3"><div></div><div class="grp">Venda (R$)</div><div class="grp">Positivação (clientes)</div></div>'
                f'<div class="cab2"><div>Categoria</div><div>{nome_per}</div><div>Média {txt_ref}</div><div>Variação</div>'
                f'<div>{nome_per}</div><div>Média {txt_ref}</div><div>Variação</div></div>', unsafe_allow_html=True)

    def pill_v(v):
        if v is None or pd.isna(v):
            return '<span class="num" style="color:#999">—</span>'
        if abs(v) < 0.005:
            return '<span class="pill info">igual</span>'
        return f'<span class="pill {"up" if v > 0 else "down"}">{pct(v, sinal=True)}</span>'

    for cat, r in vp.iterrows():
        st.markdown(
            f'<div class="lin2"><div class="nome">{html.escape(str(cat).title())}</div>'
            f'<div class="num"><b>{moeda(r["venda_mes"])}</b></div>'
            f'<div class="num" style="color:#777">{moeda(r["venda_media"])}</div>'
            f'<div>{pill_v(r["venda_mes/venda_media"])}</div>'
            f'<div class="num"><b>{n(round(r["cli_mes"]))}</b></div>'
            f'<div class="num" style="color:#777">{n(round(r["cli_media"]))}</div>'
            f'<div>{pill_v(r["cli_mes/cli_media"])}</div></div>',
            unsafe_allow_html=True)
        with st.expander("Detalhes", expanded=False):
            det = D.detalhe_categoria(df, meses, cat)
            e1, e2 = st.columns(2)
            with e1:
                st.caption("ITENS QUE MAIS VENDERAM")
                for nome, v in det["top"]:
                    st.markdown(f"{html.escape(nome)} — **{moeda(v)}**")
            with e2:
                st.caption("ATENÇÃO")
                antes = [D.soma_meses(meses[0], -i) for i in range(det["janela"], 0, -1)]
                nome_antes = f"{rotulo(antes[0])} a {rotulo(antes[-1])}"
                nome_cat = html.escape(str(cat).title())
                em_per = f"em {nome_per}" if len(meses) == 1 else f"de {nome_per}"
                st.markdown(f"**{n(det['sem_compra'])}** clientes que compraram {nome_cat} de {nome_antes} "
                            f"não compraram {em_per}")
                parados = det["lista_parados"]
                if not parados:
                    st.markdown(f"Nenhum item de {nome_cat} que vendia de {nome_antes} parou de vender {em_per}")
                else:
                    st.markdown(f"**{len(parados)}** {'item que vendia' if len(parados) == 1 else 'itens que vendiam'} "
                                f"de {nome_antes} {'parou' if len(parados) == 1 else 'pararam'} de vender {em_per}:")
                    lista = "".join(f"<li>{html.escape(p.title())}</li>" for p in parados[:8])
                    if len(parados) > 8:
                        lista += f"<li>e mais {len(parados) - 8}</li>"
                    st.markdown(f'<ul style="margin:-6px 0 8px 0;font-size:.85rem;color:#555">{lista}</ul>',
                                unsafe_allow_html=True)
                st.markdown(f"Positivação {em_per}: **{pct(det['positivacao'])}** dos clientes que compraram "
                            f"alguma coisa também compraram {nome_cat}")

    if vendas is not None:
        st.caption(f"Base com vendas de {rotulo(periodos[0])} a {rotulo(periodos[-1])}.")


# --------------------------------------------------------------------------- administração
def admin():
    faixa("Administração", "Atualizar a base de vendas e o master data. Só a administradora vê esta área.")
    vendas, master, metas = dados_atuais()
    if C.USAR_METAS:
        t1, t2, t3 = st.tabs(["Base de vendas", "Master data", "Metas"])
    else:
        t1, t2 = st.tabs(["Base de vendas", "Master data"])
        t3 = None

    with t1:
        if vendas is not None:
            ps = sorted(vendas["PERIODO"].unique())
            st.markdown(f"Base atual: **{n(len(vendas))} linhas**, de **{rotulo(ps[0])}** a **{rotulo(ps[-1])}**, "
                        f"total **{moeda(vendas['VALOR'].sum())}**.")
        else:
            st.markdown("Ainda não há base de vendas.")
        st.caption("Envie a planilha da integração (SQL_INTEGRAÇÃO), em .xlsx ou .csv. Ela substitui a base inteira. "
                   "Apoio e Super Nosso entram com toda a venda (menos VENDAS) quando o master data está carregado.")
        arq = st.file_uploader("Base de vendas", type=["xlsx", "xls", "csv"], key="up_vendas")
        if arq is not None and st.button("Atualizar base de vendas", type="primary"):
            try:
                with st.spinner("Lendo a planilha… a base grande leva cerca de 1 minuto."):
                    df, res = D.ler_vendas(arq, arq.name)
                    D.salvar(df, D.ARQ_VENDAS)
                carregar_tudo.clear()
                guardar(D.ARQ_VENDAS)
                fora = ", ".join(f"{k}: {n(v)}" for k, v in res["fora_tipo"].items())
                st.success(f"Base atualizada: {n(res['linhas_usadas'])} linhas de {rotulo(res['meses'][0])} a "
                           f"{rotulo(res['meses'][-1])}, total {moeda(res['total'])}.")
                st.caption(f"Linhas lidas: {n(res['linhas_lidas'])}. Fora por tipo de venda: {fora or 'nenhuma'}. "
                           f"Fora por categoria: {n(res['fora_categoria'])}. Fora por equipe: {n(res['fora_equipe'])}.")
            except Exception as e:
                st.error(f"Não consegui ler a base: {e}")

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

    if t3 is not None:
        with t3:
            aba_metas(vendas, metas)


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

if not st.session_state.get("liberado"):
    tela_senha()
    st.stop()

# --------------------------------------------------------------------------- navegação
# Menu lateral igual ao do Mix Mínimo: cartão azul com as logos Dec | P&G e grupos em azul-marinho.
try:
    _LOGO = base64.b64encode((Path(__file__).parent / "assets" / "logo_dec_pg.png").read_bytes()).decode()
except Exception:
    _LOGO = ""
st.markdown("""
<style>
[data-testid="stSidebar"] {background-color:#FBF7F0; border-right:1px solid #EADFCD;}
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
