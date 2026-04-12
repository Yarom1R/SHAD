from sqlalchemy import Column, Integer, ForeignKey, Numeric
from sqlalchemy.orm import relationship
from .base import Base

class Expense(Base):
    __tablename__ = 'expenses'
    expense_id = Column(Integer, primary_key=True)
    event_id = Column(Integer, ForeignKey('events.event_id'))
    payer_id = Column(Integer, ForeignKey('users.user_id'))
    value = Column(Numeric)

    event = relationship('Event', back_populates='expenses')
