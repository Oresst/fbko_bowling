"""Поддерживаемые блоки Markdown в обычных новостях."""

import re


def news_blocks(body):
    """Вернуть блоки текста без HTML. Заголовок h1 уже задан названием новости."""
    blocks = []
    current = None
    for line in body.splitlines():
        line = line.strip()
        if not line:
            current = None
            continue
        heading = re.fullmatch(r'(#{1,6})\s+(.+)', line)
        if heading:
            level = max(2, len(heading[1]))
            blocks.append((f'h{level}', [heading[2]]))
            current = None
            continue
        marker = re.match(r'([-*+]|\d+[.)])\s+', line)
        if marker:
            tag = 'ol' if marker[1][0].isdigit() else 'ul'
            line = line[marker.end():]
        else:
            tag = 'p'
        if tag != current:
            blocks.append((tag, []))
            current = tag
        blocks[-1][1].append(line)
    return blocks
