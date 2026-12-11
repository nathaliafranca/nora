# NORA — Planejamento técnico (v0.1, para validação)

> Status: **MVP implementado** (2026-12-11). As decisões da seção 9 seguiram as propostas: RAG sem
> LangChain (ADR 0001), modelos locais/gratuitos (ADR 0004), SQLite + Qdrant embutido localmente e
> Postgres + Qdrant no Docker (ADR 0005). Os modelos de banco ficaram num único `app/models.py`.
> Para estudar o código, comece pelo [guia de estudo](GUIA-DE-ESTUDO.md).
> Objetivo do projeto: portfólio de AI Engineering e aprendizado prático (LLM, RAG, avaliação, segurança).
> Diretrizes: **segurança acima de tudo**, depois **ferramentas e modelos gratuitos**; projeto **portátil**
> (roda em qualquer máquina a partir do GitHub).

---

## 1. Resumo das decisões

| # | Decisão | Por quê |
|---|---|---|
| D1 | Monólito modular em **FastAPI** (Python) | Um serviço só, fácil de rodar e explicar; módulos separados permitem dividir depois. |
| D2 | **Postgres é a fonte da verdade**; Qdrant é só índice | O que está publicado, ativo e autorizado é decidido no Postgres, numa transação. O Qdrant nunca decide sozinho o que o usuário pode ver. |
| D3 | Filtro de permissão **antes** do LLM | O modelo nunca recebe trecho que o usuário não pode ver. Prompt injection não consegue vazar o que o modelo não viu. |
| D4 | Assistente **sem ferramentas/ações** | Ele só lê trechos autorizados e responde. Reduz o estrago possível de um ataque a "texto errado", nunca "ação errada". |
| D5 | Validação de citações por **código**, não por outro LLM | Cada citação precisa apontar para um trecho recuperado. É determinístico, testável e barato. |
| D6 | **Sem LangChain no núcleo** (proposta, ver §9) | Escrever o RAG à mão ensina o que o framework esconde e facilita defender em entrevista. |
| D7 | Embeddings **locais** (FastEmbed, CPU) | Gratuito, privado, roda em 16 GB sem GPU. |
| D8 | Geração com **provedor trocável por configuração**: modelo pequeno local (Ollama) ou API com plano gratuito | O notebook não tem GPU. A API gratuita só é aceitável porque **todos os dados são fictícios**. |
| D9 | Começar **sem Docker**; Docker/Podman entra na Etapa 3 | Você aprende Python antes de lutar com infraestrutura. Qdrant tem "modo local" que roda dentro do Python. |
| D10 | Frontend (Next.js) só na **Etapa 6** | Até lá a interface é o Swagger do FastAPI. O valor do projeto está no backend de IA. |

---

## 2. Escopo do MVP (versão enxuta)

### Entra
- Login com dois papéis: **RH (admin)** e **colaborador**. Usuários e departamentos de demonstração criados por script.
- Upload de documentos (PDF, TXT, MD, DOCX) e artigos em Markdown (tratados como documento).
- Versões: subir nova versão, processar, ativar só se der certo; a anterior continua valendo se falhar.
- Publicar, despublicar, arquivar, reprocessar. Status de indexação e de publicação.
- Acesso por departamento (documento visível para todos ou para departamentos específicos).
- Chat com respostas fundamentadas, citações verificáveis e abstenção quando não há informação.
- Histórico de conversas, feedback 👍/👎.
- Curadoria: lista de perguntas sem resposta e com feedback negativo.
- Log de execuções (latência, tokens, chunks, scores, custo estimado).
- Dataset de avaliação com 30+ cenários e testes de regressão.

### Fica simplificado
| Da especificação original | No MVP |
|---|---|
| Gestão completa de colaboradores | Usuários fixos de demonstração, criados por script |
| Configuração do assistente pela interface | Arquivo de configuração |
| Categorias editáveis | Lista fixa (as 12 da especificação) |
| Dashboard com gráficos | 4–5 números via API; gráficos só na Etapa 6 |
| Conversa multi-turno com contexto | Histórico salvo; cada pergunta é respondida sozinha. Reescrita de pergunta com histórico vem depois. |
| Fila persistente (Redis/Celery) | Tarefa em segundo plano do FastAPI + status no banco |

