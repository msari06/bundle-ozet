from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from urllib.parse import quote, urlencode

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.templating import Jinja2Templates

from bundle_ozet.analyze import _looks_turkish
from bundle_ozet.config import AppConfig
from bundle_ozet.dashboard_summary import generate_executive_summary
from bundle_ozet.forecast import build_forecast_report
from bundle_ozet.startup_factory import generate_startup_factory_report
from bundle_ozet.timeseries import build_daily_series, series_to_csv_text
from bundle_ozet.stats import build_dashboard_stats
from bundle_ozet.store import AlertRow, SeenStore

_WEB_ROOT = Path(__file__).resolve().parent
_TEMPLATES = Jinja2Templates(directory=str(_WEB_ROOT / "templates"))


def _fmt_ts(ts: float) -> str:
    try:
        return datetime.fromtimestamp(ts).strftime("%d.%m.%Y %H:%M")
    except (ValueError, OSError):
        return ""


def _urlquote(s: str) -> str:
    return quote(s, safe="")


def _row_matches_query(row: AlertRow, q: str) -> bool:
    if not q:
        return True
    qlow = q.lower()
    return (
        qlow in row.title.lower()
        or qlow in row.summary.lower()
        or qlow in row.analysis_json.lower()
    )


def _row_is_global(row: AlertRow) -> bool:
    if row.source_name.startswith("Bundle:"):
        return False
    return True


def _infer_source_language(
    source_name: str,
    title: str,
    summary: str,
    analysis: dict,
) -> str:
    raw = str(analysis.get("original_language") or "").strip().lower()
    if raw and raw != "unknown":
        return raw.upper()

    source = source_name.lower()
    english_sources = [
        "techcrunch",
        "the verge",
        "venturebeat",
        "sifted",
        "tech.eu",
        "crunchbase",
    ]
    turkish_sources = [
        "bundle:",
        "webrazzi",
        "shiftdelete",
    ]
    if any(name in source for name in english_sources):
        return "EN"
    if any(name in source for name in turkish_sources):
        return "TR"

    text = f"{title}\n{summary}\n{analysis.get('opportunity_thesis', '')}".strip()
    return "TR" if _looks_turkish(text) else "INTL"


def _parse_optional_priority(v: str | int | None) -> int | None:
    if v is None:
        return None
    if isinstance(v, int):
        return v if 0 <= v <= 10 else None
    t = str(v).strip()
    if not t:
        return None
    try:
        n = int(t)
    except ValueError:
        return None
    return n if 0 <= n <= 10 else None


def _parse_ymd(s: str | None) -> date | None:
    if not s:
        return None
    t = str(s).strip()[:10]
    if len(t) < 10:
        return None
    try:
        return date.fromisoformat(t)
    except ValueError:
        return None


def _row_created_local_date(row: AlertRow) -> date:
    return datetime.fromtimestamp(row.created_at).date()


def _row_in_date_range(
    row: AlertRow, d_from: date | None, d_to: date | None
) -> bool:
    d = _row_created_local_date(row)
    if d_from and d < d_from:
        return False
    if d_to and d > d_to:
        return False
    return True


def index_query_string(
    *,
    q: str = "",
    filter_cat: str = "",
    scope: str = "all",
    page: int | None = None,
    min_priority: int | None = None,
    sort: str = "date",
    date_from: str = "",
    date_to: str = "",
) -> str:
    parts: list[tuple[str, str]] = []
    if q:
        parts.append(("q", q))
    if filter_cat:
        parts.append(("cat", filter_cat))
    if scope == "global":
        parts.append(("scope", "global"))
    if min_priority is not None:
        parts.append(("min_priority", str(min_priority)))
    if sort and sort != "date":
        parts.append(("sort", sort))
    df = (date_from or "").strip()
    if df:
        parts.append(("from", df[:10]))
    dt = (date_to or "").strip()
    if dt:
        parts.append(("to", dt[:10]))
    if page is not None and page > 1:
        parts.append(("page", str(page)))
    return urlencode(parts)


def _aggregate_category_counts(rows: list[AlertRow]) -> list[tuple[str, int]]:
    counts: dict[str, int] = {}
    for r in rows:
        for c in r.analysis_dict().get("categories") or []:
            if isinstance(c, str):
                t = c.strip()
                if t:
                    counts[t] = counts.get(t, 0) + 1
    return sorted(counts.items(), key=lambda x: (-x[1], x[0]))


