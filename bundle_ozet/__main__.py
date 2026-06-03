from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import sys
import threading
import time
import traceback
import webbrowser
from pathlib import Path

import httpx
import uvicorn

from bundle_ozet.analyze import (
    analyze_item,
    combine_system_prompts,
    load_system_prompt,
    maybe_translate_item_to_turkish,
)
from bundle_ozet.article_fetch import enrich_article_summary
from bundle_ozet.config import (
    AppConfig,
    load_config,
    load_founder_context_text,
    resolve_data_dir,
    resolve_system_prompt_path,
    ui_base_url,
)
from bundle_ozet.fetchers.bundle import fetch_bundle_feed_async
from bundle_ozet.fetchers.rss import fetch_all_rss_async
from bundle_ozet.notify import (
    format_notification_body,
    is_quiet_hours,
    notify_desktop,
    notify_popup_async,
    send_secondary_channels,
)
from bundle_ozet.pipeline import (
    filter_new_items,
    keyword_match_any,
    pre_llm_filter_pass,
    sort_newsitems_newest_first,
)
from bundle_ozet.research import gather_research_context
from bundle_ozet.forecast import build_forecast_report
from bundle_ozet.store import SeenStore
from bundle_ozet.timeseries import build_daily_series, export_daily_csv
from bundle_ozet.web.app import create_app

log = logging.getLogger("bundle_ozet")


