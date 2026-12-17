"""Cervejas e sumos do bar, com preços de loja consultados em Maputo a 17/12/2026.

São preços de prateleira de supermercado, para servir de ponto de partida: o preço
do balcão, o custo e o stock acertam-se em Stock. Quem já existe nunca é alterado.
"""

from django.db import transaction

from .models import Product, ProductCategory

BAZARA = "Preço de referência: bazara.co.mz, 17/12/2026."

# (categoria, código, nome, preço, nota)
BAR_DRINKS = [
    ("Cervejas", "CERV-001", "2M 330ml", "65.00", BAZARA),
    ("Cervejas", "CERV-002", "2M Txoti 250ml", "60.00", BAZARA),
    ("Cervejas", "CERV-003", "Laurentina Preta 250ml", "60.00", BAZARA),
    ("Cervejas", "CERV-004", "Manica 330ml", "65.00", BAZARA),
    ("Cervejas", "CERV-005", "Impala Milho 330ml", "65.00", BAZARA),
    ("Cervejas", "CERV-006", "Txilar 330ml", "55.00", BAZARA),
    ("Cervejas", "CERV-007", "Heineken 330ml", "85.00", BAZARA),
    ("Cervejas", "CERV-008", "Heineken Silver 440ml", "110.00", BAZARA),
    ("Cervejas", "CERV-009", "Castle Lite 330ml", "82.00", BAZARA + " 490 MT por 6."),
    ("Cervejas", "CERV-010", "Corona 335ml", "95.00", BAZARA),
    ("Cervejas", "CERV-011", "Stella Artois 330ml", "91.00", BAZARA + " 545 MT por 6."),
    ("Sumos", "SUMO-001", "Compal Pêssego 200ml", "60.00", BAZARA),
    ("Sumos", "SUMO-002", "Compal Tutti Frutti 200ml", "70.00", BAZARA),
    ("Sumos", "SUMO-003", "Cappy Manga 330ml", "65.00", BAZARA),
    ("Sumos", "SUMO-004", "Cappy Laranja 330ml", "60.00", BAZARA),
    ("Sumos", "SUMO-005", "Ceres Litchi 200ml", "50.00", BAZARA),
    ("Sumos", "SUMO-006", "Santal Laranja, Pêssego e Maçã 500ml", "75.00", BAZARA),
    ("Sumos", "SUMO-007", "Malambe natural 250ml", "100.00", BAZARA),
]


@transaction.atomic
def add_bar_drinks() -> int:
    """Acrescenta as bebidas em falta, sem stock. Devolve quantas criou."""
    created = 0
    for category_name, sku, name, price, notes in BAR_DRINKS:
        if Product.objects.filter(sku=sku).exists() or Product.objects.filter(department="bar", name__iexact=name).exists():
            continue
        lookup = {"name": category_name, "department": "bar", "parent": None}
        category = (
            ProductCategory.objects.filter(**lookup, deleted_at__isnull=True).first()
            or ProductCategory.objects.create(**lookup)
        )
        Product.objects.create(
            category=category, department="bar", item_type=Product.ItemType.RESALE, name=name, sku=sku,
            unit=Product.Unit.BOTTLE, sale_price=price, stock_quantity=0, low_stock_threshold=6, reorder_quantity=24, notes=notes,
        )
        created += 1
    return created
