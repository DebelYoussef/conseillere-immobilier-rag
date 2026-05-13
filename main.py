"""
main.py — ImmoBot API Backend
Démarrage : uvicorn main:app --reload
Swagger UI : http://127.0.0.1:8000/docs
"""

import shutil
from pathlib import Path
from typing import List

from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from rag_engine import (
    load_pdf_documents,
    split_documents,
    create_vectorstore,
    build_prompt,
    answer_question,
    DATA_DIR,
    OLLAMA_MODEL,
    TOP_K,
)
from langchain_ollama import ChatOllama

DATA_DIR.mkdir(exist_ok=True)

# ── Application FastAPI ───────────────────────────────────────────────────────
app = FastAPI(
    title="ImmoBot — Conseiller Immobilier IA",
    description="""
## 🏠 ImmoBot — Assistant Juridique & Immobilier

Bienvenue sur l'API d'ImmoBot, votre conseiller immobilier francophone basé sur l'IA.

### Fonctionnalités :
- **Achat immobilier** : étapes, frais de notaire, compromis de vente
- **Vente immobilier** : procédures, diagnostics obligatoires
- **Location** : droits locataires, droits bailleurs, dépôt de garantie
- **Crédit immobilier** : taux, conditions, simulation

### Utilisation :
1. Chargez vos PDFs via `/upload`
2. Posez vos questions via `/chat`
3. Testez tous les endpoints via cette interface Swagger
""",
    version="1.0.0",
    contact={"name": "ImmoBot Support"},
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)
# Auto-charger les PDFs existants au démarrage
@app.on_event("startup")
def startup_load():
    try:
        chunks = rebuild_index()
        print(f"✅ {len(rag['loaded_files'])} PDF(s) chargés automatiquement ({chunks} chunks)")
    except FileNotFoundError:
        print("⚠️  Aucun PDF dans data/ — en attente d'upload.") 

# ── État global du RAG ────────────────────────────────────────────────────────
rag = {
    "retriever":    None,
    "llm":          None,
    "prompt":       None,
    "loaded_files": [],
    "total_chunks": 0,
}


def rebuild_index():
    """Recharge tous les PDFs et reconstruit l'index FAISS."""
    documents = load_pdf_documents(DATA_DIR)
    chunks    = split_documents(documents)
    vs        = create_vectorstore(chunks)
    rag["retriever"]    = vs.as_retriever(search_kwargs={"k": TOP_K})
    rag["llm"]          = ChatOllama(model=OLLAMA_MODEL, temperature=0)
    rag["prompt"]       = build_prompt()
    rag["loaded_files"] = [p.name for p in sorted(DATA_DIR.glob("*.pdf"))]
    rag["total_chunks"] = len(chunks)
    return len(chunks)


# ── Schémas Pydantic ──────────────────────────────────────────────────────────
class ChatRequest(BaseModel):
    question: str
    history: list = []   # ← AJOUTER ça
    class Config:
        json_schema_extra = {
            "example": {
                "question": "Et combien ça coûte ?",
                "history": [
                    {"role": "user",      "content": "Quelles sont les étapes pour acheter ?"},
                    {"role": "assistant", "content": "Les étapes sont : 1. Recherche..."}
                ]
            }
        }


class ChatResponse(BaseModel):
    answer:   str
    sources:  List[str]
    question: str


class UploadResponse(BaseModel):
    message: str
    files:   List[str]
    chunks:  int


class StatusResponse(BaseModel):
    ready:        bool
    loaded_files: List[str]
    total_chunks: int
    model:        str


# ── Endpoints ─────────────────────────────────────────────────────────────────

@app.get("/", tags=["Général"], summary="Vérification de l'état de l'API")
def root():
    return {
        "status": "en ligne",
        "app": "ImmoBot — Conseiller Immobilier IA",
        "docs": "http://127.0.0.1:8000/docs",
        "index_ready": rag["retriever"] is not None,
    }


@app.get(
    "/status",
    response_model=StatusResponse,
    tags=["Général"],
    summary="État du système RAG",
)
def status():
    """Retourne l'état de l'index FAISS et la liste des documents chargés."""
    return {
        "ready":        rag["retriever"] is not None,
        "loaded_files": rag["loaded_files"],
        "total_chunks": rag["total_chunks"],
        "model":        OLLAMA_MODEL,
    }


