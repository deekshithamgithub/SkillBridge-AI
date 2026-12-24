import json

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import AnalysisRecord, LearnedSkill, User


def save_analysis(db: Session, user_id: int, top_job: str, top_score: float, skills: set):
    db.add(AnalysisRecord(user_id=user_id, top_job=top_job, top_score=top_score,
                          skills=json.dumps(sorted(skills))))
    db.commit()


def get_history(db: Session, user_id: int, limit: int = 30) -> list:
    rows = db.scalars(
        select(AnalysisRecord).where(AnalysisRecord.user_id == user_id)
        .order_by(AnalysisRecord.id.desc()).limit(limit)
    ).all()
    return [
        {"created_at": r.created_at.isoformat(), "top_job": r.top_job, "top_score": r.top_score}
        for r in reversed(rows)
    ]


def get_learned(db: Session, user_id: int) -> set:
    return set(db.scalars(select(LearnedSkill.skill).where(LearnedSkill.user_id == user_id)).all())


def toggle_learned(db: Session, user_id: int, skill: str) -> set:
    existing = db.scalar(
        select(LearnedSkill).where(LearnedSkill.user_id == user_id, LearnedSkill.skill == skill)
    )
    if existing:
        db.delete(existing)
    else:
        db.add(LearnedSkill(user_id=user_id, skill=skill))
    db.commit()
    return get_learned(db, user_id)


def delete_user(db: Session, user_id: int):
    db.execute(delete(LearnedSkill).where(LearnedSkill.user_id == user_id))
    db.execute(delete(AnalysisRecord).where(AnalysisRecord.user_id == user_id))
    db.execute(delete(User).where(User.id == user_id))
    db.commit()