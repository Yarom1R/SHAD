import datetime
from sqlalchemy import Integer, Column, ForeignKey, DateTime, Boolean, String
from sqlalchemy.orm import relationship
from .base import Base

class Event(Base):
    __tablename__ = 'events'
    event_id = Column(Integer, primary_key=True)
    trip_id = Column(Integer, ForeignKey('trips.trip_id'))
    title = Column(String)
    happened_datetime = Column(DateTime, default=datetime.datetime.utcnow)
    settled_up = Column(Boolean, default=False)

    trip = relationship('Trip', back_populates='events')
    expenses = relationship('Expense', back_populates='event')
    debts = relationship('Debt', back_populates='event')
