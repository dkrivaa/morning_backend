import httpx
from fastapi import HTTPException
from dotenv import load_dotenv
import os
import json
from datetime import datetime
from utilities.report_period import report_period


def get_token() -> str:
    """ This function gets the JWT token for the API """
    load_dotenv()
    token_url = os.getenv('TOKEN_URL')
    client_id = os.getenv("CLIENT_ID")
    client_secret = os.getenv("CLIENT_SECRET")
    payload = {
        'grant_type': 'client_credentials',
        'client_id': client_id,
        'client_secret': client_secret,
    }
    response = httpx.post(token_url, data=payload)
    if response.status_code == 200:
        return response.json().get('accessToken')
    else:
        raise Exception(f"Failed to get token: {response.status_code} - {response.text}")


def get_expenses(date: str = None):
    """ This function gets all the expenses for the upcoming / present reporting period """
    load_dotenv()
    expense_url = os.getenv('EXPENSE_URL')
    # Getting the JWT token
    token = get_token()
    payload = report_period(date).model_dump()
    print(type(payload))
    print(payload)

    headers = {
        "Content-Type": "application/json",
        'Authorization': f'Bearer {token}'
    }

    try:
        response = httpx.post(expense_url, json=payload, headers=headers)
        response.raise_for_status()
        items = response.json()['items']
        return {"items": items, "total": len(items)}

    except httpx.HTTPStatusError as e:
        raise HTTPException(
            status_code=e.response.status_code,
            detail={
                "message": "Failed to fetch incomes from GreenInvoice",
                "upstream_status": e.response.status_code,
                "upstream_body": e.response.text
            }
        )
    except httpx.RequestError as e:
        raise HTTPException(
            status_code=503,
            detail={
                "message": "Could not reach GreenInvoice API",
                "error": str(e)
            }
        )


def get_incomes(date: str = None, all_records: bool = False):
    """ This function gets all the incomes for the upcoming / present reporting period """
    load_dotenv()
    income_url = os.getenv('INCOME_URL')
    # Getting the JWT token
    token = get_token()
    if all_records:
        payload = {"fromDate": "2000-01-01",
                   "toDate": datetime.now().strftime("%Y-%m-%d"),
                   "type": [320, 400]}
    else:
        payload = report_period(date).model_dump() if date else report_period().model_dump()

    headers = {
        "Content-Type": "application/json",
        'Authorization': f'Bearer {token}'
    }

    try:
        all_items = []
        page = 1
        page_size = 100  # max page size — reduces number of round trips

        while True:
            paged_payload = {**payload, "type": [320, 400], "page": page, "pageSize": page_size}

            response = httpx.post(income_url, json=paged_payload, headers=headers)
            response.raise_for_status()
            data = response.json()

            items = data.get("items", [])
            all_items.extend(items)

            total = data.get("total", 0)
            if len(all_items) >= total or len(items) < page_size:
                break

            page += 1

        return {"items": all_items, "total": len(all_items)}

    except httpx.HTTPStatusError as e:
        raise HTTPException(
            status_code=e.response.status_code,
            detail={
                "message": "Failed to fetch incomes from GreenInvoice",
                "upstream_status": e.response.status_code,
                "upstream_body": e.response.text
            }
        )
    except httpx.RequestError as e:
        raise HTTPException(
            status_code=503,
            detail={
                "message": "Could not reach GreenInvoice API",
                "error": str(e)
            }
        )


def get_linked_docs(doc_id: str):
    """ This function gets the invoice for a given receipt ID """
    load_dotenv()
    # Getting the JWT token
    token = get_token()
    payload = {"receiptId": doc_id}

    headers = {
        "Content-Type": "application/json",
        'Authorization': f'Bearer {token}'
    }

    try:
        response = httpx.get(f'https://api.greeninvoice.co.il/api/v1/documents/{doc_id}/linked', headers=headers)
        response.raise_for_status()
        return response.json()

    except httpx.HTTPStatusError as e:
        raise HTTPException(
            status_code=e.response.status_code,
            detail={
                "message": "Failed to fetch invoice details from GreenInvoice",
                "upstream_status": e.response.status_code,
                "upstream_body": e.response.text
            }
        )
    except httpx.RequestError as e:
        raise HTTPException(
            status_code=503,
            detail={
                "message": "Could not reach GreenInvoice API",
                "error": str(e)
            }
        )


# items = get_linked_docs("177a1524-3515-4e73-9795-1bf17ea0c113")
items = get_incomes()['items']
for item in items:
    print(item)



