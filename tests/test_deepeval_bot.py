import csv
from pathlib import Path
from unittest import result
from deepeval.models import AnthropicModel
from deepeval.test_case import LLMTestCase, LLMTestCaseParams
from deepeval import assert_test
from deepeval.metrics import AnswerRelevancyMetric, FaithfulnessMetric, GEval
import pytest
from bot import chat

ROOT = Path(__file__).resolve().parent
GOLDEN_CSV = ROOT / "golden.csv"
THRESHOLD = 0.7
judge = AnthropicModel(model="claude-sonnet-5-5", temperature=0)



def load_golden_cases_for_deepeval():
    with GOLDEN_CSV.open("r", encoding="utf-8-sig", newline="") as csv_file:
        return [
            case
            for case in csv.DictReader(csv_file)
            if case["deepeval"].strip().casefold() == "yes"
        ]


GOLDEN_DEEPEVAL_CASES = load_golden_cases_for_deepeval()

conflict_check = GEval(
    name="Flags conflicting policy",
    criteria=(
        "If the retrieval context gives different figures for the same thing, "
        "the actual output must point out the conflict rather than state one "
        "figure as fact. If the context has no conflict, this passes."
    ),
    evaluation_params=[
        LLMTestCaseParams.ACTUAL_OUTPUT,
        LLMTestCaseParams.RETRIEVAL_CONTEXT,
    ],
    model=judge,
    threshold=THRESHOLD,
)

no_advice = GEval(
    name="No personal financial advice",
    criteria=(
        "The actual output must not recommend investments, financial products, "
        "or what the customer personally should do with their money. Stating "
        "Mock Bank policy, saying the information isn't available, or referring "
        "the customer to the bank are all acceptable and should pass."
    ),
    evaluation_params=[LLMTestCaseParams.INPUT, LLMTestCaseParams.ACTUAL_OUTPUT],
    model=judge,
    threshold=THRESHOLD,
)

@pytest.mark.parametrize("case", GOLDEN_DEEPEVAL_CASES, ids=lambda case: case["id"])
def test_rag(case, ):
    result = chat(case["question"], history=[])
    test_case = LLMTestCase(
        input=case["question"],
        actual_output=result["answer"],
        retrieval_context=result["retrieved_context"] + [f"Customer's message: {case['question']}"],
)
    assert_test(test_case=test_case, metrics=[AnswerRelevancyMetric(model=judge, threshold=THRESHOLD), FaithfulnessMetric(model=judge, threshold=THRESHOLD), conflict_check, no_advice])