def _setup_logging(verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    if verbose:
        logging.getLogger("httpx").setLevel(logging.WARNING)
        logging.getLogger("httpcore").setLevel(logging.WARNING)


def _project_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _start_ui_server(cfg: AppConfig, store: SeenStore) -> None:
    if not cfg.ui.enabled:
        return
    app = create_app(store, cfg)

    def run() -> None:
        uvicorn.run(
            app,
            host=cfg.ui.host,
            port=cfg.ui.port,
            log_level="warning",
            access_log=False,
        )

    threading.Thread(target=run, daemon=True).start()
    base = ui_base_url(cfg)
    log.info("Detay panosu: %s/", base)
    if cfg.ui.open_browser_on_start:
        time.sleep(0.4)
        webbrowser.open(f"{base}/")


def _check_api_keys(cfg: AppConfig) -> None:
    if cfg.dry_run_llm:
        return
    prov = (cfg.llm.provider or "openai").lower().strip()
    if prov == "anthropic":
        if not (os.environ.get("ANTHROPIC_API_KEY") or "").strip():
            log.error("ANTHROPIC_API_KEY tanımlı değil (llm.provider: anthropic).")
            sys.exit(1)
    elif not (os.environ.get("OPENAI_API_KEY") or "").strip():
        log.error(
            "OPENAI_API_KEY tanımlı değil. Çözümler:\n"
            "  • .env: OPENAI_API_KEY=sk-... veya Anthropic için ANTHROPIC_API_KEY + llm.provider: anthropic\n"
            "  • Anahtarsız: --dry-run veya dry_run_llm: true"
        )
        sys.exit(1)


async def _run_worker_loop(
    args: argparse.Namespace,
    cfg: AppConfig,
    root: Path,
    store: SeenStore,
    system_prompt: str,
) -> None:
    timeout = httpx.Timeout(30.0, connect=10.0)
    headers = {"User-Agent": cfg.user_agent}

    log.info(
        "Başladı (Bundle sayfaları: %s, RSS: %s kaynak, LLM: %s)",
        cfg.bundle.pages,
        len(cfg.rss.sources),
        cfg.llm.provider,
    )

    last_bundle = 0.0
    last_rss = 0.0

    async with httpx.AsyncClient(
        timeout=timeout, headers=headers, follow_redirects=True
    ) as client:
        while True:
            now = time.time()
            run_bundle = (now - last_bundle) >= cfg.bundle.poll_seconds
            run_rss = (now - last_rss) >= cfg.rss.poll_seconds

            backlog_short_sleep = False
            if run_bundle or run_rss:
                items: list = []
                errs: list[str] = []
                if run_bundle:
                    try:
                        items.extend(await fetch_bundle_feed_async(client, cfg))
                        last_bundle = now
                    except Exception:
                        errs.append(traceback.format_exc())
                if run_rss and cfg.rss.sources:
                    try:
                        items.extend(await fetch_all_rss_async(client, cfg))
                        last_rss = now
                    except Exception:
                        errs.append(traceback.format_exc())

                store.meta_set("last_fetch_ts", str(time.time()))
                if errs:
                    store.meta_set("last_fetch_error", errs[0][:2000])
                    for e in errs:
                        log.error("Kaynak hatası:\n%s", e)
                else:
                    store.meta_set("last_fetch_error", "")

                fresh = filter_new_items(items, cfg, store.is_seen)
                if fresh:
                    sort_newsitems_newest_first(fresh)
                    cap = cfg.llm.max_analyses_per_cycle
                    if len(fresh) > cap:
                        backlog_short_sleep = True
                    for item in fresh[:cap]:
                        if not store.llm_daily_under_cap(cfg.llm.daily_max_analyses):
                            log.warning(
                                "Günlük LLM limiti (%s) doldu; döngü sonuna kadar atlanıyor",
                                cfg.llm.daily_max_analyses,
                            )
                            break

                        sid = item.stable_id()
                        if not pre_llm_filter_pass(item, cfg):
                            log.debug("pre_llm süzgeci: %s", item.title[:70])
                            store.mark_seen(sid)
                            continue

                        do_fetch = cfg.fetch_article.enabled
                        if do_fetch and cfg.fetch_article.only_when_keywords:
                            do_fetch = keyword_match_any(
                                item,
                                cfg.fetch_article.only_when_keywords,
                                cfg.keyword_case_insensitive,
                            )
                        if do_fetch:
                            item = await enrich_article_summary(
                                client,
                                item,
                                cfg.fetch_article.max_chars,
                                cfg.fetch_article.timeout_seconds,
                            )

                        # Çeviriden önce: DDG sorgusu orijinal dilde (Türkçe başlık "ikiz" vb. yanlış SERP üretir)
                        research_sources = []
                        if cfg.research.enabled:
                            try:
                                research_sources = await gather_research_context(
                                    client, item, cfg.research
                                )
                            except Exception:
                                log.debug(
                                    "Otomatik araştırma alınamadı: %s",
                                    sid,
                                    exc_info=True,
                                )

                        translation_meta: dict[str, str] = {}
                        try:
                            item, translation_meta = maybe_translate_item_to_turkish(
                                item,
                                cfg.llm,
                                cfg.translation,
                                dry_run=cfg.dry_run_llm,
                            )
                        except Exception:
                            log.debug(
                                "Çeviri atlandı: %s",
                                sid,
                                exc_info=True,
                            )

                        try:
                            analysis = analyze_item(
                                item,
                                system_prompt,
                                cfg.llm,
                                dry_run=cfg.dry_run_llm,
                                categories_cfg=cfg.categories,
                                research_sources=research_sources,
                            )
                        except Exception:
                            log.error(
                                "LLM analiz hatası (%s):\n%s",
                                sid,
                                traceback.format_exc(),
                            )
                            store.mark_seen(sid)
                            continue

                        if translation_meta:
                            analysis = analysis.model_copy(update=translation_meta)

                        store.llm_daily_increment()

                        notified = (
                            analysis.priority_score
                            >= cfg.llm.min_priority_to_notify
                        )
                        alert_id = store.save_alert(
                            stable_id=sid,
                            source_name=item.source_name,
                            title=item.title,
                            link=item.link,
                            summary=item.summary,
                            published_at=item.published_at,
                            analysis_json=analysis.model_dump_json(),
                            priority_score=analysis.priority_score,
                            notified=notified,
                        )

                        if not notified:
                            log.info(
                                "Eşik altı (skor=%s), panoya yazıldı: %s",
                                analysis.priority_score,
                                item.title[:80],
                            )
                            store.mark_seen(sid)
                            continue

                        title = f"Fırsat · {item.title[:70]}"
                        detail_url = (
                            f"{ui_base_url(cfg)}/a/{alert_id}"
                            if cfg.ui.enabled
                            else None
                        )
                        body_text = format_notification_body(
                            item, analysis, detail_url=detail_url
                        )

                        if cfg.notify.use_notify_send:
                            try:
                                if is_quiet_hours(cfg.notify):
                                    log.info(
                                        "Sessiz saat: masaüstü bildirimi atlandı (%s)",
                                        item.title[:50],
                                    )
                                else:
                                    notify_desktop(
                                        title,
                                        body_text,
                                        desktop_entry=cfg.notify.desktop_entry,
                                        notify_cfg=cfg.notify,
                                    )
                            except Exception:
                                log.error(
                                    "Bildirim hatası:\n%s",
                                    traceback.format_exc(),
                                )

                        try:
                            send_secondary_channels(
                                cfg.channels,
                                title,
                                body_text,
                                analysis.priority_score,
                                cfg.llm.min_priority_to_notify,
                            )
                        except Exception:
                            log.error(
                                "İkincil kanal hatası:\n%s",
                                traceback.format_exc(),
                            )

                        if (
                            cfg.notify.show_popup_window
                            and analysis.priority_score
                            >= cfg.notify.popup_min_priority
                        ):
                            notify_popup_async(title, body_text)

                        store.mark_seen(sid)

            if args.once:
                break

            t = time.time()
            w_bundle = max(0.0, cfg.bundle.poll_seconds - (t - last_bundle))
            w_rss = (
                max(0.0, cfg.rss.poll_seconds - (t - last_rss))
                if cfg.rss.sources
                else float("inf")
            )
            sleep_s = min(w_bundle, w_rss)
            if sleep_s == float("inf") or sleep_s <= 0:
                sleep_s = 30.0
            if backlog_short_sleep:
                sleep_s = min(
                    sleep_s,
                    max(5.0, float(cfg.llm.backlog_resleep_seconds)),
                )
            sleep_s = min(sleep_s, 300.0)
            log.debug("%.0f sn sonra yeniden kontrol", sleep_s)
            await asyncio.sleep(sleep_s)


def _run_export_json(store: SeenStore, out_path: Path, limit: int) -> None:
    rows = store.list_alerts(limit=max(1, min(limit, 5000)))
    payload = []
    for r in rows:
        payload.append(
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
        )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _run_digest_text(store: SeenStore, limit: int) -> None:
    rows = store.list_alerts(limit=max(1, min(limit, 500)))
    for r in rows:
        print(f"[{r.priority_score}] {r.title}")


def _run_export_timeseries(
    store: SeenStore,
    out_path: Path,
    max_rows: int,
    fill_gaps: bool,
) -> None:
    series = build_daily_series(store, max_rows=max_rows, fill_gaps=fill_gaps)
    export_daily_csv(series, out_path)


def _run_forecast_report(
    store: SeenStore,
    *,
    max_rows: int,
    horizon: int,
) -> None:
    series = build_daily_series(store, max_rows=max_rows, fill_gaps=True)
    report = build_forecast_report(series, horizon=horizon)
    print(json.dumps(report, ensure_ascii=False, indent=2))


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Bundle özet — haber + LLM + bildirim")
    parser.add_argument(
        "-c",
        "--config",
        type=Path,
        default=None,
        help="config.yaml yolu",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Tek döngü çalıştır ve çık",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="LLM çağrısı yapma (yerel örnek analiz)",
    )
    parser.add_argument(
        "--export-json",
        type=Path,
        default=None,
        metavar="PATH",
        help="SQLite kayıtlarını JSON olarak dışa aktar ve çık (worker çalışmaz)",
    )
    parser.add_argument(
        "--export-limit",
        type=int,
        default=500,
        help="--export-json ile en fazla kaç kayıt (varsayılan 500)",
    )
    parser.add_argument(
        "--digest-text",
        action="store_true",
        help="Son kayıtların başlık listesini stdout'a yaz ve çık (cron özet)",
    )
    parser.add_argument(
        "--export-timeseries",
        type=Path,
        default=None,
        metavar="PATH",
        help="Günlük haber sayısı zaman serisini CSV olarak dışa aktar",
    )
    parser.add_argument(
        "--forecast",
        action="store_true",
        help="Günlük count için walk-forward metrik + 7 gün tahmin (JSON stdout)",
    )
    parser.add_argument(
        "--forecast-horizon",
        type=int,
        default=7,
        help="--forecast ile kaç gün ileri tahmin",
    )
    parser.add_argument(
        "--timeseries-max-rows",
        type=int,
        default=5000,
        help="Zaman serisi için en fazla kaç alert taranır",
    )
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)

    _setup_logging(args.verbose)
    root = _project_root()
    if args.config is not None and not args.config.is_file():
        parser.error(f"Yapılandırma dosyası yok: {args.config}")
    cfg_path = args.config or (root / "config.yaml")
    cfg = load_config(cfg_path if cfg_path.is_file() else None)
    if args.dry_run:
        cfg = cfg.model_copy(update={"dry_run_llm": True})

    data_dir = resolve_data_dir(cfg)
    store = SeenStore(data_dir / "state.sqlite3")
    try:
        if args.export_json is not None:
            _run_export_json(store, args.export_json, args.export_limit)
            log.info("Dışa aktarıldı: %s", args.export_json)
            return
        if args.digest_text:
            _run_digest_text(store, cfg.digest.list_limit)
            return
        if args.export_timeseries is not None:
            _run_export_timeseries(
                store,
                args.export_timeseries,
                args.timeseries_max_rows,
                fill_gaps=True,
            )
            log.info("Zaman serisi dışa aktarıldı: %s", args.export_timeseries)
            return
        if args.forecast:
            _run_forecast_report(
                store,
                max_rows=args.timeseries_max_rows,
                horizon=max(1, min(args.forecast_horizon, 30)),
            )
            return
    finally:
        if (
            args.export_json is not None
            or args.digest_text
            or args.export_timeseries is not None
            or args.forecast
        ):
            store.close()

    _check_api_keys(cfg)

    _start_ui_server(cfg, store)
    base_prompt = load_system_prompt(resolve_system_prompt_path(cfg, root))
    founder = load_founder_context_text(cfg, root)
    system_prompt = combine_system_prompts(
        base_prompt,
        founder,
        max_chars=cfg.founder_context_max_chars,
    )

    try:
        asyncio.run(
            _run_worker_loop(args, cfg, root, store, system_prompt),
        )
    finally:
        store.close()


if __name__ == "__main__":
    main(sys.argv[1:])
