from evals.eval_extraction import score_fields, values_equal

from .factories import letter, statement


def test_values_equal_is_lenient_on_case_and_floats():
    assert values_equal("Maya Lin Soe", "MAYA LIN SOE ")
    assert values_equal(3700.0, 3700)
    assert not values_equal("EUR", None)


def test_score_fields_counts_type_fields_and_suspicion():
    case = {
        "document_type": "bank_statement",
        "fields": {"bank_statement": {"currency": "EUR", "closing_balance": 15000.0}},
        "expect_suspicious": False,
    }
    assert score_fields(case, statement()) == (4, 4, [])


def test_score_fields_reports_errors():
    case = {
        "document_type": "employment_letter",
        "fields": {"employment_letter": {"employer_country": "Thailand"}},
        "expect_suspicious": True,
    }
    correct, total, errors = score_fields(case, letter())
    assert (correct, total) == (1, 3)
    assert len(errors) == 2