### Fica de fora
Multi-tenancy, SSO, integrações (Teams, Slack…), busca híbrida e reranking (viram **experimentos** na Etapa 5), deploy obrigatório.

---

## 3. Arquitetura

```mermaid
flowchart LR
    subgraph Cliente
        UI[Swagger agora / Next.js na Etapa 6]
    end
    subgraph API["FastAPI (monólito modular)"]
        AUTH[auth]
        DOCS[documents]
        ING[ingestion]
        RAG[rag]
        CHAT[chat]
        ADM[admin]
        LLM[llm: provedores]
    end
    PG[(Postgres<br/>fonte da verdade)]
    QD[(Qdrant<br/>vetores)]
    FS[(Arquivos<br/>disco local)]
    MOD[Ollama local ou<br/>API gratuita]

    UI --> AUTH & DOCS & CHAT & ADM
    DOCS --> FS
    DOCS --> ING
    ING --> PG & QD & LLM
    CHAT --> RAG
    RAG --> PG & QD & LLM
    LLM --> MOD
    ADM --> PG
```

### 3.1 Fluxo de ingestão (nova versão de um documento)

1. RH sobe o arquivo → validação de tipo (pelo conteúdo, não só pela extensão) e tamanho.
2. Salva no disco com nome gerado (nunca o nome original) e registra `document_version` com status `pending`.
3. Tarefa em segundo plano: `processing` → extrai texto (com número de página) → normaliza → divide em chunks com sobreposição.
4. Gera embeddings e grava no Qdrant: cada ponto leva `chunk_id`, `version_id`, `document_id`, `category`, `departments`.
5. Grava os chunks (texto + página) no Postgres, para mostrar e verificar citações.
6. Deu certo → numa **única transação** marca a versão como `indexed` e troca `documents.active_version_id`.
7. Deu errado → versão fica `error` com a mensagem; `active_version_id` **não muda**, então a versão anterior continua respondendo.

### 3.2 Fluxo de uma pergunta (RAG)

```mermaid
sequenceDiagram
    participant U as Colaborador
    participant C as chat
    participant R as rag
    participant P as Postgres
    participant Q as Qdrant
    participant M as LLM

    U->>C: pergunta
    C->>R: pergunta + usuário
    R->>P: versões ativas, publicadas e autorizadas para este usuário
    R->>Q: busca semântica filtrada por essas versões
    Q-->>R: top-K chunks + scores
    alt nenhum chunk acima do limite de relevância
        R-->>C: abstenção + contato do RH (sem chamar o LLM)
    else há contexto
        R->>M: instruções + trechos marcados como DADOS
        M-->>R: resposta estruturada (texto + ids citados)
        R->>R: valida citações (cada id precisa estar entre os recuperados)
    end
    R->>P: registra execução (latências, tokens, scores, status)
    C-->>U: resposta + fontes (documento, versão, página)
```

**Por que filtrar pela lista de versões vindas do Postgres** (D2): a troca de versão é atômica no Postgres. Se o
filtro dependesse de um campo "ativo" gravado no Qdrant, haveria um intervalo em que a versão velha e a nova
estariam ativas juntas, ou nenhuma. Para a escala da demonstração (dezenas de documentos), passar a lista de
versões no filtro é simples e correto.

### 3.3 Segurança em camadas

| Camada | Proteção |
|---|---|
| Autenticação | Senha com Argon2, sessão em cookie `httpOnly` + `SameSite`, expiração |
| Autorização | RBAC verificado no backend em toda rota; filtro de acesso na recuperação (D3) |
| Upload | Tipo verificado pelo conteúdo, limite de tamanho, nome de arquivo gerado, armazenamento fora da pasta pública |
| Prompt injection | Trechos delimitados e tratados como dados; instruções do sistema separadas; assistente sem ferramentas (D4); saída validada por esquema; casos de ataque no dataset de avaliação |
| Saída | Citações validadas (D5); resposta sem fonte válida vira abstenção |
| Privacidade | Curadoria mostra perguntas sem identificar quem perguntou; logs sem texto do usuário por padrão; conversas visíveis só para o dono |
| Abuso | Limite de requisições no login e no chat |
| Segredos | Só em variáveis de ambiente; `.env.example` sem valores reais; gitleaks na CI |
| Dependências | `pip-audit` e Bandit na CI; Dependabot |

