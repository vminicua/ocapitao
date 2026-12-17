from django.core.management.base import BaseCommand

from bar.drinks import add_bar_drinks


class Command(BaseCommand):
    help = "Acrescenta ao bar as cervejas e os sumos em falta. Não altera produtos existentes."

    def handle(self, *args, **options):
        self.stdout.write(self.style.SUCCESS(f"Bebidas acrescentadas: {add_bar_drinks()}."))
