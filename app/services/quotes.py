"""Quote repository stub.

This order has no dependency on the quoting module (deg-0, mock allowed), so a
small in-memory stub supplies fictional quotes.  Replace get_quote() with the
real repository (SELECT ... FROM sales_quotes) when the quoting work lands - the
API layer only needs a Quote object with the attributes below.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..errors import SalesDocError


class QuoteNotFound(SalesDocError):
    code = "E_QUOTE_NOT_FOUND"

    def __init__(self, quote_id: str) -> None:
        self.quote_id = quote_id
        super().__init__(f"quote not found: {quote_id}")

    def to_dict(self) -> dict[str, str]:
        return {"code": self.code, "quote_id": self.quote_id}


@dataclass(frozen=True)
class QuoteItem:
    product_name: str
    monthly_rent_cents: int
    lease_months: int
    free_months: int


@dataclass(frozen=True)
class Quote:
    quote_id: str
    quote_no: str
    org_id: str
    customer_name: str
    project_name: str
    quote_date: str
    items: tuple[QuoteItem, ...]
    lease_months: int
    free_months: int
    contract_total_cents: int
    deposit_cents: int
    currency: str = "CNY"
    owner_operator_id: str = "sales_01"
    # --- internal fields: never rendered into the outward facing PDF ---
    floor_price_cents: int = 0
    discount_rate_bps: int = 0
    approval_note: str = ""
    internal_margin_cents: int = 0


FICTIONAL_QUOTES: dict[str, Quote] = {
    "Q-2026-0001": Quote(
        quote_id="Q-2026-0001",
        quote_no="YS-2026-0001",
        org_id="11111111-1111-4111-8111-111111111111",
        customer_name="示例客户甲（虚构）",
        project_name="示例会员空间 A 座招商",
        quote_date="2026-12-08",
        items=(
            QuoteItem("独立办公室 A-1201（48 ㎡）", 1_280_000, 24, 2),
            QuoteItem("共享工位（4 席）", 480_000, 24, 1),
            QuoteItem("多功能会议室包（10 小时/月）", 120_000, 12, 0),
        ),
        lease_months=24,
        free_months=2,
        contract_total_cents=44_160_000,
        deposit_cents=2_560_000,
        owner_operator_id="sales_01",
        floor_price_cents=1_020_000,
        discount_rate_bps=850,
        approval_note="底价 10,200.00 元/月，已让利 8.5%，需招商总监审批。",
        internal_margin_cents=6_880_000,
    ),
    "Q-2026-0002": Quote(
        quote_id="Q-2026-0002",
        quote_no="YS-2026-0002",
        org_id="11111111-1111-4111-8111-111111111111",
        customer_name="示例客户乙（虚构）",
        project_name="示例会员空间 B 座招商",
        quote_date="2026-12-08",
        items=(
            QuoteItem("独立办公室 B-0808（32 ㎡）", 880_000, 36, 3),
            QuoteItem("共享工位（2 席）", 240_000, 36, 0),
        ),
        lease_months=36,
        free_months=3,
        contract_total_cents=40_320_000,
        deposit_cents=1_760_000,
        owner_operator_id="sales_01",
        floor_price_cents=720_000,
        discount_rate_bps=600,
        approval_note="底价 7,200.00 元/月，让利 6%，已走审批流。",
        internal_margin_cents=5_040_000,
    ),
    "Q-2026-0003": Quote(
        quote_id="Q-2026-0003",
        quote_no="YS-2026-0003",
        org_id="11111111-1111-4111-8111-111111111111",
        customer_name="示例客户丙（虚构）",
        project_name="示例会员空间 C 座招商",
        quote_date="2026-12-08",
        items=(
            QuoteItem("整层办公 C-1501（320 ㎡）", 8_800_000, 60, 6),
        ),
        lease_months=60,
        free_months=6,
        contract_total_cents=528_000_000,
        deposit_cents=17_600_000,
        owner_operator_id="sales_02",
        floor_price_cents=7_400_000,
        discount_rate_bps=1100,
        approval_note="底价 74,000.00 元/月，让利 11%，需董事会审批。",
        internal_margin_cents=88_000_000,
    ),
}


def get_quote(quote_id: str) -> Quote:
    quote = FICTIONAL_QUOTES.get(quote_id)
    if quote is None:
        raise QuoteNotFound(quote_id)
    return quote


def quote_to_context(quote: Quote) -> dict[str, object]:
    """Build the render context with an explicit allow-list.

    Only the fields an external customer may see are copied.  floor_price,
    discount_rate, approval_note and margin stay in the repository.
    """
    return {
        "quote_no": quote.quote_no,
        "quote_date": quote.quote_date,
        "customer_name": quote.customer_name,
        "project_name": quote.project_name,
        "issuer": "示例会员空间平台（虚构）",
        "items": [
            {
                "product_name": item.product_name,
                "monthly_rent_cents": item.monthly_rent_cents,
                "lease_months": item.lease_months,
                "free_months": item.free_months,
            }
            for item in quote.items
        ],
        "lease_months": quote.lease_months,
        "free_months": quote.free_months,
        "contract_total_cents": quote.contract_total_cents,
        "deposit_cents": quote.deposit_cents,
    }
