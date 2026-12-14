from datetime import date

from django.contrib.auth import login, logout
from django.contrib.auth.forms import AuthenticationForm
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import HttpResponseRedirect
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import formats, timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST

from .models import Screening, Ticket, TicketBatchMember


def staff_role(user):
    if user.is_authenticated and user.is_active:
        if user.is_staff and user.is_superuser:
            return "admin"
        if user.groups.filter(name="Кассиры").exists():
            return "cashier"
    return ""


def render_page(request, template, title, *, status=200, **context):
    return render(
        request, template, {"title": title, "role": staff_role(request.user), **context}, status=status
    )


def screenings():
    return Screening.objects.select_related("film", "hall")


def showtime(screening):
    return timezone.localtime(screening.starts_at)


def home(request):
    try:
        selected = date.fromisoformat(request.GET.get("date", "")).isoformat()
    except ValueError:
        selected = ""

    dates = {}
    cards = {}
    for show in screenings().filter(starts_at__gt=timezone.now()):
        local = showtime(show)
        iso = local.date().isoformat()
        dates[iso] = formats.date_format(local, "j E")
        if selected and iso != selected:
            continue
        card = cards.setdefault(show.film_id, {"film": show.film, "shows": []})
        card["shows"].append(show)
    return render_page(
        request, "home.html", "Афиша", dates=dates, selected=selected, films=cards.values()
    )


def render_seats(request, show, *, status=200, error="", selected=()):
    selected = set(selected)
    occupied = set(show.tickets.values_list("seat", flat=True))
    rows = []
    for row in range(1, show.hall.rows + 1):
        cells = []
        for column in range(1, show.hall.columns + 1):
            seat_id = (row - 1) * show.hall.columns + column
            cells.append({
                "id": seat_id,
                "number": column,
                "taken": seat_id in occupied,
                "selected": seat_id in selected,
            })
        rows.append({"number": row, "seats": cells})
    started = show.starts_at <= timezone.now()
    selling = staff_role(request.user) == "cashier" and not started
    return render_page(
        request, "seats.html", show.film.title, status=status, show=show, rows=rows,
        free=show.hall.capacity - len(occupied), started=started, selling=selling, error=error,
    )


@never_cache
def seats(request, pk):
    return render_seats(request, get_object_or_404(screenings(), pk=pk))


@require_POST
@never_cache
def sell(request, pk):
    if staff_role(request.user) != "cashier":
        raise PermissionDenied

    try:
        selected = sorted(int(value) for value in request.POST.getlist("seat"))
    except ValueError:
        selected = [0]

    with transaction.atomic():
        show = get_object_or_404(screenings(), pk=pk)
        if show.starts_at <= timezone.now():
            error = "Сеанс уже начался. Выберите другой сеанс."
        elif not selected:
            error = "Выберите места на схеме зала."
        elif selected[0] < 1 or selected[-1] > show.hall.capacity or len(set(selected)) != len(selected):
            error = "Проверьте выбранные места на схеме зала."
        elif show.tickets.filter(seat__in=selected).exists():
            error = "Одно из выбранных мест уже продано. Проверьте схему зала."
        else:
            Ticket.objects.bulk_create([
                Ticket(screening=show, seat=seat, price=show.price, cashier=request.user)
                for seat in selected
            ])
            ticket_ids = list(show.tickets.filter(seat__in=selected).order_by("seat").values_list("pk", flat=True))
            first, *members = ticket_ids
            if members:
                TicketBatchMember.objects.bulk_create([
                    TicketBatchMember(ticket_id=pk, first_ticket_id=first) for pk in members
                ])
                return redirect("batch_receipt", pk=first)
            return redirect("receipt", pk=first)

    return render_seats(request, show, status=409, error=error, selected=selected)


@never_cache
def receipt(request, pk, batch=False):
    if staff_role(request.user) != "cashier":
        raise PermissionDenied
    tickets = Ticket.objects.filter(cashier=request.user).select_related("screening__film", "screening__hall")
    first = get_object_or_404(tickets, pk=pk)
    issued = [first]
    if batch:
        member_ids = first.batch_members.values_list("ticket_id", flat=True)
        issued.extend(tickets.filter(pk__in=member_ids, screening_id=first.screening_id).order_by("seat"))
    title = "Билеты" if len(issued) > 1 else "Билет"
    return render_page(request, "ticket.html", title, tickets=issued, show=first.screening)


@require_http_methods(["GET", "POST"])
@never_cache
def staff_login(request):
    role = staff_role(request.user)
    if role:
        return staff_destination(role)

    form = AuthenticationForm(request, data=request.POST if request.method == "POST" else None)
    if request.method == "POST":
        if form.is_valid():
            user = form.get_user()
            role = staff_role(user)
            if role:
                login(request, user)
                return staff_destination(role)
        return render_page(
            request, "login.html", "Вход", status=401, error="Проверьте логин и пароль."
        )
    return render_page(request, "login.html", "Вход")


def staff_destination(role):
    if role == "admin":
        return redirect("admin:index")
    return HttpResponseRedirect(reverse("home") + "#schedule")


@require_POST
def staff_logout(request):
    logout(request)
    return redirect("home")
