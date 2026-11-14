from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable, Dict, List


def run_fleet(
    jobs: List[Dict[str, str]],
    make_harness: Callable[[str], Any],
    max_workers: int = 4,
) -> List[Dict[str, Any]]:
    """Run multiple agent harness tasks concurrently.

    Parameters:
    - jobs: List of dicts, each with keys 'name', 'workdir', 'task'.
    - make_harness: Factory callback (workdir) -> Harness instance.
    - max_workers: Number of concurrent worker threads (default 4).

    Returns list of dicts in input order:
    - {"name": str, "ok": True, "report": str} on success
    - {"name": str, "ok": False, "report": "<type>: <message>"} on failure
    """
    def _execute_job(job: Dict[str, str]) -> Dict[str, Any]:
        name = job.get("name", "")
        workdir = job.get("workdir", ".")
        task = job.get("task", "")
        try:
            h = make_harness(workdir)
            report = h.run(task)
            return {"name": name, "ok": True, "report": report}
        except Exception as exc:
            return {
                "name": name,
                "ok": False,
                "report": f"{type(exc).__name__}: {exc}",
            }

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        results = list(executor.map(_execute_job, jobs))

    return results
