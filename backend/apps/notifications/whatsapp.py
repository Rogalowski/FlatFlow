"""WhatsApp through CallMeBot (free, unofficial; K0, K4 of stage 7): one ``send`` over ``urllib``.

The user activates CallMeBot himself (a WhatsApp message to the bot's number) and gets his own
API key. The key is part of the URL, so neither the URL nor the original exception is ever
logged: errors carry a short code only. CallMeBot answers with text; "queued" / "sent" in it is
taken as success (to verify on the server, K0).
"""

from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from apps.notifications.telegram import DeliveryError

URL = "https://api.callmebot.com/whatsapp.php"
TIMEOUT = 15


def send(phone: str, apikey: str, text: str) -> None:
    query = urlencode({"phone": phone, "text": text[:1500], "apikey": apikey})
    request = Request(f"{URL}?{query}", method="GET")  # noqa: S310  # nosec B310 - fixed https
    try:
        with urlopen(request, timeout=TIMEOUT) as response:  # noqa: S310  # nosec B310
            body = response.read().decode(errors="replace").lower()
    except HTTPError as exc:
        raise DeliveryError(f"whatsapp_{exc.code}", permanent=exc.code in (401, 403)) from None
    except URLError, OSError, HTTPException:
        raise DeliveryError("whatsapp_network") from None
    if "apikey" in body and "invalid" in body:
        raise DeliveryError("whatsapp_bad_key", permanent=True)
    if "not sent" in body or ("queued" not in body and "sent" not in body):
        raise DeliveryError("whatsapp_rejected")
