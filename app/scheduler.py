"""APScheduler 定时任务：每周一增量抓取。"""
from apscheduler.schedulers.background import BackgroundScheduler

_scheduler = None


def get_scheduler():
    global _scheduler
    if _scheduler is None:
        _scheduler = BackgroundScheduler()
    return _scheduler


def start_scheduler(day_of_week='mon', hour=6, minute=0):
    """默认每周一 06:00 执行增量抓取。"""
    sched = get_scheduler()
    sched.add_job(run_crawl_job, 'cron',
                  day_of_week=day_of_week, hour=hour, minute=minute,
                  id='news_crawl', replace_existing=True, misfire_grace_time=3600)
    sched.start()
    print(f'Scheduler: every {day_of_week} {hour:02d}:{minute:02d} (incremental)')
    return sched


def run_crawl_job():
    """定时增量抓取：从上次成功抓取日期到今天。"""
    from app.crawler import crawl_all
    from app.database import (insert_news, build_records_from_news,
                              log_crawl, get_last_crawl_date)
    try:
        since = get_last_crawl_date()
        items = crawl_all(since=since)
        new_count, total, relevant = insert_news(items)
        rec_count = build_records_from_news()
        log_crawl('scheduler', 'success', new_count, relevant, rec_count)
        print(f'[crawl] since={since} crawled={len(items)} new={new_count} records={rec_count}')
    except Exception as e:
        log_crawl('scheduler', 'error', 0, 0, 0, str(e)[:200])
