# Automated quality gates

OPUS keeps its application runtime free of third-party packages. The quality
tools in `requirements-dev.txt` are for development and CI only; they are not
needed to run `python -m opus`.

## Local commands

From the repository root, using Python 3.11 or newer:

```bash
python -m pip install -r requirements-dev.txt
python -m compileall -q opus tests main.py
python -m bandit -r opus scripts --severity-level medium --confidence-level medium
python -m coverage run --branch -m unittest discover -s tests -v
python -m coverage report --show-missing --fail-under=70
```

## CI policy

| Gate | Scope | Acceptance rule |
| --- | --- | --- |
| Python compilation | `opus/`, `tests/`, `main.py` | Must compile on Python 3.11, 3.12, and 3.13 |
| Frontend syntax | `opus/static/app.js` | Node syntax check must pass |
| API contract syntax | `docs/openapi.json` | JSON parser must accept the document |
| Unit and integration tests | All `tests/` | Every test must pass in the three-version matrix |
| Coverage | `opus/` | Branch measurement enabled; combined statement/branch coverage must be at least 70% |
| Static security analysis | `opus/` and `scripts/` | Bandit findings must not meet both medium-or-higher severity and medium-or-higher confidence |

The coverage report omits `opus/__main__.py`, which is a thin command-line
entry point that delegates application startup. Coverage data and HTML reports
are ignored by Git. The CI workflow installs the exact direct tool versions
listed in `requirements-dev.txt` and caches the pip environment by that file.

## Interpretation and limitations

Coverage indicates which code paths the test suite exercised. It is not proof
that untested code is correct, that all business requirements are met, or that
the application is safe for live deployment. Bandit is a static Python source
scanner; it does not scan transitive dependencies, GitHub Actions, the runner
image, browser JavaScript, configuration outside the scanned paths, or a
running deployment. A clean Bandit run is not a penetration test or security
certification.

The existing OPUS boundary remains unchanged: synthetic data only, loopback
binding only, and no real police/personal data or network exposure. The missing
identity, authorization, encryption, independent audit, retention, privacy,
and agency acceptance controls remain release blockers.

## Latest verified CI result

GitHub Actions run [#52448081242](https://github.com/ATULPANDEYIITR/OPUS_Unified_Police_Operations_Intelligence_System/actions/runs/52448081242)
passed on the final branch head for Python 3.11, 3.12, and 3.13. Each job
passed compilation, JavaScript/OpenAPI checks, Bandit, and all 108 tests. The
combined statement/branch coverage for `opus/` was 85.5% in each job,
exceeding the 70% minimum. Bandit reported no findings at the configured
medium-or-higher severity and confidence thresholds.
