from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Request, Depends
from fastapi.responses import Response
from fastapi.security import APIKeyHeader
from fastapi.middleware.cors import CORSMiddleware
import httpx
from services.greeninvoice_client import GreenInvoiceClient, DocumentCategory
from services.expenses import calc_other_expenses, check_number_of_expenses
from dotenv import load_dotenv
import os
import json
import asyncio
import base64
from utilities.report_period import report_period
from utilities.pdf import make_pdf_buffer


api_key_header = APIKeyHeader(name="x-api-secret", auto_error=False)


async def verify_secret(key: str = Depends(api_key_header)):
    if key != os.getenv("API_SECRET"):
        raise HTTPException(status_code=403, detail="Forbidden")


@asynccontextmanager
async def lifespan(app: FastAPI):
    load_dotenv()
    app.state.gi_client = GreenInvoiceClient(
        client_id=os.getenv("CLIENT_ID"),
        client_secret=os.getenv("CLIENT_SECRET"),
    )
    yield
    await app.state.gi_client.aclose()

app = FastAPI(lifespan=lifespan, dependencies=[Depends(verify_secret)])

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",              # local dev
        "https://your-app.vercel.app",        # production (update after Vercel deploy)
        os.getenv("FRONTEND_URL", ""),        # flexible via env var
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Other-Expenses"],
)


def get_gi_client(request: Request) -> GreenInvoiceClient:
    return request.app.state.gi_client


@app.get("/api/expenses-count")
async def get_expenses_count(date: str = None, client: GreenInvoiceClient = Depends(get_gi_client)):
    date_from, date_to = report_period(date).model_dump().values()

    try:
        expenses = await client.fetch_documents(DocumentCategory.EXPENSES, date_from, date_to)

    except httpx.HTTPStatusError as e:
        raise HTTPException(
            status_code=e.response.status_code,
            detail={
                "message": "Failed to fetch expenses from GreenInvoice",
                "upstream_status": e.response.status_code,
                "upstream_body": e.response.text,
            }
        )
    except httpx.RequestError as e:
        raise HTTPException(
            status_code=503,
            detail={
                "message": "Could not reach GreenInvoice API",
                "error": str(e),
            }
        )

    results = check_number_of_expenses(expenses.get("items", []))
    return results


@app.get("/api/report/expenses-pdf")
async def get_expenses_pdf(date: str = None, client: GreenInvoiceClient = Depends(get_gi_client)):
    # Calculate report period (date_from, date_to) based on the provided date or default to current period.
    date_from, date_to = report_period(date).model_dump().values()

    # Fetch all expense data from GreenInvoice API for the given report period.
    # returns {"items": all_items, "total": len(all_items)}
    try:
        expenses = await client.fetch_documents(DocumentCategory.EXPENSES, date_from, date_to)

    except httpx.HTTPStatusError as e:
        raise HTTPException(
            status_code=e.response.status_code,
            detail={
                "message": "Failed to fetch expenses from GreenInvoice",
                "upstream_status": e.response.status_code,
                "upstream_body": e.response.text,
            }
        )
    except httpx.RequestError as e:
        raise HTTPException(
            status_code=503,
            detail={
                "message": "Could not reach GreenInvoice API",
                "error": str(e),
            }
        )

    # Split the expenses into two lists: those with documents and those without.
    expenses_with_docs = []
    expenses_without_docs = []

    for item in expenses.get("items", []):
        (expenses_with_docs if "url" in item else expenses_without_docs).append(item)

    # Make PDF for expenses
    try:
        pdf_bytes = await make_pdf_buffer(expenses_with_docs, DocumentCategory.EXPENSES)

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail={
                "message": "Failed to generate expenses PDF",
                "error": str(e),
            }
        )

    other_expenses = calc_other_expenses(expenses_without_docs)

    encoded = base64.b64encode(
        json.dumps(other_expenses, ensure_ascii=False).encode("utf-8")
    ).decode("ascii")

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": "attachment; filename=expenses.pdf",
                 "X-Other_expenses": encoded}
    )


@app.get("/api/report/income-pdf")
async def get_income_pdf(date: str = None, client: GreenInvoiceClient = Depends(get_gi_client)):
    date_from, date_to = report_period(date).model_dump().values()

    try:
        incomes = await client.fetch_documents(DocumentCategory.INCOMES, date_from, date_to)
    except httpx.HTTPStatusError as e:
        raise HTTPException(
            status_code=e.response.status_code,
            detail={
                "message": "Failed to fetch incomes from GreenInvoice",
                "upstream_status": e.response.status_code,
                "upstream_body": e.response.text,
            }
        )
    except httpx.RequestError as e:
        raise HTTPException(
            status_code=503,
            detail={
                "message": "Could not reach GreenInvoice API",
                "error": str(e),
            }
        )

    # Build lookup of already-fetched docs by id
    fetched_by_id = {doc["id"]: doc for doc in incomes.get("items", [])}

    type_400 = [doc for doc in incomes.get("items", []) if doc.get("type") == 400]

    try:
        linked_results = await asyncio.gather(
            *[client.fetch_linked_docs(doc["id"]) for doc in type_400],
            return_exceptions=True,
        )
    except httpx.RequestError as e:
        raise HTTPException(
            status_code=503,
            detail={
                "message": "Could not reach GreenInvoice API while fetching linked documents",
                "error": str(e),
            }
        )

    failed_linked = [
        doc["id"] for doc, result in zip(type_400, linked_results)
        if isinstance(result, Exception)
    ]
    if failed_linked:
        raise HTTPException(
            status_code=500,
            detail={
                "message": f"Failed to fetch linked documents for {len(failed_linked)} receipts",
                "failed_ids": failed_linked,
            }
        )

    # Collect all linked doc IDs that are not in the already-fetched docs
    all_linked_ids = [
        linked_doc["id"]
        for result in linked_results
        for linked_doc in result
        if linked_doc["id"] not in fetched_by_id
    ]

    # Fetch missing docs concurrently
    if all_linked_ids:
        try:
            missing_results = await asyncio.gather(
                *[client.fetch_single_document(doc_id) for doc_id in all_linked_ids],
                return_exceptions=True,
            )
        except httpx.RequestError as e:
            raise HTTPException(
                status_code=503,
                detail={
                    "message": "Could not reach GreenInvoice API while fetching missing linked documents",
                    "error": str(e),
                }
            )

        failed_missing = [
            doc_id for doc_id, result in zip(all_linked_ids, missing_results)
            if isinstance(result, Exception)
        ]
        if failed_missing:
            raise HTTPException(
                status_code=500,
                detail={
                    "message": f"Failed to fetch {len(failed_missing)} linked documents",
                    "failed_ids": failed_missing,
                }
            )

        # Add newly fetched docs to lookup
        for doc_id, result in zip(all_linked_ids, missing_results):
            fetched_by_id[doc_id] = result

    # Build ordered list: preserve original order, insert linked docs after their parent 400
    linked_by_id = {
        doc["id"]: [
            fetched_by_id[linked_doc["id"]]
            for linked_doc in result
        ]
        for doc, result in zip(type_400, linked_results)
    }

    ordered_docs = []
    for doc in incomes.get("items", []):
        ordered_docs.append(doc)
        if doc.get("type") == 400:
            ordered_docs.extend(linked_by_id[doc["id"]])

    try:
        pdf_bytes = await make_pdf_buffer(ordered_docs, DocumentCategory.INCOMES)
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail={
                "message": "Failed to generate income PDF",
                "error": str(e),
            }
        )

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": "attachment; filename=income.pdf",
        }
    )