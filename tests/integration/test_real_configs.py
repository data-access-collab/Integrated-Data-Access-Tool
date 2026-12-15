import pytest

from idat.dsa40_form_handler.forms import ConfigForm
from idat.dsa40_form_handler.management.commands.load_mappings import FileConfigSource
from idat.vlopse.models import Vlopse


@pytest.mark.django_db
def test_fixture_configs_load():
    config_source = FileConfigSource()
    raws = config_source.ls()
    assert len(raws), "configs should be found"
    for vlopse in Vlopse.objects.all():
        raw = config_source.load(vlopse.name)
        raw["vlopse"] = vlopse
        f = ConfigForm(raw)
        assert f.is_valid(), f"{vlopse}: {f.errors.as_text()}"
