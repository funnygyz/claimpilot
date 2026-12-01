"""类目树数据的完整性测试（不依赖 Neo4j）。"""
from collections import Counter

from app.category_taxonomy import COMPLAINT_TYPE_NAMES, EXCEPTIONS, PARENTS, leaf_to_parent


def test_every_parent_has_children():
    for parent, (name, children) in PARENTS.items():
        assert name, f"{parent} 缺少中文名"
        assert children, f"{parent} 没有子类目"


def test_children_are_unique_across_parents():
    children = [c for _, (_, items) in PARENTS.items() for c in items]
    dupes = [name for name, n in Counter(children).items() if n > 1]
    assert not dupes, f"子类目重复归属：{dupes}"


def test_leaf_to_parent_matches():
    mapping = leaf_to_parent()
    expected = sum(len(items) for _, items in PARENTS.values())
    assert len(mapping) == expected
    assert mapping["fashion_roupa_feminina"] == "cat_vestuario"


def test_exceptions_point_to_existing_parents():
    for parent, codes in EXCEPTIONS.items():
        assert parent in PARENTS, f"例外指向不存在的父类目：{parent}"
        assert codes, f"{parent} 的例外为空"
        for code in codes:
            assert code in COMPLAINT_TYPE_NAMES, f"投诉类型缺少中文名：{code}"


def test_tree_covers_main_categories():
    mapping = leaf_to_parent()
    for category in ("alimentos", "livros_tecnicos", "informatica_acessorios", "fashion_underwear_e_moda_praia"):
        assert category in mapping
