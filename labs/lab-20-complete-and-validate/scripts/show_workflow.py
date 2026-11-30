"""Print the jobs of the CI workflow and what each needs: python -m scripts.show_workflow

A quick look at the pipeline's shape without leaving the terminal (needs PyYAML, a dev dependency).
"""

from pathlib import Path

import yaml

WORKFLOW = Path(".github/workflows/ci.yml")


def main() -> None:
    jobs = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]
    for name, job in jobs.items():
        needs = ", ".join(job.get("needs", [])) or "nothing"
        print(f"{name}: needs {needs}")
        for step in job["steps"]:
            if "uses" in step:
                print(f"    uses {step['uses']}")


if __name__ == "__main__":
    main()
