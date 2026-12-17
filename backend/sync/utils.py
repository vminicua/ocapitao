from datetime import date, datetime, time, timezone
from decimal import Decimal
from uuid import UUID

from django.db import models
from django.utils import timezone as django_timezone


def to_primitive(value):
    if isinstance(value, datetime) and value.tzinfo is not None:
        return value.astimezone(timezone.utc).isoformat()
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, UUID):
        return str(value)
    return value


def normalize_value(field, value):
    """Reduz o valor à forma que teria depois de lido da base de dados."""
    if value is None or isinstance(field, models.JSONField):
        return value
    value = field.to_python(value)
    if isinstance(field, models.DecimalField):
        return value.quantize(Decimal(1).scaleb(-field.decimal_places))
    if isinstance(field, models.DateTimeField) and django_timezone.is_naive(value):
        return django_timezone.make_aware(value)
    return value


def serialize_instance(instance) -> dict:
    data: dict[str, object] = {}
    for field in instance._meta.get_fields():
        if field.auto_created and not field.concrete:
            continue
        if field.many_to_many and not field.auto_created:
            manager = getattr(instance, field.name)
            data[field.name] = [to_primitive(pk) for pk in manager.values_list("pk", flat=True)]
            continue
        if not getattr(field, "concrete", False):
            continue

        value = getattr(instance, field.name)
        if getattr(field, "is_relation", False):
            data[field.name] = to_primitive(value.pk) if value else None
            if value is not None and value._meta.label == "accounts.User":
                # Os utilizadores têm ids locais; o email identifica-os nas duas bases.
                data[f"{field.name}__email"] = value.email
        else:
            data[field.name] = to_primitive(normalize_value(field, value))
    if instance._meta.label == "accounts.Employee":
        # Permite criar a conta na outra base, sem PIN, se ainda não existir.
        user = instance.user
        data["user__profile"] = {
            "username": user.username, "first_name": user.first_name, "last_name": user.last_name,
            "phone": user.phone, "is_active": user.is_active, "role_code": user.role.code if user.role_id else None,
        }
    return data
