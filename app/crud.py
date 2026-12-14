from sqlalchemy import case, func, or_
from sqlalchemy.orm import Session

from app import models, schemas


def list_tasks(db: Session, owner_id: int, search=None, priority=None, category=None, done=None, sort="default"):
    task = models.Task
    query = db.query(task).filter(task.owner_id == owner_id)
    if search:
        # Escape LIKE metacharacters so search matches literal text.
        value = search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        pattern = f"%{value}%"
        query = query.filter(or_(task.title.ilike(pattern, escape="\\"), task.category.ilike(pattern, escape="\\")))
    if priority:
        query = query.filter(task.priority == priority)
    if category:
        query = query.filter(func.lower(task.category) == category.lower())
    if done is not None:
        query = query.filter(task.done == done)
    orders = {
        "default": (task.done.asc(), task.id.desc()),
        "newest": (task.id.desc(),),
        "deadline": (task.due_date.is_(None), task.due_date.asc(), task.id.desc()),
        "priority": (case({"High": 0, "Medium": 1, "Low": 2}, value=task.priority, else_=3), task.id.desc()),
        "title": (func.lower(task.title).asc(), task.id.desc()),
    }
    return query.order_by(*orders[sort]).all()


def get_task(db: Session, task_id: int, owner_id: int):
    return db.query(models.Task).filter(models.Task.id == task_id, models.Task.owner_id == owner_id).first()


def create_task(db: Session, task: schemas.TaskCreate, owner_id: int):
    db_task = models.Task(**task.model_dump(), owner_id=owner_id)
    db.add(db_task)
    db.commit()
    db.refresh(db_task)
    return db_task


def update_task(db: Session, task_id: int, task: schemas.TaskUpdate, owner_id: int):
    db_task = get_task(db, task_id, owner_id)
    if not db_task:
        return None
    for key, value in task.model_dump(exclude_unset=True).items():
        setattr(db_task, key, value)
    db.commit()
    db.refresh(db_task)
    return db_task


def delete_task(db: Session, task_id: int, owner_id: int):
    db_task = get_task(db, task_id, owner_id)
    if not db_task:
        return False
    db.delete(db_task)
    db.commit()
    return True
