"""RAGAS faithfulness and answer relevancy, with an API model as the judge.

RAGAS drives its judge through a LangChain chat model. `ApiJudge` is a minimal
one built on the Anthropic SDK, so the judge goes through the same client as the
rest of the project and its token use can be recorded per answer.

- Faithfulness: the share of the claims in an answer that the retrieved passages
  support. Only defined when passages were retrieved, so RAG answers only.
- Answer relevancy: how closely questions generated back from the answer match the
  question that was asked (cosine similarity of embeddings); an evasive answer scores 0.
"""
from __future__ import annotations

import asyncio
import threading
import warnings
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import PrivateAttr

from coursegraph import config, index


class ApiJudge(BaseChatModel):
    """A LangChain chat model that calls the API model through the Anthropic SDK and counts tokens."""

    model: str
    max_tokens: int = 8000
    effort: str = "low"
    _usage: dict = PrivateAttr(default_factory=lambda: {"input_tokens": 0, "output_tokens": 0, "calls": 0})
    _lock: Any = PrivateAttr(default_factory=threading.Lock)

    @property
    def _llm_type(self) -> str:
        return "api-judge"

    @property
    def usage(self) -> dict:
        return dict(self._usage)

    def _generate(self, messages: list[BaseMessage], stop=None, run_manager=None, **kwargs) -> ChatResult:
        import anthropic

        client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
        system = "\n\n".join(str(m.content) for m in messages if m.type == "system")
        turns = [
            {"role": "assistant" if m.type == "ai" else "user", "content": str(m.content)}
            for m in messages
            if m.type != "system"
        ]
        request = {"model": self.model, "max_tokens": self.max_tokens, "messages": turns,
                   "output_config": {"effort": self.effort}}
        if system:
            request["system"] = system
        response = client.with_options(timeout=180.0).messages.create(**request)
        with self._lock:
            self._usage["input_tokens"] += response.usage.input_tokens
            self._usage["output_tokens"] += response.usage.output_tokens
            self._usage["calls"] += 1
        text = "".join(block.text for block in response.content if block.type == "text")
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=text))])


def score(question: str, answer: str, contexts: list[str], judge_model: str) -> tuple[dict, dict]:
    """Return ({metric: value}, judge token usage) for one answer.

    `contexts` is empty for a baseline answer, in which case faithfulness is not computed.
    """
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")           # RAGAS marks its LangChain wrappers as deprecated
        from ragas.dataset_schema import SingleTurnSample
        from ragas.embeddings import LangchainEmbeddingsWrapper
        from ragas.llms import LangchainLLMWrapper
        from ragas.metrics import Faithfulness, ResponseRelevancy

        judge = ApiJudge(model=judge_model)
        # The API model rejects a sampling temperature, which RAGAS sets by default.
        llm = LangchainLLMWrapper(judge, bypass_temperature=True)
        embeddings = LangchainEmbeddingsWrapper(index.embeddings())

        async def run() -> dict:
            scores = {}
            relevancy = ResponseRelevancy(llm=llm, embeddings=embeddings)
            sample = SingleTurnSample(user_input=question, response=answer, retrieved_contexts=contexts or None)
            scores["answer_relevancy"] = float(await relevancy.single_turn_ascore(sample))
            if contexts:
                scores["faithfulness"] = float(await Faithfulness(llm=llm).single_turn_ascore(sample))
            return scores

        return asyncio.run(run()), judge.usage
