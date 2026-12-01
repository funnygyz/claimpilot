"""类目 → 耐用品 / 非耐用品 / 未知 的映射。

拿不准的返回 None（转人工），不默认成某一类。
"""
from __future__ import annotations

# 消耗品：食品、美妆、书刊音像、服饰、节庆用品、文具
NON_DURABLE: frozenset[str] = frozenset({
    "alimentos",
    "alimentos_bebidas",
    "bebidas",
    "beleza_saude",
    "perfumaria",
    "fraldas_higiene",
    "flores",
    "livros_interesse_geral",
    "livros_tecnicos",
    "livros_importados",
    "dvds_blu_ray",
    "cds_dvds_musicais",
    "musica",
    "papelaria",
    "artigos_de_festas",
    "artigos_de_natal",
    "fashion_bolsas_e_acessorios",
    "fashion_calcados",
    "fashion_roupa_masculina",
    "fashion_roupa_feminina",
    "fashion_roupa_infanto_juvenil",
    "fashion_underwear_e_moda_praia",
    "fashion_esporte",
})

# 耐用品：电子、家电、家具、工具、汽车、运动器材、乐器、玩具、钟表、家居耐用品
DURABLE: frozenset[str] = frozenset({
    "informatica_acessorios",
    "telefonia",
    "telefonia_fixa",
    "eletronicos",
    "eletrodomesticos",
    "eletrodomesticos_2",
    "eletroportateis",
    "audio",
    "consoles_games",
    "pcs",
    "pc_gamer",
    "tablets_impressao_imagem",
    "cine_foto",
    "moveis_decoracao",
    "moveis_escritorio",
    "moveis_sala",
    "moveis_quarto",
    "moveis_cozinha_area_de_servico_jantar_e_jardim",
    "moveis_colchao_e_estofado",
    "cama_mesa_banho",
    "utilidades_domesticas",
    "casa_construcao",
    "casa_conforto",
    "casa_conforto_2",
    "climatizacao",
    "ferramentas_jardim",
    "construcao_ferramentas_construcao",
    "construcao_ferramentas_jardim",
    "construcao_ferramentas_iluminacao",
    "construcao_ferramentas_ferramentas",
    "construcao_ferramentas_seguranca",
    "sinalizacao_e_seguranca",
    "automotivo",
    "esporte_lazer",
    "instrumentos_musicais",
    "brinquedos",
    "relogios_presentes",
    "cool_stuff",
    "malas_acessorios",
    "artes",
    "artes_e_artesanato",
    "portateis_casa_forno_e_cafe",
    "portateis_cozinha_e_preparadores_de_alimentos",
    "la_cuisine",
})

# 明确不映射的（返回 None）：母婴、宠物、市场代发、服务、行业用品
AMBIGUOUS: frozenset[str] = frozenset({
    "bebes",
    "pet_shop",
    "market_place",
    "seguros_e_servicos",
    "industria_comercio_e_negocios",
    "agro_industria_e_comercio",
})


def classify(category: str | None) -> bool | None:
    """返回 True=耐用品 / False=非耐用品 / None=未知。"""
    name = (category or "").strip().lower()
    if not name:
        return None
    if name in DURABLE:
        return True
    if name in NON_DURABLE:
        return False
    return None
