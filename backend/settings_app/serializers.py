from rest_framework import serializers

from config.common.serializers import SyncableModelSerializer

from .models import Settings


class SettingsSerializer(SyncableModelSerializer):
    class Meta:
        model = Settings
        fields = [
            "id",
            "remote_id",
            "sync_status",
            "deleted_at",
            "created_at",
            "updated_at",
            "business_name",
            "legal_name",
            "nuit",
            "address",
            "city",
            "country",
            "phone",
            "email",
            "currency_code",
            "currency_symbol",
            "timezone",
            "tax_rate",
            "appointment_slot_minutes",
            "receipt_header",
            "receipt_footer",
            "printer_name",
            "business_hours",
            "opening_time",
            "closing_time",
            "closed_weekdays",
            "backup_folder",
            "ssh_tunnel_command",
            "sync_interval_seconds",
            "auto_sync_enabled",
            "enable_barbershop_module",
            "enable_bar_module",
            "enable_carwash_module",
            "enable_pos_module",
            "enable_reports_module",
            "allow_walk_in",
            "enable_low_stock_alerts",
            "allow_negative_stock",
            "require_pin_on_sale",
            "default_markup_percent",
            "default_commission_percent",
            "dark_mode",
        ]

    def validate_closed_weekdays(self, value):
        if not isinstance(value, list) or any(type(day) is not int or not 0 <= day <= 6 for day in value):
            raise serializers.ValidationError("Dias de fecho inválidos.")
        if len(set(value)) == 7:
            raise serializers.ValidationError("A casa tem de abrir pelo menos um dia por semana.")
        return sorted(set(value))

    def validate_appointment_slot_minutes(self, value):
        if not 5 <= value <= 240:
            raise serializers.ValidationError("O intervalo da agenda deve ficar entre 5 e 240 minutos.")
        return value
