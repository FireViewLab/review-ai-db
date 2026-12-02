"""Data↔AI v4 contract v2.1, checked against the fixture shared with review-data.

tests/fixtures/v4_contract.json is the same file the Data server tests use. If either side
changes the request, response, level bands or error codes, one of the two suites fails.
"""

import json
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.analyzers.p_text_v4 import BANDS, V4Policy, V4Predictor
from app.api.v4_analyze import MAX_REVIEWS, router

CONTRACT = json.loads((Path(__file__).parent / "fixtures" / "v4_contract.json").read_text())
REQUEST, RESPONSE = CONTRACT["request"], CONTRACT["response"]
HEADERS = {CONTRACT["endpoint"]["auth_header"]: "synthetic-test"}
# Production cuts (validation precision 0.5 / 0.8).
POLICY = V4Policy("text-first-v1", 0.27972, 0.86608)
PROBABILITIES = {r["review_id"]: r["text_probability"] for r in RESPONSE["results"]}


def make_client(configured=True):
    app = FastAPI()
    app.state.internal_token = SecretStr("synthetic-test")
    if configured:
        by_text = {r["content"]: PROBABILITIES[r["review_id"]] for r in REQUEST["reviews"]}
        app.state.v4_predictor = V4Predictor(
            lambda texts: [by_text[t] for t in texts], POLICY, "ptext-koelectra-v4.0"
        )
    app.include_router(router)
    return TestClient(app)


def test_limits_and_bands_match_contract():
    assert MAX_REVIEWS == CONTRACT["endpoint"]["max_reviews"]
    assert BANDS == {k: tuple(map(float, v)) for k, v in CONTRACT["level_bands"].items()}


def test_response_follows_contract():
    body = make_client().post(CONTRACT["endpoint"]["path"], json=REQUEST, headers=HEADERS).json()
    assert set(body) == set(RESPONSE)
    assert (body["platform"], body["product_id"]) == (REQUEST["platform"], REQUEST["product_id"])
    assert [r["review_id"] for r in body["results"]] == [r["review_id"] for r in REQUEST["reviews"]]
    for got in body["results"]:
        assert set(got) == set(RESPONSE["results"][0])
        low, high = CONTRACT["level_bands"][got["level"]]
        assert low <= got["policy_index"] <= high
        tolerance = CONTRACT["text_score_tolerance"]
        assert abs(got["text_score"] - (1 - got["text_probability"]) * 100) <= tolerance + 0.5
    assert [r["level"] for r in body["results"]] == [r["level"] for r in RESPONSE["results"]]


def test_health_is_public_with_contract_fields():
    body = make_client().get(CONTRACT["health"]["path"]).json()
    assert set(body) == set(CONTRACT["health"]["fields"])


@pytest.mark.parametrize(
    ("status", "body", "headers", "configured"),
    [
        (401, REQUEST, {}, True),
        (422, {**REQUEST, "reviews": REQUEST["reviews"] * 2}, HEADERS, True),
        (503, REQUEST, HEADERS, False),
    ],
)
def test_error_statuses_are_in_contract(status, body, headers, configured):
    response = make_client(configured).post(CONTRACT["endpoint"]["path"], json=body, headers=headers)
    assert response.status_code == status
    assert status in {e["status"] for e in CONTRACT["errors"]}
