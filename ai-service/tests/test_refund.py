"""退款金额计算的单测（纯函数，不依赖数据库/网络）。"""
from decimal import Decimal

import pytest

from app.engine.refund import (
    CENT,
    Item,
    OrderMoney,
    Payment,
    build_order_money,
    calc_refund,
    money,
)


def mk(items, payments):
    """items: [(id, price, freight)]；payments: [(type, value)]"""
    return build_order_money(
        [Item(i, Decimal(str(p)), Decimal(str(f))) for i, p, f in items],
        [Payment(t, Decimal(str(v))) for t, v in payments],
    )
@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("1.005", "1.01"),
        ("1.004", "1.00"),
        ("2.345", "2.35"),
        (0, "0.00"),
        ("-1.005", "-1.01"),
        (Decimal("10"), "10.00"),
    ],
)
def test_money_rounds_half_up(raw, expected):
    assert money(raw) == Decimal(expected)


def test_build_totals():
    o = mk([(1, "100.00", "10.00"), (2, "50.00", "5.00")],
           [("credit_card", "145.00"), ("voucher", "20.00")])
    assert o.goods_total == Decimal("150.00")
    assert o.freight_total == Decimal("15.00")
    assert o.gross_total == Decimal("165.00")
    assert o.paid_total == Decimal("165.00")
    assert o.discount_total == Decimal("20.00")
    assert o.cash_paid == Decimal("145.00")


def test_validate_ok_with_cent_tolerance():
    o = mk([(1, "100.00", "0")], [("credit_card", "99.99")])
    assert o.validate() == []


def test_validate_reports_mismatch():
    o = mk([(1, "100.00", "0")], [("credit_card", "99.90")])
    assert any("不一致" in x for x in o.validate())


def test_validate_reports_discount_over_paid():
    o = OrderMoney(items=[Item(1, Decimal("10"))], payments=[],
                   goods_total=Decimal("10"), paid_total=Decimal("5"),
                   discount_total=Decimal("6"), cash_paid=Decimal("-1"))
    assert any("优惠金额大于支付总额" in x for x in o.validate())


def test_validate_reports_zero_goods():
    o = mk([(1, "0", "10.00")], [("credit_card", "10.00")])
    assert any("商品总额为 0" in x for x in o.validate())
def test_full_refund_equals_cash_paid_single_item():
    o = mk([(1, "100.00", "10.00")], [("credit_card", "110.00")])
    r = calc_refund(o)
    assert r.refund == Decimal("110.00")
    assert r.discount_share == Decimal("0.00")
    assert r.breakdown["mode"] == "full"


def test_full_refund_equals_cash_paid_with_voucher():
    o = mk([(1, "100.00", "0")], [("credit_card", "90.00"), ("voucher", "10.00")])
    r = calc_refund(o)
    assert r.refund == Decimal("90.00")
    assert r.discount_share == Decimal("10.00")


def test_full_refund_never_drifts_on_three_items():
    o = mk([(1, "33.33", "0"), (2, "33.33", "0"), (3, "33.34", "0")],
           [("credit_card", "100.00")])
    assert calc_refund(o).refund == Decimal("100.00")


def test_full_refund_after_partial_mode():
    o = mk([(1, "100.00", "0")], [("credit_card", "100.00")])
    r = calc_refund(o, item_ids=[1], already_refunded=Decimal("10"))
    assert r.breakdown["mode"] == "full_after_partial"
    assert r.refund == Decimal("90.00")
def test_partial_by_value_ratio():
    o = mk([(1, "60.00", "0"), (2, "40.00", "0")], [("credit_card", "100.00")])
    assert calc_refund(o, [1]).refund == Decimal("60.00")
    assert calc_refund(o, [2]).refund == Decimal("40.00")


def test_partial_allocates_discount_proportionally():
    o = mk([(1, "100.00", "0"), (2, "100.00", "0")],
           [("credit_card", "180.00"), ("voucher", "20.00")])
    r = calc_refund(o, [1])
    assert r.ratio == Decimal("0.5000")
    assert r.fair_share == Decimal("90.00")
    assert r.discount_share == Decimal("10.00")
    assert r.refund == Decimal("90.00")


def test_partial_includes_freight():
    o = mk([(1, "50.00", "10.00"), (2, "50.00", "10.00")], [("credit_card", "120.00")])
    r = calc_refund(o, [1])
    assert r.goods == Decimal("50.00")
    assert r.freight == Decimal("10.00")
    assert r.fair_share == Decimal("60.00")


def test_partial_multiple_items_at_once():
    o = mk([(1, "30.00", "0"), (2, "30.00", "0"), (3, "40.00", "0")],
           [("credit_card", "100.00")])
    r = calc_refund(o, [1, 2])
    assert r.ratio == Decimal("0.6000")
    assert r.refund == Decimal("60.00")


def test_voucher_heavier_than_selected_value_never_negative():
    o = mk([(1, "10.00", "0"), (2, "190.00", "0")], [("voucher", "200.00")])
    r = calc_refund(o, [1])
    assert r.refund == Decimal("0.00")
    assert r.discount_share == Decimal("10.00")
def test_sequential_refunds_sum_to_cash():
    o = mk([(1, "33.33", "0"), (2, "33.33", "0"), (3, "33.34", "0")],
           [("credit_card", "100.00")])
    first = calc_refund(o, [1])
    second = calc_refund(o, [2], already_refunded=first.refund)
    third = calc_refund(o, [3], already_refunded=first.refund + second.refund)
    assert first.refund + second.refund + third.refund == Decimal("100.00")


