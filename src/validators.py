from pydantic import BaseModel, model_validator

class LineItem(BaseModel):
    line_item: str
    qty: float
    unit_price: float

class InvoiceReport(BaseModel):
    invoice_id: str
    currency: str
    lines: list[LineItem]
    declared_total: float
    computed_total: float
    approved_amount_tnd: float | None = None
    status: str            # "OK" or "ANOMALY"
    anomalies: list[str] = []

    @model_validator(mode="after")
    def check_invariants(self):
        s = round(sum(l.qty * l.unit_price for l in self.lines), 2)
        if abs(s - self.computed_total) > 0.01:
            raise ValueError(f"computed_total={self.computed_total} but the sum of lines is {s}")
        if abs(self.computed_total - self.declared_total) > 0.01 and self.status == "OK":
            raise ValueError("declared_total differs from computed_total, so status must be ANOMALY")
        return self