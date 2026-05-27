import httpx
import pymupdf
import asyncio
from io import BytesIO
from services.greeninvoice_client import DocumentCategory


def _extract_url(item: dict, category: DocumentCategory) -> str:
    """ Helper function to extract the correct URL based on the document category. """
    if category == DocumentCategory.INCOMES:
        return item["url"]["he"]
    return item["url"]


async def make_pdf_buffer(
    docs: list[dict],
    category: DocumentCategory,
    max_concurrent: int = 10,
) -> bytes:
    urls = [_extract_url(doc, category) for doc in docs]
    sem = asyncio.Semaphore(max_concurrent)

    async with httpx.AsyncClient(timeout=30.0) as client:
        async def download(url: str):
            async with sem:
                return await client.get(url)

        responses = await asyncio.gather(
            *[download(url) for url in urls],
            return_exceptions=True,
        )

    data_pdf = pymupdf.open()
    failed_count = 0

    for resp in responses:
        if isinstance(resp, Exception) or resp.status_code != 200:
            failed_count += 1
            continue

        pdf = pymupdf.open("pdf", resp.content)
        data_pdf.insert_pdf(pdf)

    if failed_count > 0:
        raise RuntimeError(f"{failed_count} of {len(urls)} documents could not be downloaded")

    pdf_buffer = BytesIO()
    data_pdf.save(pdf_buffer)
    pdf_buffer.seek(0)

    return pdf_buffer.read()

