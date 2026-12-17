"""Menu oficial d'O Capitão (2026-12-17). Preços em MT; durações em minutos são estimativas."""
from django.db import transaction

from .models import Service, ServiceCategory

OFFICIAL_MENU = [
    ("Cortes", "Corte normal", 30, "150.00", ""),
    ("Cortes", "Punk", 30, "150.00", ""),
    ("Cortes", "Escovinha", 30, "150.00", ""),
    ("Cortes", "Fade, low, mid ou taper", 45, "200.00", ""),
    ("Cortes", "Careca simples à máquina", 20, "100.00", ""),
    ("Cortes", "Careca com navalha", 30, "170.00", ""),
    ("Cortes", "Juba", 20, "100.00", ""),
    ("Cortes", "Style ou freestyle", 15, "100.00", "Soma-se ao preço do corte."),
    ("Barba", "Barba", 20, "100.00", ""),
    ("Barba", "Sobrancelhas", 10, "50.00", ""),
    ("Barba", "Corte normal ou punk com barba", 45, "200.00", ""),
    ("Barba", "Fade com barba", 60, "250.00", ""),
    ("Barba", "Careca com navalha e barba", 45, "220.00", ""),
    ("Barba", "Corte normal, barba e sobrancelhas", 55, "230.00", ""),
    ("Putos", "Corte de puto", 30, "100.00", "Até 12 anos."),
    ("Putos", "Fade de puto", 40, "150.00", "Até 12 anos."),
    ("Putos", "Pai e puto", 60, "220.00", "Corte normal para os dois; puto até 12 anos."),
    ("Pintura", "Pintura a preto, só cabelo", 30, "150.00", ""),
    ("Pintura", "Pintura a preto, só barba", 20, "100.00", ""),
    ("Pintura", "Corte normal ou punk com pintura a preto", 60, "250.00", ""),
    ("Pintura", "Punk com style e pintura a preto", 75, "350.00", ""),
    ("Pintura", "Careca com navalha, pintura na barba e lavagem", 60, "320.00", ""),
    ("Pintura", "Cores, cabelo curto, sem lavagem", 60, "500.00", ""),
    ("Pintura", "Cores, cabelo curto, com lavagem", 75, "550.00", ""),
    ("Pintura", "Cores, cabelo longo, com lavagem", 120, "1000.00", ""),
    ("Lavagem e textura", "Lavagem", 15, "100.00", ""),
    ("Lavagem e textura", "Lavar e esticar", 30, "150.00", ""),
    ("Lavagem e textura", "Franjinha", 20, "100.00", ""),
    ("Lavagem e textura", "Texturizar", 60, "200.00", ""),
    ("Lavagem e textura", "Texturizar e franjinha", 75, "250.00", ""),
    ("Tranças", "Trançar simples", 60, "100.00", "Sem mechas."),
    ("Tranças", "Trançar média", 90, "150.00", "Sem mechas."),
    ("Tranças", "Trançar trabalhada", 120, "200.00", "Sem mechas."),
    ("Tranças", "Trançar simples e cortar", 90, "200.00", "Sem mechas."),
    ("Tranças", "Trançar média e cortar", 120, "250.00", "Sem mechas."),
    ("Tranças", "Trançar trabalhada e cortar", 150, "300.00", "Sem mechas."),
    ("Tranças", "Trançar simples e franjinha", 75, "150.00", "Sem mechas."),
    ("Tranças", "Trançar média e franjinha", 105, "200.00", "Sem mechas."),
    ("Tranças", "Trançar trabalhada e franjinha", 135, "250.00", "Sem mechas."),
]


@transaction.atomic
def apply_official_menu() -> dict[str, int]:
    """Cria ou atualiza os serviços do menu e desativa os restantes da barbearia.

    Nada é apagado: vendas e marcações antigas continuam ligadas aos seus serviços.
    """
    result = {"created": 0, "updated": 0, "deactivated": 0}
    categories = {}
    for category, name, duration, price, description in OFFICIAL_MENU:
        if category not in categories:
            lookup = {"department": "barbershop", "name": category, "parent": None}
            root = ServiceCategory.objects.filter(**lookup, deleted_at__isnull=True).first() or ServiceCategory.objects.create(**lookup)
            if not root.active:
                root.active = True
                root.save(update_fields=["active", "updated_at"])
            categories[category] = root
        service = Service.objects.filter(department="barbershop", name=name, deleted_at__isnull=True).first()
        values = {
            "category": category, "subcategory": "", "category_ref": categories[category], "price": price, "active": True,
        }
        if service is None:
            Service.objects.create(
                department="barbershop", name=name, duration_minutes=duration, description=description, **values
            )
            result["created"] += 1
            continue
        # A duração de um serviço existente pode já ter sido afinada na aplicação.
        for field, value in values.items():
            setattr(service, field, value)
        service.description = service.description or description
        service.save()
        result["updated"] += 1
    names = [item[1] for item in OFFICIAL_MENU]
    for service in Service.objects.filter(department="barbershop", active=True, deleted_at__isnull=True).exclude(name__in=names):
        service.active = False
        service.save(update_fields=["active", "updated_at"])
        result["deactivated"] += 1
    return result
