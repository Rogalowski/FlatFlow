"""Cursor pages of a list, newest first (notifications, the change log): G3 of stage 6.

The response is ``{results, next, previous}``; ``next`` is the URL of the following page (its
``cursor`` query parameter is what the SPA sends back). New rows do not shift the pages already
being read, and rows with the same ``created_at`` are neither lost nor repeated.
"""

from collections.abc import Callable
from typing import Any

from ninja.pagination import CursorPagination, paginate

PAGE_SIZE = 20
MAX_PAGE_SIZE = 50


def newest_first() -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Decorator for an endpoint returning a queryset with ``created_at`` and ``id``."""
    return paginate(
        CursorPagination,
        ordering=("-created_at", "-id"),
        page_size=PAGE_SIZE,
        max_page_size=MAX_PAGE_SIZE,
    )