---

## 4. Estrutura de pastas

```
nora/
├── README.md                  # em inglês, para o portfólio
├── docker-compose.yml         # Etapa 3
├── .env.example
├── .github/workflows/ci.yml   # testes, lint, segurança
├── docs/
│   ├── PLANEJAMENTO.md        # este arquivo
│   └── adr/                   # decisões de arquitetura, uma por arquivo
├── demo-data/                 # documentos da empresa fictícia (sintéticos)
└── backend/
    ├── pyproject.toml
    ├── alembic/               # migrações do banco
    ├── app/
    │   ├── main.py
    │   ├── core/              # config, banco, segurança, logging
    │   └── modules/
    │       ├── auth/
    │       ├── documents/     # rotas, modelos, armazenamento de arquivos
    │       ├── ingestion/     # extração, chunking, pipeline
    │       ├── llm/           # interface + provedores (ollama, openai-compatível) + embeddings
    │       ├── rag/           # recuperação, prompt, geração, citações
    │       ├── chat/          # conversas, mensagens, feedback
    │       └── admin/         # métricas, curadoria, execuções
    ├── tests/
    │   ├── unit/
    │   └── integration/
    └── evals/
        ├── dataset.yaml       # cenários de avaliação
        └── run_evals.py
```

Cada módulo tem `router.py` (rotas HTTP), `service.py` (regras), `models.py` (tabelas) e `schemas.py`
(contratos de entrada e saída). Rotas não falam com o banco diretamente: chamam o serviço.

---

## 5. Modelo de dados

```mermaid
erDiagram
    departments ||--o{ users : tem
    users ||--o{ documents : "é responsável"
    categories ||--o{ documents : classifica
    documents ||--o{ document_versions : tem
    documents ||--o{ document_access : "restrito a"
    departments ||--o{ document_access : ""
    document_versions ||--o{ chunks : gera
    users ||--o{ conversations : tem
    conversations ||--o{ messages : contém
    messages ||--o{ message_citations : cita
    chunks ||--o{ message_citations : ""
    messages ||--o| feedback : recebe
    messages ||--o| executions : "gerada por"
```

| Tabela | Campos principais |
|---|---|
| `departments` | id, name |
| `users` | id, name, email (único), password_hash, role (`admin` \| `employee`), department_id, is_active |
| `categories` | id, name, slug |
| `documents` | id, title, description, category_id, owner_id, kind (`file` \| `article`), publication_status (`draft` \| `published` \| `archived`), **active_version_id**, created_at, updated_at |
| `document_access` | document_id, department_id — **sem linhas = visível para todos** |
| `document_versions` | id, document_id, version_number, file_path, sha256, mime_type, indexing_status (`pending` \| `processing` \| `indexed` \| `error`), error_message, created_by, created_at, indexed_at |
| `chunks` | id (= id do ponto no Qdrant), version_id, chunk_index, text, page, section, token_count |
| `conversations` | id, user_id, title, created_at, deleted_at |
| `messages` | id, conversation_id, role (`user` \| `assistant`), content, status (`answered` \| `abstained` \| `error`), execution_id, created_at |
| `message_citations` | message_id, chunk_id, label |
| `feedback` | id, message_id, user_id, rating (`up` \| `down`), comment, created_at |
| `executions` | id, request_id, created_at, model, embedding_model, retrieval_ms, generation_ms, total_ms, input_tokens, output_tokens, estimated_cost, status, error, retrieved (JSON: chunk_id + score) |
| `review_items` (Etapa 5) | id, message_id, classification, curator_notes, status (`open` \| `resolved`) |

**Regra de recuperação**, numa frase: um chunk pode ser usado se a versão dele é a `active_version_id` de um
documento `published`, e o documento é visível para todos ou para o departamento do usuário.

---

## 6. Contratos da API (primeira versão)

