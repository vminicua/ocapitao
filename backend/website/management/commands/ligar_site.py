from getpass import getpass

from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand, CommandError
from django.db.models import Q

from accounts.models import User
from website.models import WebsiteLink, WebsitePassword
from website.services import WebsiteError, create_key, synchronise, valid_base_url

DEFAULT_URL = "https://ocapitao.digitalhorizon.co.mz"
MIN_LENGTH = 12


class Command(BaseCommand):
    help = "Liga este computador ao site O Capitão."

    def add_arguments(self, parser):
        parser.add_argument("--endereco", help="Endereço do site.")
        parser.add_argument("--password", action="store_true", help="Só define a password de um administrador.")
        parser.add_argument("--agora", action="store_true", help="Sincroniza já, uma vez.")
        parser.add_argument("--reenviar", action="store_true", help="Volta a enviar todas as vendas.")
        parser.add_argument("--desligar", action="store_true", help="Deixa de trocar dados com o site.")

    def handle(self, *args, **options):
        if options["desligar"]:
            WebsiteLink.objects.update(enabled=False)
            self.stdout.write("A ligação ao site está desligada.")
        elif options["password"]:
            self._set_password()
        elif options["agora"] or options["reenviar"]:
            if options["reenviar"]:
                WebsiteLink.objects.update(sales_cursor=None)
            self._sync()
        else:
            self._connect(options["endereco"])

    def _connect(self, address):
        address = address or input(f"Endereço do site [{DEFAULT_URL}]: ").strip() or DEFAULT_URL
        try:
            url = valid_base_url(address)
        except WebsiteError as exc:
            raise CommandError(str(exc)) from exc
        code = create_key(url)
        WebsiteLink.objects.all().delete()
        WebsiteLink.objects.create(base_url=url)
        self.stdout.write(
            "\nEntre no WordPress, abra o menu O Capitão, cole este código em "
            f"\"Computador da loja\" e guarde:\n\n  {code}\n"
        )
        input("Depois de guardar no site, carregue em Enter aqui. ")
        self._sync()
        if not WebsitePassword.objects.exists():
            self.stdout.write("\nFalta a password com que o administrador entra no site.")
            self._set_password()
            self._sync()

    def _set_password(self):
        login = input("Utilizador do administrador (nome, email ou utilizador): ").strip()
        users = User.objects.filter(is_active=True).filter(Q(is_superuser=True) | Q(role__code="admin")).filter(
            Q(username__iexact=login) | Q(email__iexact=login) | Q(first_name__iexact=login)
        )
        if not login or users.count() != 1:
            raise CommandError("Não encontrei um administrador com esse nome.")
        password = getpass("Password nova para o site (não aparece enquanto escreve): ")
        if len(password) < MIN_LENGTH or password.isdigit():
            raise CommandError(f"Use pelo menos {MIN_LENGTH} caracteres e não só números.")
        if password != getpass("Repita a password: "):
            raise CommandError("As duas não são iguais.")
        WebsitePassword.objects.update_or_create(user=users.get(), defaults={"password": make_password(password)})
        self.stdout.write("Password do site guardada.")

    def _sync(self):
        link = WebsiteLink.objects.filter(enabled=True).first()
        if link is None:
            raise CommandError("Este computador ainda não está ligado ao site.")
        try:
            result = synchronise(link)
        except WebsiteError as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(
            f"Ligação a funcionar. Marcações recebidas: {result['marcacoes']}. Vendas enviadas: {result['vendas']}."
        )
