"""退款金额计算，纯函数。

    gross = Σ(商品价 + 运费)
    paid  = Σ支付流水
    disc  = Σ(voucher)
    cash  = paid - disc
    应退  = min(选中货值 × cash / gross, cash - 已退)

整单退款直接返回 cash，避免逐项舍入产生 1 分钱误差。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Iterable, Sequence

CENT = Decimal("0.01")
DISCOUNT_PAYMENT_TYPES = {"voucher"}


def money(value) -> Decimal:
    """统一转成"分"精度，四舍五入。"""
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class Item:
    order_item_id: int
    price: Decimal
    freight: Decimal = Decimal("0")


@dataclass(frozen=True)
class Payment:
    payment_type: str
    value: Decimal


@dataclass
class OrderMoney:
    items: list[Item]
    payments: list[Payment]
    goods_total: Decimal = Decimal("0")
    freight_total: Decimal = Decimal("0")
    paid_total: Decimal = Decimal("0")
    discount_total: Decimal = Decimal("0")
    cash_paid: Decimal = Decimal("0")

    @property
    def gross_total(self) -> Decimal:
        return money(self.goods_total + self.freight_total)

    def validate(self) -> list[str]:
        """返回数据一致性问题（不抛异常，交由调用方决定怎么处理）。"""
        issues: list[str] = []
        diff = abs(self.paid_total - self.gross_total)
        if diff > CENT:
            issues.append(f"支付总额与商品+运费不一致：差 {diff}")
        if self.discount_total > self.paid_total:
            issues.append("优惠金额大于支付总额")
        if self.goods_total <= 0:
            issues.append("商品总额为 0，无法分摊")
        return issues


@dataclass
class RefundResult:
    goods: Decimal
    freight: Decimal
    discount_share: Decimal
    fair_share: Decimal
    already_refunded: Decimal
    refund: Decimal
    ratio: Decimal
    breakdown: dict = field(default_factory=dict)


def build_order_money(items: Iterable[Item], payments: Iterable[Payment]) -> OrderMoney:
    items = list(items)
    payments = list(payments)
    goods = sum((money(i.price) for i in items), Decimal("0"))
    freight = sum((money(i.freight) for i in items), Decimal("0"))
    paid = sum((money(p.value) for p in payments), Decimal("0"))
    disc = sum(
        (money(p.value) for p in payments if p.payment_type in DISCOUNT_PAYMENT_TYPES),
        Decimal("0"),
    )
    return OrderMoney(
        items=items,
        payments=payments,
        goods_total=money(goods),
        freight_total=money(freight),
        paid_total=money(paid),
        discount_total=money(disc),
        cash_paid=money(paid - disc),
    )


def calc_refund(
    order: OrderMoney,
    item_ids: Sequence[int] | None = None,
    already_refunded: Decimal | float | str = Decimal("0"),
) -> RefundResult:
    """计算一次退款的金额。

    - `item_ids=None`：整单退款；
    - `already_refunded`：该订单此前已退的现金总额（用于扣上限，不参与分摊）。
    """
    already = money(already_refunded)
    if already < 0:
        raise ValueError("已退金额不能为负")
    if not order.items:
        return RefundResult(
            Decimal("0"), Decimal("0"), Decimal("0"), Decimal("0"), already, Decimal("0"),
            Decimal("0"), {"reason": "no_items"},
        )

    if item_ids is None:
        selected = list(order.items)
    else:
        wanted = set(item_ids)
        selected = [i for i in order.items if i.order_item_id in wanted]
        missing = wanted - {i.order_item_id for i in selected}
        if missing:
            raise ValueError(f"订单里没有这些行号：{sorted(missing)}")

    goods = money(sum((money(i.price) for i in selected), Decimal("0")))
    freight = money(sum((money(i.freight) for i in selected), Decimal("0")))
    selected_gross = money(goods + freight)
    gross_total = order.gross_total
    full = len(selected) == len(order.items)

    ratio = (selected_gross / gross_total) if gross_total else Decimal("0")
    cash_remaining = money(max(Decimal("0"), order.cash_paid - already))

    if full and already == 0:
        # 整单：直接用可退现金，杜绝逐项舍入漂移
        fair = money(order.cash_paid)
        refund = fair
        mode = "full"
    else:
        fair = money(selected_gross * (order.cash_paid / gross_total)) if gross_total else Decimal("0")
        refund = money(min(fair, cash_remaining))
        mode = "partial" if not full else "full_after_partial"

    discount_share = money(max(Decimal("0"), selected_gross - fair))

    return RefundResult(
        goods=goods,
        freight=freight,
        discount_share=discount_share,
        fair_share=fair,
        already_refunded=already,
        refund=refund,
        ratio=ratio.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP),
        breakdown={
            "mode": mode,
            "goods": str(goods),
            "freight": str(freight),
            "selected_gross": str(selected_gross),
            "gross_total": str(gross_total),
            "cash_paid": str(order.cash_paid),
            "fair_share": str(fair),
            "already": str(already),
            "cash_remaining": str(cash_remaining),
        },
    )
