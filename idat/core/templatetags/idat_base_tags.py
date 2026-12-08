import logging
import re
from typing import Any

from django import template
from django.utils.html import escape
from django.utils.safestring import SafeString, mark_safe

from idat.core.icons import get_icon, icons

logger = logging.getLogger(__name__)

register = template.Library()


@register.simple_tag
def define(value: Any) -> Any:  # noqa: ANN401
    """Store a value in a variable for later use

    Example:
        {% define 'some-value' as my_var %}
        <p>This is {{ my_var }}</p>
    """
    return value


# {% get_icon name as icon %}: icon.body (shapes), icon.filled. Used by <c-icon>.
register.simple_tag(get_icon)


@register.filter
def has_icon(name: str) -> bool:
    """Whether icon <name> is in the allowlist. For icon names that come from data
    (e.g. Vlopse.logo), which can outlive their icon: check before <c-icon>, which
    raises on unknown names, and fall back. A missing icon is logged as a warning.

    Example:
        {% if vlopse.logo|has_icon %}
          <c-icon :name="vlopse.logo" />
        {% else %}…{% endif %}
    """
    if not name:
        return False
    if name not in icons():
        logger.warning("Icon %r is not in idat/assets/icons/allowlist.json", name)
        return False
    return True


_HELP_LINK = re.compile(r"\[([^\]\n]+)\]\((https?://[^\s)]+|mailto:[^\s)]+)\)")
_HELP_BOLD = re.compile(r"\*\*(?=\S)(.+?)(?<=\S)\*\*")
_HELP_ITALIC = re.compile(r"(?<![*\w])\*(?=\S)(.+?)(?<=\S)\*(?![*\w])")
_HELP_ITEM = re.compile(r"^\s*[-•]\s+")


def _help_inline(text: str) -> str:
    """Escape one line, then turn **bold**, *italic* and [text](url) into HTML"""
    html = escape(text)
    html = _HELP_LINK.sub(
        r'<a href="\2" target="_blank" rel="noopener noreferrer">\1</a>',
        html,
    )
    html = _HELP_BOLD.sub(r"<strong>\1</strong>", html)
    return _HELP_ITALIC.sub(r"<em>\1</em>", html)


@register.filter
def help_markup(value: Any) -> SafeString:  # noqa: ANN401
    """Render the markup of help tips and cards (mappings/help.json) as safe HTML

    The text is escaped first, so authors cannot inject HTML. Supported:
      **bold** · *italic* · [link text](https://…) (opens in a new tab)
      a blank line starts a new paragraph, a line break inside one is kept,
      lines starting with "- " form a bullet list.
    Style the result with the help-text utility (input.css), e.g.
    <div class="help-text type-body-md">{{ body|help_markup }}</div>
    """
    blocks: list[str] = []
    for chunk in re.split(r"\n\s*\n", str(value or "").replace("\r\n", "\n").strip()):
        lines = [line for line in chunk.split("\n") if line.strip()]
        if not lines:
            continue
        html: list[str] = []
        items: list[str] = []
        para: list[str] = []
        for line in lines:
            if _HELP_ITEM.match(line):
                if para:
                    html.append("<p>" + "<br>".join(para) + "</p>")
                    para = []
                items.append("<li>" + _help_inline(_HELP_ITEM.sub("", line)) + "</li>")
            else:
                if items:
                    html.append("<ul>" + "".join(items) + "</ul>")
                    items = []
                para.append(_help_inline(line.strip()))
        if para:
            html.append("<p>" + "<br>".join(para) + "</p>")
        if items:
            html.append("<ul>" + "".join(items) + "</ul>")
        blocks.extend(html)
    return mark_safe("".join(blocks))  # noqa: S308 (escaped above, only our own tags added)
