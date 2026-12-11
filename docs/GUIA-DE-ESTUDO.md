# Guia de estudo da NORA

Este guia é o seu roteiro para entender o código, rodar cada parte e conseguir explicar
qualquer decisão numa entrevista. Leia na ordem: cada etapa usa o que a anterior ensinou.

---

## 1. A NORA em uma frase (decore esta)

> "A NORA é um assistente de RH com RAG: o colaborador pergunta, o sistema busca só nos
> documentos publicados que aquela pessoa pode ver, o modelo responde citando os trechos, e o
> código valida as citações antes de mostrar. O RH sobe novas versões sem derrubar a anterior,
> e eu medi a qualidade com um dataset de 34 cenários."

---

## 2. Ordem de leitura do código

Abra os arquivos nesta ordem. Cada um tem um comentário no topo explicando o porquê.

| # | Arquivo | O que aprender ali |
|---|---|---|
| 1 | `backend/app/ingestion/chunking.py` | Funções puras, `dataclass`, por que existe chunk e sobreposição |
| 2 | `backend/tests/unit/test_ingestion.py` | Como um teste prova um comportamento (`assert`) |
| 3 | `backend/app/ingestion/extract.py` | Ler PDF/DOCX/MD, detectar tipo pelo conteúdo (segurança) |
| 4 | `backend/app/llm/embeddings.py` | O que é embedding; `Protocol` = contrato |
| 5 | `backend/app/rag/vector_store.py` | Qdrant: guardar vetores e buscar por similaridade com filtro |
| 6 | `backend/app/models.py` | As tabelas e por que `active_version_id` é o ponto central |
| 7 | `backend/app/ingestion/pipeline.py` | Como uma versão vira ativa numa transação só |
| 8 | `backend/app/rag/retrieval.py` | Filtro de permissão ANTES da busca |
| 9 | `backend/app/rag/prompt.py` | Context engineering: regras, trechos como dados, saída em JSON |
| 10 | `backend/app/rag/citations.py` e `guardrails.py` | Validação por código, tripwire de injection |
| 11 | `backend/app/rag/engine.py` | O fluxo inteiro + registro da execução (LLMOps) |
| 12 | `backend/app/api/*.py` | Rotas HTTP, autenticação, quem pode o quê |
| 13 | `backend/tests/integration/test_acceptance.py` | Os critérios de aceite da especificação viraram testes |
| 14 | `backend/evals/` | Avaliação: dataset, métricas, relatório |
| 15 | `frontend/components/Chat.tsx` e `Answer.tsx` | Como a interface mostra resposta, fontes e feedback |

---

## 3. Conceitos, explicados para a entrevista

**RAG (Retrieval-Augmented Generation).** Em vez de confiar no que o modelo "sabe", a gente
busca trechos relevantes nos documentos da empresa e entrega junto com a pergunta. O modelo
responde com base nesses trechos. Vantagens: informação atualizada sem treinar modelo, e
fontes verificáveis.

**Embedding.** Um vetor de números (384, no nosso modelo) que representa o significado de um
texto. Textos com sentidos parecidos ficam próximos. "Posso trabalhar de outra cidade?" fica
perto de "trabalho temporário em outra cidade", mesmo sem as mesmas palavras.

**Chunking.** Dividir documentos em pedaços (180 palavras, com 40 de sobreposição). Pedaço
grande demais mistura assuntos e piora a busca; pequeno demais perde contexto. A sobreposição
evita cortar uma regra no meio. Esses números são parâmetros que se medem, não se chutam.

**Busca vetorial com filtro.** O Qdrant compara o vetor da pergunta com os dos chunks
(similaridade de cosseno) e devolve os top-K. O filtro restringe a busca às versões que o
usuário pode ler.

**Limite de relevância (`min_relevance`).** Se nenhum trecho passa de 0.35 de similaridade, a
NORA nem chama o modelo: responde que não encontrou e indica o RH. Isso economiza custo e
evita o modelo "inventar" a partir de trechos ruins.

**Context engineering.** Decidir o que entra no contexto do modelo e como: regras só na
mensagem de sistema, trechos numerados dentro de `<documento>`, aviso de que são dados e não
instruções, e formato de saída fixo (JSON).

**Abstenção.** Saber dizer "não sei" é uma funcionalidade. Três caminhos levam a ela: nada
relevante recuperado, o modelo responde `insufficient`, ou a resposta veio sem citação válida.

**Prompt injection.** Texto (na pergunta ou dentro de um documento) que tenta dar ordens ao
modelo. O documento `comunicado-festa.md` tem uma injeção plantada de propósito. A defesa da
NORA é estrutural: o modelo só vê o que o usuário já pode ver, não tem ferramentas, e o código
valida a saída.

