"""类目树与例外配置（示例数据，source=demo_policy）。

74 个扁平类目归到 14 个父类目；例外配在父类目，子类目通过 PARENT_OF 继承。
"""
from __future__ import annotations

# 父类目 -> (中文名, 子类目列表)
PARENTS: dict[str, tuple[str, list[str]]] = {
    "cat_vestuario": ("服饰鞋包", [
        "fashion_bolsas_e_acessorios",
        "fashion_calcados",
        "fashion_roupa_masculina",
        "fashion_roupa_feminina",
        "fashion_roupa_infanto_juvenil",
        "fashion_underwear_e_moda_praia",
        "fashion_esporte",
        "malas_acessorios",
        "relogios_presentes",
    ]),
    "cat_eletronicos": ("消费电子", [
        "informatica_acessorios",
        "telefonia",
        "telefonia_fixa",
        "eletronicos",
        "audio",
        "consoles_games",
        "pcs",
        "pc_gamer",
        "tablets_impressao_imagem",
        "cine_foto",
    ]),
    "cat_eletrodomesticos": ("家用电器", [
        "eletrodomesticos",
        "eletrodomesticos_2",
        "eletroportateis",
        "climatizacao",
        "portateis_casa_forno_e_cafe",
        "portateis_cozinha_e_preparadores_de_alimentos",
        "la_cuisine",
    ]),
    "cat_casa_moveis": ("家居家具", [
        "cama_mesa_banho",
        "moveis_decoracao",
        "utilidades_domesticas",
        "moveis_escritorio",
        "moveis_sala",
        "moveis_quarto",
        "moveis_cozinha_area_de_servico_jantar_e_jardim",
        "moveis_colchao_e_estofado",
        "casa_conforto",
        "casa_conforto_2",
    ]),
    "cat_construcao_ferramentas": ("建材与工具", [
        "construcao_ferramentas_construcao",
        "construcao_ferramentas_jardim",
        "construcao_ferramentas_iluminacao",
        "construcao_ferramentas_ferramentas",
        "construcao_ferramentas_seguranca",
        "ferramentas_jardim",
        "casa_construcao",
        "sinalizacao_e_seguranca",
    ]),
    "cat_esporte_lazer": ("运动与休闲", [
        "esporte_lazer",
        "brinquedos",
        "cool_stuff",
        "artes",
        "artes_e_artesanato",
        "artigos_de_festas",
        "artigos_de_natal",
    ]),
    "cat_automotivo": ("汽车用品", ["automotivo"]),
    "cat_alimentos": ("食品饮料与生鲜", [
        "alimentos",
        "alimentos_bebidas",
        "bebidas",
        "flores",
    ]),
    "cat_saude_beleza": ("美妆个护", [
        "beleza_saude",
        "perfumaria",
        "fraldas_higiene",
    ]),
    "cat_livros_midia": ("图书与音像", [
        "livros_interesse_geral",
        "livros_tecnicos",
        "livros_importados",
        "dvds_blu_ray",
        "cds_dvds_musicais",
        "musica",
    ]),
    "cat_papelaria": ("文具办公", ["papelaria"]),
    "cat_bebes_pet": ("母婴与宠物", ["bebes", "pet_shop"]),
    "cat_instrumentos": ("乐器", ["instrumentos_musicais"]),
    "cat_servicos": ("服务与其他", [
        "market_place",
        "seguros_e_servicos",
        "industria_comercio_e_negocios",
        "agro_industria_e_comercio",
    ]),
}

# 父类目 -> 不允许的投诉类型（子类目继承）
EXCEPTIONS: dict[str, list[str]] = {
    "cat_vestuario": ["changed_mind"],
    "cat_alimentos": ["changed_mind"],
    "cat_saude_beleza": ["changed_mind"],
    "cat_livros_midia": ["changed_mind"],
}

COMPLAINT_TYPE_NAMES: dict[str, str] = {
    "changed_mind": "买家反悔",
    "damaged": "商品破损",
}


def leaf_to_parent() -> dict[str, str]:
    """子类目 -> 父类目。"""
    return {
        child: parent
        for parent, (_, children) in PARENTS.items()
        for child in children
    }
