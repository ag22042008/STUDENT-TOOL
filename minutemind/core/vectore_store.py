import hashlib
import os

from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from shared.embeddings import add_documents_batched, get_embedding_model, stable_chunk_id

model = "models/gemini-embedding-001"
# directory where we save everything
CHROMA_DIR = "vector_db"
# where we will save all the transcripts
COLLECTION_NAME = "meeting_transcript"


# creating the vector store
# ADDED: same transcript gives the same name, different transcript a different one
def collection_for(transcript: str) -> str:
    return "meeting_" + hashlib.md5(transcript.encode()).hexdigest()[:16]


def embedding_model():
    return get_embedding_model()


def build_vector_store(transcript: str) -> Chroma:
    print("Building Vector Store")
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=1500,
        chunk_overlap=200
    )
    chunks = splitter.split_text(transcript)
    col_name = collection_for(transcript)
    docs = [
        Document(page_content=chunk, metadata={'chunkindex': i}) for i, chunk in enumerate(chunks)
    ]
    ids = [stable_chunk_id(col_name, i, chunk) for i, chunk in enumerate(chunks)]

    embeddings = embedding_model()
    # Open or create the persisted collection first, then insert in TPM-safe
    # batches with deterministic IDs so re-runs skip already-embedded chunks.
    vector_store = Chroma(
        collection_name=col_name,
        persist_directory=CHROMA_DIR,
        embedding_function=embeddings,
    )
    add_documents_batched(vector_store, docs, ids=ids, namespace=col_name)
    return vector_store


def load_vector_store(collection_name: str = COLLECTION_NAME) -> Chroma:
    embeddings = embedding_model()
    vector_store = Chroma(
        collection_name=collection_name,
        persist_directory=CHROMA_DIR,
        embedding_function=embeddings
    )
    return vector_store


# top k elements as retrived
def get_retriever(vector_store: Chroma, k: int = 4):
    return vector_store.as_retriever(
        search_type='mmr',
        search_kwargs={"k": k, "fetch_k": 15, "lambda_mult": 0.25},
    )
