from sqlalchemy.orm import Session
from src.db import models
from datetime import datetime

# РАБОТА С ПОЛЬЗОВАТЕЛЯМИ

def get_or_create_user(
    db: Session, 
    user_id: str, 
    username: str = None, 
    first_name: str = None, 
    last_name: str = None
):
    user = db.query(models.User).filter(models.User.user_id == user_id).first()
    
    if not user:
        user = models.User(
            user_id=user_id,
            username=username,
            first_name=first_name or "Unknown",
            last_name=last_name
        )
        db.add(user)
        db.commit()
    else:
        updated = False
        if username and user.username != username:
            user.username = username
            updated = True
        if first_name and user.first_name != first_name:
            user.first_name = first_name
            updated = True
        if last_name and user.last_name != last_name:
            user.last_name = last_name
            updated = True
        if updated:
            user.last_activity = datetime.utcnow()
            db.commit()
    
    return user


def get_user_by_id(db: Session, user_id: str):
    return db.query(models.User).filter(models.User.user_id == user_id).first()


def get_user_stats(db: Session, user_id: str):
    user = get_user_by_id(db, user_id)
    if not user:
        return None
    
    messages_count = db.query(models.Message).filter(
        models.Message.user_id == user_id
    ).count()
    
    return {
        'user_id': user.user_id,
        'username': user.username,
        'first_name': user.first_name,
        'last_name': user.last_name,
        'created_at': user.created_at,
        'last_activity': user.last_activity,
        'messages_count': messages_count
    }


def get_all_users(db: Session, limit: int = 100):
    return db.query(models.User).order_by(
        models.User.last_activity.desc()
    ).limit(limit).all()


def get_active_users(db: Session, days: int = 7):
    from datetime import timedelta
    cutoff = datetime.utcnow() - timedelta(days=days)
    return db.query(models.User).filter(
        models.User.last_activity >= cutoff
    ).order_by(models.User.last_activity.desc()).all()


#РАБОТА С СООБЩЕНИЯМИ

def save_message(db: Session, user_id: str, user_name: str, query: str, response: str):
    get_or_create_user(db, user_id, first_name=user_name)
    
    message = models.Message(
        user_id=user_id,
        user_name=user_name,
        query=query,
        response=response
    )
    db.add(message)
    db.commit()
    return message


def get_user_messages(db: Session, user_id: str, limit: int = 50):
    return db.query(models.Message).filter(
        models.Message.user_id == user_id
    ).order_by(models.Message.created_at.desc()).limit(limit).all()


def get_all_messages(db: Session, limit: int = 100):
    return db.query(models.Message).order_by(
        models.Message.created_at.desc()
    ).limit(limit).all()


def get_messages_stats(db: Session):
    total = db.query(models.Message).count()
    today = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    today_count = db.query(models.Message).filter(
        models.Message.created_at >= today
    ).count()
    return {
        'total': total,
        'today': today_count
    }


# РАБОТА С ГРУППАМИ

def create_group(db: Session, group_id: int, name: str, faculty: str = None, course: int = None):
    existing = db.query(models.Group).filter(
        models.Group.group_id == group_id
    ).first()
    
    if existing:
        existing.name = name
        existing.faculty = faculty
        existing.course = course
        existing.updated_at = datetime.utcnow()
        db.commit()
        return existing
    else:
        group = models.Group(
            group_id=group_id,
            name=name,
            faculty=faculty,
            course=course
        )
        db.add(group)
        db.commit()
        return group


def get_all_groups(db: Session):
    return db.query(models.Group).order_by(models.Group.name).all()


def get_group_by_id(db: Session, group_id: int):
    return db.query(models.Group).filter(
        models.Group.group_id == group_id
    ).first()


def get_group_by_name(db: Session, name: str):
    return db.query(models.Group).filter(
        models.Group.name.ilike(f"%{name}%")
    ).first()


def count_groups(db: Session) -> int:
    return db.query(models.Group).count()


def clear_groups(db: Session):
    db.query(models.Group).delete()
    db.commit()


def delete_group(db: Session, group_id: int):
    group = get_group_by_id(db, group_id)
    if group:
        db.delete(group)
        db.commit()
    return group


# РАБОТА С РАСПИСАНИЕМ

def create_schedule(
    db: Session, 
    group_id: int, 
    date, 
    time_start: str, 
    time_end: str,
    lesson_type: str, 
    discipline: str, 
    teacher: str = None, 
    auditorium: str = None, 
    subgroup: str = None
):
    schedule = models.Schedule(
        group_id=group_id,
        date=date,
        time_start=time_start,
        time_end=time_end,
        lesson_type=lesson_type,
        discipline=discipline,
        teacher=teacher,
        auditorium=auditorium,
        subgroup=subgroup
    )
    db.add(schedule)
    db.commit()
    return schedule


def get_schedule_by_group(db: Session, group_id: int, limit: int = 500):
    from sqlalchemy import desc
    return db.query(models.Schedule).filter(
        models.Schedule.group_id == group_id
    ).order_by(desc(models.Schedule.date)).limit(limit).all()


def get_schedule_by_date(db: Session, date, group_id: int = None):
    query = db.query(models.Schedule).filter(
        models.Schedule.date == date
    )
    if group_id:
        query = query.filter(models.Schedule.group_id == group_id)
    return query.all()


def delete_schedule_by_group(db: Session, group_id: int):
    db.query(models.Schedule).filter(
        models.Schedule.group_id == group_id
    ).delete()
    db.commit()


def clear_schedule(db: Session):
    db.query(models.Schedule).delete()
    db.commit()