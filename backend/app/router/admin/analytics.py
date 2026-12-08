import threading
from contextlib import contextmanager
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import ValidationError
from sqlalchemy import text

from app.agents.business_supervisor import run_business_analysis
from app.db.postgres import SessionLocal
from app.schemas.analytics import AnalysisIn, AnalysisPeriod
from app.service.analytics_metrics import snapshot
from app.service.tracking_service import overview as tracking_overview
from app.utils.deps import get_current_admin


router = APIRouter(prefix="/admin/analytics", tags=["admin/经营分析中心"], dependencies=[Depends(get_current_admin)])
analysis_slots = threading.BoundedSemaphore(2)


def metrics_factory():
    return SessionLocal


def analysis_runner():
    return run_business_analysis


def read_snapshot(period, factory):
    with factory() as db:
        if db.bind.dialect.name == "postgresql":
            db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
            db.execute(text("SET LOCAL statement_timeout = '10000ms'"))
        return snapshot(db, period)


@router.get("/overview")
def overview(start_date: date | None = Query(None), end_date: date | None = Query(None), factory=Depends(metrics_factory)):
    try:
        period = AnalysisPeriod(**{key: value for key, value in {"start_date": start_date, "end_date": end_date}.items() if value is not None})
    except ValidationError:
        raise HTTPException(422, "日期范围无效：开始不能晚于结束，最多90天，不能包含未来日期")
    try:
        return read_snapshot(period, factory)
    except Exception:
        raise HTTPException(503, "经营统计暂不可用，请检查数据库和客服表初始化状态")


@router.post("/analyze")
def analyze(data: AnalysisIn, factory=Depends(metrics_factory), runner=Depends(analysis_runner)):
    if not analysis_slots.acquire(blocking=False):
        raise HTTPException(429, "已有分析正在进行，请稍后再试")
    try:
        try:
            values = read_snapshot(AnalysisPeriod(start_date=data.start_date, end_date=data.end_date), factory)
        except Exception:
            raise HTTPException(503, "经营统计暂不可用，请检查数据库和客服表初始化状态")
        return runner(data.question, values)
    finally:
        analysis_slots.release()


@router.get("/traffic")
def traffic(start_date: date | None = Query(None), end_date: date | None = Query(None), factory=Depends(metrics_factory)):
    try:
        period = AnalysisPeriod(**{key: value for key, value in {"start_date": start_date, "end_date": end_date}.items() if value is not None})
    except ValidationError:
        raise HTTPException(422, "日期范围无效：最多90天，不能包含未来日期")
    try:
        with factory() as db:
            return tracking_overview(db, period)
    except Exception:
        raise HTTPException(503, "访问统计暂不可用，请检查埋点表初始化状态")
