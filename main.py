"""
main.py — ImmoBot API Backend
Démarrage : uvicorn main:app --reload
Swagger UI : http://127.0.0.1:8000/docs
"""

import shutil
import uuid                          # ← session IDs
from collections import defaultdict  # ← stockage des historiques par session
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
- **Sessions** : chaque utilisateur a son propre historique de conversation

### Utilisation :
1. Chargez vos PDFs via `/upload`
2. Posez vos questions via `/chat`
3. Testez tous les endpoints via cette interface Swagger
""",
    version="2.0.0",
    contact={"name": "ImmoBot Support"},
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Auto-charger les PDFs existants au démarrage ──────────────────────────────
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

# ── Stockage des historiques par session ──────────────────────────────────────
# Chaque clé = session_id unique par utilisateur
# Chaque valeur = liste de messages { role, content }
session_histories = defaultdict(list)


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
    question:   str
    session_id: str = ""  # vide = nouvelle session créée automatiquement

    class Config:
        json_schema_extra = {
            "example": {
                "question":   "Quelles sont les étapes pour acheter un appartement ?",
                "session_id": ""  # laisser vide pour créer une nouvelle session
            }
        }


class ChatResponse(BaseModel):
    answer:     str
    sources:    List[str]
    question:   str
    session_id: str  # retourné au frontend pour qu'il le stocke


class UploadResponse(BaseModel):
    message: str
    files:   List[str]
    chunks:  int


class StatusResponse(BaseModel):
    ready:        bool
    loaded_files: List[str]
    total_chunks: int
    model:        str


# ── Endpoints Généraux ────────────────────────────────────────────────────────

@app.get("/", tags=["Général"], summary="Vérification de l'état de l'API")
def root():
    return {
        "status":       "en ligne",
        "app":          "ImmoBot — Conseiller Immobilier IA",
        "version":      "2.0.0",
        "docs":         "http://127.0.0.1:8000/docs",
        "index_ready":  rag["retriever"] is not None,
        "sessions":     len(session_histories),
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


# ── Endpoints Documents ───────────────────────────────────────────────────────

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


@app.post(
    "/update-chunking",
    tags=["Documents"],
    summary="Reconstruire l'index FAISS",
)
def update_chunking():
    """Reconstruit l'index FAISS à partir de tous les PDFs déjà présents dans data/."""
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


# ── Endpoint Chat ─────────────────────────────────────────────────────────────

@app.post(
    "/chat",
    response_model=ChatResponse,
    tags=["Chat"],
    summary="Poser une question immobilière",
)
def chat(request: ChatRequest):
    """
    Poser une question à ImmoBot.

    - Si `session_id` est vide → une nouvelle session est créée automatiquement.
    - L'historique de la session est utilisé pour comprendre le contexte des questions précédentes.
    - Le `session_id` retourné doit être sauvegardé par le frontend et renvoyé à chaque requête.

    **Exemples de questions :**
    - Quelles sont les étapes pour acheter un appartement ?
    - Quels diagnostics sont obligatoires avant une vente ?
    - Quels sont les droits du locataire en cas d'expulsion ?
    - Comment calculer les frais de notaire ?
    """
    if rag["retriever"] is None:
        raise HTTPException(
            status_code=400,
            detail="Aucun document indexé. Veuillez d'abord charger des PDFs via /upload."
        )
    if not request.question.strip():
        raise HTTPException(status_code=400, detail="La question ne peut pas être vide.")

    # Créer un nouveau session_id si l'utilisateur n'en a pas encore
    session_id = request.session_id.strip() or str(uuid.uuid4())

    # Récupérer l'historique propre à cette session
    history = session_histories[session_id]

    try:
        answer, sources, _ = answer_question(
            request.question,
            rag["retriever"],
            rag["llm"],
            rag["prompt"],
            history,  # historique de cette session uniquement
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur lors de la génération : {e}")

    # Sauvegarder les 2 nouveaux messages dans l'historique de cette session
    session_histories[session_id].append(
        {"role": "user",      "content": request.question}
    )
    session_histories[session_id].append(
        {"role": "assistant", "content": answer}
    )

    return {
        "answer":     answer,
        "sources":    sources,
        "question":   request.question,
        "session_id": session_id,  # retourné au frontend
    }


# ── Endpoints Session ─────────────────────────────────────────────────────────

@app.delete(
    "/session/{session_id}",
    tags=["Session"],
    summary="Effacer l'historique d'une session",
)
def clear_session(session_id: str):
    """
    Efface l'historique de conversation d'une session.
    Appelé quand l'utilisateur clique sur 'Effacer la conversation'.
    """
    if session_id in session_histories:
        session_histories.pop(session_id)
        return {"message": f"Session '{session_id}' effacée avec succès."}
    return {"message": f"Session '{session_id}' introuvable ou déjà vide."}


@app.get(
    "/session/{session_id}",
    tags=["Session"],
    summary="Récupérer l'historique d'une session",
)
def get_session_history(session_id: str):
    """
    Récupère l'historique complet d'une session.
    Utile pour debug ou pour restaurer une conversation.
    """
    history = session_histories.get(session_id, [])
    return {
        "session_id": session_id,
        "messages":   history,
        "total":      len(history),
    }


@app.get(
    "/sessions",
    tags=["Session"],
    summary="Lister toutes les sessions actives",
)
def list_sessions():
    """
    Liste toutes les sessions actives avec leur nombre de messages.
    Utile pour voir combien d'utilisateurs sont connectés.
    """
    return {
        "active_sessions": [
            {
                "session_id": sid,
                "messages":   len(msgs),
            }
            for sid, msgs in session_histories.items()
        ],
        "total": len(session_histories),
    }