from pathlib import Path

from pydantic import BaseModel

from idat.dsa40_form_handler.schema import AppliesIf, PlatformMapping  # noqa: TC001

_VLOPSE_CONFIG_DIR = Path(__file__).parent.parent / "fixtures" / "vlopses"


class VLOPSEConfiguration(BaseModel):
    mappings: dict[str, PlatformMapping]
    conditions: dict[str, list[AppliesIf]]
