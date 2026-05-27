import httpx
import asyncio
from datetime import datetime, timedelta, timezone
from enum import Enum


class DocumentCategory(str, Enum):
    """ Enum to represent document categories for fetching from GreenInvoice API."""
    EXPENSES = "expenses/search"
    INCOMES = "documents/search"


class GreenInvoiceClient:
    TOKEN_URL = "https://api.morning.co/idp/v1/oauth/token"
    BASE_URL = "https://api.greeninvoice.co.il/api/v1/"

    def __init__(self, client_id: str, client_secret: str):
        self._client_id = client_id
        self._client_secret = client_secret
        self._token: str | None = None
        self._token_expiry: datetime | None = None
        self._token_lock = asyncio.Lock()
        # Single shared client for all endpoints
        self._client = httpx.AsyncClient(
            base_url=self.BASE_URL,
            timeout=30.0,
        )
        self._pagesize = 100

    async def _get_token(self) -> str:
        """ Fetches a new token if the current one is expired or not set. """
        async with self._token_lock:  # only one coroutine fetches at a time
            if self._token and self._token_expiry and datetime.now(tz=timezone.utc) < self._token_expiry:
                return self._token  # second coroutine hits cache after first fills it
            resp = await self._client.post(self.TOKEN_URL, json={
                "grant_type": "client_credentials",
                "client_id": self._client_id,
                "client_secret": self._client_secret,
            })

            resp.raise_for_status()
            data = resp.json()
            self._token = data.get("accessToken")
            self._token_expiry = datetime.fromtimestamp(data["expiresAt"], tz=timezone.utc) - timedelta(minutes=2)
            return self._token

    async def _headers(self) -> dict:
        """ Helper to get generic headers for morning API with valid token """
        token = await self._get_token()
        return {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token}"
        }

    async def fetch_documents(
            self,
            category: DocumentCategory,
            date_from: str,
            date_to: str) -> dict[str, list | int]:
        """
        Fetches documents of a given category within a date range, handling pagination.
        Used for both expenses and incomes by specifying the category endpoint:

        expenses, incomes = await asyncio.gather(
            client.fetch_documents(DocumentCategory.EXPENSES, date_from, date_to),
            client.fetch_documents(DocumentCategory.INCOMES, date_from, date_to),
        )
        """

        headers = await self._headers()
        page = 1
        all_items = []

        while True:
            json_payload = {
                "page": page,
                "pageSize": self._pagesize,
                "fromDate": date_from,
                "toDate": date_to,
            }

            # If incomes only get receipts ("חשבונית מס / קבלה", "קבלה")
            if category == DocumentCategory.INCOMES:
                json_payload = {**json_payload, "type": [320, 400]}

            resp = await self._client.post(category.value, headers=headers, json=json_payload)
            resp.raise_for_status()
            data = resp.json()

            items = data.get("items", [])
            all_items.extend(items)

            total = data.get("total", 0)
            if len(all_items) >= total or len(items) < self._pagesize:
                break

            page += 1

        return {"items": all_items, "total": len(all_items)}

    async def fetch_linked_docs(self, document_id: str) -> list[dict]:
        """ Fetches documents linked to a given document ID (e.g. invoice linked to a receipt) """
        headers = await self._headers()
        resp = await self._client.get(f"documents/{document_id}/linked", headers=headers)
        resp.raise_for_status()
        return resp.json()

    async def fetch_single_document(self, document_id: str) -> dict:
        """ Fetches a single document by its ID. """
        headers = await self._headers()
        resp = await self._client.get(f"documents/{document_id}", headers=headers)
        resp.raise_for_status()
        return resp.json()

    async def aclose(self):
        """
        Closes the underlying HTTP client session.
        Should be called when the GreenInvoiceClient is no longer needed.
        """
        await self._client.aclose()
