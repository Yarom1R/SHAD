import typing as tp
from decimal import Decimal
from sqlalchemy import select
from .models.base import Session
from .models import User, Expense, Trip, Debt, Event, Summary
from .exceptions import SplitViseException

MoneyType = Decimal

def create_user(username: str, *, session: Session) -> User:

    existing = session.execute(select(User).where(User.username == username)).scalar()
    if existing:
        raise SplitViseException("username already taken")

    user = User(username=username)
    session.add(user)
    session.commit()
    return user

def create_trip(creator_id: int, title: str, description: str, *, session: Session) -> Trip:
    if not title:
        raise SplitViseException("Title of a trip should not be empty")

    creator = session.get(User, creator_id)
    if not creator:
        raise SplitViseException("User not found by id")

    trip = Trip(title=title, description=description)
    trip.users.append(creator)
    session.add(trip)
    session.commit()
    return trip

def add_user_to_trip(guest_id: int, trip_id: int, *, session: Session) -> None:
    trip = session.get(Trip, trip_id)
    if not trip:
        raise SplitViseException("Trip not found by id")

    user = session.get(User, guest_id)
    if not user:
        raise SplitViseException("User not found by id")

    if user in trip.users:
        raise SplitViseException("User already in trip")

    trip.users.append(user)
    session.commit()

def get_trip_users(trip_id: int, *, session: Session) -> list[User]:
    trip = session.get(Trip, trip_id)
    if not trip:
        raise SplitViseException("Trip not found by id")
    return list(trip.users)

def create_event(trip_id: int, people_debt: tp.Mapping[int, MoneyType],
                 people_payment: tp.Mapping[int, MoneyType], title: str, *, session: Session) -> Event:
    trip = session.get(Trip, trip_id)
    if not trip:
        raise SplitViseException("Trip not found by id")

    trip_user_ids = {u.user_id for u in trip.users}


    if sum(people_debt.values()) != sum(people_payment.values()):
        raise SplitViseException("Sum of debts and sum of payments are not equal")


    for uid in people_debt:
        if uid not in trip_user_ids:
            raise SplitViseException("Can not create debt for user not in trip")
    for uid in people_payment:
        if uid not in trip_user_ids:
            raise SplitViseException("Can not create payment for user not in trip")

    event = Event(trip_id=trip_id, title=title)
    session.add(event)
    session.flush()

    for uid, val in people_debt.items():
        session.add(Debt(event_id=event.event_id, debtor_id=uid, value=val))

    for uid, val in people_payment.items():
        session.add(Expense(event_id=event.event_id, payer_id=uid, value=val))

    session.commit()
    return event

def make_summary(
        trip_id: int,
        *,
        session: Session
) -> None:
    trip = session.get(Trip, trip_id)
    if not trip:
        raise SplitViseException("Trip not found by id")


    balances: tp.Dict[int, Decimal] = {u.user_id: Decimal(0) for u in trip.users}


    unsettled_events = session.execute(
        select(Event).where(Event.trip_id == trip_id, Event.settled_up is False)
    ).scalars().all()

    if not unsettled_events:
        return

    for event in unsettled_events:
        for exp in event.expenses:
            balances[exp.payer_id] += Decimal(str(exp.value))
        for dbt in event.debts:
            balances[dbt.debtor_id] -= Decimal(str(dbt.value))
        event.settled_up = True



    debtors = [[u_id, bal] for u_id, bal in balances.items() if bal < 0]
    creditors = [[u_id, bal] for u_id, bal in balances.items() if bal > 0]

    d_ptr = 0
    c_ptr = 0

    while d_ptr < len(debtors) and c_ptr < len(creditors):
        d_id, d_bal = debtors[d_ptr]
        c_id, c_bal = creditors[c_ptr]

        amount = min(-d_bal, c_bal)

        if amount > 0:



            summary = Summary(
                trip_id=trip_id,
                user_from_id=c_id,
                user_to_id=d_id,
                value=amount
            )
            session.add(summary)

            debtors[d_ptr][1] += amount
            creditors[c_ptr][1] -= amount

        if debtors[d_ptr][1] == 0:
            d_ptr += 1
        if creditors[c_ptr][1] == 0:
            c_ptr += 1

    session.commit()

    session.commit()
