import html
import re


def clean_html(text: str | None) -> str | None:
    """
    Nettoie le texte en convertissant le HTML en format Markdown simplifié.

    Transformations :
    - <br> -> saut de ligne
    - <li> -> liste à puces (-)
    - <strong>/<b> -> gras (**)
    - <em>/<i> -> italique (*)
    - <hN> -> titres (#)
    - <p>/<div> -> paragraphes

    :param text: Le texte à nettoyer.
    :type text: str | None
    :return: Le texte formaté ou None si l'entrée est None.
    :rtype: str | None
    """
    if text is None:
        return None

    if not isinstance(text, str):
        return str(text)

    # Decode HTML entities
    text = html.unescape(text)

    # Basic replacements
    # Line breaks
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.IGNORECASE)

    # Lists
    text = re.sub(r"<li>", "\n- ", text, flags=re.IGNORECASE)
    text = re.sub(r"</li>", "", text, flags=re.IGNORECASE)
    text = re.sub(r"<ul>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"</ul>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"<ol>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"</ol>", "\n", text, flags=re.IGNORECASE)

    # Bold / Strong
    text = re.sub(r"<(strong|b)(\s[^>]*)?>", "**", text, flags=re.IGNORECASE)
    text = re.sub(r"</(strong|b)>", "**", text, flags=re.IGNORECASE)
    # Remove empty bold markers produced by <strong></strong> or <strong> </strong>
    text = re.sub(r"\*\*\s*\*\*", "", text)

    # Italic / Em
    text = re.sub(r"<(em|i)(\s[^>]*)?>", "*", text, flags=re.IGNORECASE)
    text = re.sub(r"</(em|i)>", "*", text, flags=re.IGNORECASE)

    # Headings
    for i in range(1, 7):
        text = re.sub(f"<h{i}[^>]*>", "\n" + "#" * i + " ", text, flags=re.IGNORECASE)
        text = re.sub(f"</h{i}>", "\n", text, flags=re.IGNORECASE)

    # Paragraphs and Divs
    text = re.sub(r"<(p|div)[^>]*>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"</(p|div)>", "\n", text, flags=re.IGNORECASE)

    # Remove all other HTML tags
    text = re.sub(r"<[^>]+>", "", text)

    # Replace non-breaking spaces
    text = text.replace("\xa0", " ")

    # Clean up whitespace and filter noise lines
    lines = []
    for line in text.splitlines():
        clean_line = re.sub(r"\s+", " ", line).strip()
        if not clean_line:
            continue
        # Drop lines that are only markdown formatting artifacts with no real content
        # e.g. "**", "*", "-", ".", ":", "##", or any combination thereof
        if re.fullmatch(r"[\*\-#:\.\,\;\!\?\s]+", clean_line):
            continue
        # Drop lines where the alphanumeric content is less than 3 characters
        # (e.g. "- :", "** **", a lone punctuation word)
        if len(re.sub(r"[^a-zA-ZÀ-ÿ0-9]", "", clean_line)) < 3:
            continue
        lines.append(clean_line)

    # Collapse sequences of more than 2 consecutive blank-ish separators
    result = "\n".join(lines)

    return result
