from django.core.management.base import BaseCommand

from barbershop.menu import apply_official_menu


class Command(BaseCommand):
    help = "Aplica o menu oficial da barbearia: cria/atualiza preços e desativa serviços fora do menu."

    def handle(self, *args, **options):
        result = apply_official_menu()
        self.stdout.write(self.style.SUCCESS(
            f"Menu aplicado: {result['created']} criados, {result['updated']} atualizados, {result['deactivated']} desativados."
        ))
