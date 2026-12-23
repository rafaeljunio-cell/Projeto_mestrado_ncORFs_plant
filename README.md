# ncorf-pipeline

Pipeline de **metadados automatizado de ncORFs** (miPEPs, sORFs/smORFs, peptídeos codificados
por lncRNAs e circRNAs, uORFs) em **plantas e fungos**.

```
discover  ->  fetch  ->  parse  ->  extract  ->  validate  ->  export
 (APIs)     (PDF/XML     (texto     (IA local,    (regras,     (CSV e
            + suplementos) Markdown)  campo a campo) checagens)  JSON)
```

1. **discover**: busca em Europe PMC e OpenAlex por um plano registrado em `config/search_plan.yaml`,
   mais *snowballing* (referências e citações) a partir de DOIs-semente.
2. **fetch**: baixa texto completo e material suplementar **de acesso aberto** para
   `data/papers/<doi>/` (uma pasta por artigo, nomeada pelo DOI).
3. **parse**: converte XML JATS, PDF e tabelas (xlsx/csv) em texto.
4. **extract**: um modelo local (Ollama, por exemplo Llama) responde **um campo por vez**, copiando
   do texto a **evidência literal** de cada resposta.
5. **validate**: confere sequência de aminoácidos, tamanho, formato da espécie e consistência.
6. **export**: junta tudo em `data/exports/peptides.csv` e `peptides.json` (um peptídeo por linha).

## Instalação (Windows, Mac ou Linux)

Requisitos: Python 3.10+, [Ollama](https://ollama.com) e o modelo:

```bash
ollama pull llama3.1:8b

git clone https://github.com/SEU_USUARIO/ncorf-pipeline.git
cd ncorf-pipeline
python -m venv .venv
.venv\Scripts\activate          # no Mac/Linux: source .venv/bin/activate
pip install -e ".[pymupdf]"     # leitura de PDF leve; use ".[docling]" para tabelas melhores
copy .env.example .env          # preencha CONTACT_EMAIL (cp no Mac/Linux)
```

## Uso

```bash
ncorf discover                      # busca pelo plano
ncorf snowball                      # referências e citações das sementes (coloque a planilha em data/gold/)
ncorf fetch --limit 5               # teste primeiro com poucos artigos
ncorf parse --limit 5
ncorf extract --limit 5
ncorf validate --limit 5
ncorf export
ncorf status                        # quantos artigos em cada etapa
ncorf evaluate --gold data/gold/miPEPs_validados.xlsx
ncorf run --doi 10.1038/nature14346 # todas as etapas para um DOI
```

Todas as etapas são **retomáveis**: o `manifest.json` de cada pasta guarda o estado, e o que já
está pronto não é refeito (use `--force` para refazer).

## Pasta de dados e Google Drive

Aponte `DATA_DIR` (no `.env`) para uma pasta sincronizada pelo **Google Drive para computador**.
O pipeline só escreve em disco e o Drive faz o resto, sem precisar de credenciais da API do Drive.

```
data/
  candidates.csv                  um DOI por linha (coluna "decision": escreva "exclude" para pular)
  search_log.csv                  cada busca, com data e número de resultados
  papers/10.1038_nature14346/
    manifest.json                 DOI verdadeiro, origem e hash de cada arquivo, estado das etapas
    fulltext.xml | paper.pdf      texto completo
    supplementary/                material suplementar
    parsed/                       texto e tabelas convertidos
    extracted.json                campos extraídos, com evidência e estado
  exports/peptides.csv | .json
  gold/                           planilha de validados (fora do Git)
```

## O que cada campo carrega

Em `extracted.json`, toda resposta tem `value`, `evidence` (trechos copiados do texto),
`confidence` e `status`:

| status | significado |
|---|---|
| `ok` | valor com evidência encontrada no texto |
| `rule_table` | veio de uma tabela de suplemento por regra, sem IA |
| `not_reported` | o artigo não informa |
| `evidence_not_found` | **revisar**: a evidência citada pelo modelo não está no texto |
| `value_not_in_text` | **revisar**: a sequência dita pelo modelo não aparece no texto |
| `llm_error` | falha na chamada do modelo |

Título, ano e DOI vêm das APIs, nunca do modelo. O `export` marca `needs_review` nas linhas com alertas.

## Editar o esquema de campos

Tudo está em `config/questions.yml`: um campo por pergunta, com tipo, valores permitidos, palavras-chave
(usadas para escolher os trechos do artigo) e instrução. Para incluir um campo novo, basta
acrescentar um bloco; o código não muda. Se mudar o esquema, aumente `schema_version`.

## Artigos pagos, miRBase e exportação

- **PDF manual:** o `fetch` gera `data/manual_queue.csv`. Salve o PDF obtido pela biblioteca no caminho indicado (`paper.pdf`) e rode `ncorf run --doi ...`.
- **miRBase:** baixe o `hairpin.fa` em mirbase.org e salve em `data/ref/hairpin.fa`.
- **JSON:** `peptides.json` traz um registro por artigo, com evidência, local e confiança. Valores sem evidência confirmada ficam em `unverified_value`, fora do CSV.
- **Suplementos `.doc` antigos:** salve como `.docx`; os ignorados aparecem em `supplements_skipped` no manifest.

## Avaliação

`ncorf evaluate --gold planilha.xlsx` compara com a planilha de miPEPs validados (colunas
`Ano | Artigo | doi | Planta/foco | miPEP | Seq`) e informa recall de peptídeos, acerto exato de
sequência e de espécie. Antes de usar a planilha como gabarito, corrija os DOIs duplicados ou trocados.

## Aviso sobre acesso e direitos autorais

- O padrão baixa só o que é legalmente aberto (Europe PMC, Unpaywall).
- `fetch.use_fetchpdf` (desligado por padrão) chama o `fetchpdf`, que consulta várias fontes.
  **Antes de ligar**, leia a documentação dele e confira se cada fonte respeita os termos de uso e a lei de direitos autorais.
- PDFs, suplementos e planilhas de gabarito ficam fora do Git (`.gitignore`).
- Resultados de IA servem para **montar o banco e priorizar leitura**; amostre e confira à mão
  antes de citar ou publicar.

## Testes

```bash
pip install -e ".[dev]"
pytest -q
```

Os testes usam respostas simuladas da internet e do modelo. Ainda não foram rodados contra as APIs reais.

## Referências

Ver [`docs/referencias.md`](docs/referencias.md).
