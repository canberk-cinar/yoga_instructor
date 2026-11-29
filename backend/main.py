"""Çalıştırma: uvicorn main:app --workers 1
(Embedding modeli worker başına yüklenir; birden fazla worker RAM'i ikiye katlar.)"""

from src.app import create_app

app = create_app()

if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="127.0.0.1", port=8000, workers=1)
