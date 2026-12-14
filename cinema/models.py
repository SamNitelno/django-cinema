from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone


class Film(models.Model):
    title = models.CharField("название", max_length=140, unique=True)
    genre = models.CharField("жанр", max_length=80)
    description = models.TextField("описание", max_length=2000)
    duration = models.PositiveSmallIntegerField(
        "длительность, мин", validators=[MinValueValidator(1), MaxValueValidator(600)]
    )
    age = models.PositiveSmallIntegerField(
        "возрастное ограничение",
        choices=[(value, f"{value}+") for value in (0, 6, 12, 16, 18)],
    )
    art = models.CharField(
        "кадр",
        max_length=15,
        choices=[("orbit", "Орбита"), ("lighthouse", "Маяк"), ("summer", "Лето")],
        blank=True,
    )

    class Meta:
        ordering = ["title"]
        verbose_name = "фильм"
        verbose_name_plural = "фильмы"

    @property
    def image(self):
        return f"{self.art or 'hero'}.webp"

    def __str__(self):
        return self.title

    def clean(self):
        super().clean()
        if self.pk and self.screenings.exists():
            old = Film.objects.get(pk=self.pk)
            if self.duration != old.duration:
                raise ValidationError({"duration": "У фильма уже есть сеансы. Длительность закреплена."})


class Hall(models.Model):
    name = models.CharField("название", max_length=80, unique=True)
    rows = models.PositiveSmallIntegerField(
        "ряды", validators=[MinValueValidator(1), MaxValueValidator(30)]
    )
    columns = models.PositiveSmallIntegerField(
        "мест в ряду", validators=[MinValueValidator(1), MaxValueValidator(30)]
    )

    class Meta:
        ordering = ["name"]
        verbose_name = "зал"
        verbose_name_plural = "залы"

    @property
    def capacity(self):
        return self.rows * self.columns

    def __str__(self):
        return self.name

    def clean(self):
        super().clean()
        if self.pk and self.screenings.exists():
            old = Hall.objects.get(pk=self.pk)
            if (self.rows, self.columns) != (old.rows, old.columns):
                raise ValidationError("У зала уже есть сеансы. Схема мест закреплена.")


class Screening(models.Model):
    film = models.ForeignKey(
        Film, models.PROTECT, related_name="screenings", verbose_name="фильм"
    )
    hall = models.ForeignKey(
        Hall, models.PROTECT, related_name="screenings", verbose_name="зал"
    )
    starts_at = models.DateTimeField("начало", db_index=True)
    ends_at = models.DateTimeField("окончание", editable=False)
    price = models.PositiveIntegerField(
        "цена, ₽", validators=[MinValueValidator(1), MaxValueValidator(100000)]
    )

    class Meta:
        ordering = ["starts_at", "pk"]
        verbose_name = "сеанс"
        verbose_name_plural = "сеансы"
        indexes = [models.Index(fields=["hall", "starts_at"])]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(ends_at__gt=models.F("starts_at")),
                name="screening_ends_after_start",
            )
        ]

    def __str__(self):
        start = timezone.localtime(self.starts_at).strftime("%d.%m.%Y %H:%M")
        return f"{self.film} · {self.hall} · {start}"

    def clean(self):
        super().clean()
        if not (self.starts_at and self.film_id and self.hall_id):
            return
        now = timezone.now()
        if self.pk:
            original = Screening.objects.get(pk=self.pk)
            if original.starts_at <= now or self.tickets.exists():
                raise ValidationError("Редактировать можно будущий сеанс без проданных билетов.")
        if self.starts_at <= now:
            raise ValidationError({"starts_at": "Укажите будущее время сеанса."})

        end = self.starts_at + timedelta(minutes=self.film.duration)
        conflict = Screening.objects.filter(
            hall_id=self.hall_id, starts_at__lt=end, ends_at__gt=self.starts_at
        ).exclude(pk=self.pk)
        if conflict.exists():
            raise ValidationError("Зал уже занят в это время.")

    def save(self, *args, **kwargs):
        self.ends_at = self.starts_at + timedelta(minutes=self.film.duration)
        super().save(*args, **kwargs)


class Ticket(models.Model):
    screening = models.ForeignKey(
        Screening, models.PROTECT, related_name="tickets", verbose_name="сеанс"
    )
    seat = models.PositiveSmallIntegerField("индекс места")
    price = models.PositiveIntegerField("цена, ₽")
    cashier = models.ForeignKey(settings.AUTH_USER_MODEL, models.PROTECT, verbose_name="кассир")
    sold_at = models.DateTimeField("время продажи", auto_now_add=True)

    class Meta:
        verbose_name = "билет"
        verbose_name_plural = "билеты"
        constraints = [
            models.UniqueConstraint(fields=["screening", "seat"], name="unique_screening_seat"),
            models.CheckConstraint(condition=models.Q(seat__gt=0), name="ticket_seat_positive"),
        ]

    @property
    def position(self):
        row, column = divmod(self.seat - 1, self.screening.hall.columns)
        return row + 1, column + 1


class TicketBatchMember(models.Model):
    ticket = models.OneToOneField(Ticket, models.PROTECT, primary_key=True)
    first_ticket = models.ForeignKey(Ticket, models.PROTECT, related_name="batch_members")

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(ticket_id=models.F("first_ticket_id")),
                name="ticket_batch_member_is_not_first",
            )
        ]
