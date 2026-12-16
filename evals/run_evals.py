import time
from dataclasses import dataclass

from pydantic_evals import Case, Dataset
from pydantic_evals.evaluators import Evaluator, EvaluatorContext

from app import db
from app.ai.decide import decide
from app.ai.schemas import Decision
from evals.golden_emails import GOLDEN_EMAILS

REQUIRED_SECTIONS = {
    "brand-and-tone",
    "escalation-rules",
    "paddle-boards",
    "shelving",
    "returns-and-warranty",
    "shipping",
}
MIN_CASE_INTERVAL_SECONDS = 20
_last_case_started_at: float | None = None


@dataclass
class SectionMatches(Evaluator):
    def evaluate(self, ctx: EvaluatorContext) -> bool:
        return ctx.output.section == ctx.expected_output["section"]


@dataclass
class ActionMatches(Evaluator):
    def evaluate(self, ctx: EvaluatorContext) -> bool:
        return ctx.output.action == ctx.expected_output["action"]


def run_pipeline(email: str) -> Decision:
    global _last_case_started_at
    if _last_case_started_at is not None:
        elapsed = time.monotonic() - _last_case_started_at
        if elapsed < MIN_CASE_INTERVAL_SECONDS:
            time.sleep(MIN_CASE_INTERVAL_SECONDS - elapsed)
    _last_case_started_at = time.monotonic()
    return decide(email)


def verify_knowledge_base() -> None:
    sections = set(db.list_sections())
    missing = sorted(REQUIRED_SECTIONS - sections)
    if missing:
        raise RuntimeError(
            "The Supabase knowledge base is missing required sections: "
            f"{', '.join(missing)}. Seed the knowledge base before running evaluations."
        )


dataset = Dataset(
    name="golden-emails",
    cases=[
        Case(
            name=case["name"],
            inputs=case["email"],
            expected_output={"section": case["section"], "action": case["action"]},
        )
        for case in GOLDEN_EMAILS
    ],
    evaluators=[SectionMatches(), ActionMatches()],
)


if __name__ == "__main__":
    verify_knowledge_base()
    report = dataset.evaluate_sync(
        run_pipeline,
        max_concurrency=1,
        progress=True,
    )
    report.print(include_input=False, include_output=True, include_durations=False)
    failed_assertions = [
        (case.name, assertion_name)
        for case in report.cases
        for assertion_name, assertion in case.assertions.items()
        if not assertion.value
    ]
    failed_evaluators = sum(len(case.evaluator_failures) for case in report.cases)
    if report.failures or report.report_evaluator_failures or failed_evaluators or failed_assertions:
        print(
            "Evaluation failed: "
            f"{len(report.failures)} case error(s), "
            f"{failed_evaluators + len(report.report_evaluator_failures)} evaluator error(s), "
            f"{len(failed_assertions)} failed assertion(s)."
        )
        raise SystemExit(1)
