# De onde vêm as ideias

Nenhum destes repositórios é dependência obrigatória. Cada um inspirou uma parte.
Antes de copiar código, confira a licença de cada um.

| Parte do pipeline | Referência | O que aproveitamos |
|---|---|---|
| Plano de busca e snowballing | ResearchQ (`ErenDexter/ResearchQ`) | Buscas registradas em arquivo, com data e contagem; seguir referências e citações |
| Extração com evidência | AI_LitReview (`robsonsilvalopes/AI_LitReview`) | Trecho literal de onde saiu cada resposta; cascata de fontes abertas por DOI; Ollama |
| Perguntas em YAML e gabarito | MetaBeeAI (`MetaBeeAI/MetaBeeAI`) | Uma pasta por artigo, perguntas em `questions.yml`, avaliação contra respostas de referência |
| Esquema e validação | SciKGExtract (`sciknoworg/scikgextract`) | Saída restrita por JSON Schema, etapa de validação |
| Download e suplementos | fetchpdf (`The-Metascience-Observatory/fetchpdf`), fulltext-article-downloader | Manifesto de suplementos, proveniência com hashes |
| Triagem local | Summarize-PubMed-abstracts... (`sudiptabaroi`) | Metadados vindos do PubMed e não do modelo; checagem de números e genes contra o texto; retomar de onde parou |

## Pendências conhecidas

- Os módulos de rede (`discover`, `fetch`) foram escritos com base na documentação das APIs
  (Europe PMC, OpenAlex, Unpaywall), mas só os testes com respostas simuladas foram executados.
  Rode `ncorf discover --help` e teste com poucos artigos antes de uma coleta grande.
- Tabelas de suplemento em PDF costumam quebrar sequências de aminoácidos. Revise as linhas marcadas.
- A avaliação por nome de peptídeo é estrita: variações como `vvi-miPEP171d1` x `miPEP171d1` contam como erro.
