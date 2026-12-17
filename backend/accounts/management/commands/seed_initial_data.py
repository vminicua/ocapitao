from django.core.management.base import BaseCommand
from django.core.management.base import CommandError
from django.conf import settings
from django.utils import timezone

from accounts.models import Employee, Permission, Role, User
from bar.drinks import add_bar_drinks
from bar.models import Product, ProductCategory
from barbershop.menu import apply_official_menu
from barbershop.models import Service, ServiceCategory
from customers.loyalty import ensure_vip_card
from settings_app.models import Settings


class Command(BaseCommand):
    help = "Cria permissões, perfis, utilizador admin e dados base da aplicação."

    def handle(self, *args, **options):
        default_pin = settings.INITIAL_ADMIN_PIN.strip()
        permissions_map = [
            ("dashboard", "dashboard.view", "Ver dashboard"),
            ("barbershop", "barbershop.view", "Consultar agenda e serviços do barbershop"),
            ("barbershop", "barbershop.manage", "Gerir serviços e agendamentos do barbershop"),
            ("bar", "bar.view", "Consultar produtos e vendas do bar"),
            ("bar", "bar.manage", "Gerir produtos e vendas do bar"),
            ("carwash", "carwash.view", "Consultar operações do carwash"),
            ("carwash", "carwash.manage", "Gerir veículos e serviços do carwash"),
            ("pos", "pos.view", "Consultar POS e caixa"),
            ("pos", "pos.manage", "Gerir caixa e POS"),
            ("inventory", "inventory.view", "Consultar stock"),
            ("inventory", "inventory.manage", "Gerir stock"),
            ("reports", "reports.view", "Consultar relatórios"),
            ("sync", "sync.manage", "Executar sincronização"),
            ("users", "users.view", "Consultar utilizadores e perfis"),
            ("users", "users.manage", "Gerir utilizadores"),
            ("settings", "settings.view", "Consultar configurações"),
            ("settings", "settings.manage", "Gerir configurações"),
            ("customers", "customers.view", "Consultar clientes"),
            ("customers", "customers.manage", "Gerir clientes"),
            ("appointments", "appointments.view", "Consultar agenda"),
            ("appointments", "appointments.manage", "Gerir agenda"),
            ("vehicles", "vehicles.view", "Consultar viaturas"),
            ("vehicles", "vehicles.manage", "Gerir viaturas"),
            ("purchases", "purchases.view", "Consultar fornecedores e compras"),
            ("purchases", "purchases.manage", "Gerir fornecedores e compras"),
            ("inventory", "stock.count", "Executar e aprovar contagens de stock"),
            ("inventory", "stock.transfer", "Transferir stock entre localizações"),
            ("loyalty", "loyalty.view", "Consultar fidelização"),
            ("loyalty", "loyalty.adjust", "Ajustar pontos de fidelização"),
            ("promotions", "promotions.view", "Consultar promoções"),
            ("promotions", "promotions.manage", "Gerir promoções"),
            ("sales", "sales.cancel", "Cancelar vendas"),
            ("sales", "sales.discount", "Aplicar descontos manuais"),
            ("reports", "reports.export", "Exportar relatórios"),
        ]

        permissions = {}
        new_codes = set()
        for module, code, name in permissions_map:
            permission, permission_created = Permission.objects.get_or_create(
                code=code,
                defaults={"module": module, "name": name},
            )
            permissions[code] = permission
            if permission_created:
                new_codes.add(code)

        role_specs = {
            "admin": {
                "name": "Admin",
                "description": "Acesso completo ao sistema.",
                "permissions": list(permissions.keys()),
            },
            "manager": {
                "name": "Gerente",
                "description": "Gestão operacional da loja.",
                "permissions": [
                    "dashboard.view",
                    "barbershop.view",
                    "barbershop.manage",
                    "bar.view",
                    "bar.manage",
                    "carwash.view",
                    "carwash.manage",
                    "pos.view",
                    "pos.manage",
                    "inventory.view",
                    "inventory.manage",
                    "reports.view",
                    "sync.manage",
                    "users.view",
                    "settings.view",
                    "settings.manage",
                    "customers.view", "customers.manage", "appointments.view", "appointments.manage",
                    "vehicles.view", "vehicles.manage", "purchases.view", "purchases.manage", "stock.count",
                    "stock.transfer", "loyalty.view", "loyalty.adjust", "promotions.view", "promotions.manage",
                    "sales.cancel", "sales.discount", "reports.export",
                ],
            },
            "barber": {
                "name": "Barbeiro",
                "description": "Operação do atendimento de barbearia.",
                "permissions": [
                    "dashboard.view",
                    "barbershop.view",
                    "barbershop.manage",
                    "inventory.view",
                    "pos.view",
                    "pos.manage",
                    "reports.view",
                    "customers.view", "customers.manage", "appointments.view", "appointments.manage", "loyalty.view",
                ],
            },
            "cashier": {
                "name": "Caixa",
                "description": "Operação do POS, bar e sincronização manual.",
                "permissions": [
                    "dashboard.view",
                    "bar.view",
                    "bar.manage",
                    "pos.view",
                    "pos.manage",
                    "inventory.view",
                    "sync.manage",
                    "customers.view", "customers.manage", "appointments.view", "appointments.manage",
                    "vehicles.view", "vehicles.manage", "loyalty.view",
                ],
            },
            "washer": {
                "name": "Lavador",
                "description": "Operação do carwash.",
                "permissions": [
                    "dashboard.view",
                    "carwash.view",
                    "carwash.manage",
                    "inventory.view",
                    "pos.view",
                    "pos.manage",
                    "customers.view", "customers.manage", "appointments.view", "appointments.manage",
                    "vehicles.view", "vehicles.manage",
                ],
            },
        }

        roles = {}
        for code, spec in role_specs.items():
            role, role_created = Role.objects.get_or_create(
                code=code,
                defaults={"name": spec["name"], "description": spec["description"]},
            )
            # Este comando corre em cada arranque: num perfil existente só acrescenta
            # permissões novas, para não desfazer o que foi configurado na aplicação.
            role.permissions.add(*[
                permissions[item] for item in spec["permissions"] if role_created or item in new_codes
            ])
            roles[code] = role

        # O email do administrador pode ter sido alterado: basta existir um para a instalação estar feita.
        admin_user = (
            User.objects.filter(email="admin@ocapitao.local").first()
            or User.objects.filter(is_superuser=True).order_by("pk").first()
        )
        created = admin_user is None
        if created and not default_pin:
            raise CommandError("Defina INITIAL_ADMIN_PIN apenas para a criação inicial do administrador.")
        if created:
            admin_user = User(
                email="admin@ocapitao.local",
                first_name="Admin",
                last_name="O Capitão",
                is_staff=True,
                is_superuser=True,
                role=roles["admin"],
                force_password_change=True,
            )
            admin_user.username = "admin"
            admin_user.set_password(default_pin)
            admin_user.save()

        Employee.objects.get_or_create(
            user=admin_user,
            defaults={
                "department": Employee.Department.MANAGEMENT,
                "title": "Administrador",
                "hire_date": timezone.localdate(),
            },
        )

        access_users = [
            {
                "email": "harox@ocapitao.local",
                "username": "harox",
                "first_name": "Harox",
                "last_name": "",
                "role": roles["cashier"],
                "department": Employee.Department.CASHIER,
                "title": "Operador",
            },
            {
                "email": "hakeem@ocapitao.local",
                "username": "hakeem",
                "first_name": "Hakeem",
                "last_name": "",
                "role": roles["barber"],
                "department": Employee.Department.BARBERSHOP,
                "title": "Operador",
            },
            {
                "email": "guebuza@ocapitao.local",
                "username": "guebuza",
                "first_name": "Guebuza",
                "last_name": "",
                "role": roles["washer"],
                "department": Employee.Department.CARWASH,
                "title": "Operador",
            },
        ]

        # Só na instalação inicial: nunca recriar contas que foram alteradas ou renomeadas.
        for spec in access_users if created else []:
            user, user_created = User.objects.get_or_create(
                email=spec["email"],
                defaults={
                    "username": spec["username"],
                    "first_name": spec["first_name"],
                    "last_name": spec["last_name"],
                    "role": spec["role"],
                    "force_password_change": True,
                    "is_active": True,
                },
            )
            if user_created:
                user.username = spec["username"]
                user.first_name = spec["first_name"]
                user.last_name = spec["last_name"]
                user.role = spec["role"]
                if not default_pin:
                    user.set_unusable_password()
                else:
                    user.set_password(default_pin)
                user.save()

            Employee.objects.get_or_create(
                user=user,
                defaults={
                    "department": spec["department"],
                    "title": spec["title"],
                    "hire_date": timezone.localdate(),
                },
            )

        if not Settings.objects.exists():
            Settings.objects.create(**{
                "business_name": "O Capitão",
                "legal_name": "O Capitão, Lda",
                "city": "Maputo",
                "country": "Moçambique",
                "currency_code": "MZN",
                "currency_symbol": "MT",
                "timezone": "Africa/Maputo",
                "tax_rate": "16.00",
                "appointment_slot_minutes": 30,
                "receipt_header": "Barbershop, Bar e Carwash",
                "receipt_footer": "Obrigado pela preferência.",
                "business_hours": "Segunda a Domingo, 08:00 - 22:00",
                "ssh_tunnel_command": "ssh -L 5523:127.0.0.1:3306 salacsth@premium342.web-hosting.com -p 21098 -N",
                "sync_interval_seconds": 300,
                "auto_sync_enabled": True,
                "enable_barbershop_module": True,
                "enable_pos_module": True,
                "enable_reports_module": True,
                "enable_low_stock_alerts": True,
                "allow_negative_stock": False,
                "require_pin_on_sale": True,
            })

        if Service.objects.exists() or Product.objects.exists():
            # O catálogo já pertence ao negócio; renomear um serviço não deve fazê-lo reaparecer.
            ensure_vip_card()
            self.stdout.write(self.style.SUCCESS("Seeds iniciais verificadas; catálogo existente preservado."))
            return

        bebidas, _ = ProductCategory.objects.get_or_create(name="Bebidas", department="bar", parent=None)
        snacks, _ = ProductCategory.objects.get_or_create(name="Snacks", department="bar", parent=None)
        barbeiro_root, _ = ProductCategory.objects.get_or_create(name="Barbershop", department="barbershop", parent=None)
        lavagem_root, _ = ProductCategory.objects.get_or_create(name="Carwash", department="carwash", parent=None)
        laminas, _ = ProductCategory.objects.get_or_create(
            name="Lâminas e descartáveis",
            department="barbershop",
            parent=barbeiro_root,
        )
        cosmeticos, _ = ProductCategory.objects.get_or_create(
            name="Cosméticos de barbearia",
            department="barbershop",
            parent=barbeiro_root,
        )
        detergentes, _ = ProductCategory.objects.get_or_create(
            name="Detergentes e químicos",
            department="carwash",
            parent=lavagem_root,
        )
        acessorios_wash, _ = ProductCategory.objects.get_or_create(
            name="Acessórios de lavagem",
            department="carwash",
            parent=lavagem_root,
        )

        product_specs = [
            (bebidas, "bar", "resale", "bottle", "Água 500ml", "BAR-001", "75.00", "55.00", 24, 6, 12),
            (bebidas, "bar", "resale", "bottle", "Refrigerante", "BAR-002", "120.00", "85.00", 18, 6, 12),
            (snacks, "bar", "resale", "pack", "Batata frita", "BAR-003", "95.00", "60.00", 10, 4, 8),
            (laminas, "barbershop", "consumable", "unit", "Lâmina descartável", "BARB-001", "0.00", "25.00", 40, 12, 24),
            (cosmeticos, "barbershop", "consumable", "unit", "Gel de barbear", "BARB-002", "0.00", "320.00", 8, 3, 6),
            (detergentes, "carwash", "consumable", "liter", "Shampoo auto", "CW-001", "0.00", "480.00", 14, 5, 10),
            (acessorios_wash, "carwash", "consumable", "unit", "Pano microfibra", "CW-002", "0.00", "150.00", 16, 6, 12),
        ]
        for category, department, item_type, unit, name, sku, sale_price, cost_price, stock_quantity, low_stock, reorder in product_specs:
            Product.objects.get_or_create(
                sku=sku,
                defaults={
                    "category": category,
                    "department": department,
                    "item_type": item_type,
                    "name": name,
                    "unit": unit,
                    "sale_price": sale_price,
                    "cost_price": cost_price,
                    "stock_quantity": stock_quantity,
                    "low_stock_threshold": low_stock,
                    "reorder_quantity": reorder,
                    "image_url": "/branding/placeholders/product-default.svg",
                },
            )

        apply_official_menu()
        add_bar_drinks()
        ensure_vip_card()

        lavagem_root_service, _ = ServiceCategory.objects.get_or_create(name="Lavagens", department="carwash", parent=None)
        detalhamento_root, _ = ServiceCategory.objects.get_or_create(name="Detalhamento", department="carwash", parent=None)

        lavagem_simples, _ = ServiceCategory.objects.get_or_create(
            name="Lavagem simples",
            department="carwash",
            parent=lavagem_root_service,
        )
        lavagem_premium, _ = ServiceCategory.objects.get_or_create(
            name="Lavagem premium",
            department="carwash",
            parent=lavagem_root_service,
        )
        detalhamento_interior, _ = ServiceCategory.objects.get_or_create(
            name="Interior",
            department="carwash",
            parent=detalhamento_root,
        )

        service_specs = [
            ("carwash", "Lavagens", "Lavagem simples", lavagem_simples, "Lavagem simples", 40, "450.00"),
            ("carwash", "Lavagens", "Lavagem premium", lavagem_premium, "Lavagem completa", 60, "750.00"),
            ("carwash", "Detalhamento", "Interior", detalhamento_interior, "Aspiração interior", 25, "300.00"),
        ]
        for department, category, subcategory, category_ref, name, duration, price in service_specs:
            Service.objects.get_or_create(
                name=name,
                department=department,
                defaults={
                    "category": category,
                    "subcategory": subcategory,
                    "category_ref": category_ref,
                    "duration_minutes": duration,
                    "price": price,
                    "active": True,
                },
            )

        if created:
            self.stdout.write(self.style.SUCCESS("Utilizador admin criado com o PIN inicial definido no ambiente."))
        self.stdout.write(self.style.SUCCESS("Seeds iniciais carregadas com sucesso."))
