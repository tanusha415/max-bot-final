from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Text
from sqlalchemy.orm import relationship
from datetime import datetime
from src.db.database import Base


class User(Base):
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String(100), unique=True, nullable=False, index=True)  # Telegram ID
    username = Column(String(100), nullable=True)
    first_name = Column(String(200), nullable=False)
    last_name = Column(String(200), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    last_activity = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Связь с сообщениями
    messages = relationship("Message", back_populates="user")


class Group(Base):
    __tablename__ = "groups"
    
    id = Column(Integer, primary_key=True, index=True)
    group_id = Column(Integer, unique=True, nullable=False, index=True)
    name = Column(String(50), unique=True, nullable=False, index=True)
    faculty = Column(String(50))
    course = Column(Integer)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    schedules = relationship("Schedule", back_populates="group")


class Schedule(Base):
    __tablename__ = "schedules"
    
    id = Column(Integer, primary_key=True, index=True)
    group_id = Column(Integer, ForeignKey("groups.group_id"), nullable=False, index=True)
    date = Column(DateTime, nullable=False)
    time_start = Column(String(10))
    time_end = Column(String(10))
    lesson_type = Column(String(50))
    discipline = Column(String(100))
    teacher = Column(String(100))
    auditorium = Column(String(50))
    subgroup = Column(String(10))
    
    group = relationship("Group", back_populates="schedules")


class Message(Base):
    __tablename__ = "messages"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String(100), ForeignKey("users.user_id"), nullable=False, index=True)
    user_name = Column(String(200))
    query = Column(Text, nullable=False)
    response = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Связь с пользователем
    user = relationship("User", back_populates="messages")