def _list_index_alerts(
    store: SeenStore,
    cfg: AppConfig,
    q_raw: str | None,
    filter_cat: str,
    source_scope: str,
    page: int,
    min_priority: int | None = None,
    sort: str = "date",
    date_from_raw: str | None = None,
    date_to_raw: str | None = None,
) -> tuple[list[AlertRow], int, int]:
    q = (q_raw or "").strip()
    cc = cfg.categories
    per = max(1, min(cfg.ui.page_size, 200))
    p = max(1, page)
    sort_key = (sort or "date").strip().lower()
    if sort_key not in ("date", "priority"):
        sort_key = "date"
    df = _parse_ymd(date_from_raw)
    dt = _parse_ymd(date_to_raw)

    use_scan = bool(
        (filter_cat and cc.enabled)
        or source_scope == "global"
        or min_priority is not None
        or sort_key == "priority"
        or df is not None
        or dt is not None
    )

    if use_scan:
        scan = min(3000, max(500, per * 100))
        pool = store.list_alerts(limit=scan)
        if q:
            pool = [r for r in pool if _row_matches_query(r, q)]
        if source_scope == "global":
            pool = [r for r in pool if _row_is_global(r)]
        if filter_cat and cc.enabled:
            pool = [
                r
                for r in pool
                if filter_cat in (r.analysis_dict().get("categories") or [])
            ]
        if min_priority is not None:
            pool = [r for r in pool if r.priority_score >= min_priority]
        if df is not None or dt is not None:
            pool = [r for r in pool if _row_in_date_range(r, df, dt)]
        if sort_key == "priority":
            pool.sort(key=lambda r: (-r.priority_score, -r.created_at))
        else:
            pool.sort(key=lambda r: -r.created_at)
        total = len(pool)
        start = (p - 1) * per
        return pool[start : start + per], total, p

    total = store.count_alerts_matching(q if q else None)
    offset = (p - 1) * per
    alerts = store.list_alerts_page(
        limit=per,
        offset=offset,
        query=q if q else None,
    )
    return alerts, total, p


def _build_filter_pool(
    store: SeenStore,
    cfg: AppConfig,
    q_raw: str | None,
    source_scope: str,
    min_priority: int | None,
    sort: str,
    date_from_raw: str | None,
    date_to_raw: str | None,
) -> list[AlertRow]:
    q = (q_raw or "").strip()
    per = max(1, min(cfg.ui.page_size, 200))
    sort_key = (sort or "date").strip().lower()
    if sort_key not in ("date", "priority"):
        sort_key = "date"
    df = _parse_ymd(date_from_raw)
    dt = _parse_ymd(date_to_raw)

    scan = min(12_000, max(1500, per * 180))
    pool = store.list_alerts(limit=scan)
    if q:
        pool = [r for r in pool if _row_matches_query(r, q)]
    if source_scope == "global":
        pool = [r for r in pool if _row_is_global(r)]
    if min_priority is not None:
        pool = [r for r in pool if r.priority_score >= min_priority]
    if df is not None or dt is not None:
        pool = [r for r in pool if _row_in_date_range(r, df, dt)]
    if sort_key == "priority":
        pool.sort(key=lambda r: (-r.priority_score, -r.created_at))
    else:
        pool.sort(key=lambda r: -r.created_at)
    return pool