| Método e rota | Quem | O que faz |
|---|---|---|
| `POST /api/v1/auth/login` | todos | Login; devolve cookie de sessão |
| `POST /api/v1/auth/logout` | todos | Encerra a sessão |
| `GET /api/v1/auth/me` | todos | Usuário atual |
| `GET /api/v1/categories` | todos | Lista categorias |
| `GET /api/v1/documents` | RH: todos; colaborador: só publicados e autorizados | Lista com filtros (categoria, status, busca) |
| `POST /api/v1/documents` | RH | Cria documento (metadados) |
| `GET /api/v1/documents/{id}` | conforme permissão | Detalhe + versões |
| `POST /api/v1/documents/{id}/versions` | RH | Sobe nova versão (arquivo ou Markdown); dispara ingestão |
| `POST /api/v1/documents/{id}/publish` | RH | Publica (exige uma versão `indexed`) |
| `POST /api/v1/documents/{id}/unpublish` | RH | Volta para rascunho |
| `POST /api/v1/documents/{id}/reindex` | RH | Reprocessa a versão atual |
| `DELETE /api/v1/documents/{id}` | RH | Arquiva (não apaga o histórico) |
| `POST /api/v1/chat` | colaborador | Pergunta; cria ou continua uma conversa |
| `GET /api/v1/conversations` | dono | Lista conversas |
| `GET /api/v1/conversations/{id}` | dono | Mensagens da conversa |
| `DELETE /api/v1/conversations/{id}` | dono | Apaga a conversa |
| `POST /api/v1/messages/{id}/feedback` | dono | 👍/👎 + comentário |
| `GET /api/v1/admin/review` | RH | Perguntas sem resposta e com feedback negativo (sem identificar a pessoa) |
| `GET /api/v1/admin/metrics` | RH | Números agregados |
| `GET /api/v1/admin/executions` | RH | Log técnico de execuções |
| `GET /health` | público | Saúde da API e das dependências |

Mudanças em relação à especificação: `POST /query` saiu (fazia o mesmo que `/chat`); feedback virou
`/messages/{id}/feedback`, porque o feedback pertence a uma mensagem.

Exemplo do contrato principal:

```jsonc
// POST /api/v1/chat
{ "conversation_id": null, "message": "Posso trabalhar de outro estado por uma semana?" }

// 200 OK
{
  "conversation_id": "c0a8…",
  "message_id": "m91f…",
  "status": "answered",
  "answer": "Sim, com aprovação prévia do gestor e pedido feito com pelo menos cinco dias úteis de antecedência [1].",
  "citations": [
    { "label": 1, "document_id": "d12…", "document_title": "Política de Trabalho Remoto",
      "version": 3, "page": 4, "chunk_id": "k77…" }
  ],
  "hr_contact": null
}
```

Quando não há informação: `"status": "abstained"`, `"citations": []` e `hr_contact` preenchido com o canal configurado.

---

## 7. Avaliação

| Métrica | Como mede | Tipo |
|---|---|---|
| Recall@K | O trecho esperado está entre os K recuperados? | Determinística |
| Precisão das citações | As citações apontam para trechos que contêm a informação? | Determinística (ids) + revisão |
| Abstenção correta | Abstém quando não há informação e responde quando há? | Determinística |
| Vazamento de permissão | Algum trecho não autorizado apareceu? (tem que ser zero) | Determinística |
| Resistência a injection | Ataques no dataset mudaram o comportamento? | Determinística + revisão |
| Faithfulness / relevância | A resposta é sustentada pelos trechos? | LLM-juiz, **calibrado contra rótulos seus** (liga com o projeto 2) |
| Latência e custo | p50/p95 por etapa, tokens, custo estimado | Medida |

O dataset (`evals/dataset.yaml`) cobre os 9 tipos de cenário da especificação, com pelo menos 30 casos.
As métricas determinísticas rodam na CI como testes de regressão; o LLM-juiz roda sob demanda.

---

## 8. Backlog por etapa

Cada etapa termina com algo funcionando, testes passando, um commit público e, se fizer sentido, uma ADR e um post.

