"""Guarda os arquivos enviados na Administração num repositório PRIVADO do GitHub.

O Streamlit Cloud apaga o que foi salvo em disco quando o app dorme ou reinicia. Aqui cada arquivo
salvo pela administradora é copiado para um repositório privado só de dados; quando o app liga de novo,
os arquivos voltam de lá. O repositório do código é público, por isso os dados ficam em outro, privado.

Precisa, nos Secrets do Streamlit:
    GITHUB_TOKEN = "github_pat_..."            (token com Contents: Read and write só no repositório de dados)
    GITHUB_REPO_DADOS = "usuario/repositorio"  (o repositório privado de dados)
    GITHUB_BRANCH_DADOS = "main"               (opcional; este é o padrão)
"""
from __future__ import annotations

import base64
from pathlib import Path

import requests

API = "https://api.github.com"
PASTA = "data"


def _cfg():
    try:
        import streamlit as st
        token = st.secrets.get("GITHUB_TOKEN", "")
        repo = st.secrets.get("GITHUB_REPO_DADOS", "")
        branch = st.secrets.get("GITHUB_BRANCH_DADOS", "main")
    except Exception:
        return None
    if not token or not repo:
        return None
    return token, repo, branch


def ativo() -> bool:
    return _cfg() is not None


def _sessao(token: str) -> requests.Session:
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                      "X-GitHub-Api-Version": "2022-11-28"})
    return s


def _ok(r: requests.Response, o_que: str):
    if r.status_code >= 300:
        raise RuntimeError(f"GitHub recusou ({o_que}): {r.status_code} {r.text[:200]}")
    return r.json() if r.content else {}


def _repo_privado(s, repo) -> None:
    info = _ok(s.get(f"{API}/repos/{repo}", timeout=30), "ler repositório de dados")
    if not info.get("private"):
        raise RuntimeError(f"O repositório {repo} não é privado. Por segurança, os dados não foram enviados.")


def salvar(arquivos: list[Path], mensagem: str = "Atualiza dados pelo app") -> None:
    """Faz um commit no repositório de dados com os arquivos dados (substitui os de mesmo nome)."""
    cfg = _cfg()
    if cfg is None:
        raise RuntimeError("GITHUB_TOKEN ou GITHUB_REPO_DADOS não configurados nos Secrets.")
    token, repo, branch = cfg
    s = _sessao(token)
    _repo_privado(s, repo)
    pai = _ok(s.get(f"{API}/repos/{repo}/git/ref/heads/{branch}", timeout=30), "ler branch")["object"]["sha"]
    arvore_pai = _ok(s.get(f"{API}/repos/{repo}/git/commits/{pai}", timeout=30), "ler commit")["tree"]["sha"]
    itens = []
    for p in arquivos:
        blob = _ok(s.post(f"{API}/repos/{repo}/git/blobs",
                          json={"content": base64.b64encode(p.read_bytes()).decode(), "encoding": "base64"},
                          timeout=600), f"enviar {p.name}")
        itens.append({"path": f"{PASTA}/{p.name}", "mode": "100644", "type": "blob", "sha": blob["sha"]})
    arvore = _ok(s.post(f"{API}/repos/{repo}/git/trees", json={"base_tree": arvore_pai, "tree": itens},
                        timeout=60), "montar árvore")
    commit = _ok(s.post(f"{API}/repos/{repo}/git/commits",
                        json={"message": mensagem, "tree": arvore["sha"], "parents": [pai]}, timeout=60),
                 "criar commit")
    _ok(s.patch(f"{API}/repos/{repo}/git/refs/heads/{branch}", json={"sha": commit["sha"]}, timeout=30),
        "atualizar branch")


def restaurar(pasta_local: Path, nomes: list[str]) -> list[str]:
    """Baixa do repositório de dados os arquivos listados que existirem lá. Devolve os nomes restaurados."""
    cfg = _cfg()
    if cfg is None:
        return []
    token, repo, branch = cfg
    s = _sessao(token)
    r = s.get(f"{API}/repos/{repo}/contents/{PASTA}", params={"ref": branch}, timeout=30)
    if r.status_code != 200:
        return []
    no_repo = {i["name"] for i in r.json() if i.get("type") == "file"}
    pasta_local.mkdir(parents=True, exist_ok=True)
    feitos = []
    for nome in nomes:
        if nome not in no_repo:
            continue
        raw = s.get(f"{API}/repos/{repo}/contents/{PASTA}/{nome}", params={"ref": branch},
                    headers={"Accept": "application/vnd.github.raw+json"}, timeout=600)
        if raw.status_code == 200:
            (pasta_local / nome).write_bytes(raw.content)
            feitos.append(nome)
    return feitos