def test_cap_at_remaining_cash():
    o = mk([(1, "100.00", "0"), (2, "100.00", "0")], [("credit_card", "200.00")])
    r = calc_refund(o, [1], already_refunded=Decimal("190.00"))
    assert r.fair_share == Decimal("100.00")
    assert r.refund == Decimal("10.00")


def test_already_fully_refunded_returns_zero():
    o = mk([(1, "100.00", "0")], [("credit_card", "100.00")])
    assert calc_refund(o, [1], already_refunded=Decimal("100.00")).refund == Decimal("0.00")


def test_already_refunded_more_than_cash_returns_zero():
    o = mk([(1, "100.00", "0")], [("credit_card", "100.00")])
    assert calc_refund(o, [1], already_refunded=Decimal("150.00")).refund == Decimal("0.00")
def test_empty_order_returns_zero():
    o = build_order_money([], [])
    r = calc_refund(o)
    assert r.refund == Decimal("0.00")
    assert r.breakdown["reason"] == "no_items"


def test_empty_selection_returns_zero():
    o = mk([(1, "100.00", "0")], [("credit_card", "100.00")])
    r = calc_refund(o, [])
    assert r.refund == Decimal("0.00")
    assert r.ratio == Decimal("0")


def test_unknown_item_id_raises():
    o = mk([(1, "100.00", "0")], [("credit_card", "100.00")])
    with pytest.raises(ValueError):
        calc_refund(o, [99])


def test_negative_already_refunded_raises():
    o = mk([(1, "100.00", "0")], [("credit_card", "100.00")])
    with pytest.raises(ValueError):
        calc_refund(o, [1], already_refunded=Decimal("-1"))


def test_zero_price_gift_with_freight():
    o = mk([(1, "0", "10.00"), (2, "90.00", "0")], [("credit_card", "100.00")])
    r = calc_refund(o, [1])
    assert r.goods == Decimal("0.00")
    assert r.freight == Decimal("10.00")
    assert r.refund == Decimal("10.00")


def test_tiny_amounts():
    o = mk([(1, "0.01", "0"), (2, "0.01", "0")], [("credit_card", "0.02")])
    assert calc_refund(o, [1]).refund == Decimal("0.01")
    assert calc_refund(o).refund == Decimal("0.02")


def test_multiple_payment_types_sum():
    o = mk([(1, "100.00", "0")],
           [("credit_card", "60.00"), ("boleto", "30.00"), ("voucher", "10.00")])
    assert o.paid_total == Decimal("100.00")
    assert o.cash_paid == Decimal("90.00")
    assert calc_refund(o).refund == Decimal("90.00")


def test_ratio_is_four_decimals():
    o = mk([(1, "1.00", "0"), (2, "2.00", "0")], [("credit_card", "3.00")])
    assert calc_refund(o, [1]).ratio == Decimal("0.3333")


def test_calc_does_not_mutate_order():
    o = mk([(1, "100.00", "0")], [("credit_card", "100.00")])
    before = (o.goods_total, o.cash_paid, len(o.items))
    calc_refund(o, [1])
    assert (o.goods_total, o.cash_paid, len(o.items)) == before


def test_refund_result_breakdown_has_trace():
    o = mk([(1, "100.00", "0"), (2, "100.00", "0")], [("credit_card", "200.00")])
    b = calc_refund(o, [1]).breakdown
    for key in ("mode", "goods", "freight", "gross_total", "cash_paid", "fair_share"):
        assert key in b
def test_two_of_three_with_voucher_no_drift():
    o = mk([(1, "40.00", "0"), (2, "30.00", "0"), (3, "30.00", "0")],
           [("credit_card", "90.00"), ("voucher", "10.00")])
    first = calc_refund(o, [1])
    second = calc_refund(o, [2, 3], already_refunded=first.refund)
    assert first.refund + second.refund == Decimal("90.00")


def test_freight_only_order_full_refund():
    o = mk([(1, "0", "25.00")], [("credit_card", "25.00")])
    r = calc_refund(o)
    assert r.goods == Decimal("0.00")
    assert r.refund == Decimal("25.00")


def test_all_voucher_full_refund_is_zero_cash():
    o = mk([(1, "50.00", "0")], [("voucher", "50.00")])
    r = calc_refund(o)
    assert o.cash_paid == Decimal("0.00")
    assert r.refund == Decimal("0.00")


def test_half_cent_rounds_up_on_selection():
    o = mk([(1, "10.005", "0"), (2, "10.005", "0")], [("credit_card", "20.01")])
    r = calc_refund(o, [1])
    assert r.goods == Decimal("10.01")
    assert r.refund >= Decimal("0")


def test_not_defined_payment_counts_as_cash():
    o = mk([(1, "10.00", "0")], [("not_defined", "10.00")])
    assert o.discount_total == Decimal("0.00")
    assert o.cash_paid == Decimal("10.00")


def test_discount_share_never_exceeds_selected_gross():
    o = mk([(1, "10.00", "0"), (2, "90.00", "0")], [("voucher", "100.00")])
    r = calc_refund(o, [1])
    assert r.discount_share <= r.goods + r.freight


def test_cap_uses_cash_not_paid_total():
    # 实付 100（含 20 券），可退现金只有 80；已退 75 时最多再退 5
    o = mk([(1, "50.00", "0"), (2, "50.00", "0")],
           [("credit_card", "80.00"), ("voucher", "20.00")])
    r = calc_refund(o, [1], already_refunded=Decimal("75.00"))
    assert r.refund == Decimal("5.00")


def test_gross_zero_does_not_crash():
    o = build_order_money([Item(1, Decimal("0"), Decimal("0"))], [])
    r = calc_refund(o, [1])
    assert r.refund == Decimal("0.00")
    assert r.ratio == Decimal("0")
