from django.conf import settings
from django.db import models


class WebsiteLink(models.Model):
    """Ligação deste computador ao site. Existe no máximo uma; a chave fica no cofre do Windows."""

    base_url = models.URLField()
    enabled = models.BooleanField(default=True)
    sales_cursor = models.DateTimeField(null=True, blank=True)
    full_sales_on = models.DateField(null=True, blank=True)
    last_success_at = models.DateTimeField(null=True, blank=True)
    last_error = models.TextField(blank=True)

    def __str__(self) -> str:
        return self.base_url


class WebsitePassword(models.Model):
    """Password só para o site. Os administradores não entram no site com o PIN."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="website_password")
    password = models.CharField(max_length=128)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return str(self.user)