@app.post(
    "/upload",
    response_model=UploadResponse,
    tags=["Documents"],
    summary="Charger des documents PDF",
)
async def upload_pdfs(files: List[UploadFile] = File(...)):
    """
    Charger un ou plusieurs fichiers PDF immobiliers.
    L'index FAISS est reconstruit automatiquement après chaque upload.

    **Fichiers recommandés :**
    - guide_achat.pdf
    - guide_vente.pdf
    - guide_location.pdf
    - guide_credit.pdf
    - frais_notaire.pdf
    - loi_alur.pdf
    """
    saved = []
    for file in files:
        if not file.filename.lower().endswith(".pdf"):
            raise HTTPException(
                status_code=400,
                detail=f"'{file.filename}' n'est pas un fichier PDF valide."
            )
        dest = DATA_DIR / file.filename
        with dest.open("wb") as f:
            shutil.copyfileobj(file.file, f)
        saved.append(file.filename)

    try:
        chunks = rebuild_index()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur d'indexation : {e}")

    return {
        "message": f"{len(saved)} document(s) chargé(s) et indexé(s) avec succès.",
        "files":   saved,
        "chunks":  chunks,
    }


@app.post(
    "/chat",
    response_model=ChatResponse,
    tags=["Chat"],
    summary="Poser une question immobilière",
)
def chat(request: ChatRequest):
    """
    Poser une question à ImmoBot, votre conseiller immobilier IA.

    ImmoBot répond en français avec un ton professionnel et juridique,
    en se basant exclusivement sur les documents PDF chargés.

    **Exemples de questions :**
    - Quelles sont les étapes pour acheter un appartement ?
    - Quels diagnostics sont obligatoires avant une vente ?
    - Quels sont les droits du locataire en cas d'expulsion ?
    - Comment calculer les frais de notaire ?
    - Quelle est la durée légale d'un bail de location ?
    """
    if rag["retriever"] is None:
        raise HTTPException(
            status_code=400,
            detail="Aucun document indexé. Veuillez d'abord charger des PDFs via /upload."
        )
    if not request.question.strip():
        raise HTTPException(status_code=400, detail="La question ne peut pas être vide.")

    try:
        answer, sources, _ = answer_question(
            request.question,
            rag["retriever"],
            rag["llm"],
            rag["prompt"],
            request.history, 
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur lors de la génération : {e}")

    return {
        "answer":   answer,
        "sources":  sources,
        "question": request.question,
    }


@app.post(
    "/update-chunking",
    tags=["Documents"],
    summary="Reconstruire l'index FAISS",
)
def update_chunking():
    """
    Reconstruit l'index FAISS à partir de tous les PDFs déjà présents dans data/.
    Utile si vous avez ajouté manuellement des fichiers.
    """
    try:
        chunks = rebuild_index()
    except FileNotFoundError:
        raise HTTPException(
            status_code=404,
            detail="Aucun PDF trouvé dans le dossier data/."
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    return {
        "message": "Index FAISS reconstruit avec succès.",
        "chunks":  chunks,
        "files":   rag["loaded_files"],
    }


@app.delete(
    "/documents/{filename}",
    tags=["Documents"],
    summary="Supprimer un document PDF",
)
def delete_document(filename: str):
    """Supprime un PDF du dossier data/ et reconstruit l'index."""
    target = DATA_DIR / filename
    if not target.exists():
        raise HTTPException(
            status_code=404,
            detail=f"Document '{filename}' introuvable."
        )
    target.unlink()
    try:
        rebuild_index()
    except FileNotFoundError:
        rag["retriever"]    = None
        rag["loaded_files"] = []
        rag["total_chunks"] = 0

    return {"message": f"Document '{filename}' supprimé avec succès."}


@app.get(
    "/documents",
    tags=["Documents"],
    summary="Lister les documents indexés",
)
def list_documents():
    """Retourne la liste de tous les documents PDF actuellement indexés."""
    return {
        "documents":    rag["loaded_files"],
        "total":        len(rag["loaded_files"]),
        "total_chunks": rag["total_chunks"],
    }