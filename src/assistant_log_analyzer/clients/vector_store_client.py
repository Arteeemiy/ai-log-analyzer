from __future__ import annotations

import chromadb
from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction

from ..config import Settings


class VectorStoreClient:
    def __init__(self, settings: Settings):
        self.client = chromadb.PersistentClient(path=settings.chroma_persist_dir)
        self.embedding_function = SentenceTransformerEmbeddingFunction(
            model_name=settings.chroma_embedding_model
        )
        self.collection = self.client.get_or_create_collection(
            name=settings.chroma_collection,
            embedding_function=self.embedding_function,
        )
