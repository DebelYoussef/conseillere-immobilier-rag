# 🏠 ImmoBot — Conseiller Immobilier IA

Un chatbot RAG (Retrieval-Augmented Generation) spécialisé dans l'immobilier français.
ImmoBot répond à vos questions sur l'achat, la vente, la location et le crédit immobilier
— entièrement en local, sans clé API, avec un ton professionnel et juridique.

> Propulsé par **LangChain + FAISS + Ollama (llama3) + FastAPI + React**

---

## ✨ Fonctionnalités

- 🏡 **Achat immobilier** — étapes, frais de notaire, compromis de vente
- 🏷️ **Vente immobilier** — procédures, diagnostics obligatoires, DPE
- 🔑 **Location** — droits locataires, droits bailleurs, bail, dépôt de garantie
- 🏦 **Crédit immobilier** — taux, conditions, remboursement
- 📄 **Citations sources** — chaque réponse indique le document et la page
- 🔒 **100% local** — aucune donnée envoyée en ligne
- 📋 **Swagger UI** — testez l'API via `http://127.0.0.1:8000/docs`

---

## 🧠 Architecture

```
┌─────────────────────┐      ┌─────────────────────────────────────┐
│   React UI          │─────▶│         FastAPI Backend              │
│   localhost:3000    │◀─────│  /upload /chat /documents /status   │
└─────────────────────┘      └──────────────┬──────────────────────┘
                                            │
                             ┌──────────────▼──────────────────────┐
                             │          rag_engine.py               │
                             │                                      │
                             │  PyPDFLoader → TextSplitter          │
                             │       → HuggingFace Embeddings       │
                             │       → FAISS Index                  │
                             │       → Prompt Template              │
                             │       → ChatOllama (llama3)          │
                             └─────────────────────────────────────┘
```

---

## 🗂️ Structure du projet

```
immobot/
├── data/                    # PDFs immobiliers (git-ignoré)
│   ├── guide_achat.pdf
│   ├── guide_vente.pdf
│   ├── guide_location.pdf
│   ├── guide_credit.pdf
│   ├── frais_notaire.pdf
│   └── loi_alur.pdf
├── rag_engine.py            # Moteur RAG (chargement, chunking, FAISS, prompt)
├── main.py                  # Backend FastAPI
├── requirements.txt
├── .gitignore
├── README.md
└── frontend/                # Application React (create-react-app)
    └── src/
        └── App.js           # Interface chat ImmoBot
```

---

## 📄 Documents PDF recommandés

Téléchargez ces documents officiels gratuits et placez-les dans `data/` :

| Fichier | Source | Recherche Google |
|--------|--------|-----------------|
| `guide_achat.pdf` | notaires.fr | `"guide achat immobilier" site:notaires.fr` |
| `guide_vente.pdf` | notaires.fr | `"guide vendeur immobilier" site:notaires.fr` |
| `guide_location.pdf` | anil.org | `"guide locataire bailleur" site:anil.org` |
| `guide_credit.pdf` | banque-france.fr | `"crédit immobilier particuliers" site:banque-france.fr` |
| `frais_notaire.pdf` | service-public.fr | `"frais notaire achat" filetype:pdf site:service-public.fr` |
| `loi_alur.pdf` | legifrance.gouv.fr | `"loi alur résumé" filetype:pdf` |

---

## ⚙️ Prérequis

| Outil | Version | Lien |
|-------|---------|------|
| Python | 3.10+ | [python.org](https://python.org) |
| Node.js | 16+ | [nodejs.org](https://nodejs.org) |
| Ollama | latest | [ollama.com](https://ollama.com) |

---

## 🚀 Installation & Démarrage

### 1. Cloner le projet

```bash
git clone https://github.com/your-username/immobot.git
cd immobot
```

### 2. Installer Ollama et télécharger llama3

```bash
# Télécharger Ollama sur https://ollama.com puis :
ollama pull llama3
ollama serve        # laisser tourner en arrière-plan
```

### 3. Configurer le backend Python

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # macOS / Linux

pip install -r requirements.txt
```

### 4. Ajouter vos PDFs

```
Copier vos fichiers PDF dans le dossier data/
```

### 5. Démarrer le backend FastAPI

```bash
uvicorn main:app --reload
```

- API → **http://127.0.0.1:8000**
- Swagger UI → **http://127.0.0.1:8000/docs**

### 6. Démarrer le frontend React

```bash
# Premier lancement uniquement :
npx create-react-app frontend
cd frontend

# Remplacer src/App.js par le fichier App.js fourni
# puis :
npm start
```

- Frontend → **http://localhost:3000**

---

## 🔌 Endpoints API

| Méthode | Endpoint | Description |
|---------|----------|-------------|
| `GET` | `/` | Vérification état API |
| `GET` | `/status` | État index FAISS + documents chargés |
| `POST` | `/upload` | Charger PDF(s) et reconstruire l'index |
| `POST` | `/chat` | Poser une question à ImmoBot |
| `GET` | `/documents` | Lister les documents indexés |
| `POST` | `/update-chunking` | Reconstruire l'index manuellement |
| `DELETE` | `/documents/{filename}` | Supprimer un document |
| `GET` | `/docs` | Interface Swagger UI |

### Exemple de requête `/chat`

```bash
curl -X POST http://127.0.0.1:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"question": "Quelles sont les étapes pour acheter un appartement en France ?"}'
```

```json
{
  "question": "Quelles sont les étapes pour acheter un appartement en France ?",
  "answer": "L'achat d'un bien immobilier en France comprend plusieurs étapes clés...",
  "sources": [
    "guide_achat.pdf (page 3)",
    "frais_notaire.pdf (page 7)"
  ]
}
```

---

## 🛠️ Configuration

Modifiez les constantes en haut de `rag_engine.py` :

```python
OLLAMA_MODEL    = "llama3"    # modèle Ollama installé
CHUNK_SIZE      = 800         # taille des segments de texte
CHUNK_OVERLAP   = 150         # chevauchement entre segments
TOP_K           = 4           # nombre de segments récupérés par question
```

---

## 💡 Comment ça fonctionne

1. **Upload** — Le PDF est sauvegardé dans `data/` et chargé page par page
2. **Chunking** — Le texte est découpé en segments de 800 caractères avec chevauchement
3. **Embedding** — Chaque segment est converti en vecteur via `all-MiniLM-L6-v2`
4. **Indexation** — Les vecteurs sont stockés dans FAISS pour une recherche rapide
5. **Question** — La question est convertie en vecteur et comparée à l'index
6. **Récupération** — Les 4 segments les plus pertinents sont extraits
7. **Génération** — llama3 reçoit la question + le contexte et génère une réponse
8. **Réponse** — La réponse est retournée avec les sources citées

---

## 📜 Licence

[MIT](LICENSE)

---

## 👤 Auteur

Projet RAG immobilier — LangChain + Ollama + FastAPI + React