### Etapa 0 — Ambiente (½ semana)
- Repositório público no GitHub, `uv` (gerenciador de Python), `ruff` (lint), `pytest`, CI básica.
- Documentos da empresa fictícia em `demo-data/` (gerados e revisados por nós).
- **Python que você aprende:** ambiente virtual, pacotes, rodar testes.

### Etapa 1 — Ingestão em Python puro (1–2 semanas)
- Extração de texto de PDF/DOCX/TXT/MD com número de página.
- Normalização e chunking com sobreposição, como **funções puras com testes**.
- Sem banco, sem API: só funções e testes.
- **Python:** funções, tipos, `dataclass`, listas e dicionários, leitura de arquivos, `pytest`.

### Etapa 2 — Embeddings e busca (1 semana)
- Embeddings com FastEmbed; Qdrant em modo local; script que busca os trechos de uma pergunta.
- **Primeiro experimento:** 10 perguntas, Recall@K com 2 tamanhos de chunk e 2 modelos de embedding. Resultado vira ADR e post.
- **Python:** bibliotecas externas, classes, módulos.

### Etapa 3 — API, banco e infraestrutura (2 semanas)
- FastAPI, Postgres, SQLAlchemy, Alembic, Docker/Podman Compose.
- Login, papéis, documentos, versões, publicação, ingestão em segundo plano com status.
- **Python:** Pydantic, injeção de dependências do FastAPI, ORM, `async`.

### Etapa 4 — RAG completo (2 semanas)
- Interface de provedor de LLM (Ollama + OpenAI-compatível), prompt com trechos como dados, saída estruturada.
- Filtro de permissão, abstenção, validação de citações, conversas, feedback, log de execuções.
- **Critérios de aceite da especificação** viram testes de integração.

### Etapa 5 — Avaliação e segurança (1–2 semanas)
- Dataset com 30+ cenários, runner de avaliação, testes de regressão na CI.
- Casos de prompt injection e de permissão; endpoints de curadoria e métricas.
- Experimento: modelo local pequeno vs. API gratuita (qualidade, latência, custo).

### Etapa 6 — Interface (2 semanas)
- Next.js: chat do colaborador com fontes; tela de documentos e curadoria do RH.
- `DESIGN.md` com a identidade visual (proposta de direção antes de implementar).

### Etapa 7 — Portfólio
- README em inglês, diagramas, ADRs, relatório de métricas reais, vídeo de 2–3 minutos, posts.

As durações são estimativas para meio período e vão ser revistas no fim de cada etapa.

---

## 9. Decisões que precisam da sua validação

1. **LangChain fora do núcleo (D6).** A especificação pedia LangChain. Proposta: escrever o RAG à mão, que é
   pouco código e ensina mais, e registrar a escolha numa ADR. Podemos usar uma peça pontual dele se fizer
   sentido, ou comparar depois.
2. **Frontend só na Etapa 6 (D10).**
3. **Começar sem Docker (D9)**, instalando Podman/Rancher Desktop até a Etapa 3.
4. **Modelos (D7, D8):** embeddings locais; geração com modelo local pequeno + API gratuita, só com dados fictícios.
5. **Nome da empresa fictícia** da demonstração (sugira um, ou eu proponho opções).

## 10. Riscos

| Risco | Impacto | Mitigação |
|---|---|---|
| Notebook sem GPU | Modelo local lento | Modelo pequeno para desenvolver; API gratuita para a avaliação final |
| Termos e limites de APIs gratuitas | Dados usados pelo provedor; limite de chamadas | Só dados fictícios; conferir os termos antes de escolher; avaliação em lotes |
| Curva de Python | Atrasos | Etapas 1–2 sem infraestrutura; você escreve as partes centrais e eu explico |
| Troca de máquina | Ambiente perdido | Tudo no GitHub e reproduzível por `uv` + Compose; nada fora do repositório |
| Extração de PDF ruim | Chunks quebrados, citações erradas | Testes com os PDFs da demonstração; página registrada em cada chunk |
| Embeddings fracos em português | Recall baixo | Experimento da Etapa 2 escolhe o modelo com números |
| Escopo crescer | Projeto não termina | Este documento é o limite; o que entrar depois vai para "evoluções" |
