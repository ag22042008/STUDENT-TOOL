"""CourseMate-AI Q&A engine with MMR retrieval and Groq <-> Gemini fallback."""

from functools import lru_cache
from typing import Optional

from langchain_core.prompts import ChatPromptTemplate

from coursemate.core.vector_store import cm_load_existing_vectorstore
from shared.llm import (
    GROQ_MODEL,
    extract_response_text,
    get_gemini_llm,
    get_groq_llm,
)

CM_PROMPT = ChatPromptTemplate.from_messages([
    ("system", "You are a helpful AI assistant. Use ONLY the provided context to answer the question. If the answer is not present in the context, say: 'I could not find the answer in the document.'"),
    ("human", "Context: {context}\n\nQuestion: {question}"),
])


@lru_cache(maxsize=16)
def cm_get_llm(model_name: str = GROQ_MODEL, temperature: float = 0.2):
    """Return a fail-fast Groq chat model with automatic Gemini fallback."""
    primary_groq = get_groq_llm(model=model_name, temperature=temperature)
    fallback_gemini = get_gemini_llm(temperature=temperature)
    return primary_groq.with_fallbacks([fallback_gemini])


def cm_extract_text(content) -> str:
    """Normalize an LLM response's .content into a plain string.

    Newer Gemini models (via langchain-google-genai) can return content as
    either a plain string or a list of content blocks, e.g.
    [{'type': 'text', 'text': '...', 'extras': {'signature': '...'}}].
    This pulls out just the human-readable text in either case.
    """
    return extract_response_text(content)


def cm_answer_question(
    query: str,
    k: int,
    fetch_k: int,
    lambda_mult: float,
    model_name: str,
    temperature: float,
    vectorstore: Optional[object] = None,
):
    vs = vectorstore or cm_load_existing_vectorstore()
    if vs is None:
        raise RuntimeError("No active documents in source database. Add a PDF or URL first.")

    retriever = vs.as_retriever(
        search_type="mmr",
        search_kwargs={"k": k, "fetch_k": fetch_k, "lambda_mult": lambda_mult},
    )
    docs = retriever.invoke(query)
    context = "\n\n".join(doc.page_content for doc in docs)
    final_prompt = CM_PROMPT.invoke({"context": context, "question": query})
    response = cm_get_llm(model_name, temperature).invoke(final_prompt)
    answer_text = cm_extract_text(response.content)
    seen, sources, passages = set(), [], []
    for doc in docs:
        source = doc.metadata.get("source")
        page = doc.metadata.get("page")
        if source is None:
            continue
        label = f"{source} — p.{page + 1}" if page is not None else source
        if label not in seen:
            seen.add(label)
            sources.append(label)
            passages.append({"label": label, "text": doc.page_content})
    return answer_text, sources, passages
