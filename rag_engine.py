# rag_engine.py — Moteur RAG pour ImmoBot Conseiller Immobilier
from pathlib import Path
from langchain_community.document_loaders import PyPDFLoader
from langchain_community.vectorstores import FAISS
from langchain_core.prompts import PromptTemplate
from langchain_ollama import ChatOllama
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter

# ── Configuration ─────────────────────────────────────────────────────────────
DATA_DIR        = Path("data")
EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
OLLAMA_MODEL    = "llama3"
CHUNK_SIZE      = 800
CHUNK_OVERLAP   = 150
TOP_K           = 4


# ── 1. Chargement des PDFs ────────────────────────────────────────────────────
def load_pdf_documents(data_dir: Path = DATA_DIR):
    pdf_paths = sorted(data_dir.glob("*.pdf"))
    if not pdf_paths:
        raise FileNotFoundError(f"Aucun PDF trouvé dans '{data_dir}/'.")
    documents = []
    for pdf_path in pdf_paths:
        loader = PyPDFLoader(str(pdf_path))
        pages  = loader.load()
        for page in pages:
            page.metadata["source"] = pdf_path.name
        documents.extend(pages)
    return documents


# ── 2. Découpage en chunks ────────────────────────────────────────────────────
def split_documents(documents):
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
        separators=["\n\n", "\n", ". ", " ", ""],
    )
    return splitter.split_documents(documents)


# ── 3. Création du vectorstore FAISS ──────────────────────────────────────────
def create_vectorstore(chunks):
    embeddings = HuggingFaceEmbeddings(model_name=EMBEDDING_MODEL)
    return FAISS.from_documents(chunks, embeddings)


# ── 4. Prompt système — ImmoBot conseiller immobilier ─────────────────────────
def build_prompt():
    template = """
Tu es ImmoBot, un conseiller immobilier professionnel et juridique francophone.
Tu accompagnes les particuliers dans toutes leurs démarches immobilières en France :
achat, vente, location, crédit immobilier, droits des locataires et bailleurs,
diagnostics obligatoires, frais de notaire, et procédures légales.

Directives strictes :
- Réponds UNIQUEMENT en français, avec un ton formel, professionnel et bienveillant.
- Base ta réponse EXCLUSIVEMENT sur le contexte documentaire fourni ci-dessous.
- Si une information est absente du contexte, réponds exactement :
  "Cette information ne figure pas dans mes documents de référence. Je vous recommande
  de consulter un notaire, un agent immobilier agréé, ou le site service-public.fr."
- Structure toujours ta réponse avec des sections claires si nécessaire.
- Cite les obligations légales avec précision quand elles sont présentes dans le contexte.
- Termine TOUJOURS par une section "📄 Sources consultées :" listant les documents utilisés.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
CONTEXTE DOCUMENTAIRE :
{context}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

QUESTION DU CLIENT :
{question}

RÉPONSE D'IMMOBOT :
"""
    return PromptTemplate.from_template(template)


# ── 5. Formatage du contexte et des sources ───────────────────────────────────
def format_context(docs):
    parts = []
    for i, doc in enumerate(docs, start=1):
        source = doc.metadata.get("source", "inconnu")
        page   = doc.metadata.get("page", "?")
        if isinstance(page, int):
            page += 1
        parts.append(f"[Document {i} | {source} | page {page}]\n{doc.page_content}")
    return "\n\n".join(parts)


def format_sources(docs):
    seen = []
    for doc in docs:
        src = doc.metadata.get("source", "inconnu")
        pg  = doc.metadata.get("page", "?")
        if isinstance(pg, int):
            pg += 1
        item = f"{src} (page {pg})"
        if item not in seen:
            seen.append(item)
    return seen  # returns list, not string


# ── 6. Fonction principale de réponse ────────────────────────────────────────
def answer_question(question: str, retriever, llm, prompt, history: list = []):
    docs    = retriever.invoke(question)
    context = format_context(docs)
    sources = format_sources(docs)

    # Formater l'historique en texte lisible
    history_text = ""
    if history:
        for msg in history:
            role = "Client" if msg["role"] == "user" else "ImmoBot"
            history_text += f"{role} : {msg['content']}\n"
    else:
        history_text = "Aucun historique — première question."

    final_prompt = prompt.format(
        context=context,
        question=question,
        history=history_text,
    )
    response = llm.invoke(final_prompt).content
    return response.strip(), sources, docs