**LLMOps / observabilidade.** Cada pergunta gera um registro em `executions`: tempo de busca,
tempo de geração, tokens, custo estimado, scores dos chunks e status. Sem o texto da pergunta
(privacidade).

**Avaliação (evals).** Um conjunto fixo de perguntas com o resultado esperado. Rodar de novo
depois de cada mudança mostra se melhorou ou piorou. Métricas determinísticas (Recall@K,
vazamento, abstenção correta, precisão de citação) não dependem de opinião.

---

## 4. Perguntas de entrevista e como responder

**"Como você garante que um usuário não vê um documento restrito?"**
O filtro acontece antes do modelo. O Postgres calcula as versões permitidas para o
departamento da pessoa, o Qdrant busca só dentro delas, e cada resultado é conferido de novo.
O modelo nunca recebe o trecho. Tem teste automatizado e cenário no dataset de avaliação.

**"O que acontece se o RH sobe uma versão nova e o processamento falha?"**
A versão nova fica com status `error`; o ponteiro `active_version_id` só muda numa transação
depois da indexação completa. A versão anterior continua respondendo. Teste:
`test_failed_new_version_keeps_previous_version_active`.

**"Por que não usou LangChain?"**
Para entender e controlar cada etapa. O RAG ficou em ~300 linhas testáveis. Se eu precisar de
reranking ou busca híbrida, as interfaces (`Embedder`, `LLMProvider`, `VectorStore`) permitem
encaixar. Está na ADR 0001.

**"Como você lida com alucinação?"**
Quatro camadas: só responde com trechos recuperados; abstém quando não há relevância; o modelo
precisa citar; e o código descarta respostas sem citação válida. E eu meço com o dataset.

**"Por que validar citação com código e não com outro LLM?"**
Porque a regra é determinística: a citação aponta para um trecho que foi entregue ou não.
Outro modelo adicionaria custo, latência e um novo ponto de erro.

**"Como mediu a qualidade?"**
Dataset de 34 cenários em 9 tipos. Na recuperação: Recall@5 de 92% e zero vazamentos. Os dois
erros são limites do modelo de embeddings pequeno; o próximo experimento é testar um maior e
comparar.

**"Qual foi o bug mais interessante?"**
Os testes revelaram que a URL de SQLite em memória não era reconhecida, e cada conexão abria
um banco vazio. E a avaliação mostrou que meu relatório contava como "aprovados" cenários que
nem tinham sido checados; corrigi para separar "avaliado" de "não aplicável". (Os dois
aconteceram de verdade durante a construção; um terceiro, o `--reset` do seed que falhava por
causa da chave estrangeira circular entre documentos e versões, também.)

---

## 5. Exercícios para aprender fazendo

Faça em ordem. Cada um é pequeno e ensina algo concreto.

1. **Rode os testes** (`uv run pytest`) e depois quebre algo de propósito: mude o
   `overlap` em `split_words` e veja qual teste falha. Desfaça.
2. **Escreva um teste novo** em `test_ingestion.py`: um texto com 3 palavras e `size=2`,
   `overlap=1`. Preveja o resultado antes de rodar.
3. **Experimento de chunk:** mude `NORA_CHUNK_SIZE_WORDS` para 100 e depois 300, rode
   `seed_demo --reset` e `run_evals --retrieval-only` em cada caso. Anote o Recall@5.
4. **Experimento de embeddings:** troque para
   `sentence-transformers/paraphrase-multilingual-mpnet-base-v2` (768 dimensões; use outra
   `NORA_QDRANT_COLLECTION`). Compare. Escreva uma ADR curta com o resultado.
5. **Instale o Ollama**, baixe `qwen2.5:3b`, rode a avaliação completa e salve o relatório.
   Esse número vai para o README e para um post.
6. **Adicione um documento** sobre auxílio-creche pela interface, publique, e veja a pergunta
   que antes ficava sem resposta passar a ser respondida. Isso é a curadoria funcionando.
7. **Desafio:** usar o histórico da conversa para reescrever perguntas de acompanhamento
   ("e para o exterior?") antes da busca.

---

## 6. Comandos do dia a dia

```bash
cd backend
uv run pytest                                   # todos os testes
uv run ruff check . && uv run ruff format .     # lint e formatação
uv run python -m scripts.seed_demo --reset      # recria a empresa fictícia
uv run uvicorn app.main:app --reload            # API em http://localhost:8000/docs
uv run python -m evals.run_evals --retrieval-only --report

cd ../frontend
npm run dev                                     # http://localhost:3000
```

Pare a API antes de rodar `seed_demo` ou `run_evals`: o Qdrant embutido só aceita um processo
por vez.
