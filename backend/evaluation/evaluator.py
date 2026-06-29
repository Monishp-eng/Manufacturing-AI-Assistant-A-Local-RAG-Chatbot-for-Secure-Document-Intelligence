"""
RAG Evaluation Suite using RAGAS and DeepEval
"""
from typing import List, Dict, Optional
from dataclasses import dataclass
from datetime import datetime

try:
    from ragas.metrics import (
        faithfulness,
        answer_relevancy,
        context_precision,
        context_recall,
    )
    from ragas import evaluate
    from datasets import Dataset
except ImportError:
    faithfulness = None
    answer_relevancy = None
    context_precision = None
    context_recall = None
    evaluate = None
    Dataset = None

from utils.logger import setup_logging
from utils.exceptions import ChatbotException

logger = setup_logging(__name__)


@dataclass
class EvaluationMetrics:
    """Container for evaluation metrics"""

    faithfulness: float = 0.0
    answer_relevancy: float = 0.0
    context_precision: float = 0.0
    context_recall: float = 0.0
    average_score: float = 0.0
    timestamp: str = ""


class RAGEvaluator:
    """Evaluate RAG system performance"""

    def __init__(self):
        """Initialize evaluator"""
        if evaluate is None:
            logger.warning("RAGAS not fully installed, using basic evaluation")
            self.use_ragas = False
        else:
            self.use_ragas = True

    def evaluate_response(
        self,
        query: str,
        ground_truth: str,
        retrieved_context: List[str],
        generated_answer: str,
    ) -> EvaluationMetrics:
        """
        Evaluate RAG response

        Args:
            query: User query
            ground_truth: Expected answer
            retrieved_context: Retrieved documents
            generated_answer: Generated answer

        Returns:
            EvaluationMetrics object
        """
        try:
            if self.use_ragas:
                return self._evaluate_with_ragas(
                    query=query,
                    ground_truth=ground_truth,
                    retrieved_context=retrieved_context,
                    generated_answer=generated_answer,
                )
            else:
                return self._evaluate_basic(
                    query=query,
                    ground_truth=ground_truth,
                    retrieved_context=retrieved_context,
                    generated_answer=generated_answer,
                )

        except Exception as e:
            logger.error(f"Error during evaluation: {str(e)}")
            raise ChatbotException(f"Evaluation failed: {str(e)}")

    def _evaluate_with_ragas(
        self,
        query: str,
        ground_truth: str,
        retrieved_context: List[str],
        generated_answer: str,
    ) -> EvaluationMetrics:
        """Evaluate using RAGAS"""
        try:
            # Prepare data for RAGAS
            data = {
                "question": [query],
                "ground_truth": [ground_truth],
                "contexts": [retrieved_context],
                "answer": [generated_answer],
            }

            dataset = Dataset.from_dict(data)

            # Define metrics
            metrics = [
                faithfulness,
                answer_relevancy,
                context_precision,
                context_recall,
            ]

            # Evaluate
            results = evaluate(dataset, metrics)

            scores = results.to_dict()

            metrics_obj = EvaluationMetrics(
                faithfulness=scores.get("faithfulness", 0.0),
                answer_relevancy=scores.get("answer_relevancy", 0.0),
                context_precision=scores.get("context_precision", 0.0),
                context_recall=scores.get("context_recall", 0.0),
                timestamp=datetime.now().isoformat(),
            )

            # Calculate average
            metrics_obj.average_score = sum(
                [
                    metrics_obj.faithfulness,
                    metrics_obj.answer_relevancy,
                    metrics_obj.context_precision,
                    metrics_obj.context_recall,
                ]
            ) / 4.0

            logger.info(f"Evaluation complete. Average score: {metrics_obj.average_score:.2f}")

            return metrics_obj

        except Exception as e:
            logger.error(f"RAGAS evaluation failed: {str(e)}")
            return self._evaluate_basic(query, ground_truth, retrieved_context, generated_answer)

    def _evaluate_basic(
        self,
        query: str,
        ground_truth: str,
        retrieved_context: List[str],
        generated_answer: str,
    ) -> EvaluationMetrics:
        """Basic evaluation without RAGAS"""
        try:
            # Faithfulness: Check if answer is grounded in context
            context_text = " ".join(retrieved_context).lower()
            answer_words = set(generated_answer.lower().split())
            context_words = set(context_text.split())
            faithfulness_score = len(answer_words & context_words) / len(
                answer_words
            ) if answer_words else 0.0

            # Answer relevancy: Check similarity between answer and question
            question_words = set(query.lower().split())
            answer_words_set = set(generated_answer.lower().split())
            relevancy_score = len(question_words & answer_words_set) / len(
                question_words
            ) if question_words else 0.0

            # Context precision: How many retrieved contexts are relevant
            context_relevancy = 0.0
            if retrieved_context and ground_truth:
                relevant_count = sum(
                    1 for ctx in retrieved_context
                    if any(
                        word in ctx.lower()
                        for word in ground_truth.lower().split()
                    )
                )
                context_relevancy = relevant_count / len(retrieved_context)

            # Context recall: How much ground truth is covered by context
            context_recall_score = 1.0 if context_relevancy > 0 else 0.0

            metrics_obj = EvaluationMetrics(
                faithfulness=min(1.0, faithfulness_score),
                answer_relevancy=min(1.0, relevancy_score),
                context_precision=context_relevancy,
                context_recall=context_recall_score,
                timestamp=datetime.now().isoformat(),
            )

            metrics_obj.average_score = sum(
                [
                    metrics_obj.faithfulness,
                    metrics_obj.answer_relevancy,
                    metrics_obj.context_precision,
                    metrics_obj.context_recall,
                ]
            ) / 4.0

            return metrics_obj

        except Exception as e:
            logger.error(f"Basic evaluation failed: {str(e)}")
            return EvaluationMetrics(timestamp=datetime.now().isoformat())


class HallucinationDetector:
    """Detect hallucinations in generated answers"""

    @staticmethod
    def detect_hallucination(
        retrieved_context: List[str],
        generated_answer: str,
        threshold: float = 0.3,
    ) -> Dict:
        """
        Detect potential hallucinations

        Args:
            retrieved_context: Retrieved documents
            generated_answer: Generated answer
            threshold: Confidence threshold

        Returns:
            Dictionary with hallucination detection results
        """
        try:
            context_text = " ".join(retrieved_context).lower()
            answer_sentences = generated_answer.split(".")

            hallucinations = []

            for sentence in answer_sentences:
                if len(sentence.strip()) < 5:
                    continue

                # Check how much of sentence is covered by context
                words = set(sentence.lower().split())
                context_words = set(context_text.split())
                coverage = len(words & context_words) / len(words) if words else 0

                if coverage < threshold:
                    hallucinations.append({
                        "sentence": sentence.strip(),
                        "coverage": coverage,
                        "likelihood": "high" if coverage < 0.1 else "medium",
                    })

            return {
                "has_hallucinations": len(hallucinations) > 0,
                "hallucination_count": len(hallucinations),
                "hallucinations": hallucinations,
                "overall_coverage": (
                    len(set(generated_answer.lower().split()) & set(context_text.split()))
                    / len(set(generated_answer.lower().split()))
                    if generated_answer else 0
                ),
            }

        except Exception as e:
            logger.error(f"Hallucination detection failed: {str(e)}")
            return {
                "has_hallucinations": False,
                "hallucination_count": 0,
                "hallucinations": [],
                "error": str(e),
            }
