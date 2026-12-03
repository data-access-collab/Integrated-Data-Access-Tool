from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest
from django.core.management import call_command
from django.test import TestCase

from idat.conftest import api_prefix
from idat.dsa40_form_handler.api.views import AnswerRequest
from idat.dsa40_form_handler.models import MappingRule
from idat.dsa40_form_handler.schema import Answer

if TYPE_CHECKING:
    from django.test import Client


VALID_ANSWERS = {
    "first-name": "Joseph",
    "last-name": "Weizenbaum",
    "email-inst": "joseph@example.invalid",
    "org-addr-country": "DE",
    "data-acc-start": "1999-07-01",
    "data-acc-end": "2000-07-01",
    "cv": {
        "name": "cv.pdf",
        "size": 12345,
        "type": "application/pdf",
        "sha256": "abc123",
    },
    "prev-experience": "No",
}


class FormTests(TestCase):
    fixtures = ["mastodon"]

    @classmethod
    def setUpTestData(cls):
        call_command("load_mappings", "mastodon")

    @pytest.mark.django_db
    def test_applicable_questions_for_known_vlopse(self):
        response = self.client.get(
            f"{api_prefix}/questions", query_params={"vlopse": "mastodon"}
        )
        assert response.status_code == 200
        body = response.json()
        assert isinstance(body, list)
        ids = {q["key"] for q in body}
        assert {"first-name", "last-name", "email-inst"}.issubset(ids)

    @pytest.mark.django_db
    def test_questions_contain_choices(self):
        # TODO: this should more be in the wizard??
        response = self.client.get(
            f"{api_prefix}/questions", query_params={"vlopse": "mastodon"}
        )
        assert response.status_code == 200
        body = response.json()
        assert isinstance(body, list)
        country = next(q for q in body if q["key"] == "org-addr-country")
        assert "Germany" in country["options"]

    @pytest.mark.django_db
    def test_questions_contain_boolean_options(self):
        response = self.client.get(
            f"{api_prefix}/questions", query_params={"vlopse": "mastodon"}
        )
        assert response.status_code == 200
        body = response.json()
        assert isinstance(body, list)
        selection = next(q for q in body if q["key"] == "prev-experience")
        assert set(selection["options"]) == {"Yes", "No"}

    @pytest.mark.django_db
    @pytest.mark.skip(reason="Not implemented yet")
    def test_applicable_questions_for_multiple_vlopses(self, client: Client):
        pass

    @pytest.mark.django_db
    def test_applicable_questions_requires_vlopse(self):
        response = self.client.get(f"{api_prefix}/questions")
        assert response.status_code == 422

    @pytest.mark.django_db
    def test_applicable_questions_unknown_vlopse_returns_322(self):
        response = self.client.get(
            f"{api_prefix}/questions",
            query_params={"vlopse": ["does-not-exist"]},
        )
        assert response.status_code == 322
        assert "does-not-exist" in response.text
        assert "mastodon" not in response.text

    @pytest.mark.django_db
    def test_validate_valid_answers(self):
        data = {
            "answers": {key: val for key, val in VALID_ANSWERS.items() if key != "cv"}
        }  # FIXME: this should be valid, but the file upload is not implemented yet
        response = self.client.post(
            f"{api_prefix}/validate",
            query_params={"vlopse": "mastodon"},
            data=json.dumps(data),
            content_type="application/json",
        )
        assert response.status_code == 200
        body = response.json()
        assert body["ok"] is True
        assert body["errors"] == {}

    @pytest.mark.django_db
    def test_validate_missing_required_answer(self):
        data = {
            "answers": {k: v for k, v in VALID_ANSWERS.items() if k != "first-name"}
        }
        response = self.client.post(
            f"{api_prefix}/validate",
            query_params={"vlopse": "mastodon"},
            data=json.dumps(data),
            content_type="application/json",
        )
        assert response.status_code == 200
        body = response.json()
        assert body["ok"] is False
        assert "first-name" in body["errors"]

    @pytest.mark.django_db
    @pytest.mark.skip(reason="Not implemented yet")
    def test_required_value_changes_based_on_provided_values(self):
        data = {
            "answers": {key: val for key, val in VALID_ANSWERS.items() if key != "cv"}
        }  # FIXME: this should be valid, but the file upload is not implemented yet
        response = self.client.post(
            f"{api_prefix}/validate",
            query_params={"vlopse": "mastodon"},
            data=json.dumps(data),
            content_type="application/json",
        )
        assert response.status_code == 200
        body = response.json()
        assert body["ok"] is True

        data = {
            "answers": {key: val for key, val in VALID_ANSWERS.items() if key != "cv"}
        }  # FIXME: this should be valid, but the file upload is not implemented yet
        data["answers"]["data-acc-start"] = "1992-07-01"
        response = self.client.post(
            f"{api_prefix}/validate",
            query_params={"vlopse": "mastodon"},
            data=json.dumps(data),
            content_type="application/json",
        )
        assert response.status_code == 200
        body = response.json()
        assert body["ok"] is False
        assert "data-acc-end" in body["errors"]

    @pytest.mark.django_db
    def test_validate_requires_body_and_vlopse(self):
        response = self.client.post(f"{api_prefix}/validate")
        assert response.status_code == 400

    @pytest.mark.django_db
    def test_transform_valid_answers(self):
        data = {"answers": VALID_ANSWERS.copy()}
        response = self.client.post(
            f"{api_prefix}/transform",
            query_params={"vlopse": "mastodon"},
            data=json.dumps(data),
            content_type="application/json",
        )
        assert response.status_code == 200
        body = response.json()
        assert len(body["by_vlopse"]) == 1
        vlopse_result = body["by_vlopse"]["mastodon"]

        by_question = {a["question_id"]: a for a in vlopse_result}
        assert by_question["test1"]["type"] == "result"
        assert by_question["test1"]["value"] == "Joseph Weizenbaum"
        assert by_question["test3"]["type"] == "result"
        assert by_question["test3"]["value"] == "DEU"

    @pytest.mark.django_db
    def test_transform_requires_vlopse(self):
        response = self.client.post(f"{api_prefix}/transform")
        assert response.status_code == 400

    @pytest.mark.django_db
    def test_transform_w_vlopse_wo_questions_fails(self):
        response = self.client.post(
            f"{api_prefix}/transform",
            query_params={"vlopse": "mastodon"},
            content_type="application/json",
        )
        assert response.status_code == 422

    @pytest.mark.django_db
    @pytest.mark.skip(reason="FIX the sequence of errors.")
    def test_transform_invalid_operator_input_surfaces_as_mapping_error(self):
        answers = VALID_ANSWERS.copy()
        answers["org-addr-country"] = "Not A Real Country"
        response = self.client.post(
            f"{api_prefix}/transform",
            query_params={"vlopse": "mastodon"},
            data=json.dumps({"answers": answers}),
            content_type="application/json",
        )
        assert response.status_code == 200
        by_question = {
            a["question_id"]: a for a in response.json()["by_vlopse"]["mastodon"]
        }
        assert by_question["test3"]["type"] == "error"
        assert by_question["test3"]["errors"] == [
            {
                "type": "transformation_error",
                "loc": ["test3"],
                "message": "transformation failed",
            },
            {
                "type": "argument_error",
                "loc": "org-addr-country",
                "message": "Unknown country Not A Real Country",
            },
        ]

        # TODO: below should work again, but choose sth else than geo
        assert by_question["test1"]["type"] == "result"
        assert by_question["test1"]["value"] == "Joseph Weizenbaum"

    @pytest.mark.django_db
    def test_conditions_for_known_vlopse(self):
        response = self.client.get(
            f"{api_prefix}/condition", query_params={"vlopse": "mastodon"}
        )
        assert response.status_code == 200
        body = response.json()
        assert "data-acc-end" in body
        assert body["data-acc-end"][0]["question_id"] == "data-acc-start"

    @pytest.mark.django_db
    def test_conditions_requires_vlopse(self):
        response = self.client.get(f"{api_prefix}/condition")
        assert response.status_code == 422

    @pytest.mark.django_db
    def test_transformation_invalid_vlopse(self):
        answers = VALID_ANSWERS.copy()
        response = self.client.post(
            f"{api_prefix}/transform",
            query_params={"vlopse": ["im-invalid", "mastodon"]},
            data=json.dumps({"answers": answers}),
            content_type="application/json",
        )
        assert response.status_code == 322  # FIXME
