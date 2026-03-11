import os
from pathlib import Path
import torch

from langchain_community.document_loaders import PyPDFLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_community.embeddings import HuggingFaceEmbeddings
from langchain_chroma import Chroma
from langchain_community.llms import Ollama
from langchain_core.prompts import PromptTemplate

from sentence_transformers import CrossEncoder

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import uvicorn

# -------------------------------------------------------------
# Configuration
# -------------------------------------------------------------

PDF_DIR = "data/manuals"
DB_DIR = "db"

device = "cuda" if torch.cuda.is_available() else "cpu"
print("Running on:", device)


# -------------------------------------------------------------
# PDF Loading
# -------------------------------------------------------------

def load_documents():

    docs = []

    pdf_files = list(Path(PDF_DIR).glob("*.pdf"))

    if len(pdf_files) == 0:
        raise RuntimeError("No PDFs found in data/manuals")

    for file in pdf_files:

        loader = PyPDFLoader(str(file))
        pages = loader.load()

        for p in pages:
            p.metadata["source"] = file.name

        docs.extend(pages)

    print("Pages loaded:", len(docs))
    return docs


# -------------------------------------------------------------
# Semantic Chunking
# -------------------------------------------------------------

def split_documents(documents):

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=900,
        chunk_overlap=120,
        separators=["\n\n", "\n", ".", " ", ""]
    )

    chunks = splitter.split_documents(documents)

    print("Chunks created:", len(chunks))
    return chunks


# -------------------------------------------------------------
# Embedding Model
# -------------------------------------------------------------

def load_embedding_model():

    model = HuggingFaceEmbeddings(
        model_name="BAAI/bge-base-en-v1.5",
        model_kwargs={"device": device},
        encode_kwargs={"normalize_embeddings": True}
    )

    return model


# -------------------------------------------------------------
# Vector Store
# -------------------------------------------------------------

def build_vector_store(chunks, embeddings):

    vectordb = Chroma.from_documents(
        documents=chunks,
        embedding=embeddings,
        persist_directory=DB_DIR
    )

    return vectordb


def load_vector_store(embeddings):

    vectordb = Chroma(
        persist_directory=DB_DIR,
        embedding_function=embeddings
    )

    return vectordb


# -------------------------------------------------------------
# Reranker
# -------------------------------------------------------------

print("Initializing reranker model...")
reranker = CrossEncoder("BAAI/bge-reranker-base")


def rerank(query, docs, top_k=3):

    pairs = [[query, d.page_content] for d in docs]

    scores = reranker.predict(pairs)

    scored = list(zip(docs, scores))
    scored.sort(key=lambda x: x[1], reverse=True)

    return [x[0] for x in scored[:top_k]]


# -------------------------------------------------------------
# Retriever
# -------------------------------------------------------------

def retrieve(query, vectordb, k=10):  # Increased k for more candidates

    retriever = vectordb.as_retriever(
        search_type="similarity",
        search_kwargs={"k": k}
    )

    docs = retriever.invoke(query)

    # Debug: print how many docs retrieved before reranking
    print(f"Initial retrieval: {len(docs)} docs for query: {query[:50]}...")

    docs = rerank(query, docs)

    # Debug: print after reranking
    print(f"After reranking: {len(docs)} docs kept")
    return docs


# -------------------------------------------------------------
# LLM
# -------------------------------------------------------------

llm = Ollama(
    model="llama3.1:8b",
    temperature=0.1
)


# -------------------------------------------------------------
# Prompt
# -------------------------------------------------------------

prompt_template = """
You are a technical assistant.

Answer using ONLY the information from the provided documents.

<context>
{context}
</context>

Question:
{question}

If the answer is not in the documents, say you cannot find it.
"""

prompt = PromptTemplate(
    template=prompt_template,
    input_variables=["context", "question"]
)


# -------------------------------------------------------------
# RAG Pipeline
# -------------------------------------------------------------

def ask(question):

    docs = retrieve(question, vectordb)

    if not docs:
        print("No documents retrieved for this query.")
        context = ""
    else:
        context = "\n\n".join([d.page_content for d in docs])

    final_prompt = prompt.format(
        context=context,
        question=question
    )

    response = llm.invoke(final_prompt)

    return response.strip()


# -------------------------------------------------------------
# System Init
# -------------------------------------------------------------

print("Loading embedding model...")
embeddings = load_embedding_model()

if os.path.isdir(DB_DIR) and len(os.listdir(DB_DIR)) > 0:
    print("Loading existing vector DB...")
    vectordb = load_vector_store(embeddings)
    # --- DEBUG: Check how many documents are in the DB ---
    try:
        doc_count = len(vectordb.get()['ids'])
        print(f"Vector DB contains {doc_count} documents")
    except Exception as e:
        print(f"Could not get document count: {e}")
else:
    print("Loading PDFs...")
    documents = load_documents()

    print("Chunking documents...")
    chunks = split_documents(documents)
    
    print("Building vector DB...")
    vectordb = build_vector_store(chunks, embeddings)
    # After building, we can also check count
    doc_count = len(vectordb.get()['ids'])
    print(f"Vector DB built with {doc_count} documents")

print("System ready.")

# --- TEST RETRIEVAL DURING STARTUP ---
print("\n--- Running startup test ---")
test_query = "what is this manual about"
test_answer = ask(test_query)
print(f"Test query: '{test_query}'")
print(f"Answer: {test_answer}")
print("--- Startup test complete ---\n")


# -------------------------------------------------------------
# FastAPI App
# -------------------------------------------------------------

app = FastAPI()

# Mount the static directory to serve HTML, CSS, JS
app.mount("/static", StaticFiles(directory="static"), name="static")

class ChatRequest(BaseModel):
    query: str
    history: list = []

@app.get("/", response_class=HTMLResponse)
async def get_index():
    with open("static/index.html", "r") as f:
        return f.read()

@app.post("/chat")
async def chat_endpoint(request: ChatRequest):
    try:
        answer = ask(request.query)
        return {"answer": answer}
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})

if __name__ == "__main__":
    print("Starting FastAPI server...")
    uvicorn.run(app, host="0.0.0.0", port=8001)