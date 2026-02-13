"""LlamaIndex RAG pipeline over past review history."""

import json
import os
from pathlib import Path

from llama_index.core import (
    VectorStoreIndex,
    Document,
    StorageContext,
    load_index_from_storage,
    Settings,
)
from llama_index.llms.anthropic import Anthropic
from llama_index.embeddings.huggingface import HuggingFaceEmbedding
from config import ANTHROPIC_API_KEY, CLAUDE_MODEL

# Paths
DATA_DIR = Path(__file__).parent.parent / "data"
REVIEWS_FILE = DATA_DIR / "review_history" / "reviews.json"
PERSIST_DIR = DATA_DIR / "embeddings" / "review_index"


def _configure_settings():
    """Configure LlamaIndex global settings."""
    Settings.llm = Anthropic(model=CLAUDE_MODEL, api_key=ANTHROPIC_API_KEY)
    Settings.embed_model = HuggingFaceEmbedding(model_name="BAAI/bge-small-en-v1.5")
    Settings.chunk_size = 512
    Settings.chunk_overlap = 50


def _load_review_documents() -> list[Document]:
    """Load past review history as LlamaIndex documents."""
    with open(REVIEWS_FILE, "r") as f:
        reviews = json.load(f)

    documents = []
    for review in reviews:
        # Create a rich text representation for embedding
        text_parts = [
            f"Review: {review['review_id']}",
            f"Language: {review['language']}",
        ]

        for issue in review.get("issues_found", []):
            text_parts.append(
                f"Issue ({issue['category']}/{issue['severity']}): {issue['title']}. "
                f"Fix: {issue.get('fix', 'N/A')}"
            )

        for pattern in review.get("team_patterns", []):
            text_parts.append(f"Team pattern: {pattern}")

        if review.get("reviewer_comments"):
            text_parts.append(f"Reviewer notes: {review['reviewer_comments']}")

        doc = Document(
            text="\n".join(text_parts),
            metadata={
                "review_id": review["review_id"],
                "language": review["language"],
                "pr_url": review.get("pr_url", ""),
                "timestamp": review.get("timestamp", ""),
            },
        )
        documents.append(doc)

    return documents


def build_index(force_rebuild: bool = False) -> VectorStoreIndex:
    """Build or load the review history vector index."""
    _configure_settings()

    if PERSIST_DIR.exists() and not force_rebuild:
        storage_context = StorageContext.from_defaults(persist_dir=str(PERSIST_DIR))
        return load_index_from_storage(storage_context)

    documents = _load_review_documents()
    index = VectorStoreIndex.from_documents(documents)

    PERSIST_DIR.mkdir(parents=True, exist_ok=True)
    index.storage_context.persist(persist_dir=str(PERSIST_DIR))

    return index


class ReviewRAG:
    """Query interface for the review history RAG."""

    def __init__(self):
        self.index = build_index()
        self.query_engine = self.index.as_query_engine(similarity_top_k=3)

    async def query(self, question: str) -> str:
        """Query past review history for relevant context."""
        response = self.query_engine.query(question)
        return str(response)

    async def get_similar_reviews(self, issue_description: str) -> str:
        """Find similar past reviews for a given issue."""
        retriever = self.index.as_retriever(similarity_top_k=3)
        nodes = retriever.retrieve(issue_description)
        if not nodes:
            return ""
        return "\n\n---\n\n".join(
            f"[{node.metadata.get('review_id', 'N/A')}] {node.text}"
            for node in nodes
        )
