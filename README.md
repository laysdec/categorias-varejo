# Categorias (varejo)

App Streamlit de acompanhamento das categorias do varejo DecMinas. Não tem ligação com o Mix Mínimo nem com o Simulador.

## Telas
- **Painel**: filtros de meses (vários = acumulado), equipe, vendedor e clientes (todos, só varejo, só redes Top Contas); cartões de vendido, atingimento, comparação com o período anterior e clientes que compraram; insights do último mês contra o anterior; tabela por categoria com detalhes.
- **Administração** (só a administradora): atualizar a base de vendas, o master data e lançar metas (digitando, distribuindo pela participação média ou por planilha).

## Regras
- Venda líquida: TIPOVENDA `VENDA` + `DEVOLUCAO`. Ficam de fora `VENDAS`, `TRANSFERENCIA`, `BONIFICACAO` e `CANCELADA`.
- Categorias fora do app: Herbal Essences, Aussie e Phebo.
- Equipes: as que estiverem nos Secrets (seção `[equipes]`).
- Master data: os clientes da coluna `COD DEC` são das redes de Top Contas.
- Apoio e Super Nosso (coluna `REDE` do master data) contam toda a venda, de qualquer equipe e de qualquer tipo,
  menos `VENDAS`. Essa venda fica na equipe definida em `equipe_apoio_sn` nos Secrets.
- Metas: por mês, equipe e categoria; valem para a venda total da equipe (todos os clientes).

## Publicar no Streamlit Community Cloud
1. Main file: `app.py`.
2. Em *Settings → Secrets*, coloque (troque as senhas):
   ```
   senha_acesso = "senha de quem só vê o painel"
   admin_senha = "senha só da administradora"
   admins = []

   equipe_apoio_sn = "Nome curto da equipe que atende Apoio e Super Nosso"

   vendedores_fora = []   # nomes completos de vendedores que não entram em nenhuma análise

   [equipes]
   "NOME COMPLETO DA EQUIPE" = "Nome curto"
   ```
3. O repositório é público, mas o código não tem dados nem nomes: tudo fica nos Secrets e no servidor do app.
   Quem abre o link vê só a tela de senha.

As bases enviadas pela Administração ficam na pasta `data/` do servidor do app e, com os Secrets abaixo,
ganham uma cópia num repositório **privado** só de dados. Quando o app dorme ou reinicia, ele traz essa cópia de volta.
Este repositório de código é público, por isso os dados nunca vão para ele.

```
GITHUB_TOKEN = "github_pat_..."         # Contents: Read and write, só no repositório de dados
GITHUB_REPO_DADOS = "usuario/repositorio-de-dados"
```
