import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.conf import settings
from rest_framework.exceptions import APIException


class RawgAPIError(APIException):
    status_code = 502
    default_detail = 'The RAWG service is unavailable.'
    default_code = 'rawg_service_error'


def fetch_rawg(path, **params):
    api_key = settings.RAWG_API_KEY
    if not api_key:
        raise RawgAPIError(
            detail='RAWG_API_KEY is not configured.',
            code='rawg_not_configured',
        )

    query = urlencode({'key': api_key, **params})
    request = Request(f'https://api.rawg.io/api/{path}?{query}')

    try:
        with urlopen(request, timeout=10) as response:
            data = json.loads(response.read())
    except HTTPError as exc:
        raise RawgAPIError() from exc
    except (URLError, TimeoutError) as exc:
        raise RawgAPIError() from exc
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise RawgAPIError(detail='RAWG returned an invalid response.') from exc

    if not isinstance(data, dict):
        raise RawgAPIError(detail='RAWG returned an invalid response.')

    return data
