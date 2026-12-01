"""商品属性导入与耐用品映射的测试。"""
import pytest
from django.core.management import call_command

from apps.tickets.models import ProductAttr
from apps.tickets.services.durability import classify

CSV_TEXT = """product_id,product_category_name,product_name_lenght,product_description_lenght,product_photos_qty,product_weight_g,product_length_cm,product_height_cm,product_width_cm
p-durable,informatica_acessorios,40,287,1,225,16,10,14
p-nondurable,alimentos,30,120,1,500,20,10,10
p-ambiguous,bebes,25,90,1,300,15,8,8
p-empty,,10,10,1,100,5,5,5
"""


@pytest.mark.parametrize(
    ("category", "expected"),
    [
        ("informatica_acessorios", True),
        ("moveis_decoracao", True),
        ("alimentos", False),
        ("fashion_roupa_feminina", False),
        ("bebes", None),
        ("", None),
        ("categoria_inexistente", None),
    ],
)
def test_classify(category, expected):
    assert classify(category) is expected


@pytest.mark.django_db
def test_import_products(tmp_path):
    path = tmp_path / "products.csv"
    path.write_text(CSV_TEXT, encoding="utf-8")
    call_command("import_products", "--file", str(path), verbosity=0)

    assert ProductAttr.objects.count() == 4
    assert ProductAttr.objects.get(product_id="p-durable").is_durable is True
    assert ProductAttr.objects.get(product_id="p-nondurable").is_durable is False
    assert ProductAttr.objects.get(product_id="p-ambiguous").is_durable is None
    assert ProductAttr.objects.get(product_id="p-empty").category == ""


@pytest.mark.django_db
def test_import_products_dry_run(tmp_path):
    path = tmp_path / "products.csv"
    path.write_text(CSV_TEXT, encoding="utf-8")
    call_command("import_products", "--file", str(path), "--dry-run", verbosity=0)
    assert ProductAttr.objects.count() == 0
