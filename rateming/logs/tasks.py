from celery import shared_task
from django.core.cache import cache

from logs.feed_cache import FEED_CACHE_VERSION_KEY


@shared_task
def refresh_feed_cache():
    try:
        version = cache.incr(FEED_CACHE_VERSION_KEY)
    except ValueError:
        version = 2
        cache.set(FEED_CACHE_VERSION_KEY, version, timeout=None)
    return {'version': version}
