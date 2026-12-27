"""RAG: answer customer questions from data/faq.md and data/price_list.csv only.

Steps: embed the question, fetch the closest entries, drop weak matches, then
answer from what is left. If nothing is left the answer is None and the
question goes to a human.
"""
import csv
import re

from fastembed import TextEmbedding
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_core.runnables import Runnable
from langchain_core.vectorstores import InMemoryVectorStore
from langsmith import traceable

from app import config
from app.llm import build_answerer
from app.models import GroundedAnswer

# Small multilingual model that runs on a CPU, so Hindi questions match English entries.
EMBEDDING_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
# Measured on sample questions: answerable ones score 0.55 or more, others 0.51 or less.
MIN_SIMILARITY = 0.53

COST = re.compile(r"how much|cost|price|charge|\bfees?\b|expensive|kitn[aei]|kharch|paisa|paise|"
                  r"कितन|खर्च|पैसे|कीमत|दाम|शुल्क", re.IGNORECASE)
TIME = re.compile(r"\btime\b|\blong\b|samay|\bder\b|समय|देर|warranty|वारंटी", re.IGNORECASE)


class LocalEmbeddings(Embeddings):
    """Adapts fastembed to the LangChain embeddings interface."""

    def __init__(self):
        self.model = TextEmbedding(EMBEDDING_MODEL, cache_dir=str(config.ROOT / ".cache"))

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [vector.tolist() for vector in self.model.embed(texts)]

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([text])[0]


def load_documents() -> list[Document]:
    documents = []
    for block in (config.DATA_DIR / "faq.md").read_text(encoding="utf-8").split("\n## ")[1:]:
        question, english, hindi = block.strip().split("\n")
        english, hindi = english.removeprefix("EN: "), hindi.removeprefix("HI: ")
        # Indexed twice, because "Can I pay by UPI?" matches the answer better than the question.
        documents += [Document(text, metadata={"source": "faq", "en": english, "hi": hindi, "keywords": ""})
                      for text in (question, english)]
    with open(config.DATA_DIR / "price_list.csv", encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            documents.append(Document(f"What is the price of: {row['item']}?", metadata={
                "source": "price_list", "en": row["answer_en"], "hi": row["answer_hi"], "keywords": row["keywords"]}))
    return documents


def is_cost_question(question: str) -> bool:
    return bool(COST.search(question)) and not TIME.search(question)


class FaqAnswerer:
    def __init__(self, answerer: Runnable | None = None):
        self.store = InMemoryVectorStore(LocalEmbeddings())
        self.store.add_documents(load_documents())
        self.answerer = answerer or build_answerer()

    @traceable(run_type="retriever", name="retrieve_faq")
    def retrieve(self, question: str) -> list[Document]:
        hits = self.store.similarity_search_with_score(question, k=len(self.store.store))
        if is_cost_question(question):
            # "How much will the repair cost?" looks similar to every price entry, but
            # none of them answers it. A price counts only if the question names that item.
            return [doc for doc, _ in hits if doc.metadata["source"] == "price_list"
                    and re.search(doc.metadata["keywords"], question, re.IGNORECASE)][:3]
        best = {}                                     # keep each FAQ entry once, best match first
        for doc, score in hits:
            if score >= MIN_SIMILARITY:
                best.setdefault(doc.metadata["en"], doc)
        return list(best.values())[:3]

    def answer(self, question: str, language: str = "en") -> str | None:
        """Return an answer taken from the documents, or None if they do not contain one."""
        documents = self.retrieve(question)
        if not documents:
            return None
        if self.answerer is None:                     # offline: read out the best entry
            return documents[0].metadata[language]
        context = "\n".join(f"- {doc.page_content} {doc.metadata['en']}" for doc in documents)
        result: GroundedAnswer = self.answerer.invoke(
            {"context": context, "question": question, "language": language})
        return result.answer if result.answerable and result.answer else None
