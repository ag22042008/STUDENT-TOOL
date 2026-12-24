import time
import os
from dotenv import load_dotenv
# pyrefly: ignore [missing-import]
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langchain_core.runnables import RunnableLambda, RunnablePassthrough
from langchain_text_splitters import RecursiveCharacterTextSplitter

from shared.llm import get_gemini_llm, get_groq_llm


load_dotenv()


def getllm_groq():
    # max_retries=0 and timeout=60 so 429s fail fast to the fallback instead of hanging
    return get_groq_llm(temperature=0.2)


def getllm_gemini():
    # max_retries=0 and timeout=60 so 429s fail fast to the fallback instead of hanging
    return get_gemini_llm(temperature=0.2)


def get_resilient_llm():
    # Primary: Gemini (higher limits), Fallback: Groq
    return getllm_gemini().with_fallbacks([getllm_groq()])


def split_transcript(transcript: str) -> list:
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=15000,
        chunk_overlap=1000,
    )
    return splitter.split_text(transcript)


def summarize(transcript: str) -> str:
    if not transcript.strip():  # ADDED: avoid a crash on an empty transcript
        return ""

    llm = get_resilient_llm()
    map_prompt = ChatPromptTemplate.from_messages([
        ("system", "Summarize this portion of a meeting transcript concisely and only in English."),
        ("human", "{text}"),
    ])
    map_chain = map_prompt | llm | StrOutputParser()

    chunk_summaries = []
    for chunk in split_transcript(transcript):
        chunk_summaries.append(map_chain.invoke({"text": chunk}))
        time.sleep(4)  # pause to let the API cool down
    combined = "\n\n".join(chunk_summaries)

    combined_prompt = ChatPromptTemplate.from_messages([
        ("system", "You are an expert summariser. Combine these partial summaries into a "
                   "complete professional meeting summary in bullet points, "
                   "only in English."),  # CHANGED: English here too
        ("human", "{text}"),
    ])
    combined_chain = combined_prompt | llm | StrOutputParser()

    # CHANGED: same 15000 size every round, and at most 3 rounds
    rounds = 0
    while len(combined) > 15000 and rounds < 3:
        reduced = []
        for chunk in split_transcript(combined):
            reduced.append(combined_chain.invoke({"text": chunk}))
            time.sleep(4)
        combined = "\n\n".join(reduced)
        rounds += 1

    return combined_chain.invoke({"text": combined})  # CHANGED: final summary


def generate_title(transcript: str) -> str:
    llm = get_resilient_llm()
    title_prompt = ChatPromptTemplate.from_messages([
        ("system", "Based on the meeting transcript, generate a short professional meeting title "
                   "(max 8 words). Only return the title, nothing else."),
        ("human", "{text}"),
    ])
    title_chain = title_prompt | llm | StrOutputParser()
    return title_chain.invoke({"text": transcript[:2000]})