def create_app(store: SeenStore, cfg: AppConfig) -> FastAPI:
    app = FastAPI(title="Bundle Özet", docs_url=None, redoc_url=None)
    static_dir = _WEB_ROOT / "static"
    if static_dir.is_dir():
        app.mount(
            "/static",
            StaticFiles(directory=str(static_dir)),
            name="static",
        )

    cc = cfg.categories
    _TEMPLATES.env.filters["fmt_ts"] = _fmt_ts
    _TEMPLATES.env.filters["urlquote"] = _urlquote
    _TEMPLATES.env.globals["infer_source_language"] = _infer_source_language
    _TEMPLATES.env.globals["index_query_string"] = index_query_string

    @app.get("/health")
    async def health() -> JSONResponse:
        return JSONResponse(
            {
                "ok": True,
                "alerts_total": store.count_alerts(),
                "llm_today": store.llm_daily_count(),
                "last_fetch_ts": store.meta_get("last_fetch_ts"),
                "last_error": store.meta_get("last_fetch_error"),
            }
        )

    @app.get("/", response_class=HTMLResponse)
    async def index(
        request: Request,
        cat: str | None = None,
        q: str | None = None,
        scope: str = "all",
        page: int = 1,
        min_priority: str | None = Query(None),
        sort: str = "date",
        date_from: str | None = None,
        date_to: str | None = None,
    ) -> HTMLResponse:
        filter_cat = (cat or "").strip()
        source_scope = "global" if scope == "global" else "all"
        min_priority = _parse_optional_priority(min_priority)
        d_from = (date_from or "").strip()[:10] if date_from else ""
        d_to = (date_to or "").strip()[:10] if date_to else ""
        sort_v = (sort or "date").strip().lower()
        if sort_v not in ("date", "priority"):
            sort_v = "date"
        alerts, total, cur_page = _list_index_alerts(
            store,
            cfg,
            q,
            filter_cat,
            source_scope,
            page,
            min_priority=min_priority,
            sort=sort_v,
            date_from_raw=d_from or None,
            date_to_raw=d_to or None,
        )
        per = max(1, min(cfg.ui.page_size, 200))
        total_pages = max(1, (total + per - 1) // per) if total else 1
        category_chips: list[tuple[str, int]] = []
        if cc.enabled:
            chip_pool = _build_filter_pool(
                store,
                cfg,
                q,
                source_scope,
                min_priority=min_priority,
                sort=sort_v,
                date_from_raw=d_from or None,
                date_to_raw=d_to or None,
            )
            category_chips = _aggregate_category_counts(chip_pool)
        q_clean = (q or "").strip()
        qs_base = index_query_string(
            q=q_clean,
            filter_cat=filter_cat,
            scope=source_scope,
            page=None,
            min_priority=min_priority,
            sort=sort_v,
            date_from=d_from,
            date_to=d_to,
        )
        export_qs = index_query_string(
            q=q_clean,
            filter_cat=filter_cat,
            scope=source_scope,
            page=None,
            min_priority=min_priority,
            sort=sort_v,
            date_from=d_from,
            date_to=d_to,
        )
        export_lim = min(500, max(per, total or per))
        if export_qs:
            export_href = f"/export.json?limit={export_lim}&{export_qs}"
        else:
            export_href = f"/export.json?limit={export_lim}"
        qs_no_q = index_query_string(
            q="",
            filter_cat=filter_cat,
            scope=source_scope,
            page=None,
            min_priority=min_priority,
            sort=sort_v,
            date_from=d_from,
            date_to=d_to,
        )
        href_clear_q = "/" + ("?" + qs_no_q if qs_no_q else "")
        return _TEMPLATES.TemplateResponse(
            request,
            "index.html",
            {
                "alerts": alerts,
                "filter_cat": filter_cat,
                "q": q_clean,
                "scope": source_scope,
                "page": cur_page,
                "total": total,
                "total_pages": total_pages,
                "page_size": per,
                "category_chips": category_chips,
                "categories_enabled": cc.enabled,
                "min_priority": min_priority,
                "sort": sort_v,
                "date_from": d_from,
                "date_to": d_to,
                "qs_base": qs_base,
                "export_href": export_href,
                "href_clear_q": href_clear_q,
            },
        )

    @app.get("/export.json")
    async def export_json(
        limit: int = 100,
        min_priority: str | None = Query(None),
        q: str | None = None,
        cat: str | None = None,
        scope: str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
    ) -> JSONResponse:
        """Yerel kullanım içindir; panoyu internete açmayın."""
        lim = max(1, min(limit, 2000))
        scan = min(max(lim * 4, 200), 5000)
        pool = store.list_alerts(limit=scan)
        qq = (q or "").strip()
        if qq:
            pool = [r for r in pool if _row_matches_query(r, qq)]
        mp = _parse_optional_priority(min_priority)
        if mp is not None:
            pool = [r for r in pool if r.priority_score >= mp]
        fc = (cat or "").strip()
        if fc and cfg.categories.enabled:
            pool = [
                r
                for r in pool
                if fc in (r.analysis_dict().get("categories") or [])
            ]
        if (scope or "").strip() == "global":
            pool = [r for r in pool if _row_is_global(r)]
        df = _parse_ymd((date_from or "").strip() or None)
        dt = _parse_ymd((date_to or "").strip() or None)
        if df is not None or dt is not None:
            pool = [r for r in pool if _row_in_date_range(r, df, dt)]
        pool = pool[:lim]
        payload = [
            {
                "id": r.id,
                "stable_id": r.stable_id,
                "source_name": r.source_name,
                "title": r.title,
                "link": r.link,
                "summary": r.summary,
                "published_at": r.published_at,
                "priority_score": r.priority_score,
                "notified": r.notified,
                "created_at": r.created_at,
                "analysis": r.analysis_dict(),
            }
            for r in pool
        ]
        return JSONResponse(content=payload)

    @app.get("/a/{alert_id}", response_class=HTMLResponse)
    async def alert_detail(request: Request, alert_id: int) -> HTMLResponse:
        row = store.get_alert(alert_id)
        if row is None:
            return _TEMPLATES.TemplateResponse(
                request,
                "not_found.html",
                {"alert_id": alert_id},
                status_code=404,
            )
        analysis = row.analysis_dict()
        return _TEMPLATES.TemplateResponse(
            request,
            "detail.html",
            {"alert": row, "analysis": analysis},
        )

    @app.get("/api/stats.json")
    async def api_stats() -> JSONResponse:
        stats = build_dashboard_stats(store, cfg.dashboard.max_rows_scan)
        return JSONResponse(stats)

    @app.get("/api/forecast.json")
    async def api_forecast(horizon: int = 7) -> JSONResponse:
        h = max(1, min(horizon, 30))
        series = build_daily_series(
            store,
            max_rows=cfg.dashboard.max_rows_scan,
            fill_gaps=True,
        )
        if len(series) < 14:
            raise HTTPException(
                status_code=422,
                detail="Tahmin için en az 14 günlük veri gerekir.",
            )
        return JSONResponse(build_forecast_report(series, horizon=h))

    @app.get("/api/timeseries.csv")
    async def api_timeseries_csv() -> Response:
        """Günlük haber sayısı zaman serisi (Seçenek A) — CSV indirme."""
        series = build_daily_series(
            store,
            max_rows=cfg.dashboard.max_rows_scan,
            fill_gaps=True,
        )
        body = series_to_csv_text(series)
        return Response(
            content=body,
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": 'attachment; filename="daily_timeseries.csv"'
            },
        )

    @app.post("/api/dashboard-summary")
    async def api_dashboard_summary() -> JSONResponse:
        if not cfg.dashboard.summary_enabled:
            raise HTTPException(status_code=403, detail="Yönetici özeti yapılandırmada kapalı.")
        try:
            text = generate_executive_summary(store, cfg)
        except RuntimeError as e:
            raise HTTPException(status_code=503, detail=str(e)) from e
        return JSONResponse({"summary": text})

    @app.get("/dashboard", response_class=HTMLResponse)
    async def dashboard_page(request: Request) -> HTMLResponse:
        return _TEMPLATES.TemplateResponse(
            request,
            "dashboard.html",
            {
                "summary_enabled": cfg.dashboard.summary_enabled,
                "dry_run_llm": cfg.dry_run_llm,
            },
        )

    @app.get("/girisim-fabrikasi", response_class=HTMLResponse)
    async def startup_factory_page(request: Request) -> HTMLResponse:
        return _TEMPLATES.TemplateResponse(
            request,
            "startup_factory.html",
            {
                "factory_enabled": cfg.startup_factory.enabled,
                "dry_run_llm": cfg.dry_run_llm,
            },
        )

    @app.post("/api/startup-factory")
    async def api_startup_factory(period: str = "weekly") -> JSONResponse:
        p = (period or "").strip().lower()
        if p not in ("daily", "weekly", "monthly"):
            raise HTTPException(
                status_code=422,
                detail="period değeri daily, weekly veya monthly olmalı.",
            )
        try:
            payload = generate_startup_factory_report(store, cfg, p)
        except RuntimeError as e:
            raise HTTPException(status_code=503, detail=str(e)) from e
        return JSONResponse(payload)

    @app.get("/istatistik")
    async def istatistik_redirect() -> RedirectResponse:
        return RedirectResponse(url="/dashboard", status_code=307)

    return app
