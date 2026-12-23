from . import content, protocols


def has_results(slug):
    return slug in protocols.REPORTS or bool(content.RESULTS.get(slug))


def result_articles():
    events = {event['slug']: event for event in content.EVENTS}
    for item in content.NEWS:
        event_slug = item.get('event_slug')
        has_table = has_results(event_slug)
        if not (item.get('protocol') or has_table):
            continue
        event = events.get(event_slug, {})
        yield {
            'slug': event_slug or item['slug'],
            'article_slug': item['slug'],
            'title': event.get('title') or item.get('protocol_title') or item['title'],
            'date': event.get('date', item['date']),
            'format': event.get('format') or item.get('format'),
            'city': event.get('city') or item.get('city'),
            'protocol': item.get('protocol'),
            'has_table': has_table,
        }
