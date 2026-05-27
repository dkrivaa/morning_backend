from pydantic import BaseModel


class ReportPeriod(BaseModel):
    fromDate: str
    toDate: str



