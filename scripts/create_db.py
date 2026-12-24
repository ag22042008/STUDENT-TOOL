from langchain_community.document_loaders import PyPDFLoader, WebBaseLoader, csv_loader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_chroma import Chroma
from dotenv import load_dotenv

from shared.embeddings import add_documents_batched, get_embedding_model

load_dotenv()

links = [
    "https://en.wikipedia.org/wiki/Cloud_computing",
    "https://www.shapeblue.com/acs-beginners-part-1-introduction/",
]
data4 = WebBaseLoader(links)
docs4 = data4.load()

data = PyPDFLoader(r"C:\Users\coone\OneDrive\Desktop\Rag_project\document loaders\deeplearning.pdf")
docs = data.load()
splitter = RecursiveCharacterTextSplitter(
    chunk_size=1000,
    chunk_overlap=200,
)

chunks = splitter.split_documents(docs)
chunks2 = splitter.split_documents(docs4)

embedding_model = get_embedding_model()

vectorstore = Chroma(
    embedding_function=embedding_model,
    persist_directory="chroma_db",
)
add_documents_batched(vectorstore, chunks + chunks2, namespace="seed_db")
