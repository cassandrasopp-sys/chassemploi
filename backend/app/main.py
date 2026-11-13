"""Point d'entrée du backend ChassEmploi.

Lancer le serveur (depuis la racine du projet, venv activé) :
    uvicorn backend.app.main:app --reload
"""

from fastapi import FastAPI

# 1) On crée l'application : c'est "la cuisine" qui va contenir nos routes.
app = FastAPI(
    title="ChassEmploi API",
    description="Backend de l'application de recherche d'emploi ChassEmploi.",
    version="0.1.0",
)


# 2) Une route = une adresse + une méthode HTTP + une fonction.
#    Ici : quand quelqu'un fait GET sur /health, FastAPI appelle health().
@app.get("/health")
def health():
    # 3) On renvoie un dictionnaire Python : FastAPI le convertit en JSON.
    return {"statut": "ok", "application": "ChassEmploi"}
