# Master 1 - Travail d'Etude et de Recherche (TER)

## 🎓 Chatbot d'Orientation - Université de Reims Champagne-Ardenne (URCA)

Ce projet de fin de Master 1 Informatique vise à créer un **Assistant Conversationnel Intelligent (Chatbot)** pour aider les futurs étudiants à s'orienter parmi les formations proposées par l'université.

L'application utilise une architecture **RAG (Retrieval-Augmented Generation)** pour fournir des réponses précises basées sur les données officielles de l'université (récupérées via l'API Oreof), tout en utilisant un LLM local pour la génération de texte naturel.

## 🏗️ Architecture Technique

Le projet repose sur une architecture moderne et modulaire :

- **Frontend** : [Streamlit](https://streamlit.io/) pour une interface utilisateur interactive et simple.
- **Backend API** : [Sanic](https://sanic.dev/) (Python asynchrone) pour gérer la logique métier et les WebSocket.
- **Base de données** : **PostgreSQL** avec l'extension **pgvector** pour le stockage vectoriel (embeddings).
- **LLM** : **Ollama** tournant en local (modèle par défaut : `mistral-nemo`) pour l'inférence.
- **Ingestion** : Script Python asynchrone pour scrapper/consommer l'API Oreof, enrichir les compétences via l'API France Travail (codes ROME) et vectoriser les données.

```mermaid
graph TD
    User["Utilisateur"] -->|HTTP/WS| UI["Interface Streamlit"]
    UI -->|WebSocket| API["API Sanic"]
    
    subgraph "Backend System"
        API -->|1. Search| DB["PostgreSQL + pgvector"]
        API -->|2. Context + Prompt| LLM["Ollama - LLM local"]
        
        Ingest["Script d'Ingestion"] -->|Fetch formations| Oreof["API Oreof (URCA)"]
        Ingest -->|Fetch compétences ROME| FT["API France Travail"]
        Ingest -->|Embed & Store| DB
    end
```

### 🔄 Workflow de Traitement

Voici comment une requête utilisateur est traitée par le `ChatAgent` :

```mermaid
flowchart TD
    Start["Requête utilisateur\n(+ secteur sélectionné optionnel)"] --> Intent["Extraire intention\n(IDs mentionnés, doc_type_hints)"]
    Intent --> Filters["Extraire filtres composante\n(include/exclude)"]
    Filters --> Enhance["Enrichir la requête\n(secteur + historique)"]

    Enhance --> RetrieveCheck{"Filtres composante\nprésents ?"}
    RetrieveCheck -- "Oui" --> RetrieveFiltered["Recherche vectorielle\n+ filtres ILIKE composante"]
    RetrieveCheck -- "Non" --> SectorCheck{"Secteur sélectionné ?"}
    SectorCheck -- "Oui" --> RetrieveSector["Recherche pré-filtrée\npar secteur (mapping ROME)"]
    SectorCheck -- "Non" --> RetrieveDefault["Recherche vectorielle\nstandard"]

    RetrieveFiltered --> Expand
    RetrieveSector --> Expand
    RetrieveDefault --> Expand

    Expand["Expansion par formation\n(get_by_source_ids sur les\nsource_id trouvés)"] --> MergeIDs{"IDs explicites\ndans la requête ?"}
    MergeIDs -- "Oui" --> Targeted["Fusionner les chunks ciblés\n(priorité haute)"]
    MergeIDs -- "Non" --> Dedup
    Targeted --> Dedup

    Dedup["Déduplication\n(source_id, doc_type)"] --> Lyceen{"Profil lycéen\ndétecté ?"}
    Lyceen -- "Oui" --> FilterLyceen["Retirer Masters/Doctorats"]
    Lyceen -- "Non" --> SortHints
    FilterLyceen --> SortHints["Tri par doc_type_hints\n+ similarité"]

    SortHints --> Threshold{"Documents au-dessus\ndu seuil ?"}
    Threshold -- "Non" --> Fallback["Réponse de repli\n(sans appel LLM)"]
    Threshold -- "Oui" --> Prompt["Construire le prompt\n(contexte + historique)"]
    Prompt --> LLM["Génération LLM streamée"]

    Fallback --> End["Réponse"]
    LLM --> End

    style Start fill:#f9f,stroke:#333
    style End fill:#9f9,stroke:#333
```

## 📋 Prérequis

Avant de lancer le projet, assurez-vous d'avoir installé :

1.  **Docker & Docker Compose** : [Installer Docker](https://docs.docker.com/get-docker/)

*Toute la stack (PostgreSQL/pgvector, Ollama, API, UI) tourne dans des conteneurs : aucune installation locale de Python, `uv` ou Ollama n'est nécessaire.*

## 🚀 Installation

### 1. Cloner le projet
```bash
git clone https://github.com/PaulBayfield/M1-TER.git
cd M1-TER
```

### 2. Configuration
Dupliquez le fichier `.env.example` en `.env` et ajustez les variables si nécessaire.
```bash
cp .env.example .env
```
*Note : Les configurations par défaut fonctionnent pour un environnement de développement standard.*

### 3. Démarrer la stack complète
Construit les images puis démarre PostgreSQL/pgvector, Ollama, l'API et l'interface utilisateur.
```bash
docker compose up -d --build
```
*Note : au premier lancement, le conteneur Ollama télécharge automatiquement le modèle configuré (`OLLAMA_MODEL`, par défaut `mistral-nemo`), ce qui peut prendre plusieurs minutes. Suivez la progression avec `docker compose logs -f ollama`.*

## ⚙️ Utilisation

Le projet utilise un point d'entrée unique `__main__.py` géré avec `fire`, exécuté à l'intérieur des conteneurs `api`/`ui` (commandes définies dans `docker-compose.yml`).

### 1. Ingestion des données (Sourcing)
Cette étape est **nécessaire au premier lancement** pour initialiser le schéma (extension `pgvector`, tables) et peupler la base de données avec les formations de l'URCA.
```bash
docker compose run --rm ingest
```

### 2. Serveur API
Le serveur backend Sanic démarre automatiquement avec `docker compose up -d` et est accessible sur `http://localhost:8000`.
```bash
docker compose logs -f api
```

### 3. Interface Utilisateur
L'application Streamlit démarre également automatiquement avec `docker compose up -d` et est accessible sur `http://localhost:8501`.
```bash
docker compose logs -f ui
```

## 🛠 Commandes Utiles

- **Vérifier le statut du serveur** :
  ```bash
  curl http://localhost:8000/health
  ```

- **Arrêter la stack** :
  ```bash
  docker compose down
  ```

## 👤 Auteur

**Paul BAYFIELD**
- Email : paul.bayfield@etudiant.univ-reims.fr
- Projet : Master 1 Informatique - TER
