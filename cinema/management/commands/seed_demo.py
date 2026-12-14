from datetime import timedelta
import json

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from cinema.models import Film, Hall, Screening


class Command(BaseCommand):
    help = "Добавить учебные фильмы, залы, сеансы и две учётные записи."

    @transaction.atomic
    def handle(self, *args, **options):
        users = get_user_model().objects
        cashiers, _ = Group.objects.get_or_create(name="Кассиры")
        if not users.filter(username="admin").exists():
            users.create_superuser("admin", password="AdminDemo2026!")
        if not users.filter(username="cashier").exists():
            cashier = users.create_user("cashier", password="CashierDemo2026!")
            cashier.groups.add(cashiers)

        data = json.loads((settings.BASE_DIR / "demo.json").read_text(encoding="utf-8"))
        films = [Film.objects.get_or_create(title=f["title"], defaults=f)[0] for f in data["films"]]
        halls = [Hall.objects.get_or_create(name=h["name"], defaults=h)[0] for h in data["halls"]]

        now = timezone.localtime()
        today = now.replace(hour=0, minute=0, second=0, microsecond=0)
        for day in range(7):
            date = today + timedelta(days=day)
            if Screening.objects.filter(starts_at__gte=date, starts_at__lt=date + timedelta(days=1)).exists():
                continue
            for item in data["shows"]:
                starts_at = date + timedelta(hours=17 + item["hours"])
                if item["day"] != day % 2 or starts_at <= now:
                    continue
                screening = Screening(
                    film=films[item["film"]],
                    hall=halls[item["hall"]],
                    starts_at=starts_at,
                    price=item["price"],
                )
                try:
                    screening.full_clean()
                except ValidationError as error:
                    self.stderr.write(str(error))
                    continue
                screening.save()

        self.stdout.write(self.style.SUCCESS("Демоданные готовы."))
