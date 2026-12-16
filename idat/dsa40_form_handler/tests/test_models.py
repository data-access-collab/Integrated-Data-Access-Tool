from __future__ import annotations

import pytest
from django.test import TestCase

from idat.dsa40_form_handler.form_field_types import (
    ISO_3166_1,
    FileUpload,
    Selection,
    Text,
)
from idat.dsa40_form_handler.models import InputType, VLOPSEQuestion
from idat.vlopse.models import Vlopse

pytestmark = pytest.mark.django_db


class TestVLOPSEQuestionFixtureParsing(TestCase):
    fixtures = ["mastodon"]

    @classmethod
    def setUpTestData(cls):
        # replace the questions and vlopses seeded by the data migrations
        cls.mastodon = Vlopse.objects.get(name="mastodon")

    def get_question(self, key: str) -> VLOPSEQuestion:
        return VLOPSEQuestion.objects.get(key=key)

    def test_free_text(self):
        q = self.get_question("test1")
        assert q.input_type == InputType.TEXT
        config = q.parsed_config
        assert isinstance(config, Text)
        assert config.max_length == 200

    def test_date_select(self):
        q = self.get_question("test4")
        assert q.input_type == InputType.DATE_SELECT

    def test_file_upload(self):
        q = self.get_question("test6")
        assert q.input_type == InputType.FILE_UPLOAD
        config = q.parsed_config
        assert isinstance(config, FileUpload)
        assert config.allowed_types == ["pdf", "docx"]

    def test_iso_code(self):
        q = self.get_question("test3")
        assert q.input_type == InputType.ISO_3166_1
        config = q.parsed_config
        assert isinstance(config, ISO_3166_1)
        assert config.allowed_countries == ["CH", "DK"]

    def test_yes_no_model(self):
        q = self.get_question("test7")
        assert q.input_type == InputType.SELECTION
        config = q.parsed_config

        assert isinstance(config, Selection)
        assert config.options == ["Yes", "No"]
