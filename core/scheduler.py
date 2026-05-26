from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.executors.asyncio import AsyncIOExecutor
from apscheduler.jobstores.memory import MemoryJobStore


def create_scheduler() -> AsyncIOScheduler:
    """Create and return a configured APScheduler instance."""
    jobstores = {
        "default": MemoryJobStore(),
    }
    executors = {
        "default": AsyncIOExecutor(),
    }
    job_defaults = {
        "coalesce": True,        # merge missed runs into a single execution
        "max_instances": 1,      # prevent overlapping runs of the same job
        "misfire_grace_time": 60,
    }

    scheduler = AsyncIOScheduler(
        jobstores=jobstores,
        executors=executors,
        job_defaults=job_defaults,
    )
    return scheduler
